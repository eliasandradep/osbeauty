"""tratar_resposta() (lembrete_confirmacao.py) — interpreta a resposta da
cliente a um lembrete de confirmação de presença já enviado (status
'agendado' + lembrete_enviado=True) e aplica 'confirmado'/'cancelado',
independente de atendimento por IA ou funil estar ativo pro tenant.
Isolamento multi-tenant seguindo o mesmo padrão de
tests/test_appointment_isolation.py (telefone não é único globalmente)."""
from datetime import time, timedelta

from models import db, Agendamento, AgendamentoHistorico
from lembrete_confirmacao import tratar_resposta, _agora_local
import lembrete_confirmacao
from tests.conftest import make_empresa, make_integracao_whatsapp, make_booking_setup

TELEFONE = '11988887777'


def _criar_pendente(empresa, servico, profissional, telefone=TELEFONE, daqui_a_horas=20, **kw):
    alvo = _agora_local() + timedelta(hours=daqui_a_horas)
    defaults = dict(
        nome_cliente='Cliente Teste', telefone=telefone,
        profissional_id=profissional.id, servico_id=servico.id, servicos_lista=[servico],
        data=alvo.date(), hora_inicio=time(alvo.hour, alvo.minute),
        duracao_min=60, status='agendado', empresa_id=empresa.id,
        lembrete_wa=True, lembrete_enviado=True,
    )
    defaults.update(kw)
    ag = Agendamento(**defaults)
    db.session.add(ag)
    db.session.commit()
    return ag


def _evento(telefone=TELEFONE, mensagem='sim'):
    return {'canal': 'whatsapp', 'phone': telefone, 'external_thread_id': telefone, 'mensagem': mensagem}


def _mock_ack(monkeypatch):
    enviados = []
    monkeypatch.setattr(lembrete_confirmacao.meta_client, 'enviar_mensagem_whatsapp',
                         lambda *a, **k: enviados.append(a))
    return enviados


def test_resposta_sim_confirma_agendamento(monkeypatch):
    empresa = make_empresa()
    integ = make_integracao_whatsapp(empresa)
    servico, prof = make_booking_setup(empresa)
    ag = _criar_pendente(empresa, servico, prof)
    enviados = _mock_ack(monkeypatch)

    tratado = tratar_resposta(integ, _evento(mensagem='claro, com certeza'))

    assert tratado is True
    db.session.refresh(ag)
    assert ag.status == 'confirmado'
    assert len(enviados) == 1
    hist = AgendamentoHistorico.query.filter_by(agendamento_id=ag.id).first()
    assert hist is not None
    assert hist.usuario_nome == 'Cliente via WhatsApp'
    assert hist.usuario_id is None


def test_resposta_nao_cancela_agendamento(monkeypatch):
    empresa = make_empresa()
    integ = make_integracao_whatsapp(empresa)
    servico, prof = make_booking_setup(empresa)
    ag = _criar_pendente(empresa, servico, prof)
    _mock_ack(monkeypatch)

    tratado = tratar_resposta(integ, _evento(mensagem='não, não vou poder ir'))

    assert tratado is True
    db.session.refresh(ag)
    assert ag.status == 'cancelado'


def test_resposta_ambigua_nao_muda_status_e_reforca_pergunta(monkeypatch):
    empresa = make_empresa()
    integ = make_integracao_whatsapp(empresa)
    servico, prof = make_booking_setup(empresa)
    ag = _criar_pendente(empresa, servico, prof)
    enviados = _mock_ack(monkeypatch)

    tratado = tratar_resposta(integ, _evento(mensagem='quem é vc'))

    assert tratado is True
    db.session.refresh(ag)
    assert ag.status == 'agendado'
    assert len(enviados) == 1
    assert 'SIM' in enviados[0][2]


def test_sem_agendamento_pendente_retorna_false(monkeypatch):
    empresa = make_empresa()
    integ = make_integracao_whatsapp(empresa)
    _mock_ack(monkeypatch)

    tratado = tratar_resposta(integ, _evento(telefone='11900000000'))

    assert tratado is False


def test_agendamento_sem_lembrete_enviado_nao_e_afetado(monkeypatch):
    empresa = make_empresa()
    integ = make_integracao_whatsapp(empresa)
    servico, prof = make_booking_setup(empresa)
    ag = _criar_pendente(empresa, servico, prof, lembrete_enviado=False)
    _mock_ack(monkeypatch)

    tratado = tratar_resposta(integ, _evento())

    assert tratado is False
    db.session.refresh(ag)
    assert ag.status == 'agendado'


def test_isolamento_entre_tenants_com_mesmo_telefone(monkeypatch):
    empresa_a = make_empresa(nome='Empresa A')
    empresa_b = make_empresa(nome='Empresa B')
    integ_a = make_integracao_whatsapp(empresa_a)
    servico_a, prof_a = make_booking_setup(empresa_a, nome_servico='Corte A')
    servico_b, prof_b = make_booking_setup(empresa_b, nome_servico='Corte B')
    ag_a = _criar_pendente(empresa_a, servico_a, prof_a)
    ag_b = _criar_pendente(empresa_b, servico_b, prof_b)
    _mock_ack(monkeypatch)

    tratar_resposta(integ_a, _evento(mensagem='sim'))

    db.session.refresh(ag_a)
    db.session.refresh(ag_b)
    assert ag_a.status == 'confirmado'
    assert ag_b.status == 'agendado'  # nunca alcançado, empresa errada


def test_duas_pendencias_resolve_a_mais_proxima(monkeypatch):
    empresa = make_empresa()
    integ = make_integracao_whatsapp(empresa)
    servico, prof = make_booking_setup(empresa)
    ag_proxima = _criar_pendente(empresa, servico, prof, daqui_a_horas=5)
    ag_distante = _criar_pendente(empresa, servico, prof, daqui_a_horas=23)
    _mock_ack(monkeypatch)

    tratar_resposta(integ, _evento(mensagem='sim'))

    db.session.refresh(ag_proxima)
    db.session.refresh(ag_distante)
    assert ag_proxima.status == 'confirmado'
    assert ag_distante.status == 'agendado'
