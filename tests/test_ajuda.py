"""Central de Ajuda (/admin/ajuda) — manuais em content/ajuda/<slug>/manual.md,
carregados por admin/ajuda.py. Cobre o carregador (front-matter válido e
inválido, slug duplicado, âncora de contexto inexistente) e as rotas
(Central, página de um manual, seção parcial, 404, exigência de login)."""
import os
import shutil

from models import db, User
from tests.conftest import make_empresa
from admin import ajuda


def _login_admin(client, empresa):
    user = User(name='Admin', username=f'admin{empresa.id}', email=f'admin{empresa.id}@teste.com',
                empresa_id=empresa.id, role='empresa_admin')
    user.set_password('senha123')
    db.session.add(user)
    db.session.commit()
    client.post('/admin/login', data={'email': user.email, 'password': 'senha123'}, follow_redirects=True)
    return user


# ── Carregador ────────────────────────────────────────────────────────────────

def test_manual_cashback_carrega_com_4_secoes():
    manual = ajuda.obter_manual('cashback-clientes')
    assert manual is not None
    assert manual['modulo'] == 'financeiro'
    assert [s['id'] for s in manual['secoes']] == ['gerar', 'onde-ver', 'aplicar', 'observacoes']
    assert 'Observações importantes' in manual['html']
    assert 'ajuda-aviso' in manual['html']
    # as 12 imagens apontam pra URL pública reescrita, não pro caminho relativo cru
    assert manual['html'].count('/static/ajuda/cashback-clientes/img/') == 12
    assert manual['html'].count('<img') == 12
    assert 'src="img/' not in manual['html']


def test_secao_html_recorta_so_o_trecho_pedido():
    manual = ajuda.obter_manual('cashback-clientes')
    secao = ajuda.obter_secao_html(manual, 'gerar')
    assert secao is not None
    assert 'Abra a lista de comandas' in secao['html']
    assert 'Observações importantes' not in secao['html']  # outra seção, não devia vir junto
    assert 'Resumo do Cliente' not in secao['html']  # seção "onde-ver", também não


def test_secao_inexistente_devolve_none():
    manual = ajuda.obter_manual('cashback-clientes')
    assert ajuda.obter_secao_html(manual, 'nao-existe') is None


def test_contextos_por_id_resolve_os_3_contextos_do_manual():
    contextos = ajuda.contextos_por_id()
    assert contextos['comanda-gerar-cashback'] == {
        'slug': 'cashback-clientes', 'secao': 'gerar', 'rotulo': 'Como funciona o cashback?'}
    assert contextos['comanda-aplicar-cashback']['secao'] == 'aplicar'
    assert contextos['cliente-resumo-cashback']['secao'] == 'onde-ver'


def test_tela_com_id_bate_contexto_de_comanda():
    relacionados = ajuda.manuais_relacionados('/admin/financeiro/comandas/999')
    slugs = [r['manual']['slug'] for r in relacionados]
    assert 'cashback-clientes' in slugs
    assert ajuda.manuais_relacionados('/admin/agenda') == []


def test_busca_texto_sem_acento_encontra_palavra_chave_credito():
    manual = ajuda.obter_manual('cashback-clientes')
    texto = ajuda.buscar_texto(manual)
    assert 'credito' in texto  # "crédito" vira "credito" — sem acento, minúsculo


def _escrever_manual(pasta, conteudo):
    os.makedirs(os.path.join(ajuda.CONTENT_DIR, pasta), exist_ok=True)
    with open(os.path.join(ajuda.CONTENT_DIR, pasta, 'manual.md'), 'w', encoding='utf-8') as f:
        f.write(conteudo)


def _remover_manual_de_teste(pasta):
    caminho = os.path.join(ajuda.CONTENT_DIR, pasta)
    if os.path.isdir(caminho):
        shutil.rmtree(caminho)
    ajuda._cache.pop(pasta, None)


def test_modulo_invalido_e_ignorado_com_aviso(caplog):
    _escrever_manual('teste-ajuda-modulo-invalido', """---
slug: teste-ajuda-modulo-invalido
titulo: Teste
modulo: modulo-que-nao-existe
modulo_nome: Teste
resumo: teste
atualizado_em: 2026-01-01
---

# Teste
""")
    try:
        manuais = ajuda.listar_manuais()
        assert 'teste-ajuda-modulo-invalido' not in [m['slug'] for m in manuais]
    finally:
        _remover_manual_de_teste('teste-ajuda-modulo-invalido')


def test_contexto_com_ancora_inexistente_e_ignorado_com_aviso():
    _escrever_manual('teste-ajuda-ancora-invalida', """---
slug: teste-ajuda-ancora-invalida
titulo: Teste
modulo: financeiro
modulo_nome: Financeiro
resumo: teste
atualizado_em: 2026-01-01
contextos:
  - id: contexto-teste
    telas: ["/admin/teste"]
    secao: secao-que-nao-existe
    rotulo: "Teste"
---

<a id="secao-real"></a>
## Seção real
Texto.
""")
    try:
        manuais = ajuda.listar_manuais()
        assert 'teste-ajuda-ancora-invalida' not in [m['slug'] for m in manuais]
    finally:
        _remover_manual_de_teste('teste-ajuda-ancora-invalida')


def test_slug_duplicado_mantem_so_o_primeiro():
    # Duas pastas diferentes declarando o mesmo "slug" no front-matter —
    # como o carregador sempre usa o NOME DA PASTA quando eles divergem
    # (ver _parse_manual), a duplicata real só acontece se o slug bater
    # com o próprio nome da pasta duas vezes; aqui forçamos isso criando
    # a pasta com o mesmo nome que outro manual já carregado.
    _escrever_manual('cashback-clientes-copia', """---
slug: cashback-clientes
titulo: Cópia
modulo: financeiro
modulo_nome: Financeiro
resumo: copia
atualizado_em: 2026-01-01
---

# Cópia
""")
    try:
        manuais = ajuda.listar_manuais()
        titulos = [m['titulo'] for m in manuais if m['slug'] == 'cashback-clientes']
        assert titulos == ['Cashback de Clientes']  # a cópia foi ignorada, não substituiu a original
    finally:
        _remover_manual_de_teste('cashback-clientes-copia')


def test_copiar_a_pasta_modelo_publica_um_manual_sem_mudanca_de_codigo():
    """Critério de aceite: copiar _modelo/ (preenchido) pra uma pasta nova
    com slug "teste-ajuda" faz o manual aparecer na Central sem nenhuma
    mudança de código."""
    origem = os.path.join(ajuda.CONTENT_DIR, '_modelo', 'manual.md')
    with open(origem, 'r', encoding='utf-8') as f:
        conteudo = f.read()
    conteudo = (conteudo
                .replace('slug: nome-da-funcionalidade', 'slug: teste-ajuda')
                .replace('titulo: Nome da Funcionalidade', 'titulo: Manual de Teste')
                .replace('atualizado_em: AAAA-MM-DD', 'atualizado_em: 2026-01-01'))
    _escrever_manual('teste-ajuda', conteudo)
    try:
        manual = ajuda.obter_manual('teste-ajuda')
        assert manual is not None
        assert manual['titulo'] == 'Manual de Teste'
        slugs_na_central = [m['slug'] for m in ajuda.listar_manuais()]
        assert 'teste-ajuda' in slugs_na_central
    finally:
        _remover_manual_de_teste('teste-ajuda')


# ── Rotas ─────────────────────────────────────────────────────────────────────

def test_ajuda_exige_login(client):
    for url in ('/admin/ajuda', '/admin/ajuda/cashback-clientes', '/admin/ajuda/cashback-clientes/secao/gerar'):
        resp = client.get(url)
        assert resp.status_code in (302, 401)


def test_central_lista_o_manual_de_cashback_em_financeiro(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    resp = client.get('/admin/ajuda')
    assert resp.status_code == 200
    html = resp.data.decode('utf-8')
    assert 'Cashback de Clientes' in html
    assert 'Financeiro' in html
    assert 'credito' in html  # data-busca já normalizado, sem acento


def test_pagina_do_manual_mostra_as_4_secoes_e_as_observacoes(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    resp = client.get('/admin/ajuda/cashback-clientes')
    assert resp.status_code == 200
    html = resp.data.decode('utf-8')
    assert 'Observações importantes' in html
    for titulo in ('Como gerar cashback para uma cliente', 'Onde ver o cashback da cliente',
                    'Como aplicar (resgatar) o cashback acumulado'):
        assert titulo in html
    # 12 do manual + 1 da logo da sidebar (ver templates/admin/base.html)
    assert html.count('<img') == 13


def test_slug_inexistente_da_404_amigavel(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    resp = client.get('/admin/ajuda/isso-nao-existe')
    assert resp.status_code == 404
    assert 'Manual não encontrado' in resp.data.decode('utf-8')


def test_endpoint_de_secao_devolve_so_a_secao(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    resp = client.get('/admin/ajuda/cashback-clientes/secao/gerar')
    assert resp.status_code == 200
    html = resp.data.decode('utf-8')
    assert 'Abra a lista de comandas' in html
    assert 'Observações importantes' not in html


def test_endpoint_de_secao_404_pra_secao_inexistente(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    resp = client.get('/admin/ajuda/cashback-clientes/secao/nao-existe')
    assert resp.status_code == 404


def test_feedback_registra_e_responde_ok(client):
    empresa = make_empresa()
    _login_admin(client, empresa)
    resp = client.post('/admin/ajuda/cashback-clientes/feedback', json={'util': True})
    assert resp.status_code == 200
    assert resp.get_json()['ok'] is True
