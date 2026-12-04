"""Editar Conta a Receber (/admin/financeiro/contas-a-receber/<id>/editar) —
mesmo pedido do usuário pra Contas a Pagar (ver test_conta_pagar_editar.py),
mas com uma regra a mais: contas lançadas manualmente podem ser editadas;
contas geradas automaticamente por `_sync_conta_receber` ao fechar uma
comanda (`ContaReceber.comanda_id` setado, ver admin/routes.py) NÃO podem —
o botão some da tela e a rota recusa a edição mesmo que alguém poste direto
na URL."""
from datetime import date, timedelta
from decimal import Decimal

from models import db, User, Profissional, Cliente, Comanda, ContaReceber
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


def _criar_conta_manual(empresa):
    cr = ContaReceber(empresa_id=empresa.id, descricao='Mensalidade', valor=Decimal('80.00'),
                       vencimento=date.today())
    db.session.add(cr)
    db.session.commit()
    return cr


def _criar_conta_de_comanda(empresa):
    comanda = Comanda(empresa_id=empresa.id, codigo=1, data=date.today(), status='fechada')
    db.session.add(comanda)
    db.session.commit()
    cr = ContaReceber(empresa_id=empresa.id, descricao='Comanda #1', valor=Decimal('150.00'),
                       vencimento=date.today(), comanda_id=comanda.id)
    db.session.add(cr)
    db.session.commit()
    return cr


def test_administrador_edita_conta_a_receber_manual(client):
    empresa = make_empresa()
    cr = _criar_conta_manual(empresa)
    cliente = Cliente(nome='Ana', telefone='11999999999', empresa_id=empresa.id)
    db.session.add(cliente)
    db.session.commit()
    _login(client, empresa, role='empresa_admin')

    nova_vencimento = (date.today() + timedelta(days=15)).isoformat()
    resp = client.post(f'/admin/financeiro/contas-a-receber/{cr.id}/editar', data={
        'descricao': 'Mensalidade (atualizada)', 'valor': '90,00', 'vencimento': nova_vencimento,
        'cliente_id': str(cliente.id), 'observacoes': 'ajuste',
    }, follow_redirects=True)
    assert resp.status_code == 200

    atualizada = db.session.get(ContaReceber, cr.id)
    assert atualizada.descricao == 'Mensalidade (atualizada)'
    assert atualizada.valor == Decimal('90.00')
    assert atualizada.vencimento.isoformat() == nova_vencimento
    assert atualizada.cliente_id == cliente.id


def test_recepcao_edita_conta_a_receber_manual(client):
    empresa = make_empresa()
    cr = _criar_conta_manual(empresa)
    _login(client, empresa, role='recepcionista')

    resp = client.post(f'/admin/financeiro/contas-a-receber/{cr.id}/editar', data={
        'descricao': 'Mensalidade (recepção)', 'valor': '85,00', 'vencimento': date.today().isoformat(),
    }, follow_redirects=True)
    assert resp.status_code == 200
    assert db.session.get(ContaReceber, cr.id).descricao == 'Mensalidade (recepção)'


def test_conta_de_comanda_nao_pode_ser_editada(client):
    empresa = make_empresa()
    cr = _criar_conta_de_comanda(empresa)
    _login(client, empresa, role='empresa_admin')

    resp = client.post(f'/admin/financeiro/contas-a-receber/{cr.id}/editar', data={
        'descricao': 'Tentativa de editar', 'valor': '1,00', 'vencimento': date.today().isoformat(),
    }, follow_redirects=True)
    assert resp.status_code == 200
    assert 'não podem ser editadas' in resp.data.decode('utf-8')

    intacta = db.session.get(ContaReceber, cr.id)
    assert intacta.descricao == 'Comanda #1'
    assert intacta.valor == Decimal('150.00')


def test_botao_editar_some_pra_conta_de_comanda(client):
    empresa = make_empresa()
    _criar_conta_manual(empresa)
    _criar_conta_de_comanda(empresa)
    _login(client, empresa, role='empresa_admin')
    html = client.get('/admin/financeiro/contas-a-receber').data.decode('utf-8')

    assert html.count('abrirEditar(this.dataset)') == 1  # só a conta manual tem o botão


def test_atendente_nao_edita_conta_a_receber(client):
    empresa = make_empresa()
    cr = _criar_conta_manual(empresa)
    _login_atendente(client, empresa)

    resp = client.post(f'/admin/financeiro/contas-a-receber/{cr.id}/editar', data={
        'descricao': 'Tentativa', 'valor': '1,00', 'vencimento': date.today().isoformat(),
    })
    assert resp.status_code == 403
    assert db.session.get(ContaReceber, cr.id).descricao == 'Mensalidade'


def test_edicao_isolada_por_tenant():
    empresa_a = make_empresa()
    empresa_b = make_empresa()
    cr_b = _criar_conta_manual(empresa_b)
    from app import app as flask_app
    client_a = flask_app.test_client()
    _login(client_a, empresa_a, role='empresa_admin')
    resp = client_a.post(f'/admin/financeiro/contas-a-receber/{cr_b.id}/editar', data={
        'descricao': 'Invasão', 'valor': '1,00', 'vencimento': date.today().isoformat(),
    })
    assert resp.status_code == 404
    assert db.session.get(ContaReceber, cr_b.id).descricao == 'Mensalidade'
