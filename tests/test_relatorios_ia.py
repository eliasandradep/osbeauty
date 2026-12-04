"""Assistente de Relatórios por IA (/admin/relatorios/assistente) — cobre o
dispatcher de tools isolado (contagem de agendamentos, faturamento,
isolamento de tenant, validação de período), o loop de tool-use com a
Anthropic mockada (nunca chamada de verdade — ver tests/conftest.py) e as
rotas (login, restrição a administrador, caminho feliz)."""
from datetime import date, time
from decimal import Decimal
from unittest.mock import patch, MagicMock

from flask import g

from models import db, User, Agendamento, Comanda, PagamentoComanda, Profissional
from tests.conftest import make_empresa, make_booking_setup
from admin import relatorios_ia


def _login(client, empresa, role='empresa_admin'):
    user = User(name='Usuário', username=f'u{empresa.id}{role}', email=f'u{empresa.id}{role}@teste.com',
                empresa_id=empresa.id, role=role)
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)
    return user


def _make_agendamento(empresa, profissional, data_, status='agendado'):
    ag = Agendamento(nome_cliente='Cliente Teste', profissional_id=profissional.id,
                      data=data_, hora_inicio=time(10, 0), status=status, empresa_id=empresa.id)
    db.session.add(ag)
    db.session.commit()
    return ag


_codigo_comanda = [0]


def _fechar_comanda_com_pagamento(empresa, profissional, data_, valor):
    _codigo_comanda[0] += 1
    comanda = Comanda(codigo=_codigo_comanda[0], data=data_, profissional_id=profissional.id,
                       status='fechada', empresa_id=empresa.id)
    db.session.add(comanda)
    db.session.flush()
    db.session.add(PagamentoComanda(comanda_id=comanda.id, forma_pagamento='dinheiro',
                                     valor=Decimal(str(valor)), data_pagamento=data_))
    db.session.commit()
    return comanda


# ── Dispatcher de tools (sem IA) ────────────────────────────────────────────

def test_contar_agendamentos_conta_so_do_periodo_e_empresa():
    empresa_a = make_empresa()
    empresa_b = make_empresa()
    _, prof_a = make_booking_setup(empresa_a)
    _, prof_b = make_booking_setup(empresa_b)

    _make_agendamento(empresa_a, prof_a, date(2026, 12, 5))
    _make_agendamento(empresa_a, prof_a, date(2026, 12, 20))
    _make_agendamento(empresa_a, prof_a, date(2027, 1, 2))  # fora do período
    _make_agendamento(empresa_b, prof_b, date(2026, 12, 10))  # outro tenant

    resultado = relatorios_ia.contar_agendamentos(
        empresa_a.id, {'data_ini': '2026-12-01', 'data_fim': '2026-12-31'})
    assert resultado['total'] == 2


def test_contar_agendamentos_filtra_por_status():
    empresa = make_empresa()
    _, prof = make_booking_setup(empresa)
    _make_agendamento(empresa, prof, date(2026, 12, 5), status='cancelado')
    _make_agendamento(empresa, prof, date(2026, 12, 6), status='agendado')

    resultado = relatorios_ia.contar_agendamentos(
        empresa.id, {'data_ini': '2026-12-01', 'data_fim': '2026-12-31', 'status': 'cancelado'})
    assert resultado['total'] == 1


def test_contar_agendamentos_status_invalido_levanta_value_error():
    empresa = make_empresa()
    try:
        relatorios_ia.contar_agendamentos(
            empresa.id, {'data_ini': '2026-12-01', 'data_fim': '2026-12-31', 'status': 'nao-existe'})
        assert False, 'devia ter levantado ValueError'
    except ValueError:
        pass


def test_periodo_invalido_fim_antes_do_inicio_levanta_value_error():
    empresa = make_empresa()
    try:
        relatorios_ia.contar_agendamentos(
            empresa.id, {'data_ini': '2026-12-31', 'data_fim': '2026-12-01'})
        assert False, 'devia ter levantado ValueError'
    except ValueError:
        pass


def test_periodo_maior_que_366_dias_levanta_value_error():
    empresa = make_empresa()
    try:
        relatorios_ia.contar_agendamentos(
            empresa.id, {'data_ini': '2025-01-01', 'data_fim': '2026-12-31'})
        assert False, 'devia ter levantado ValueError'
    except ValueError:
        pass


def test_calcular_faturamento_soma_so_do_periodo_e_empresa():
    empresa_a = make_empresa()
    empresa_b = make_empresa()
    _, prof_a = make_booking_setup(empresa_a)
    _, prof_b = make_booking_setup(empresa_b)

    _fechar_comanda_com_pagamento(empresa_a, prof_a, date(2026, 12, 10), 150)
    _fechar_comanda_com_pagamento(empresa_a, prof_a, date(2026, 12, 20), 50)
    _fechar_comanda_com_pagamento(empresa_a, prof_a, date(2027, 1, 2), 999)  # fora do período
    _fechar_comanda_com_pagamento(empresa_b, prof_b, date(2026, 12, 15), 500)  # outro tenant

    g.empresa_id = empresa_a.id
    resultado = relatorios_ia.calcular_faturamento(
        empresa_a.id, {'data_ini': '2026-12-01', 'data_fim': '2026-12-31'})
    assert resultado['total'] == 200.0


# ── Loop de tool-use (Anthropic mockada) ────────────────────────────────────

def _bloco(tipo, **kwargs):
    bloco = MagicMock()
    bloco.type = tipo
    for k, v in kwargs.items():
        setattr(bloco, k, v)
    return bloco


def _resposta_texto(texto):
    resp = MagicMock()
    resp.stop_reason = 'end_turn'
    resp.content = [_bloco('text', text=texto)]
    return resp


def _resposta_tool_use(nome, input_, tool_use_id='tool_1'):
    resp = MagicMock()
    resp.stop_reason = 'tool_use'
    resp.content = [_bloco('tool_use', id=tool_use_id, name=nome, input=input_)]
    return resp


def test_responder_pergunta_um_turno_so():
    empresa = make_empresa()
    _, prof = make_booking_setup(empresa)
    _make_agendamento(empresa, prof, date(2026, 12, 5))

    cliente_fake = MagicMock()
    cliente_fake.messages.create.side_effect = [
        _resposta_tool_use('contar_agendamentos', {'data_ini': '2026-12-01', 'data_fim': '2026-12-31'}),
        _resposta_texto('Você tem 1 agendamento em dezembro de 2026.'),
    ]
    with patch.object(relatorios_ia, '_client', return_value=cliente_fake):
        resultado = relatorios_ia.responder_pergunta(
            'quantos agendamentos tenho em dezembro de 2026?', [], empresa, empresa.id)

    assert resultado['resposta'] == 'Você tem 1 agendamento em dezembro de 2026.'
    assert resultado['ultimo_resultado']['total'] == 1
    assert cliente_fake.messages.create.call_count == 2


def test_responder_pergunta_falha_de_rede_vira_relatorio_ia_error():
    empresa = make_empresa()
    cliente_fake = MagicMock()
    cliente_fake.messages.create.side_effect = RuntimeError('timeout')
    with patch.object(relatorios_ia, '_client', return_value=cliente_fake):
        try:
            relatorios_ia.responder_pergunta('qualquer coisa', [], empresa, empresa.id)
            assert False, 'devia ter levantado RelatorioIAError'
        except relatorios_ia.RelatorioIAError:
            pass


# ── Rotas ─────────────────────────────────────────────────────────────────

def test_assistente_exige_login(client):
    resp = client.get('/admin/relatorios/assistente')
    assert resp.status_code in (302, 401)


def test_assistente_bloqueado_pra_nao_administrador(client):
    empresa = make_empresa()
    _login(client, empresa, role='recepcionista')
    resp = client.get('/admin/relatorios/assistente')
    assert resp.status_code == 403


def test_assistente_pagina_200_pra_administrador(client):
    empresa = make_empresa()
    _login(client, empresa, role='empresa_admin')
    resp = client.get('/admin/relatorios/assistente')
    assert resp.status_code == 200


def test_assistente_perguntar_200_com_resposta_da_ia_mockada(client):
    empresa = make_empresa()
    _, prof = make_booking_setup(empresa)
    _make_agendamento(empresa, prof, date(2026, 12, 5))
    _login(client, empresa, role='empresa_admin')

    cliente_fake = MagicMock()
    cliente_fake.messages.create.side_effect = [
        _resposta_tool_use('contar_agendamentos', {'data_ini': '2026-12-01', 'data_fim': '2026-12-31'}),
        _resposta_texto('Você tem 1 agendamento em dezembro.'),
    ]
    with patch.object(relatorios_ia, '_client', return_value=cliente_fake):
        resp = client.post('/admin/relatorios/assistente/perguntar',
                            json={'pergunta': 'quantos agendamentos em dezembro?', 'historico': []})

    assert resp.status_code == 200
    corpo = resp.get_json()
    assert corpo['resposta'] == 'Você tem 1 agendamento em dezembro.'
    assert corpo['dados']['total'] == 1


def test_assistente_perguntar_sem_pergunta_da_400(client):
    empresa = make_empresa()
    _login(client, empresa, role='empresa_admin')
    resp = client.post('/admin/relatorios/assistente/perguntar', json={'pergunta': ''})
    assert resp.status_code == 400


def test_assistente_perguntar_falha_da_ia_vira_503(client):
    empresa = make_empresa()
    _login(client, empresa, role='empresa_admin')
    with patch.object(relatorios_ia, 'responder_pergunta', side_effect=relatorios_ia.RelatorioIAError('boom')):
        resp = client.post('/admin/relatorios/assistente/perguntar', json={'pergunta': 'faturamento?'})
    assert resp.status_code == 503
