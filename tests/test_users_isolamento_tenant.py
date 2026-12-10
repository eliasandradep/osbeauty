"""Correção de segurança original: /admin/users, /admin/users/<id>/edit e
/admin/users/<id>/delete buscavam o User por `User.query`/`db.get_or_404`
puro, sem filtro de empresa — um administrador de uma empresa conseguia ver,
editar e excluir usuários de QUALQUER outra empresa. Na Etapa 2 essas rotas
passaram a ser exclusivas de saas_admin (ver test_user_profissional_redundancia.py),
o que por si só já bloqueia qualquer administrador de empresa — os testes
abaixo confirmam isso e que saas_admin, gerenciando contas da plataforma,
não lista nem alcança usuários de empresa."""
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


def test_empresa_admin_nao_acessa_listagem_de_usuarios(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    assert client.get('/admin/users').status_code == 404


def test_empresa_admin_nao_edita_nem_exclui_usuario_de_outra_empresa(client):
    empresa_a = make_empresa()
    empresa_b = make_empresa()
    _login_admin(client, empresa_a)
    user_b = User(name='Recepção B', username=f'recepb{empresa_b.id}', email=f'recepb{empresa_b.id}@teste.com',
                  empresa_id=empresa_b.id, role='recepcionista')
    user_b.set_password('senha123')
    db.session.add(user_b)
    db.session.commit()
    user_b_id = user_b.id

    assert client.get(f'/admin/users/{user_b_id}/edit').status_code == 404
    resp_post = client.post(f'/admin/users/{user_b_id}/edit', data={
        'name': 'Sequestrado', 'username': f'recepb{empresa_b.id}', 'email': f'recepb{empresa_b.id}@teste.com',
        'role': 'empresa_admin',
    })
    assert resp_post.status_code == 404
    assert client.post(f'/admin/users/{user_b_id}/delete').status_code == 404

    db.session.refresh(user_b)
    assert user_b.name == 'Recepção B'
    assert user_b.role == 'recepcionista'


def test_saas_admin_nao_ve_usuarios_de_empresa_na_listagem(client):
    empresa = make_empresa()
    user_empresa = User(name='Recepção Empresa', username=f'recepemp{empresa.id}', email=f'recepemp{empresa.id}@teste.com',
                         empresa_id=empresa.id, role='recepcionista')
    user_empresa.set_password('senha123')
    db.session.add(user_empresa)
    db.session.commit()

    _login_saas_admin(client)
    html = client.get('/admin/users').data.decode('utf-8')
    assert 'Recepção Empresa' not in html
