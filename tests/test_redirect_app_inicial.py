"""Bug relatado: usuária com perfil 'profissional' no app do iPhone (PWA,
start_url="/admin/" — ver static/manifest.json) recebia 403 ao abrir o app.
Causa: GET /admin/ (admin.index), e as telas de entrada /admin/login (GET
autenticado), /admin/esqueci-senha e /admin/resetar-senha/<token> mandavam
QUALQUER usuário já autenticado direto pro Dashboard sem checar permissão —
e Dashboard é restrito a administrador/recepção (tem_acesso_dashboard()).
Perfis fora disso (profissional, atendente, pessoal, leitura) caíam num 403
só de abrir o app com a sessão ainda válida. Corrigido com o helper
_redirect_pos_login(), que manda quem não tem acesso ao Dashboard pra
Agenda (acessível a todo perfil autenticado) em vez de abort(403)."""
from models import db, User, Profissional
from tests.conftest import make_empresa


def _login_profissional(client, empresa, perfil_acesso='profissional'):
    prof = Profissional(nome='Fulana', empresa_id=empresa.id, perfil_acesso=perfil_acesso, ativo=True)
    db.session.add(prof)
    db.session.commit()
    user = User(name='Fulana', username=f'prof{empresa.id}{perfil_acesso}', email=f'prof{empresa.id}{perfil_acesso}@teste.com',
                empresa_id=empresa.id, role='profissional', profissional_id=prof.id)
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    resp = client.post('/admin/login', data={'email': user.email, 'password': 'senha123'})
    return user


def test_login_de_profissional_nao_vai_pro_dashboard_restrito(client):
    empresa = make_empresa()
    user = _login_profissional(client, empresa, 'profissional')

    resp = client.get('/admin/login')
    assert resp.status_code == 302
    assert resp.headers['Location'].endswith('/admin/agenda')


def test_abrir_a_raiz_ja_logado_como_profissional_nao_da_403(client):
    """Reproduz o atalho do PWA no iPhone: GET /admin/ com sessão já
    autenticada — não pode cair num 403."""
    empresa = make_empresa()
    _login_profissional(client, empresa, 'profissional')

    resp = client.get('/admin/')
    assert resp.status_code == 302
    assert resp.headers['Location'].endswith('/admin/agenda')

    resp = client.get('/admin/', follow_redirects=True)
    assert resp.status_code == 200


def test_esqueci_senha_e_resetar_senha_ja_logado_como_profissional_nao_da_403(client):
    empresa = make_empresa()
    _login_profissional(client, empresa, 'profissional')

    resp = client.get('/admin/esqueci-senha')
    assert resp.status_code == 302
    assert resp.headers['Location'].endswith('/admin/agenda')

    resp = client.get('/admin/resetar-senha/qualquer-token')
    assert resp.status_code == 302
    assert resp.headers['Location'].endswith('/admin/agenda')


def test_abrir_a_raiz_ja_logado_como_recepcao_vai_pro_dashboard(client):
    empresa = make_empresa()
    user = User(name='Recepção', username=f'recepcao{empresa.id}', email=f'recepcao{empresa.id}@teste.com',
                empresa_id=empresa.id, role='recepcionista')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'})

    resp = client.get('/admin/')
    assert resp.status_code == 302
    assert resp.headers['Location'].endswith('/admin/dashboard')
    resp = client.get('/admin/', follow_redirects=True)
    assert resp.status_code == 200


def test_abrir_a_raiz_ja_logado_como_administrador_vai_pro_dashboard(client):
    empresa = make_empresa()
    user = User(name='Admin', username=f'admin{empresa.id}', email=f'admin{empresa.id}@teste.com',
                empresa_id=empresa.id, role='empresa_admin')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'})

    resp = client.get('/admin/')
    assert resp.status_code == 302
    assert resp.headers['Location'].endswith('/admin/dashboard')
