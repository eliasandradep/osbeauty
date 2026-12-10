"""Lembrete de confirmação de presença via WhatsApp — 24h antes do
agendamento, pedindo confirmação (SIM) ou cancelamento (NÃO) à cliente.

Funciona independente do atendimento por IA (ai_attendance) ou do funil
Renata Rosa — é uma garantia básica de agenda, não um recurso de plano. Por
isso roda antes de qualquer gating desses dois, direto no webhook (ver
meta_webhook/routes.py::_processar_evento), e nunca depende de
AtendimentoIAConversa.

Envio do lembrete em si via Message Template da Meta (não texto livre):
mensagens iniciadas pela EMPRESA só são aceitas pela Graph API dentro de um
template pré-aprovado no WhatsApp Business Manager — texto livre só vale
dentro da janela de 24h desde a última mensagem do CLIENTE, o que quase
nunca é o caso aqui (o lembrete é a empresa iniciando contato dias depois
do agendamento ter sido feito). A resposta da cliente, em contrapartida,
reabre essa janela — por isso a confirmação/cancelamento (tratar_resposta)
responde com texto livre normalmente.

Desambiguação sem estado: em vez de guardar "aguardando resposta de qual
agendamento" numa tabela de conversa, cada mensagem é resolvida direto
contra o banco — "tem algum Agendamento desse telefone/empresa com
status='agendado' e lembrete_enviado=True?" Se houver mais de um (raro),
aplica na mais próxima e confirma qual foi afetado na resposta.
"""
import json
import logging
import os
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import meta_client
from crypto_utils import decrypt_token
from meta_webhook.phone_utils import mesmo_telefone, para_wa_id
from models import db, Agendamento, AgendamentoHistorico, IntegracaoMeta, AGENDAMENTO_STATUS

logger = logging.getLogger(__name__)

_TZ_BRASIL = ZoneInfo('America/Sao_Paulo')

TEMPLATE_NOME   = os.getenv('WHATSAPP_TEMPLATE_CONFIRMACAO_NOME', 'confirmacao_agendamento')
TEMPLATE_IDIOMA = os.getenv('WHATSAPP_TEMPLATE_CONFIRMACAO_IDIOMA', 'pt_BR')

_RE_SIM = re.compile(r'(?i)\b(sim|claro|confirmo|confirmar|pode ser|com certeza|certeza|isso|ok)\b')
_RE_NAO = re.compile(r'(?i)\b(n[aã]o|cancela|cancelar)\b')


def _agora_local():
    return datetime.now(_TZ_BRASIL).replace(tzinfo=None)


def _servico_nome(a):
    if a.servicos_lista:
        return ', '.join(s.nome for s in a.servicos_lista)
    return a.servico.nome if a.servico else 'atendimento'


def _integracao_whatsapp(empresa_id):
    return IntegracaoMeta.query.filter_by(empresa_id=empresa_id, canal='whatsapp', status='conectado').first()


def enviar_lembretes_pendentes():
    """Chamado pelo job do APScheduler (app.py) periodicamente. Candidatos:
    agendados, com lembrete_wa ligado, ainda não enviados, com telefone
    cadastrado, cujo horário cai dentro das próximas 24h."""
    agora  = _agora_local()
    limite = agora + timedelta(hours=24)
    candidatos = Agendamento.query.filter(
        Agendamento.status == 'agendado',
        Agendamento.lembrete_wa.is_(True),
        Agendamento.lembrete_enviado.is_(False),
        Agendamento.telefone.isnot(None),
        Agendamento.data >= agora.date(),
        Agendamento.data <= limite.date(),
    ).all()
    for a in candidatos:
        dt = datetime.combine(a.data, a.hora_inicio)
        if not (agora < dt <= limite):
            continue
        try:
            _enviar_lembrete(a)
        except Exception:
            logger.exception('Falha ao enviar lembrete de confirmação (agendamento %s)', a.id)


def _enviar_lembrete(a):
    integ = _integracao_whatsapp(a.empresa_id)
    if not integ:
        return
    # Só tenta enviar depois que o template customizado do tenant foi
    # aprovado pela Meta (ver admin/routes.py::configuracoes, section
    # 'confirmacao_whatsapp') — sem isso a chamada à Graph API só falharia.
    if integ.confirmacao_template_status != 'aprovado':
        return
    wa_id = para_wa_id(a.telefone)
    if not wa_id:
        return
    token = decrypt_token(integ.access_token_enc)
    valores = {
        'nome': a.nome_cliente,
        'empresa': integ.empresa.nome,
        'data': a.data.strftime('%d/%m'),
        'hora': a.hora_inicio.strftime('%H:%M'),
        'servico': _servico_nome(a),
    }
    tokens = json.loads(integ.confirmacao_template_params or '[]')
    componentes = [{
        'type': 'body',
        'parameters': [{'type': 'text', 'text': valores[tok]} for tok in tokens],
    }]
    meta_client.enviar_template_whatsapp(integ.identificador_externo, wa_id, TEMPLATE_NOME,
                                         TEMPLATE_IDIOMA, componentes, token)
    a.lembrete_enviado = True
    db.session.commit()


def _agendamentos_pendentes_confirmacao(empresa_id, telefone):
    candidatos = Agendamento.query.filter(
        Agendamento.empresa_id == empresa_id,
        Agendamento.status == 'agendado',
        Agendamento.lembrete_enviado.is_(True),
    ).order_by(Agendamento.data, Agendamento.hora_inicio).all()
    return [a for a in candidatos if mesmo_telefone(a.telefone, telefone)]


def tratar_resposta(integ, evento) -> bool:
    """Chamado pelo webhook (meta_webhook/routes.py::_processar_evento)
    antes de qualquer outro roteamento (IA/funil/menu padrão) — a
    confirmação de presença vale pra qualquer tenant, independente de
    plano. Retorna True se tratou a mensagem (chamador não deve
    processá-la de novo)."""
    if evento.get('canal') != 'whatsapp':
        return False
    telefone = evento.get('phone') or evento.get('external_thread_id')
    if not telefone:
        return False

    pendentes = _agendamentos_pendentes_confirmacao(integ.empresa_id, telefone)
    if not pendentes:
        return False

    agendamento = pendentes[0]  # mais próxima no tempo
    texto = (evento.get('mensagem') or '').strip()
    if _RE_NAO.search(texto):
        novo_status, resposta = 'cancelado', _texto_cancelado(agendamento)
    elif _RE_SIM.search(texto):
        novo_status, resposta = 'confirmado', _texto_confirmado(agendamento)
    else:
        _responder(integ, evento, _texto_nao_entendi(agendamento))
        return True

    agendamento.status = novo_status
    db.session.add(AgendamentoHistorico(
        empresa_id=agendamento.empresa_id,
        agendamento_id=agendamento.id,
        cliente_nome=agendamento.nome_cliente,
        data_agendamento=agendamento.data,
        acao='status',
        descricao=(f'Status: Agendado → {dict(AGENDAMENTO_STATUS).get(novo_status, novo_status)} '
                   '(resposta da cliente ao lembrete via WhatsApp)'),
        usuario_id=None,
        usuario_nome='Cliente via WhatsApp',
    ))
    db.session.commit()
    _responder(integ, evento, resposta)
    return True


def _responder(integ, evento, texto):
    token = decrypt_token(integ.access_token_enc)
    meta_client.enviar_mensagem_whatsapp(integ.identificador_externo, evento['external_thread_id'], texto, token)


def _texto_confirmado(a):
    return (f'Prontinho! Sua presença no agendamento de {a.data.strftime("%d/%m")} às '
            f'{a.hora_inicio.strftime("%H:%M")} está confirmada. Até breve! 😊')


def _texto_cancelado(a):
    return (f'Tudo bem, seu agendamento de {a.data.strftime("%d/%m")} às {a.hora_inicio.strftime("%H:%M")} '
            'foi cancelado. Se quiser marcar outro horário, é só chamar.')


def _texto_nao_entendi(a):
    return (f'Não entendi sua resposta. Pra confirmar sua presença no agendamento de '
            f'{a.data.strftime("%d/%m")} às {a.hora_inicio.strftime("%H:%M")}, responda SIM. '
            'Pra cancelar, responda NÃO.')
