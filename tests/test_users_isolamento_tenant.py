"""Correção de segurança: /admin/users, /admin/users/<id>/edit e
/admin/users/<id>/delete buscavam o User por `User.query`/`db.get_or_404`
puro, sem filtro de empresa — um administrador de uma empresa conseguia ver,
editar e excluir usuários de QUALQUER outra empresa (inclusive alterar papel
e resetar senha). Corrigido pra usar `tq(User)` (helper de tenant-scoping já
usado em todo o resto do admin, ver admin/tenant.py), mesmo padrão aplicado
antes em ContaPagar/ContaReceber (ver tests/test_conta_pagar_editar.py)."""
from models import db, User
from tests.conftest import make_empresa


def _login_admin(client, empresa):
    user = User(name='Admin', username=f'admin{empresa.id}', email=f'admin{empresa.id}@teste.com',
                empresa_id=empresa.id, role='empresa_admin')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)
    return user


def test_listagem_de_usuarios_nao_mostra_outras_empresas(client):
    empresa_a = make_empresa()
    empresa_b = make_empresa()
    admin_a = _login_admin(client, empresa_a)
    user_b = User(name='Recepção B', username=f'recepb{empresa_b.id}', email=f'recepb{empresa_b.id}@teste.com',
                  empresa_id=empresa_b.id, role='recepcionista')
    user_b.set_password('senha123')
    db.session.add(user_b)
    db.session.commit()

    html = client.get('/admin/users').data.decode('utf-8')
    assert admin_a.name in html
    assert 'Recepção B' not in html


def test_nao_edita_usuario_de_outra_empresa(client):
    empresa_a = make_empresa()
    empresa_b = make_empresa()
    _login_admin(client, empresa_a)
    user_b = User(name='Recepção B', username=f'recepb{empresa_b.id}', email=f'recepb{empresa_b.id}@teste.com',
                  empresa_id=empresa_b.id, role='recepcionista')
    user_b.set_password('senha123')
    db.session.add(user_b)
    db.session.commit()
    user_b_id = user_b.id

    resp_get = client.get(f'/admin/users/{user_b_id}/edit')
    assert resp_get.status_code == 404

    resp_post = client.post(f'/admin/users/{user_b_id}/edit', data={
        'name': 'Sequestrado', 'username': f'recepb{empresa_b.id}', 'email': f'recepb{empresa_b.id}@teste.com',
        'role': 'empresa_admin',
    })
    assert resp_post.status_code == 404
    db.session.refresh(user_b)
    assert user_b.name == 'Recepção B'
    assert user_b.role == 'recepcionista'


def test_nao_exclui_usuario_de_outra_empresa(client):
    empresa_a = make_empresa()
    empresa_b = make_empresa()
    _login_admin(client, empresa_a)
    user_b = User(name='Recepção B', username=f'recepb{empresa_b.id}', email=f'recepb{empresa_b.id}@teste.com',
                  empresa_id=empresa_b.id, role='recepcionista')
    user_b.set_password('senha123')
    db.session.add(user_b)
    db.session.commit()
    user_b_id = user_b.id

    resp = client.post(f'/admin/users/{user_b_id}/delete')
    assert resp.status_code == 404
    assert db.session.get(User, user_b_id) is not None
