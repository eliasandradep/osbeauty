"""Visualização e alteração da agenda (grid web/mobile via
/admin/agenda/dados, Listagem, criar/editar/excluir/mudar status) são
liberadas pra qualquer perfil ver e mexer na agenda de qualquer
profissional, inclusive 'leitura' — agenda_scope() não restringe mais essas
ações. Em troca, toda alteração fica registrada em AgendamentoHistorico
(ver tests/test_agenda_historico.py) pra identificar quem fez o quê."""
from datetime import date, time, timedelta

from models import db, User, Profissional, Servico, Agendamento, AgendamentoHistorico
from tests.conftest import make_empresa


def _amanha():
    return date.today() + timedelta(days=1)


def _login_perfil(client, empresa, perfil, prof):
    user = User(name=perfil.title(), username=f'{perfil}{prof.id}', email=f'{perfil}{prof.id}@teste.com',
                empresa_id=empresa.id, role='profissional', profissional_id=prof.id)
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)
    return user


def _dois_profissionais_com_agendamento(empresa):
    prof_a = Profissional(nome='Profissional A', empresa_id=empresa.id, ativo=True, perfil_acesso='profissional')
    prof_b = Profissional(nome='Profissional B', empresa_id=empresa.id, ativo=True)
    db.session.add_all([prof_a, prof_b])
    db.session.flush()
    servico = Servico(nome='Corte', empresa_id=empresa.id, ativo=True)
    db.session.add(servico)
    db.session.flush()
    dia = _amanha()
    ag_a = Agendamento(empresa_id=empresa.id, profissional_id=prof_a.id, servico_id=servico.id,
                        nome_cliente='Cliente da A', data=dia, hora_inicio=time(10, 0),
                        duracao_min=60, status='agendado')
    ag_b = Agendamento(empresa_id=empresa.id, profissional_id=prof_b.id, servico_id=servico.id,
                        nome_cliente='Cliente da B', data=dia, hora_inicio=time(11, 0),
                        duracao_min=60, status='agendado')
    db.session.add_all([ag_a, ag_b])
    db.session.commit()
    return prof_a, prof_b, ag_a, ag_b, dia


def test_perfil_profissional_ve_agendamento_de_outro_profissional_na_grade(client):
    empresa = make_empresa()
    prof_a, prof_b, ag_a, ag_b, dia = _dois_profissionais_com_agendamento(empresa)
    _login_perfil(client, empresa, 'profissional', prof_a)

    resp = client.get(f'/admin/agenda/dados?data={dia.isoformat()}')
    assert resp.status_code == 200
    ids = {e['id'] for e in resp.get_json()['events']}
    assert ag_a.id in ids
    assert ag_b.id in ids  # antes era filtrado pra só a própria profissional


def test_perfil_pessoal_ve_agendamento_de_outro_profissional_na_grade(client):
    empresa = make_empresa()
    prof_a, prof_b, ag_a, ag_b, dia = _dois_profissionais_com_agendamento(empresa)
    prof_a.perfil_acesso = 'pessoal'
    db.session.commit()
    _login_perfil(client, empresa, 'pessoal', prof_a)

    resp = client.get(f'/admin/agenda/dados?data={dia.isoformat()}')
    ids = {e['id'] for e in resp.get_json()['events']}
    assert ag_a.id in ids
    assert ag_b.id in ids


def test_perfil_leitura_ve_agendamento_de_outro_profissional_na_grade(client):
    empresa = make_empresa()
    prof_a, prof_b, ag_a, ag_b, dia = _dois_profissionais_com_agendamento(empresa)
    prof_a.perfil_acesso = 'leitura'
    db.session.commit()
    _login_perfil(client, empresa, 'leitura', prof_a)

    resp = client.get(f'/admin/agenda/dados?data={dia.isoformat()}')
    ids = {e['id'] for e in resp.get_json()['events']}
    assert ag_a.id in ids
    assert ag_b.id in ids


def test_perfil_profissional_ve_agendamento_de_outro_na_listagem(client):
    empresa = make_empresa()
    prof_a, prof_b, ag_a, ag_b, dia = _dois_profissionais_com_agendamento(empresa)
    _login_perfil(client, empresa, 'profissional', prof_a)

    resp = client.get('/admin/agenda/listagem')
    body = resp.data.decode('utf-8')
    assert 'Cliente da A' in body
    assert 'Cliente da B' in body  # antes era filtrado pra só a própria profissional


def test_profissional_cria_agendamento_de_outra_profissional_e_fica_no_historico(client):
    empresa = make_empresa()
    prof_a, prof_b, ag_a, ag_b, dia = _dois_profissionais_com_agendamento(empresa)
    user_a = _login_perfil(client, empresa, 'profissional', prof_a)

    resp = client.post('/admin/agenda/novo', data={
        'data': dia.isoformat(), 'hora_inicio': '15:00', 'profissional_id': str(prof_b.id),
        'nome_cliente': 'Agendado Por A', 'servico_id': str(Servico.query.first().id),
    }, follow_redirects=True)
    assert resp.status_code == 200
    novo = Agendamento.query.filter_by(nome_cliente='Agendado Por A').first()
    assert novo is not None
    assert novo.profissional_id == prof_b.id

    h = (AgendamentoHistorico.query.filter_by(agendamento_id=novo.id, acao='criado', empresa_id=empresa.id)
         .order_by(AgendamentoHistorico.id.desc()).first())
    assert h is not None
    assert h.usuario_nome == user_a.name
    assert 'Agendado Por A' in h.descricao


def test_profissional_edita_agendamento_de_outra_profissional_e_fica_no_historico(client):
    empresa = make_empresa()
    prof_a, prof_b, ag_a, ag_b, dia = _dois_profissionais_com_agendamento(empresa)
    user_a = _login_perfil(client, empresa, 'profissional', prof_a)

    resp = client.post(f'/admin/agenda/{ag_b.id}/editar', data={
        'data': dia.isoformat(), 'hora_inicio': '16:00', 'profissional_id': str(prof_b.id),
        'nome_cliente': 'Nome Alterado', 'servico_id': str(Servico.query.first().id),
    }, follow_redirects=True)
    assert resp.status_code == 200
    db.session.refresh(ag_b)
    assert ag_b.nome_cliente == 'Nome Alterado'

    h = (AgendamentoHistorico.query.filter_by(agendamento_id=ag_b.id, acao='editado', empresa_id=empresa.id)
         .order_by(AgendamentoHistorico.id.desc()).first())
    assert h is not None
    assert h.usuario_nome == user_a.name
    assert 'Cliente da B → Nome Alterado' in h.descricao
    assert '16:00' in h.descricao


def test_profissional_exclui_agendamento_de_outra_profissional_e_fica_no_historico(client):
    empresa = make_empresa()
    prof_a, prof_b, ag_a, ag_b, dia = _dois_profissionais_com_agendamento(empresa)
    user_a = _login_perfil(client, empresa, 'profissional', prof_a)
    ag_b_id = ag_b.id

    resp = client.post(f'/admin/agenda/{ag_b_id}/excluir', follow_redirects=True)
    assert resp.status_code == 200
    assert db.session.get(Agendamento, ag_b_id) is None

    h = (AgendamentoHistorico.query.filter_by(agendamento_id=ag_b_id, acao='excluido', empresa_id=empresa.id)
         .order_by(AgendamentoHistorico.id.desc()).first())
    assert h is not None
    assert h.usuario_nome == user_a.name
    assert 'Cliente da B' in h.descricao


def test_profissional_muda_status_de_agendamento_de_outra_profissional_e_fica_no_historico(client):
    empresa = make_empresa()
    prof_a, prof_b, ag_a, ag_b, dia = _dois_profissionais_com_agendamento(empresa)
    user_a = _login_perfil(client, empresa, 'profissional', prof_a)

    resp = client.post(f'/admin/agenda/{ag_b.id}/status', json={'status': 'concluido'})
    assert resp.status_code == 200
    assert resp.get_json()['ok'] is True
    db.session.refresh(ag_b)
    assert ag_b.status == 'concluido'

    h = (AgendamentoHistorico.query.filter_by(agendamento_id=ag_b.id, acao='status', empresa_id=empresa.id)
         .order_by(AgendamentoHistorico.id.desc()).first())
    assert h is not None
    assert h.usuario_nome == user_a.name
    assert 'concluído' in h.descricao.lower() or 'Concluído' in h.descricao


def test_perfil_leitura_tambem_pode_criar_editar_e_excluir_agendamento(client):
    empresa = make_empresa()
    prof_a, prof_b, ag_a, ag_b, dia = _dois_profissionais_com_agendamento(empresa)
    prof_a.perfil_acesso = 'leitura'
    db.session.commit()
    _login_perfil(client, empresa, 'leitura', prof_a)

    resp = client.post('/admin/agenda/novo', data={
        'data': dia.isoformat(), 'hora_inicio': '17:00', 'profissional_id': str(prof_a.id),
        'nome_cliente': 'Criado Por Leitura', 'servico_id': str(Servico.query.first().id),
    }, follow_redirects=True)
    assert resp.status_code == 200
    novo = Agendamento.query.filter_by(nome_cliente='Criado Por Leitura').first()
    assert novo is not None

    resp = client.post(f'/admin/agenda/{novo.id}/editar', data={
        'data': dia.isoformat(), 'hora_inicio': '17:30', 'profissional_id': str(prof_a.id),
        'nome_cliente': 'Editado Por Leitura', 'servico_id': str(Servico.query.first().id),
    }, follow_redirects=True)
    assert resp.status_code == 200
    db.session.refresh(novo)
    assert novo.nome_cliente == 'Editado Por Leitura'

    resp = client.post(f'/admin/agenda/{novo.id}/excluir', follow_redirects=True)
    assert resp.status_code == 200
    assert db.session.get(Agendamento, novo.id) is None
