"""Carregador de conteúdo da Central de Ajuda (/admin/ajuda).

Cada manual é uma pasta em content/ajuda/<slug>/ com manual.md
(front-matter YAML + corpo em Markdown) e uma subpasta img/ com os
prints. Adicionar um manual novo não precisa de nenhuma mudança de
código: basta soltar a pasta aqui (ver content/ajuda/README.md) — este
módulo relê o diretório e reconverte cada manual.md sempre que seu mtime
muda, sem precisar reiniciar o processo.
"""
import logging
import os
import re
import unicodedata
from datetime import date

import markdown as _markdown
import yaml

logger = logging.getLogger(__name__)

CONTENT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'content', 'ajuda')

# Mesma ordem/nomes dos grupos do menu lateral (ver templates/admin/base.html)
# — um manual com módulo fora desta lista é rejeitado na validação.
# "primeiros-passos" é o único grupo sem equivalente na sidebar: aparece no
# topo da Central só quando algum manual o usa.
MODULOS_VALIDOS = [
    ('primeiros-passos', 'Primeiros passos'),
    ('agenda',           'Agenda'),
    ('financeiro',       'Financeiro'),
    ('clientes',         'Clientes'),
    ('relatorios',       'Relatórios'),
    ('servicos',         'Serviços'),
    ('produtos',         'Produtos'),
    ('profissionais',    'Profissionais'),
    ('divulgacao',       'Divulgação'),
    ('configurar',       'Configurar'),
]
_NOME_MODULO = dict(MODULOS_VALIDOS)
_ORDEM_MODULO = {slug: i for i, (slug, _) in enumerate(MODULOS_VALIDOS)}

_RE_FRONT_MATTER = re.compile(r'\A---\s*\n(.*?)\n---\s*\n(.*)\Z', re.DOTALL)
# '<a id="x"></a>' seguido (sem linha em branco) de um heading markdown —
# vira 'heading {: #x }' (sintaxe attr_list) antes de qualquer HTML cru
# chegar perto do parser, pra não depender de como o Markdown decide
# misturar (ou não) HTML cru com sintaxe de heading em linhas adjacentes.
_RE_ANCORA_HEADING = re.compile(r'<a id="([\w-]+)"></a>[ \t]*\n(#{1,6})[ \t]+(.+?)[ \t]*$', re.MULTILINE)
_RE_WARNING = re.compile(r'^> \[!WARNING\][ \t]*\n((?:^>.*\n?)*)', re.MULTILINE)

_cache = {}  # nome_da_pasta -> (mtime, dict do manual ou None se inválido)


def _sem_acento(texto):
    """Minúsculo e sem acento — usado tanto na busca da Central quanto
    para comparar o "modulo" do front-matter com MODULOS_VALIDOS."""
    nfkd = unicodedata.normalize('NFKD', texto or '')
    return ''.join(c for c in nfkd if not unicodedata.combining(c)).lower()


def _converter_aviso(corpo):
    """'> [!WARNING]\\n> - item\\n> - item' (callout ao estilo GitHub, que
    nenhuma extensão do Markdown padrão entende) vira um bloco <div> cru
    já estilizado (classe .ajuda-aviso, ver static/css/ajuda.css)."""
    def _sub(m):
        paragrafos, itens = [], []
        for linha in m.group(1).splitlines():
            texto = linha.lstrip('>').strip()
            if not texto:
                continue
            if texto.startswith('- '):
                itens.append(texto[2:].strip())
            else:
                paragrafos.append(texto)
        partes = ['\n<div class="ajuda-aviso">\n<strong>⚠️ Atenção</strong>\n']
        for p in paragrafos:
            partes.append(f'<p>{p}</p>\n')
        if itens:
            partes.append('<ul>\n')
            partes.extend(f'<li>{item}</li>\n' for item in itens)
            partes.append('</ul>\n')
        partes.append('</div>\n')
        return ''.join(partes)
    return _RE_WARNING.sub(_sub, corpo)


def _extrair_secoes_e_marcar_ids(corpo):
    """Aplica _RE_ANCORA_HEADING (ver comentário acima) e devolve o corpo
    já substituído + a lista de seções h2, na ordem em que aparecem —
    vira o sumário lateral da página do manual."""
    secoes = []

    def _sub(m):
        id_, nivel, titulo = m.group(1), m.group(2), m.group(3).strip()
        if nivel == '##':
            secoes.append({'id': id_, 'titulo': titulo})
        return f'{nivel} {titulo} {{: #{id_} }}'

    novo_corpo = _RE_ANCORA_HEADING.sub(_sub, corpo)
    return novo_corpo, secoes


def _url_imagens(slug):
    return f'/static/ajuda/{slug}/img/'


def _parse_manual(caminho_md, pasta):
    with open(caminho_md, 'r', encoding='utf-8') as f:
        texto = f.read()

    m = _RE_FRONT_MATTER.match(texto)
    if not m:
        raise ValueError('sem front-matter YAML (o arquivo precisa começar com "---")')
    front = yaml.safe_load(m.group(1)) or {}
    corpo = m.group(2)

    slug = front.get('slug') or pasta
    if slug != pasta:
        logger.warning('Manual em %s: slug do front-matter ("%s") difere do nome da pasta '
                        '("%s") — usando o nome da pasta.', caminho_md, slug, pasta)
        slug = pasta

    modulo = front.get('modulo')
    if modulo not in _ORDEM_MODULO:
        raise ValueError(f'módulo "{modulo}" não é um módulo válido ({", ".join(_ORDEM_MODULO)})')

    corpo, secoes = _extrair_secoes_e_marcar_ids(corpo)
    corpo = _converter_aviso(corpo)
    corpo = corpo.replace('](img/', '](' + _url_imagens(slug))
    html = _markdown.markdown(corpo, extensions=['extra', 'sane_lists', 'attr_list'])

    ids_secoes = {s['id'] for s in secoes}
    contextos = front.get('contextos') or []
    for ctx in contextos:
        if ctx.get('secao') not in ids_secoes:
            raise ValueError(f'contexto "{ctx.get("id")}" aponta pra seção "{ctx.get("secao")}", '
                              f'que não existe como título h2 (âncora) neste manual')

    atualizado_em = front.get('atualizado_em')
    if isinstance(atualizado_em, str):
        try:
            atualizado_em = date.fromisoformat(atualizado_em)
        except ValueError:
            logger.warning('Manual "%s": "atualizado_em: %s" não é uma data válida (AAAA-MM-DD) '
                            '— ignorando o campo.', slug, atualizado_em)
            atualizado_em = None

    titulo = front.get('titulo') or slug
    resumo = front.get('resumo') or ''
    palavras_chave = front.get('palavras_chave') or []

    return {
        'slug': slug,
        'titulo': titulo,
        'modulo': modulo,
        'modulo_nome': front.get('modulo_nome') or _NOME_MODULO.get(modulo, modulo),
        'ordem': front.get('ordem', 100),
        'resumo': resumo,
        'palavras_chave': palavras_chave,
        'publico': front.get('publico') or [],
        'versao': front.get('versao', 1),
        'atualizado_em': atualizado_em,
        'contextos': contextos,
        'secoes': secoes,
        'html': html,
    }


def _pastas_de_manuais():
    if not os.path.isdir(CONTENT_DIR):
        return []
    return sorted(
        nome for nome in os.listdir(CONTENT_DIR)
        if not nome.startswith('_')
        and os.path.isfile(os.path.join(CONTENT_DIR, nome, 'manual.md'))
    )


def _carregar_com_cache(pasta):
    caminho = os.path.join(CONTENT_DIR, pasta, 'manual.md')
    try:
        mtime = os.path.getmtime(caminho)
    except OSError:
        return None
    cacheado = _cache.get(pasta)
    if cacheado and cacheado[0] == mtime:
        return cacheado[1]
    try:
        manual = _parse_manual(caminho, pasta)
    except Exception as exc:
        logger.warning('Manual de ajuda inválido em %s — ignorado na Central: %s', caminho, exc)
        manual = None
    _cache[pasta] = (mtime, manual)
    return manual


def listar_manuais():
    """Todos os manuais válidos, ordenados por módulo (mesma ordem do
    menu lateral) e depois por "ordem"/título. Manuais com erro de
    validação (módulo inválido, âncora de contexto inexistente, slug
    duplicado...) são pulados silenciosamente pra quem lista — o aviso
    vai só pro log, nunca derruba a página."""
    manuais, slugs_vistos = [], set()
    for pasta in _pastas_de_manuais():
        manual = _carregar_com_cache(pasta)
        if manual is None:
            continue
        if manual['slug'] in slugs_vistos:
            logger.warning('Manual de ajuda com slug duplicado "%s" (pasta %s) — ignorado.',
                            manual['slug'], pasta)
            continue
        slugs_vistos.add(manual['slug'])
        manuais.append(manual)
    manuais.sort(key=lambda m: (_ORDEM_MODULO.get(m['modulo'], 999), m['ordem'], m['titulo']))
    return manuais


def obter_manual(slug):
    for manual in listar_manuais():
        if manual['slug'] == slug:
            return manual
    return None


def buscar_texto(manual):
    """Texto normalizado (minúsculo, sem acento) usado pelo filtro de
    busca da Central — comparado no navegador contra o termo digitado,
    também normalizado do mesmo jeito (ver static/js/ajuda.js)."""
    partes = [manual['titulo'], manual['resumo'], ' '.join(manual['palavras_chave'])]
    return _sem_acento(' '.join(partes))


def obter_secao_html(manual, secao_id):
    """Recorta do HTML já renderizado só o trecho de uma seção — do
    <h2 id="secao"> (exclusive) até o próximo <h2> ou o fim do
    documento. Usado pelo painel lateral de ajuda contextual, que mostra
    só aquele pedaço, não o manual inteiro. None se a seção não existe."""
    html = manual['html']
    padrao = re.compile(r'<h2[^>]*\bid="' + re.escape(secao_id) + r'"[^>]*>(.*?)</h2>', re.DOTALL)
    inicio = padrao.search(html)
    if not inicio:
        return None
    resto = html[inicio.end():]
    fim = re.search(r'<h2[\s>]', resto)
    trecho = resto[:fim.start()] if fim else resto
    titulo = re.sub(r'<[^>]+>', '', inicio.group(1)).strip()
    return {'titulo': titulo, 'html': trecho.strip()}


def contextos_por_id():
    """{'<contexto-id>': {'slug', 'secao', 'rotulo'}, ...} de todos os
    manuais carregados — é o que o macro help_link(id) usa pra montar o
    link "Como funciona?" sem precisar saber de qual manual ele vem."""
    out = {}
    for manual in listar_manuais():
        for ctx in manual['contextos']:
            out[ctx['id']] = {
                'slug': manual['slug'],
                'secao': ctx['secao'],
                'rotulo': ctx.get('rotulo') or 'Como funciona?',
            }
    return out


def _tela_bate(padrao, path):
    """Casa um padrão de tela tipo '/admin/financeiro/comandas/<id>' com
    um path real tipo '/admin/financeiro/comandas/132' — '<id>' vira
    qualquer segmento sem barra."""
    regex = '^' + re.escape(padrao).replace(re.escape('<id>'), r'[^/]+') + '$'
    return re.match(regex, path) is not None


def manuais_relacionados(path):
    """[{'manual':..., 'contextos':[...]}] — manuais com algum contexto
    cuja tela bate com `path`, usados pelo botão "?" da topbar pra saber
    o que oferecer na tela atual."""
    relacionados = []
    for manual in listar_manuais():
        contextos_da_tela = [c for c in manual['contextos']
                              if any(_tela_bate(p, path) for p in c.get('telas', []))]
        if contextos_da_tela:
            relacionados.append({'manual': manual, 'contextos': contextos_da_tela})
    return relacionados
