"""Editar Conta a Pagar (/admin/financeiro/contas-a-pagar/<id>/editar) — não
existia nenhuma ação de editar nessa tela (só criar/dar baixa/excluir); o
usuário pediu que o perfil recepcionista também pudesse editar. Como
financeiro_scope() == 'full' já cobre toda a tela de Contas a Pagar/Receber
pra administrador e recepção (ver _FINANCEIRO_FULL_ENDPOINTS em
admin/__init__.py), a nova rota entrou nesse mesmo grupo — igual
contas_pagar/conta_pagar_baixa — em vez de criar uma regra de permissão só
pra ela."""
from datetime import date, timedelta
from decimal import Decimal

from models import db, User, Profissional, ContaPagar, CategoriaFinanceira
from tests.conftest import make_empresa


def _login(client, empresa, role='empresa_admin'):
    user = User(name='Usuário', username=f'u{empresa.id}{role}', email=f'u{empresa.id}{role}@teste.com',
                empresa_id=empresa.id, role=role)
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)
    return user


def _login_atendente(client, empresa):
    prof = Profissional(nome='Atendente', empresa_id=empresa.id, perfil_acesso='atendente')
    db.session.add(prof)
    db.session.commit()
    user = User(name='Atendente', username=f'atend{empresa.id}', email=f'atend{empresa.id}@teste.com',
                empresa_id=empresa.id, role='profissional', profissional_id=prof.id)
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)
    return user


def _criar_conta(empresa):
    cp = ContaPagar(empresa_id=empresa.id, descricao='Aluguel', valor=Decimal('100.00'),
                     vencimento=date.today(), fornecedor='Dono do imóvel')
    db.session.add(cp)
    db.session.commit()
    return cp


def test_administrador_edita_conta_a_pagar(client):
    empresa = make_empresa()
    cp = _criar_conta(empresa)
    cat = CategoriaFinanceira(empresa_id=empresa.id, nome='Fixas')
    db.session.add(cat)
    db.session.commit()
    _login(client, empresa, role='empresa_admin')

    nova_vencimento = (date.today() + timedelta(days=30)).isoformat()
    resp = client.post(f'/admin/financeiro/contas-a-pagar/{cp.id}/editar', data={
        'descricao': 'Aluguel (atualizado)', 'valor': '150,00', 'vencimento': nova_vencimento,
        'categoria_id': str(cat.id), 'fornecedor': 'Novo fornecedor', 'observacoes': 'ajuste de valor',
    }, follow_redirects=True)
    assert resp.status_code == 200

    atualizada = db.session.get(ContaPagar, cp.id)
    assert atualizada.descricao == 'Aluguel (atualizado)'
    assert atualizada.valor == Decimal('150.00')
    assert atualizada.vencimento.isoformat() == nova_vencimento
    assert atualizada.categoria_id == cat.id
    assert atualizada.fornecedor == 'Novo fornecedor'
    assert atualizada.observacoes == 'ajuste de valor'


def test_editar_conta_a_pagar_com_dados_invalidos_nao_altera_nada(client):
    empresa = make_empresa()
    cp = _criar_conta(empresa)
    _login(client, empresa, role='empresa_admin')

    resp = client.post(f'/admin/financeiro/contas-a-pagar/{cp.id}/editar', data={
        'descricao': '', 'valor': '150,00', 'vencimento': date.today().isoformat(),
    }, follow_redirects=True)
    assert resp.status_code == 200

    intacta = db.session.get(ContaPagar, cp.id)
    assert intacta.descricao == 'Aluguel'
    assert intacta.valor == Decimal('100.00')


def test_recepcao_edita_conta_a_pagar(client):
    empresa = make_empresa()
    cp = _criar_conta(empresa)
    user = _login(client, empresa, role='recepcionista')
    assert user.role == 'recepcionista'

    resp = client.post(f'/admin/financeiro/contas-a-pagar/{cp.id}/editar', data={
        'descricao': 'Aluguel (recepção)', 'valor': '120,00', 'vencimento': date.today().isoformat(),
    }, follow_redirects=True)
    assert resp.status_code == 200

    atualizada = db.session.get(ContaPagar, cp.id)
    assert atualizada.descricao == 'Aluguel (recepção)'
    assert atualizada.valor == Decimal('120.00')


def test_edicao_isolada_por_tenant():
    empresa_a = make_empresa()
    empresa_b = make_empresa()
    cp_b = _criar_conta(empresa_b)
    # Garante que o id de empresa_b não é acessível pelo client de empresa_a
    # — reaproveita o mesmo client via duas sessões distintas.
    from app import app as flask_app
    client_a = flask_app.test_client()
    _login(client_a, empresa_a, role='empresa_admin')
    resp = client_a.post(f'/admin/financeiro/contas-a-pagar/{cp_b.id}/editar', data={
        'descricao': 'Invasão', 'valor': '1,00', 'vencimento': date.today().isoformat(),
    })
    assert resp.status_code == 404
    intacta = db.session.get(ContaPagar, cp_b.id)
    assert intacta.descricao == 'Aluguel'


def test_atendente_nao_edita_conta_a_pagar(client):
    empresa = make_empresa()
    cp = _criar_conta(empresa)
    _login_atendente(client, empresa)

    resp = client.post(f'/admin/financeiro/contas-a-pagar/{cp.id}/editar', data={
        'descricao': 'Tentativa', 'valor': '1,00', 'vencimento': date.today().isoformat(),
    })
    assert resp.status_code == 403
    intacta = db.session.get(ContaPagar, cp.id)
    assert intacta.descricao == 'Aluguel'


def test_botao_editar_aparece_na_listagem(client):
    empresa = make_empresa()
    _criar_conta(empresa)
    _login(client, empresa, role='empresa_admin')
    html = client.get('/admin/financeiro/contas-a-pagar').data.decode('utf-8')
    assert 'Editar' in html
    assert '/editar' in html
