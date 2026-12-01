"""Tela completa da comanda (/admin/financeiro/comandas/<id>, diferente do
modal rápido da agenda) nunca mostrava Profissional nem Comissão por item —
só dava pra editar Descrição/Valor/Qtd, mesmo o back-end (_save_comanda)
já aceitando item_profissional_id/item_comissao_valor/item_comissao_tipo
no form (ver tests/test_comanda_fechar_perde_itens.py). Agora quem tem
comissoes_scope() == 'all' (administrador) vê e edita esses dois campos por
item; quem não tem continua sem vê-los, mas o valor existente é preservado
(hidden inputs) — salvar a comanda sem tocar nesses campos não apaga a
comissão/profissional já lançados por um administrador antes."""
from datetime import date

from models import db, User, Profissional, Servico, Comanda, ComandaItem
from tests.conftest import make_empresa


def _login_admin(client, empresa):
    user = User(name='Admin', username=f'admin{empresa.id}', email=f'admin{empresa.id}@teste.com',
                empresa_id=empresa.id, role='empresa_admin')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)
    return user


def _login_profissional(client, empresa, prof):
    user = User(name='Fulana', username=f'prof{prof.id}', email=f'prof{prof.id}@teste.com',
                empresa_id=empresa.id, role='profissional', profissional_id=prof.id)
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)
    return user


def _form_base(hoje, prof_id=''):
    return {
        'data': hoje.isoformat(), 'status': 'aberta', 'cliente_id': '',
        'nome_cliente': 'Cliente Teste', 'observacoes': '', 'unidade_id': '',
        'profissional_id': prof_id, 'desconto': '0',
    }


def _comanda_com_item(empresa, prof, comissao_valor=70, comissao_tipo='%'):
    c = Comanda(codigo=1, empresa_id=empresa.id, data=date.today(), status='aberta',
                profissional_id=prof.id)
    item = ComandaItem(descricao='Mechas', valor=680, quantidade=1, profissional_id=prof.id,
                        comissao_valor=comissao_valor, comissao_tipo=comissao_tipo)
    c.itens.append(item)
    db.session.add(c)
    db.session.commit()
    return c, item


def test_administrador_ve_campos_de_profissional_e_comissao_preenchidos(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    prof = Profissional(nome='Fulana', empresa_id=empresa.id, ativo=True)
    db.session.add(prof)
    db.session.commit()
    c, item = _comanda_com_item(empresa, prof)

    resp = client.get(f'/admin/financeiro/comandas/{c.id}')
    html = resp.data.decode('utf-8')
    assert 'name="item_profissional_id"' in html
    assert f'<option value="{prof.id}" selected>Fulana</option>' in html
    assert 'name="item_comissao_valor"' in html
    assert 'value="70,00"' in html
    assert 'name="item_comissao_tipo"' in html


def test_administrador_edita_comissao_e_profissional_do_item(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    prof_a = Profissional(nome='Fulana', empresa_id=empresa.id, ativo=True)
    prof_b = Profissional(nome='Beltrana', empresa_id=empresa.id, ativo=True)
    db.session.add_all([prof_a, prof_b])
    db.session.commit()
    c, item = _comanda_com_item(empresa, prof_a, comissao_valor=70)

    form = _form_base(date.today(), prof_id=str(prof_a.id))
    form.update({
        'item_descricao': ['Mechas'], 'item_valor': ['680,00'], 'item_quantidade': ['1'],
        'item_servico_id': [''], 'item_produto_id': [''], 'item_venda_pacote_item_id': [''],
        'item_profissional_id': [str(prof_b.id)],
        'item_comissao_valor': ['50,00'], 'item_comissao_tipo': ['%'],
    })
    resp = client.post(f'/admin/financeiro/comandas/{c.id}', data=form, follow_redirects=True)
    assert resp.status_code == 200

    novo_item = ComandaItem.query.filter_by(comanda_id=c.id).first()
    assert novo_item.profissional_id == prof_b.id
    assert float(novo_item.comissao_valor) == 50.0


def test_perfil_profissional_nao_ve_campos_editaveis_mas_preserva_comissao(client):
    empresa = make_empresa()
    prof = Profissional(nome='Fulana', empresa_id=empresa.id, ativo=True, perfil_acesso='profissional')
    db.session.add(prof)
    db.session.commit()
    c, item = _comanda_com_item(empresa, prof, comissao_valor=70)
    _login_profissional(client, empresa, prof)

    resp = client.get(f'/admin/financeiro/comandas/{c.id}')
    html = resp.data.decode('utf-8')
    # Só a seção de itens já renderizada importa aqui — o <script> mais
    # abaixo sempre contém o texto "<select name=..." como literal de JS
    # (usado por addItem() quando PODE_VER_COMISSAO=true em tempo real),
    # então não pode entrar nessa checagem.
    itens_section = html.split('id="itensList"')[1].split('<script>')[0]
    assert 'name="item_profissional_id"' in itens_section  # hidden, preserva o valor
    assert '<select name="item_profissional_id"' not in itens_section  # mas não é editável
    assert '<input type="hidden" name="item_comissao_valor" value="70,00"' in itens_section

    # Salva a comanda sem mexer em profissional/comissão (só reenvia o form,
    # igual o navegador faria com os hidden inputs).
    form = _form_base(date.today())
    form.update({
        'item_descricao': ['Mechas'], 'item_valor': ['680,00'], 'item_quantidade': ['1'],
        'item_servico_id': [''], 'item_produto_id': [''], 'item_venda_pacote_item_id': [''],
        'item_profissional_id': [str(prof.id)],
        'item_comissao_valor': ['70,00'], 'item_comissao_tipo': ['%'],
    })
    resp = client.post(f'/admin/financeiro/comandas/{c.id}', data=form, follow_redirects=True)
    assert resp.status_code == 200

    novo_item = ComandaItem.query.filter_by(comanda_id=c.id).first()
    assert novo_item.profissional_id == prof.id
    assert float(novo_item.comissao_valor) == 70.0


def test_picker_de_servico_e_produto_carrega_comissao_padrao_do_catalogo(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    servico = Servico(nome='Corte', empresa_id=empresa.id, ativo=True, preco=80,
                       comissao_valor=40, comissao_tipo='%')
    db.session.add(servico)
    db.session.commit()

    resp = client.get('/admin/financeiro/comandas/nova')
    html = resp.data.decode('utf-8')
    assert 'data-comissao="40,00"' in html
    assert 'data-comissao-tipo="%"' in html
