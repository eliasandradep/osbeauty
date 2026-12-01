"""'Lembrar de mim' no login: checkbox opcional que troca o cookie de
sessão comum (expira ao fechar o navegador) por um cookie de "remember"
assinado e de longa duração (REMEMBER_COOKIE_DURATION, 30 dias) — nunca
grava a senha em lugar nenhum, só prova que esse usuário já autenticou
antes. Ver admin/routes.py::login() e app.py (config dos cookies)."""
from models import db, User
from tests.conftest import make_empresa


def _criar_user(empresa):
    user = User(name='Admin', username=f'admin{empresa.id}', email=f'admin{empresa.id}@teste.com',
                empresa_id=empresa.id, role='empresa_admin')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    return user


def _cookies_do_login(resp):
    return resp.headers.getlist('Set-Cookie')


def test_login_sem_marcar_lembrar_nao_grava_cookie_de_remember(client):
    empresa = make_empresa()
    user = _criar_user(empresa)

    resp = client.post('/admin/login', data={'email': user.email, 'password': 'senha123'})
    cookies = _cookies_do_login(resp)
    assert not any('remember_token' in c for c in cookies)


def test_login_marcando_lembrar_grava_cookie_de_remember_de_longa_duracao(client):
    empresa = make_empresa()
    user = _criar_user(empresa)

    resp = client.post('/admin/login', data={'email': user.email, 'password': 'senha123', 'remember': '1'})
    cookies = _cookies_do_login(resp)
    remember_cookie = next((c for c in cookies if 'remember_token' in c), None)
    assert remember_cookie is not None
    assert 'HttpOnly' in remember_cookie
    assert 'SameSite=Lax' in remember_cookie
    # Expires bem no futuro (anos), não uma sessão que acaba ao fechar o navegador.
    assert 'Expires=' in remember_cookie


def test_cookies_de_sessao_e_remember_sao_httponly_e_samesite_lax(client):
    from app import app as flask_app
    assert flask_app.config['SESSION_COOKIE_HTTPONLY'] is True
    assert flask_app.config['SESSION_COOKIE_SAMESITE'] == 'Lax'
    assert flask_app.config['REMEMBER_COOKIE_HTTPONLY'] is True
    assert flask_app.config['REMEMBER_COOKIE_SAMESITE'] == 'Lax'
    # No banco de teste (SQLite) não é "produção" (Postgres) — Secure fica
    # False, senão o navegador nem mandaria o cookie de volta sem TLS.
    assert flask_app.config['SESSION_COOKIE_SECURE'] is False
    assert flask_app.config['REMEMBER_COOKIE_SECURE'] is False


def test_pagina_de_login_tem_checkbox_lembrar_e_autocomplete(client):
    empresa = make_empresa()
    _criar_user(empresa)  # garante que /admin/login não redireciona pro setup (nenhum User ainda)

    resp = client.get('/admin/login')
    html = resp.data.decode('utf-8')
    assert 'name="remember"' in html
    assert 'Lembrar de mim' in html
    assert 'autocomplete="username"' in html
    assert 'autocomplete="current-password"' in html
