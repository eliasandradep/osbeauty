"""Tela de fechamento de comanda (modal em /admin/agenda, compartilhado
desktop/mobile) tinha 3 causas de rolagem lateral no celular:
1) a tabela de serviços tinha colunas com largura fixa somando bem mais que
   a tela de um celular (140+100+100+120px...), sem nenhum wrapper com
   scroll nem adaptação — virava a tela inteira pros lados;
2) o grid "Adicionar serviço" só reposicionava 2 dos 5 campos no mobile,
   deixando Comissão e o botão "Inserir" sobrepostos um no outro;
3) o cabeçalho (nome da cliente + profissional) não truncava, podendo
   empurrar o botão de fechar pra fora da tela em nomes longos.
Corrigido com: tabela virando cards empilhados (técnica data-label) sem
nenhuma rolagem horizontal, grid de "Adicionar serviço" com posição
explícita pros 5 campos + botão, e truncamento com reticências no
cabeçalho. Este teste garante que esses trechos de CSS/HTML continuam no
template (regressão simples, puramente de marcação — não substitui abrir
num celular de verdade)."""
from models import db, User
from tests.conftest import make_empresa


def _login_admin(client, empresa):
    user = User(name='Admin', username=f'admin{empresa.id}', email=f'admin{empresa.id}@teste.com',
                empresa_id=empresa.id, role='empresa_admin')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)
    return user


def test_tabela_de_servicos_vira_cards_no_mobile_sem_colunas_fixas(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    html = client.get('/admin/agenda').data.decode('utf-8')

    assert '.cmd-table thead { display: none; }' in html
    assert '.cmd-table, .cmd-table tbody, .cmd-table tr, .cmd-table td { display: block; width: 100%; }' in html
    assert "content: attr(data-label);" in html
    for label in ('Serviço / Produto', 'Profissional', 'Qtd', 'Preço', 'Total', 'Comissão'):
        assert f'data-label="{label}"' in html


def test_grid_de_adicionar_servico_posiciona_os_5_campos_sem_sobrepor(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    html = client.get('/admin/agenda').data.decode('utf-8')

    for n in range(1, 6):
        assert f'.cmd-add-svc-grid .cmd-field:nth-child({n})' in html
    assert '.cmd-btn-add-svc { grid-column: 1 / -1; grid-row: 4; }' in html


def test_cabecalho_da_comanda_trunca_nome_longo_em_vez_de_estourar_a_largura(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    html = client.get('/admin/agenda').data.decode('utf-8')

    assert 'id="cmdTitle" class="cmd-header-title" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap"' in html
    assert 'id="cmdHeaderSub" style="font-size:.75rem;color:#c9a97a;opacity:.85;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"' in html
    assert '.cmd-link-ext-text { display: none; }' in html
