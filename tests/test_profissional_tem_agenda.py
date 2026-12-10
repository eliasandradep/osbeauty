"""Profissional.tem_agenda (default True) — Etapa 1 da unificação Usuário/
Profissional validada com o usuário: um cadastro de Profissional com
perfil_acesso='administrador'/'recepcao' pode não prestar serviço nenhum
(ex.: dono da empresa, recepção sem atendimento) e, nesse caso, não deveria
ocupar coluna na Agenda. Desmarcar "Aparece na Agenda" só tira a coluna do
calendário (admin/routes.py::agenda, linha ~2702) — login e permissões
continuam exatamente iguais, resolvidos por perfil_acesso/role como sempre
(ver admin/permissions.py), nunca por tem_agenda."""
from datetime import date

from models import db, User, Profissional
from tests.conftest import make_empresa


def _login_perfil(client, empresa, perfil, prof):
    user = User(name=perfil.title(), username=f'{perfil}{prof.id}', email=f'{perfil}{prof.id}@teste.com',
                empresa_id=empresa.id, role='profissional', profissional_id=prof.id)
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)
    return user


def _login_admin(client, empresa):
    user = User(name='Admin', username=f'admin{empresa.id}', email=f'admin{empresa.id}@teste.com',
                empresa_id=empresa.id, role='empresa_admin')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)
    return user


def test_profissional_existente_sem_tem_agenda_definido_continua_na_agenda(client):
    """Simula dado pré-existente (coluna recém-migrada, nunca setada
    explicitamente) — o default do modelo garante True, então ninguém some
    da Agenda sem ação explícita."""
    empresa = make_empresa()
    prof = Profissional(nome='Profissional Legado', empresa_id=empresa.id, ativo=True)
    db.session.add(prof)
    db.session.commit()
    assert prof.tem_agenda is True
    _login_admin(client, empresa)

    resp = client.get('/admin/agenda')
    assert resp.status_code == 200
    assert 'Profissional Legado' in resp.data.decode('utf-8')


def test_profissional_com_tem_agenda_false_nao_aparece_na_agenda(client):
    empresa = make_empresa()
    prof = Profissional(nome='Dono Sem Agenda', empresa_id=empresa.id, ativo=True,
                         perfil_acesso='administrador', tem_agenda=False)
    db.session.add(prof)
    db.session.commit()
    _login_admin(client, empresa)

    resp = client.get('/admin/agenda')
    assert resp.status_code == 200
    html = resp.data.decode('utf-8')
    assert 'Dono Sem Agenda' not in html


def test_editar_profissional_desmarcando_toggle_some_da_agenda(client):
    empresa = make_empresa()
    prof = Profissional(nome='Recepção Geral', empresa_id=empresa.id, ativo=True,
                         perfil_acesso='recepcao')
    db.session.add(prof)
    db.session.commit()
    _login_admin(client, empresa)

    resp = client.get('/admin/agenda')
    assert 'Recepção Geral' in resp.data.decode('utf-8')

    resp = client.post(f'/admin/profissionais/{prof.id}', data={
        'nome': 'Recepção Geral', 'perfil_acesso': 'recepcao',
        # 'tem_agenda' ausente = checkbox desmarcado
    }, follow_redirects=True)
    assert resp.status_code == 200
    db.session.refresh(prof)
    assert prof.tem_agenda is False

    resp = client.get('/admin/agenda')
    assert 'Recepção Geral' not in resp.data.decode('utf-8')


def test_tem_agenda_false_nao_afeta_login_nem_permissao(client):
    """A permissão continua vindo só de perfil_acesso/role — tem_agenda=False
    não bloqueia nem rebaixa acesso a nenhuma tela."""
    empresa = make_empresa()
    prof = Profissional(nome='Admin Sem Agenda', empresa_id=empresa.id, ativo=True,
                         perfil_acesso='administrador', tem_agenda=False)
    db.session.add(prof)
    db.session.commit()
    _login_perfil(client, empresa, 'administrador', prof)

    for url in ('/admin/dashboard', '/admin/metrics', '/admin/configuracoes', '/admin/unidades'):
        resp = client.get(url)
        assert resp.status_code == 200, f'{url} deveria ser 200, veio {resp.status_code}'


def test_tem_agenda_nao_aparece_isolado_entre_tenants(client):
    empresa_a = make_empresa()
    empresa_b = make_empresa()
    prof_b = Profissional(nome='Profissional Empresa B', empresa_id=empresa_b.id, ativo=True)
    db.session.add(prof_b)
    db.session.commit()
    _login_admin(client, empresa_a)

    resp = client.get('/admin/agenda')
    assert 'Profissional Empresa B' not in resp.data.decode('utf-8')
