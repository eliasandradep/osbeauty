"""enviar_lembretes_pendentes() (lembrete_confirmacao.py) — job do
APScheduler que manda o Message Template de confirmação de presença 24h
antes do agendamento. Cobre a seleção de candidatos (janela de 24h, flags
lembrete_wa/lembrete_enviado/status) e que falha no envio não marca
lembrete_enviado (pra tentar de novo no próximo ciclo)."""
from datetime import time, timedelta

from models import db, Agendamento
from lembrete_confirmacao import enviar_lembretes_pendentes, _agora_local
import lembrete_confirmacao
from tests.conftest import make_empresa, make_integracao_whatsapp, make_booking_setup


def _criar_agendamento(empresa, servico, profissional, daqui_a_horas, **kw):
    alvo = _agora_local() + timedelta(hours=daqui_a_horas)
    defaults = dict(
        nome_cliente='Cliente Teste', telefone='11988887777',
        profissional_id=profissional.id, servico_id=servico.id, servicos_lista=[servico],
        data=alvo.date(), hora_inicio=time(alvo.hour, alvo.minute),
        duracao_min=60, status='agendado', empresa_id=empresa.id,
        lembrete_wa=True, lembrete_enviado=False,
    )
    defaults.update(kw)
    ag = Agendamento(**defaults)
    db.session.add(ag)
    db.session.commit()
    return ag


def _mock_envio(monkeypatch, enviados, falhar=False):
    def _fake(*args, **kwargs):
        if falhar:
            raise RuntimeError('500 erro simulado')
        enviados.append(args)
    monkeypatch.setattr(lembrete_confirmacao.meta_client, 'enviar_template_whatsapp', _fake)


def test_agendamento_dentro_da_janela_de_24h_recebe_lembrete(monkeypatch):
    empresa = make_empresa()
    make_integracao_whatsapp(empresa)
    servico, prof = make_booking_setup(empresa)
    ag = _criar_agendamento(empresa, servico, prof, daqui_a_horas=23)

    enviados = []
    _mock_envio(monkeypatch, enviados)
    enviar_lembretes_pendentes()

    assert len(enviados) == 1
    db.session.refresh(ag)
    assert ag.lembrete_enviado is True


def test_agendamento_fora_da_janela_nao_recebe_lembrete(monkeypatch):
    empresa = make_empresa()
    make_integracao_whatsapp(empresa)
    servico, prof = make_booking_setup(empresa)
    ag = _criar_agendamento(empresa, servico, prof, daqui_a_horas=30)

    enviados = []
    _mock_envio(monkeypatch, enviados)
    enviar_lembretes_pendentes()

    assert enviados == []
    db.session.refresh(ag)
    assert ag.lembrete_enviado is False


def test_lembrete_wa_desligado_nao_recebe_lembrete(monkeypatch):
    empresa = make_empresa()
    make_integracao_whatsapp(empresa)
    servico, prof = make_booking_setup(empresa)
    _criar_agendamento(empresa, servico, prof, daqui_a_horas=23, lembrete_wa=False)

    enviados = []
    _mock_envio(monkeypatch, enviados)
    enviar_lembretes_pendentes()

    assert enviados == []


def test_lembrete_ja_enviado_nao_e_reenviado(monkeypatch):
    empresa = make_empresa()
    make_integracao_whatsapp(empresa)
    servico, prof = make_booking_setup(empresa)
    _criar_agendamento(empresa, servico, prof, daqui_a_horas=23, lembrete_enviado=True)

    enviados = []
    _mock_envio(monkeypatch, enviados)
    enviar_lembretes_pendentes()

    assert enviados == []


def test_agendamento_nao_agendado_nao_recebe_lembrete(monkeypatch):
    empresa = make_empresa()
    make_integracao_whatsapp(empresa)
    servico, prof = make_booking_setup(empresa)
    _criar_agendamento(empresa, servico, prof, daqui_a_horas=23, status='cancelado')

    enviados = []
    _mock_envio(monkeypatch, enviados)
    enviar_lembretes_pendentes()

    assert enviados == []


def test_falha_no_envio_nao_marca_lembrete_enviado(monkeypatch):
    empresa = make_empresa()
    make_integracao_whatsapp(empresa)
    servico, prof = make_booking_setup(empresa)
    ag = _criar_agendamento(empresa, servico, prof, daqui_a_horas=23)

    enviados = []
    _mock_envio(monkeypatch, enviados, falhar=True)
    enviar_lembretes_pendentes()  # não deve propagar a exceção

    db.session.refresh(ag)
    assert ag.lembrete_enviado is False
    # Neutraliza pra não ficar como candidato pendente nos testes seguintes
    # (banco de teste é compartilhado pela sessão inteira, sem reset entre
    # testes — ver tests/conftest.py).
    ag.lembrete_wa = False
    db.session.commit()


def test_template_nao_aprovado_nao_recebe_lembrete(monkeypatch):
    empresa = make_empresa()
    make_integracao_whatsapp(empresa, confirmacao_template_status='pendente')
    servico, prof = make_booking_setup(empresa)
    ag = _criar_agendamento(empresa, servico, prof, daqui_a_horas=23)

    enviados = []
    _mock_envio(monkeypatch, enviados)
    enviar_lembretes_pendentes()

    assert enviados == []
    db.session.refresh(ag)
    assert ag.lembrete_enviado is False
    # Neutraliza (mesma razão do teste de falha de envio acima).
    ag.lembrete_wa = False
    db.session.commit()


def test_sem_integracao_whatsapp_nao_quebra(monkeypatch):
    empresa = make_empresa()
    servico, prof = make_booking_setup(empresa)
    ag = _criar_agendamento(empresa, servico, prof, daqui_a_horas=23)

    enviados = []
    _mock_envio(monkeypatch, enviados)
    enviar_lembretes_pendentes()

    assert enviados == []
    db.session.refresh(ag)
    assert ag.lembrete_enviado is False
