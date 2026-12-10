"""_processar_evento (meta_webhook/routes.py) precisa checar uma resposta
pendente de confirmação de presença ANTES de qualquer outro roteamento
(funil/IA/menu padrão) e antes de criar/atualizar Lead — confirmação de
presença não é uma interação de lead-gen, e precisa valer pra qualquer
tenant, independente de plano/IA ativa. Mesmo padrão de
tests/test_webhook_routing.py."""
from datetime import time, timedelta

from models import Lead, db, Agendamento
from meta_webhook.routes import _processar_evento
import meta_client
from lembrete_confirmacao import _agora_local
from tests.conftest import make_empresa, make_integracao_whatsapp, make_booking_setup

TELEFONE = '5511988887777'


def _evento_whatsapp(integracao, mensagem, telefone=TELEFONE):
    return {
        'identificador_externo': integracao.identificador_externo,
        'external_thread_id': telefone,
        'phone': telefone,
        'nome': 'Cliente Teste',
        'mensagem': mensagem,
        'canal': 'whatsapp',
        'quick_reply_payload': None,
        'ad_id': None,
        'ad_title': None,
    }


def test_resposta_a_lembrete_pendente_nao_cria_lead_nem_roteia_pra_ia(monkeypatch):
    empresa = make_empresa(plano='pro', atendimento_ia_ativo=True)
    integracao = make_integracao_whatsapp(empresa)
    servico, prof = make_booking_setup(empresa)
    alvo = _agora_local() + timedelta(hours=20)
    ag = Agendamento(nome_cliente='Cliente Teste', telefone=TELEFONE, profissional_id=prof.id,
                      servico_id=servico.id, servicos_lista=[servico], data=alvo.date(),
                      hora_inicio=time(alvo.hour, alvo.minute), duracao_min=60, status='agendado',
                      empresa_id=empresa.id, lembrete_wa=True, lembrete_enviado=True)
    db.session.add(ag)
    db.session.commit()

    enviados = []
    monkeypatch.setattr(meta_client, 'enviar_mensagem_whatsapp',
                         lambda *a, **k: enviados.append(a[2]))

    from unittest.mock import patch
    with patch('ai_attendance.orquestrador.classificar') as mock_classificar:
        _processar_evento(_evento_whatsapp(integracao, 'sim'))
        assert mock_classificar.called is False  # nunca chegou no atendimento por IA

    db.session.refresh(ag)
    assert ag.status == 'confirmado'
    assert Lead.query.filter_by(empresa_id=empresa.id).first() is None
    assert len(enviados) == 1


def test_sem_lembrete_pendente_segue_fluxo_normal(monkeypatch):
    empresa = make_empresa(plano='free', atendimento_ia_ativo=False)
    integracao = make_integracao_whatsapp(empresa)

    enviados = []
    monkeypatch.setattr(meta_client, 'enviar_mensagem_whatsapp',
                         lambda *a, **k: enviados.append(a[2]))

    _processar_evento(_evento_whatsapp(integracao, 'oi'))

    lead = Lead.query.filter_by(empresa_id=empresa.id).first()
    assert lead is not None  # fluxo normal rodou, criou o Lead de sempre
