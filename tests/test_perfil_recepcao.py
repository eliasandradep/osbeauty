"""Perfil 'recepcao' (role='recepcionista', ou Profissional.perfil_acesso=
'recepcao') ganha acesso às telas de catálogo (mesmo critério do atendente)
e também ao Dashboard, Leads e ao resumo Financeiro — precisa acompanhar
isso no dia a dia (ver tem_acesso_dashboard() em admin/permissions.py).
Dentro de Financeiro, por ter financeiro_scope() == 'full', também acessa
Contas a Pagar/Receber, Vendas de Pacote, Formas de Pagamento e Categorias
Financeiras (ver _FINANCEIRO_FULL_ENDPOINTS em admin/__init__.py) — só
EXCLUIR uma conta a pagar/receber continua restrito a administrador, mesmo
padrão de exclusão mais restrita usado em catálogo. 'atendente' ganha a
mesma liberação de Dashboard/Leads (ver testes mais abaixo). Continua fora
de Usuários, Configurações e Integrações. Exclusão nas telas de catálogo
continua restrita a administrador."""
from models import db, User, Categoria, ContaPagar, ContaReceber
from datetime import date
from tests.conftest import make_empresa


def _login_recepcionista(client, empresa):
    """role='recepcionista' direto no User — caminho usado hoje em produção,
    sem passar por Profissional.perfil_acesso."""
    user = User(name='Recepção', username=f'recepcao{empresa.id}', email=f'recepcao{empresa.id}@teste.com',
                empresa_id=empresa.id, role='recepcionista')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    resp = client.post('/admin/login', data={'email': user.email, 'password': 'senha123'},
                        follow_redirects=True)
    assert resp.status_code == 200
    return user


def test_recepcao_acessa_telas_de_catalogo(client):
    empresa = make_empresa()
    _login_recepcionista(client, empresa)

    for url in ('/admin/servicos', '/admin/categorias', '/admin/produtos',
                '/admin/produtos/categorias', '/admin/profissionais',
                '/admin/unidades', '/admin/expedientes', '/admin/servicos/pacotes'):
        resp = client.get(url)
        assert resp.status_code == 200, f'{url} deveria ser 200 pra recepção, veio {resp.status_code}'


def test_recepcao_nao_acessa_cadastros_estrategicos(client):
    empresa = make_empresa()
    _login_recepcionista(client, empresa)

    for url in ('/admin/users', '/admin/users/new', '/admin/configuracoes',
                '/admin/integracoes'):
        resp = client.get(url)
        assert resp.status_code == 403, f'{url} deveria ser 403 pra recepção, veio {resp.status_code}'


def test_recepcao_acessa_financeiro_full(client):
    """Tudo que depende só de financeiro_scope() == 'full' (não de
    is_administrador()) passou a funcionar pra recepção: Contas a Pagar/
    Receber, Venda de Pacote (operação de balcão, igual Comandas) e os
    cadastros de apoio Formas de Pagamento/Categorias Financeiras. Antes,
    o menu mostrava esses links pra recepção mas a rota sempre dava 403."""
    empresa = make_empresa()
    _login_recepcionista(client, empresa)

    for url in ('/admin/financeiro/contas-a-pagar', '/admin/financeiro/contas-a-receber',
                '/admin/financeiro/vendas-pacote', '/admin/financeiro/vendas-pacote/nova',
                '/admin/financeiro/formas-pagamento', '/admin/financeiro/categorias'):
        resp = client.get(url)
        assert resp.status_code == 200, f'{url} deveria ser 200 pra recepção, veio {resp.status_code}'


def test_recepcao_ve_todos_os_links_de_financeiro_no_menu(client):
    empresa = make_empresa()
    _login_recepcionista(client, empresa)

    html = client.get('/admin/financeiro/vendas-pacote').data.decode('utf-8')
    assert 'href="/admin/financeiro/vendas-pacote"' in html
    assert 'href="/admin/financeiro/formas-pagamento"' in html
    assert 'href="/admin/financeiro/categorias"' in html
    assert 'href="/admin/financeiro/contas-a-pagar"' in html
    assert 'href="/admin/financeiro/contas-a-receber"' in html


def test_recepcao_nao_exclui_conta_a_pagar_nem_a_receber(client):
    """Exclusão de conta a pagar/receber continua restrita a administrador,
    mesmo com financeiro_scope() == 'full' — mesmo padrão de exclusão mais
    restrita do catálogo. O botão "Excluir" também some da tela pra recepção
    (perm.admin), pra não mostrar um link que sempre dá 403."""
    empresa = make_empresa()
    _login_recepcionista(client, empresa)
    cp = ContaPagar(descricao='Aluguel', valor=100, vencimento=date.today(), empresa_id=empresa.id)
    cr = ContaReceber(descricao='Pacote vendido', valor=200, vencimento=date.today(), empresa_id=empresa.id)
    db.session.add_all([cp, cr])
    db.session.commit()

    resp = client.post(f'/admin/financeiro/contas-a-pagar/{cp.id}/excluir')
    assert resp.status_code == 403
    resp = client.post(f'/admin/financeiro/contas-a-receber/{cr.id}/excluir')
    assert resp.status_code == 403
    assert db.session.get(ContaPagar, cp.id) is not None
    assert db.session.get(ContaReceber, cr.id) is not None

    html = client.get('/admin/financeiro/contas-a-pagar').data.decode('utf-8')
    assert 'Excluir' not in html


def test_recepcao_acessa_dashboard_leads_e_financeiro(client):
    """Recepção precisa acompanhar o dashboard geral, a lista de leads e o
    resumo financeiro no dia a dia."""
    empresa = make_empresa()
    _login_recepcionista(client, empresa)

    for url in ('/admin/dashboard', '/admin/leads', '/admin/financeiro'):
        resp = client.get(url)
        assert resp.status_code == 200, f'{url} deveria ser 200 pra recepção, veio {resp.status_code}'


def test_recepcao_ve_links_de_dashboard_e_leads_no_menu(client):
    empresa = make_empresa()
    _login_recepcionista(client, empresa)

    html = client.get('/admin/dashboard').data.decode('utf-8')
    assert 'href="/admin/dashboard"' in html
    assert 'href="/admin/leads"' in html


def test_atendente_tambem_acessa_dashboard_e_leads(client):
    """Atendente (agenda 'all') também acompanha leads e o dashboard geral —
    mesma liberação dada à recepção."""
    empresa = make_empresa()
    from models import Profissional
    prof = Profissional(nome='Atendente', empresa_id=empresa.id, perfil_acesso='atendente')
    db.session.add(prof)
    db.session.commit()
    user = User(name='Atendente', username=f'atend{empresa.id}', email=f'atend{empresa.id}@teste.com',
                empresa_id=empresa.id, role='profissional', profissional_id=prof.id)
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)

    for url in ('/admin/dashboard', '/admin/leads'):
        resp = client.get(url)
        assert resp.status_code == 200, f'{url} deveria ser 200 pro atendente, veio {resp.status_code}'


def test_perfis_sem_acesso_ao_dashboard_continuam_bloqueados(client):
    """'profissional' e 'leitura' continuam fora do Dashboard/Leads — a
    liberação é só pra administrador, recepção e atendente."""
    empresa = make_empresa()
    from models import Profissional
    for perfil in ('profissional', 'leitura'):
        prof = Profissional(nome=f'User {perfil}', empresa_id=empresa.id, perfil_acesso=perfil)
        db.session.add(prof)
        db.session.commit()
        user = User(name=perfil, username=f'{perfil}{empresa.id}', email=f'{perfil}{empresa.id}@teste.com',
                    empresa_id=empresa.id, role='profissional', profissional_id=prof.id)
        user.set_password('senha123')
        db.session.add(user)
        db.session.commit()
        client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)

        for url in ('/admin/dashboard', '/admin/leads'):
            resp = client.get(url)
            assert resp.status_code == 403, f'{url} deveria ser 403 pro perfil {perfil}, veio {resp.status_code}'
        client.get('/admin/logout')


def test_recepcao_nao_exclui_categoria(client):
    empresa = make_empresa()
    _login_recepcionista(client, empresa)
    cat = Categoria(nome='Cabelo', empresa_id=empresa.id)
    db.session.add(cat)
    db.session.commit()

    resp = client.post('/admin/categorias', data={'action': 'delete', 'id': cat.id})
    assert resp.status_code == 403
    assert db.session.get(Categoria, cat.id) is not None
