"""Etapa 2: _backfill_usuarios_sem_profissional (app.py) cria um Profissional
companheiro (tem_agenda=False) pra todo User solto de empresa
(empresa_admin/recepcionista), sem tocar em user.role — current_perfil()
(admin/permissions.py) resolve permissão por role primeiro, então o vínculo
é só aditivo e não pode mudar nem um pingo de acesso."""
from app import _backfill_usuarios_sem_profissional
from models import db, User, Profissional
from tests.conftest import make_empresa


def _login(client, user):
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)


def test_empresa_admin_orfao_ganha_profissional_administrador(client):
    empresa = make_empresa()
    user = User(name='Dona da Empresa', username=f'dona{empresa.id}', email=f'dona{empresa.id}@teste.com',
                empresa_id=empresa.id, role='empresa_admin')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()

    _backfill_usuarios_sem_profissional()
    db.session.refresh(user)

    assert user.profissional_id is not None
    assert user.role == 'empresa_admin'  # permissão não muda
    prof = db.session.get(Profissional, user.profissional_id)
    assert prof.perfil_acesso == 'administrador'
    assert prof.tem_agenda is False
    assert prof.nome == 'Dona da Empresa'


def test_recepcionista_orfao_ganha_profissional_recepcao(client):
    empresa = make_empresa()
    user = User(name='Recepção', username=f'recep{empresa.id}', email=f'recep{empresa.id}@teste.com',
                empresa_id=empresa.id, role='recepcionista')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()

    _backfill_usuarios_sem_profissional()
    db.session.refresh(user)

    prof = db.session.get(Profissional, user.profissional_id)
    assert prof.perfil_acesso == 'recepcao'
    assert prof.tem_agenda is False


def test_backfill_nao_afeta_login_nem_permissao(client):
    empresa = make_empresa()
    user = User(name='Dona 2', username=f'dona2{empresa.id}', email=f'dona2{empresa.id}@teste.com',
                empresa_id=empresa.id, role='empresa_admin')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()

    _login(client, user)
    before = {url: client.get(url).status_code for url in ('/admin/dashboard', '/admin/configuracoes')}

    _backfill_usuarios_sem_profissional()

    for url, status_before in before.items():
        assert client.get(url).status_code == status_before


def test_backfill_e_idempotente(client):
    empresa = make_empresa()
    user = User(name='Dona 3', username=f'dona3{empresa.id}', email=f'dona3{empresa.id}@teste.com',
                empresa_id=empresa.id, role='empresa_admin')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()

    _backfill_usuarios_sem_profissional()
    db.session.refresh(user)
    primeiro_profissional_id = user.profissional_id

    _backfill_usuarios_sem_profissional()
    db.session.refresh(user)
    assert user.profissional_id == primeiro_profissional_id
