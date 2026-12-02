"""Bug relatado: uma comanda fechada com saldo devedor transfere a dívida
pro saldo da cliente (Comanda.saldo_ajustado + Cliente.saldo). Registrar um
pagamento NUMA COMANDA JÁ FECHADA (via "Registrar Pagamento" na tela cheia,
ou via o modal rápido da agenda) deixava esse saldo transferido obsoleto:
a comanda passava a mostrar saldo R$0,00 (corretamente paga), mas o banner
"Dívida transferida ao cliente" e o saldo real da cliente continuavam
acusando o valor antigo — uma dívida fantasma que nunca se desfazia sozinha.

Corrigido com _reconciliar_saldo_ajustado(c, novo_saldo), chamado (delta-
aware, nunca substituição absoluta) em todo ponto que fecha/reabre uma
comanda ou muda o saldo de uma que já está fechada: _fechar_comanda,
_reabrir_comanda, _save_comanda, comanda_pagamento_add, api_comanda_pag_add
e conta_receber_baixa."""
from datetime import date

from models import db, User, Cliente, Profissional, Servico, Comanda, ComandaItem, ContaReceber
from tests.conftest import make_empresa, make_booking_setup


def _login_admin(client, empresa):
    user = User(name='Admin', username=f'admin{empresa.id}', email=f'admin{empresa.id}@teste.com',
                empresa_id=empresa.id, role='empresa_admin')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)
    return user


def _comanda_fechada_com_divida(empresa, cliente, valor=100):
    """Comanda fechada sem nenhum pagamento — fica com saldo devedor de
    `valor`, transferido pro saldo da cliente (como a tela faria pelo botão
    "Fechar comanda")."""
    from admin.routes import _fechar_comanda
    c = Comanda(codigo=1, empresa_id=empresa.id, data=date.today(), status='aberta',
                cliente_id=cliente.id)
    c.itens.append(ComandaItem(descricao='Mechas', valor=valor, quantidade=1))
    db.session.add(c)
    db.session.flush()
    _fechar_comanda(c)
    db.session.commit()
    return c


def test_fechar_comanda_sem_pagamento_transfere_divida_pro_saldo_da_cliente(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    cliente = Cliente(nome='Adriana', telefone='11999990000', empresa_id=empresa.id, saldo=0)
    db.session.add(cliente)
    db.session.commit()

    c = _comanda_fechada_com_divida(empresa, cliente, valor=100)
    db.session.refresh(cliente)
    assert c.saldo_ajustado == 100
    assert cliente.saldo == -100


def test_pagamento_total_na_comanda_ja_fechada_desfaz_a_divida_transferida(client):
    """Reproduz o bug relatado: baixa dada corretamente (forma + valor
    certos) numa comanda já fechada com dívida pendente — a dívida
    transferida pro saldo da cliente tem que sumir junto."""
    empresa = make_empresa()
    _login_admin(client, empresa)
    cliente = Cliente(nome='Adriana', telefone='11999990000', empresa_id=empresa.id, saldo=0)
    db.session.add(cliente)
    db.session.commit()
    c = _comanda_fechada_com_divida(empresa, cliente, valor=100)

    resp = client.post(f'/admin/financeiro/comandas/{c.id}/pagamento',
                        data={'forma_pagamento': 'dinheiro', 'valor': '100,00', 'parcelas': '1'},
                        follow_redirects=True)
    assert resp.status_code == 200

    db.session.refresh(c)
    db.session.refresh(cliente)
    assert c.saldo == 0
    assert c.saldo_ajustado is None
    assert cliente.saldo == 0  # dívida de 100 totalmente desfeita, não só a comanda


def test_pagamento_total_via_modal_da_agenda_tambem_desfaz_a_divida(client):
    """Mesmo cenário, mas pelo endpoint usado pelo modal rápido da agenda
    (api_comanda_pag_add) — era o único caminho que nunca reconciliava
    nada, só dizia 'o fechamento explícito cuida disso depois'."""
    empresa = make_empresa()
    _login_admin(client, empresa)
    cliente = Cliente(nome='Adriana', telefone='11999990000', empresa_id=empresa.id, saldo=0)
    db.session.add(cliente)
    db.session.commit()
    c = _comanda_fechada_com_divida(empresa, cliente, valor=100)

    resp = client.post(f'/admin/api/comanda/{c.id}/pag-add',
                        json={'forma_pagamento': 'dinheiro', 'valor': '100,00', 'parcelas': 1})
    assert resp.status_code == 200
    assert resp.get_json()['ok'] is True

    db.session.refresh(c)
    db.session.refresh(cliente)
    assert c.saldo == 0
    assert c.saldo_ajustado is None
    assert cliente.saldo == 0


def test_pagamento_parcial_na_comanda_ja_fechada_reduz_a_divida_na_proporcao_certa(client):
    """Dívida de 100; cliente paga só 60. saldo_ajustado deve cair pra 40 —
    não ficar em 100 (bug antigo, só reconciliava quando zerava) nem em 60
    (não é o saldo restante, é quanto ainda falta)."""
    empresa = make_empresa()
    _login_admin(client, empresa)
    cliente = Cliente(nome='Adriana', telefone='11999990000', empresa_id=empresa.id, saldo=0)
    db.session.add(cliente)
    db.session.commit()
    c = _comanda_fechada_com_divida(empresa, cliente, valor=100)

    resp = client.post(f'/admin/financeiro/comandas/{c.id}/pagamento',
                        data={'forma_pagamento': 'dinheiro', 'valor': '60,00', 'parcelas': '1'},
                        follow_redirects=True)
    assert resp.status_code == 200

    db.session.refresh(c)
    db.session.refresh(cliente)
    assert c.saldo == 40
    assert c.saldo_ajustado == 40
    assert cliente.saldo == -40  # devia só os 40 que faltam, não os 100 originais


def test_fechar_reabrir_e_fechar_de_novo_nao_duplica_a_divida_transferida(client):
    """Editar os itens de uma comanda já fechada e fechar de novo (mesmo
    saldo) não pode transferir a dívida duas vezes."""
    from admin.routes import _fechar_comanda, _reabrir_comanda
    empresa = make_empresa()
    _login_admin(client, empresa)
    cliente = Cliente(nome='Adriana', telefone='11999990000', empresa_id=empresa.id, saldo=0)
    db.session.add(cliente)
    db.session.commit()
    c = _comanda_fechada_com_divida(empresa, cliente, valor=100)

    _reabrir_comanda(c)
    db.session.commit()
    db.session.refresh(cliente)
    assert cliente.saldo == 0  # reabrir desfaz a transferência

    _fechar_comanda(c)
    db.session.commit()
    db.session.refresh(cliente)
    assert cliente.saldo == -100  # fecha de novo, transfere só uma vez


def test_receber_conta_a_receber_de_comanda_fechada_desfaz_a_divida(client):
    """Mesma reconciliação, mas pelo caminho de Contas a Receber (dar baixa
    numa conta vinculada a uma comanda já fechada com dívida)."""
    empresa = make_empresa()
    _login_admin(client, empresa)
    cliente = Cliente(nome='Adriana', telefone='11999990000', empresa_id=empresa.id, saldo=0)
    db.session.add(cliente)
    db.session.commit()
    c = _comanda_fechada_com_divida(empresa, cliente, valor=100)
    cr = ContaReceber.query.filter_by(comanda_id=c.id, status='pendente').first()
    assert cr is not None

    resp = client.post(f'/admin/financeiro/contas-a-receber/{cr.id}/receber',
                        data={'forma_pagamento': 'dinheiro', 'data_recebimento': date.today().isoformat()},
                        follow_redirects=True)
    assert resp.status_code == 200

    db.session.refresh(c)
    db.session.refresh(cliente)
    assert c.saldo == 0
    assert c.saldo_ajustado is None
    assert cliente.saldo == 0
