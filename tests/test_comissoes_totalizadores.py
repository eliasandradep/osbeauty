"""Página Financeiro / Comissões ganhou: (1) uma linha de total no rodapé
da tabela, somando as colunas "Valor Serviço" e "Comissão" dos itens
listados, e (2) um card "Valor de Serviços" no topo, ao lado dos cards já
existentes (agora renomeados pra "Comissão a Pagar" em vez de "Pendente",
mesmo valor) — tudo respeitando os filtros de período/profissional/status
já aplicados."""
from datetime import date

from models import db, User, Profissional, Comanda, ComandaItem
from tests.conftest import make_empresa


def _login_admin(client, empresa):
    user = User(name='Admin', username=f'admin{empresa.id}', email=f'admin{empresa.id}@teste.com',
                empresa_id=empresa.id, role='empresa_admin')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)
    return user


def _item_com_comissao(empresa, prof, descricao, valor, comissao_pct, codigo):
    c = Comanda(codigo=codigo, empresa_id=empresa.id, data=date.today(), status='fechada',
                profissional_id=prof.id)
    item = ComandaItem(descricao=descricao, valor=valor, quantidade=1,
                        comissao_valor=comissao_pct, comissao_tipo='%', profissional_id=prof.id)
    c.itens.append(item)
    db.session.add(c)
    db.session.commit()
    return item


def test_rodape_soma_valor_servico_e_comissao_dos_itens_listados(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    prof = Profissional(nome='Prof Comissão', empresa_id=empresa.id, ativo=True)
    db.session.add(prof)
    db.session.commit()

    _item_com_comissao(empresa, prof, 'Mechas', 680, 70, codigo=1)      # comissão = 476,00
    _item_com_comissao(empresa, prof, 'Corte', 150, 70, codigo=2)       # comissão = 105,00

    resp = client.get('/admin/financeiro/comissoes?periodo=custom'
                       f'&dt_ini={date.today().isoformat()}&dt_fim={date.today().isoformat()}')
    assert resp.status_code == 200
    html = resp.data.decode('utf-8')

    assert 'Total do período' in html
    assert html.count('R$ 830,00') >= 2  # card "Valor de Serviços" (topo) + rodapé da tabela
    assert html.count('R$ 581,00') >= 2  # card "Comissão a Pagar"/"Total Comissões" (topo) + rodapé
    assert 'Valor de Serviços' in html
    assert 'Comissão a Pagar' in html


def test_rodape_nao_aparece_sem_itens(client):
    empresa = make_empresa()
    _login_admin(client, empresa)

    resp = client.get('/admin/financeiro/comissoes?periodo=custom'
                       f'&dt_ini={date.today().isoformat()}&dt_fim={date.today().isoformat()}')
    assert resp.status_code == 200
    assert 'Total do período' not in resp.data.decode('utf-8')
