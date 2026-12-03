"""Cashback pra clientes: ao fechar uma comanda, o usuário pode marcar
'gerar cashback' informando uma porcentagem (sobre o valor líquido da
comanda — total menos desconto manual). Cada comanda geradora cria uma
linha em CashbackCliente, válida por 12 meses a partir da DATA DA COMANDA.
O saldo "disponível" da cliente (Cliente.cashback_percentual_disponivel)
é sempre a soma das linhas não usadas e ainda não vencidas — uma linha
some do total sozinha ao vencer, sem job nenhum.

A cliente pode "usar" esse saldo acumulado como desconto numa comanda
futura (tudo ou nada): marcando 'cashback_usar' ao fechar, o desconto =
percentual disponível × valor líquido DESSA comanda, e todas as linhas que
compunham aquele saldo são marcadas usado=True, apontando pra essa
comanda (comanda_uso_id) — reabrir ou excluir essa comanda devolve o
cashback consumido. Excluir a comanda GERADORA remove o cashback que ela
deu (ver admin/routes.py: _processar_cashback, _reverter_cashback)."""
from datetime import date, timedelta

from models import db, User, Cliente, Comanda, ComandaItem, CashbackCliente
from tests.conftest import make_empresa


def _login_admin(client, empresa):
    user = User(name='Admin', username=f'admin{empresa.id}', email=f'admin{empresa.id}@teste.com',
                empresa_id=empresa.id, role='empresa_admin')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)
    return user


def _cliente(empresa, nome='Maria'):
    cl = Cliente(nome=nome, telefone='11999990000', empresa_id=empresa.id, saldo=0)
    db.session.add(cl)
    db.session.commit()
    return cl


def _comanda_aberta(empresa, cliente, valor=500, codigo=1):
    c = Comanda(codigo=codigo, empresa_id=empresa.id, data=date.today(), status='aberta',
                cliente_id=cliente.id)
    c.itens.append(ComandaItem(descricao='Serviço', valor=valor, quantidade=1))
    db.session.add(c)
    db.session.commit()
    return c


def _form_base(c, status='fechada', cashback_gerar=None, cashback_pct='', cashback_usar=False):
    form = {
        'data': c.data.isoformat(), 'status': status, 'cliente_id': str(c.cliente_id or ''),
        'nome_cliente': 'Cliente Teste', 'observacoes': '', 'unidade_id': '',
        'profissional_id': '', 'desconto': '0',
        'item_descricao': [i.descricao for i in c.itens],
        'item_valor': [f'{i.valor:.2f}'.replace('.', ',') for i in c.itens],
        'item_quantidade': [str(i.quantidade) for i in c.itens],
        'item_servico_id': [''] * len(c.itens),
        'item_produto_id': [''] * len(c.itens),
        'item_venda_pacote_item_id': [''] * len(c.itens),
        'item_profissional_id': [''] * len(c.itens),
        'item_comissao_valor': [''] * len(c.itens),
        'item_comissao_tipo': ['%'] * len(c.itens),
    }
    if cashback_gerar:
        form['cashback_gerar'] = '1'
        form['cashback_gerar_percentual'] = cashback_pct
    if cashback_usar:
        form['cashback_usar'] = '1'
    return form


def test_fechar_comanda_com_cashback_gera_entrada_valida_por_12_meses(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    cliente = _cliente(empresa)
    c = _comanda_aberta(empresa, cliente, valor=500)

    resp = client.post(f'/admin/financeiro/comandas/{c.id}',
                        data=_form_base(c, cashback_gerar=True, cashback_pct='5,00'),
                        follow_redirects=True)
    assert resp.status_code == 200

    db.session.refresh(c)
    db.session.refresh(cliente)
    cb = CashbackCliente.query.filter_by(comanda_gerador_id=c.id).first()
    assert cb is not None
    assert float(cb.percentual) == 5.0
    assert float(cb.valor_gerado) == 25.0  # 5% de 500
    assert cb.criado_em == c.data
    assert cb.data_expiracao == c.data.replace(year=c.data.year + 1)
    assert c.cashback_gerar is True
    assert float(c.cashback_gerar_percentual) == 5.0
    assert float(cliente.cashback_percentual_disponivel) == 5.0
    assert float(cliente.cashback_valor_disponivel) == 25.0


def test_resalvar_a_mesma_comanda_atualiza_em_vez_de_duplicar(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    cliente = _cliente(empresa)
    c = _comanda_aberta(empresa, cliente, valor=500)
    client.post(f'/admin/financeiro/comandas/{c.id}',
                data=_form_base(c, cashback_gerar=True, cashback_pct='5,00'))

    client.post(f'/admin/financeiro/comandas/{c.id}',
                data=_form_base(c, cashback_gerar=True, cashback_pct='8,00'))

    entradas = CashbackCliente.query.filter_by(comanda_gerador_id=c.id).all()
    assert len(entradas) == 1
    assert float(entradas[0].percentual) == 8.0
    db.session.refresh(cliente)
    assert float(cliente.cashback_percentual_disponivel) == 8.0


def test_desmarcar_gerar_cashback_remove_a_entrada(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    cliente = _cliente(empresa)
    c = _comanda_aberta(empresa, cliente, valor=500)
    client.post(f'/admin/financeiro/comandas/{c.id}',
                data=_form_base(c, cashback_gerar=True, cashback_pct='5,00'))

    client.post(f'/admin/financeiro/comandas/{c.id}', data=_form_base(c, cashback_gerar=False))

    assert CashbackCliente.query.filter_by(comanda_gerador_id=c.id).first() is None
    db.session.refresh(c)
    db.session.refresh(cliente)
    assert c.cashback_gerar is False
    assert float(cliente.cashback_percentual_disponivel) == 0.0


def test_cashback_vencido_nao_conta_no_total_disponivel(client):
    empresa = make_empresa()
    cliente = _cliente(empresa)
    c1 = Comanda(codigo=1, empresa_id=empresa.id, data=date.today() - timedelta(days=400),
                 status='fechada', cliente_id=cliente.id)
    db.session.add(c1)
    db.session.flush()
    db.session.add(CashbackCliente(
        empresa_id=empresa.id, cliente_id=cliente.id, comanda_gerador_id=c1.id,
        percentual=10, valor_gerado=50,
        criado_em=c1.data, data_expiracao=date.today() - timedelta(days=35),  # já venceu
    ))
    c2 = Comanda(codigo=2, empresa_id=empresa.id, data=date.today() - timedelta(days=10),
                 status='fechada', cliente_id=cliente.id)
    db.session.add(c2)
    db.session.flush()
    db.session.add(CashbackCliente(
        empresa_id=empresa.id, cliente_id=cliente.id, comanda_gerador_id=c2.id,
        percentual=3, valor_gerado=15,
        criado_em=c2.data, data_expiracao=date.today() + timedelta(days=300),  # ainda válido
    ))
    db.session.commit()

    assert float(cliente.cashback_percentual_disponivel) == 3.0  # só o válido


def test_aplicar_cashback_disponivel_desconta_da_comanda_e_consome_o_saldo(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    cliente = _cliente(empresa)

    comanda_geradora = Comanda(codigo=1, empresa_id=empresa.id, data=date.today(), status='fechada',
                                cliente_id=cliente.id)
    db.session.add(comanda_geradora)
    db.session.flush()
    entrada = CashbackCliente(
        empresa_id=empresa.id, cliente_id=cliente.id, comanda_gerador_id=comanda_geradora.id,
        percentual=5, valor_gerado=25, criado_em=date.today(),
        data_expiracao=date.today() + timedelta(days=300),
    )
    db.session.add(entrada)
    db.session.commit()

    c = _comanda_aberta(empresa, cliente, valor=500, codigo=2)
    resp = client.post(f'/admin/financeiro/comandas/{c.id}',
                        data=_form_base(c, cashback_usar=True), follow_redirects=True)
    assert resp.status_code == 200

    db.session.refresh(c)
    db.session.refresh(entrada)
    assert float(c.cashback_usar_percentual) == 5.0
    assert float(c.cashback_usar_valor) == 25.0  # 5% de 500
    assert c.saldo == 500 - 25  # desconto de cashback entra no saldo
    assert entrada.usado is True
    assert entrada.comanda_uso_id == c.id

    db.session.refresh(cliente)
    assert float(cliente.cashback_percentual_disponivel) == 0.0  # consumido


def test_reabrir_comanda_que_usou_cashback_devolve_pra_cliente(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    cliente = _cliente(empresa)
    comanda_geradora = Comanda(codigo=1, empresa_id=empresa.id, data=date.today(), status='fechada',
                                cliente_id=cliente.id)
    db.session.add(comanda_geradora)
    db.session.flush()
    entrada = CashbackCliente(
        empresa_id=empresa.id, cliente_id=cliente.id, comanda_gerador_id=comanda_geradora.id,
        percentual=5, valor_gerado=25, criado_em=date.today(),
        data_expiracao=date.today() + timedelta(days=300),
    )
    db.session.add(entrada)
    db.session.commit()
    c = _comanda_aberta(empresa, cliente, valor=500, codigo=2)
    client.post(f'/admin/financeiro/comandas/{c.id}', data=_form_base(c, cashback_usar=True))

    # Reabre a comanda que usou o cashback.
    client.post(f'/admin/financeiro/comandas/{c.id}',
                data=_form_base(c, status='aberta'))

    db.session.refresh(entrada)
    assert entrada.usado is False
    assert entrada.comanda_uso_id is None
    db.session.refresh(cliente)
    assert float(cliente.cashback_percentual_disponivel) == 5.0


def test_excluir_comanda_geradora_remove_o_cashback_do_cliente(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    cliente = _cliente(empresa)
    c = _comanda_aberta(empresa, cliente, valor=500)
    client.post(f'/admin/financeiro/comandas/{c.id}',
                data=_form_base(c, cashback_gerar=True, cashback_pct='5,00'))

    resp = client.post(f'/admin/financeiro/comandas/{c.id}/excluir', follow_redirects=True)
    assert resp.status_code == 200

    assert CashbackCliente.query.filter_by(comanda_gerador_id=c.id).first() is None
    db.session.refresh(cliente)
    assert float(cliente.cashback_percentual_disponivel) == 0.0


def test_excluir_comanda_que_usou_cashback_devolve_pra_cliente(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    cliente = _cliente(empresa)
    comanda_geradora = Comanda(codigo=1, empresa_id=empresa.id, data=date.today(), status='fechada',
                                cliente_id=cliente.id)
    db.session.add(comanda_geradora)
    db.session.flush()
    entrada = CashbackCliente(
        empresa_id=empresa.id, cliente_id=cliente.id, comanda_gerador_id=comanda_geradora.id,
        percentual=5, valor_gerado=25, criado_em=date.today(),
        data_expiracao=date.today() + timedelta(days=300),
    )
    db.session.add(entrada)
    db.session.commit()
    c = _comanda_aberta(empresa, cliente, valor=500, codigo=2)
    client.post(f'/admin/financeiro/comandas/{c.id}', data=_form_base(c, cashback_usar=True))

    resp = client.post(f'/admin/financeiro/comandas/{c.id}/excluir', follow_redirects=True)
    assert resp.status_code == 200

    db.session.refresh(entrada)
    assert entrada.usado is False
    assert entrada.comanda_uso_id is None
    db.session.refresh(cliente)
    assert float(cliente.cashback_percentual_disponivel) == 5.0


def test_criar_comanda_nova_ja_fechada_com_cashback_funciona(client):
    """Comanda criada direto como 'fechada' (comanda_nova) não tem id ainda
    quando _save_comanda roda — regressão: CashbackCliente exige
    comanda_gerador_id, que só existe depois de um flush."""
    empresa = make_empresa()
    _login_admin(client, empresa)
    cliente = _cliente(empresa)

    form = {
        'data': date.today().isoformat(), 'status': 'fechada', 'cliente_id': str(cliente.id),
        'nome_cliente': 'Cliente Teste', 'observacoes': '', 'unidade_id': '', 'profissional_id': '',
        'desconto': '0',
        'item_descricao': ['Serviço'], 'item_valor': ['200,00'], 'item_quantidade': ['1'],
        'item_servico_id': [''], 'item_produto_id': [''], 'item_venda_pacote_item_id': [''],
        'item_profissional_id': [''], 'item_comissao_valor': [''], 'item_comissao_tipo': ['%'],
        'cashback_gerar': '1', 'cashback_gerar_percentual': '5,00',
    }
    resp = client.post('/admin/financeiro/comandas/nova', data=form, follow_redirects=True)
    assert resp.status_code == 200

    c = Comanda.query.filter_by(empresa_id=empresa.id, nome_cliente='Cliente Teste').first()
    assert c is not None
    cb = CashbackCliente.query.filter_by(comanda_gerador_id=c.id).first()
    assert cb is not None
    assert float(cb.valor_gerado) == 10.0  # 5% de 200
