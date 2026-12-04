# Central de Ajuda — como publicar um manual novo

A Central de Ajuda (`/admin/ajuda`) lê direto desta pasta. **Publicar um
manual novo não precisa de nenhuma mudança de código** — o carregador
(`admin/ajuda.py`) relê este diretório a cada requisição e reconverte cada
`manual.md` sempre que o arquivo muda (comparando a data de modificação).

## Passo a passo

1. Copie a pasta `_modelo/` para `<slug-do-manual>/` (ex.: `fechar-caixa/`).
   O nome da pasta **é** o slug — vira a URL `/admin/ajuda/<slug>`.
2. Abra `<slug-do-manual>/manual.md` e preencha o front-matter (bloco entre
   `---`), seguindo os comentários que já estão lá.
3. Escreva o conteúdo em Markdown normal. Duas convenções obrigatórias:
   - Toda seção (`##`) e todo passo (`###`) que você quiser poder linkar
     diretamente (sumário lateral, ajuda contextual, link compartilhável)
     precisa de uma âncora `<a id="algo"></a>` **na linha imediatamente
     acima** do título — sem linha em branco entre as duas. O carregador
     funde as duas numa só e usa esse id como `#algo` na URL.
   - Só os `##` (nível 2) viram seção no sumário lateral; `###` (nível 3)
     é só um passo dentro da seção.
4. Prints: salve em `<slug-do-manual>/img/NN-descricao.jpg` (dois dígitos
   no início, pra manter a ordem) e referencie no Markdown como
   `![texto alternativo](img/NN-descricao.jpg)` — o carregador troca esse
   caminho pela URL pública (`/static/ajuda/<slug>/img/NN-descricao.jpg`)
   sozinho. Depois de cada imagem, uma linha em itálico (`*assim*`) vira a
   legenda.
5. Um aviso importante pode usar o formato:
   ```
   > [!WARNING]
   > - Primeiro ponto de atenção.
   > - Segundo ponto de atenção.
   ```
   Isso vira uma caixa amarela destacada — não é Markdown padrão, é uma
   convenção só deste projeto (ver `_converter_aviso` em `admin/ajuda.py`).
6. (Opcional) Ajuda contextual: se você quiser um link "Como funciona?"
   dentro de alguma tela do sistema, declare em `contextos:` no
   front-matter (`id`, `telas`, `secao` — tem que ser o id de um `##` já
   existente no manual, `rotulo`) e, no template Jinja daquela tela:
   ```jinja
   {% import 'admin/_ajuda_macros.html' as ajuda_macros with context %}
   ...
   {{ ajuda_macros.help_link('o-id-que-voce-escolheu') }}
   ```
7. Pronto — abra `/admin/ajuda` e o manual já aparece agrupado pelo
   `modulo` que você escolheu. Se não aparecer, veja o log do servidor:
   um manual com erro (módulo inválido, âncora de `contextos` inexistente,
   slug duplicado...) é ignorado silenciosamente na tela, mas sempre grava
   um aviso no log explicando o motivo.

## Módulos válidos

Mesma lista e ordem do menu lateral do admin — um manual com `modulo` fora
desta lista é rejeitado:

`primeiros-passos` (grupo extra, sem equivalente na sidebar — aparece no
topo da Central só quando algum manual o usa), `agenda`, `financeiro`,
`clientes`, `relatorios`, `servicos`, `produtos`, `profissionais`,
`divulgacao`, `configurar`.

## Testando localmente

Com o servidor rodando, edite o `manual.md` e recarregue a página — não
precisa reiniciar nada, o carregador detecta a mudança pelo mtime do
arquivo.
