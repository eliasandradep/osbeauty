"""Etapa 2 da unificação Usuário/Profissional: a tela de Usuários
(/admin/users*) ficou exclusiva de contas saas_admin — toda gestão de
administrador/recepção/profissional de uma empresa passa a ser feita só
pelo cadastro de Profissionais (que já provisiona login via
_provision_login). Qualquer conta de empresa recebe 404 nessas rotas, e
mesmo saas_admin não consegue criar/promover contas de empresa por aqui."""
from models import db, User
from tests.conftest import make_empresa, _slug_unico


def _login_admin(client, empresa):
    user = User(name='Admin', username=f'admin{empresa.id}', email=f'admin{empresa.id}@teste.com',
                empresa_id=empresa.id, role='empresa_admin')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)
    return user


def _login_saas_admin(client):
    tag = _slug_unico('saasadmin')
    user = User(name='SaaS Admin', username=tag, email=f'{tag}@teste.com', role='saas_admin')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)
    return user


def test_empresa_admin_recebe_404_em_todas_rotas_de_usuarios(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    outro = User(name='Outro', username='outro1', email='outro1@teste.com',
                 empresa_id=empresa.id, role='recepcionista')
    outro.set_password('senha123')
    db.session.add(outro)
    db.session.commit()

    assert client.get('/admin/users').status_code == 404
    assert client.get('/admin/users/new').status_code == 404
    assert client.get(f'/admin/users/{outro.id}/edit').status_code == 404
    assert client.post(f'/admin/users/{outro.id}/delete').status_code == 404


def test_saas_admin_nao_cria_conta_de_empresa_por_essa_tela(client):
    _login_saas_admin(client)

    resp = client.post('/admin/users/new', data={
        'name': 'Tentativa', 'username': 'tentativa1', 'email': 'tentativa1@teste.com',
        'password': 'senha123456', 'confirm': 'senha123456', 'role': 'empresa_admin',
    }, follow_redirects=True)
    assert resp.status_code == 200
    assert 'cadastro de Profissionais' in resp.get_data(as_text=True)
    assert User.query.filter_by(username='tentativa1').first() is None


def test_saas_admin_nao_cria_conta_profissional_por_essa_tela(client):
    _login_saas_admin(client)

    resp = client.post('/admin/users/new', data={
        'name': 'Tentativa Fantasma', 'username': 'fantasma1', 'email': 'fantasma1@teste.com',
        'password': 'senha123456', 'confirm': 'senha123456', 'role': 'profissional',
    }, follow_redirects=True)
    assert resp.status_code == 200
    assert 'cadastro de Profissionais' in resp.get_data(as_text=True)
    assert User.query.filter_by(username='fantasma1').first() is None


def test_saas_admin_gerencia_a_propria_conta_por_essa_tela(client):
    admin = _login_saas_admin(client)
    resp = client.get('/admin/users')
    assert resp.status_code == 200
    assert admin.name in resp.get_data(as_text=True)


def test_link_usuarios_some_do_menu_pra_empresa_admin(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    html = client.get('/admin/dashboard').get_data(as_text=True)
    assert '/admin/users' not in html


def test_link_usuarios_aparece_no_menu_pra_saas_admin(client):
    _login_saas_admin(client)
    html = client.get('/admin/dashboard').get_data(as_text=True)
    assert '/admin/users' in html
