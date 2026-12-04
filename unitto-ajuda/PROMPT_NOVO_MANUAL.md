# Prompt recorrente — adicionar um novo manual

> Use depois que a Central de Ajuda já existir (ou seja, depois de PROMPT_CLAUDE_CODE.md). Prepare antes a pasta do manual: copie `_modelo/`, escreva o `manual.md` e coloque os prints em `img/`. Troque o que estiver entre `<...>`.

```text
Adicione um novo manual à Central de Ajuda do Unitto.

Material: <caminho>/<slug>/manual.md e <caminho>/<slug>/img/

1. Copie a pasta para o diretório de conteúdo da ajuda (o mesmo de content/ajuda/cashback-clientes) e confira se as imagens ficam acessíveis na URL pública.
2. Valide o front-matter com o carregador da ajuda: slug único, módulo válido, âncoras citadas em "contextos" existentes no Markdown. Corrija o que for preciso no arquivo e me diga o que mudou.
3. Para cada item em "contextos", ache o template da tela indicada em "telas" e coloque help_link("<id do contexto>") ao lado do elemento descrito em "perto_de". Mesmo padrão visual dos links de cashback já existentes. Não mude nenhuma regra de negócio.
4. Se os prints mostrarem nome do salão, nome de usuário ou dados de clientes reais, me avise antes de publicar.
5. Rode os testes da ajuda e abra /admin/ajuda/<slug> para conferir títulos, imagens, sumário e o painel contextual em cada tela.

Me devolva: a lista de arquivos alterados e os pontos de ajuda contextual que você inseriu (tela + elemento).
```
