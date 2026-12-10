"""Etapa 2: /signup passou a criar, junto com o User(role='empresa_admin')
da nova empresa, um Profissional companheiro (tem_agenda=False,
perfil_acesso='administrador') já vinculado — pra nenhuma empresa nova
voltar a criar um User órfão (ver app.py::_backfill_usuarios_sem_profissional,
que resolve isso pras empresas já existentes)."""
from models import db, User, Profissional
from tests.conftest import _slug_unico


def test_signup_cria_profissional_vinculado_ao_dono(client):
    slug = _slug_unico('nova-empresa')
    resp = client.post('/signup', data={
        'nome_empresa': 'Nova Empresa', 'nome_user': 'Dona Nova',
        'username': slug.replace('-', ''), 'email': f'{slug}@teste.com',
        'senha': 'senha123456', 'confirma': 'senha123456', 'slug': slug,
    }, follow_redirects=True)
    assert resp.status_code == 200

    user = User.query.filter_by(email=f'{slug}@teste.com').first()
    assert user is not None
    assert user.role == 'empresa_admin'
    assert user.profissional_id is not None

    prof = db.session.get(Profissional, user.profissional_id)
    assert prof.perfil_acesso == 'administrador'
    assert prof.tem_agenda is False
    assert prof.empresa_id == user.empresa_id
