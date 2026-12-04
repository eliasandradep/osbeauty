# Prompt para o Claude Code — Central de Ajuda do Unitto + manual de Cashback

> Como usar: copie a pasta `unitto-ajuda/` para a raiz do repositório do Unitto (ou para um lugar que o Claude Code consiga ler), abra o Claude Code no repositório e cole o bloco abaixo. O protótipo visual está em `prototipo/central-de-ajuda.html`. Abra no navegador antes, para ver o resultado esperado.

---

```text
Quero adicionar ao painel admin do Unitto uma Central de Ajuda com manuais passo a passo, e publicar o primeiro manual: "Cashback de Clientes". Outros manuais virão aos poucos, então a solução precisa permitir adicionar manual novo SEM mexer em código: só soltar uma pasta com um Markdown e as imagens.

O material está em ./unitto-ajuda/ (ajuste o caminho se eu tiver colocado em outro lugar):
- unitto-ajuda/manuais/cashback-clientes/manual.md  -> manual pronto (front-matter YAML + Markdown)
- unitto-ajuda/manuais/cashback-clientes/img/       -> 12 prints já anonimizados
- unitto-ajuda/manuais/_modelo/manual.md             -> modelo para os próximos manuais
- unitto-ajuda/prototipo/central-de-ajuda.html      -> protótipo visual do resultado esperado (referência de layout, não copie o código dele)

## 0. Antes de codar: entenda o projeto
Descubra a stack (o painel é renderizado no servidor, com rotas em /admin/..., CSS em /static/css/admin.css e templates com classes como .admin-topbar, .snav-group, .snav-sub e .sidebar__footer). Ache:
- onde ficam as rotas/views do admin e o template base (sidebar + topbar);
- como os arquivos estáticos são servidos;
- se já existe alguma biblioteca de Markdown e de YAML nas dependências (prefira as que já existem);
- os templates das telas de comanda (/admin/financeiro/comandas/nova e /admin/financeiro/comandas/<id>) e de cliente (/admin/clientes/<id>).
Me mostre um plano curto, com os arquivos que vai criar ou alterar, antes de implementar.

## 1. Conteúdo como dados (fonte única)
- Mova unitto-ajuda/manuais/ para um diretório de conteúdo do projeto (sugestão: <app>/content/ajuda/<slug>/manual.md + img/). As imagens precisam ser servidas como estáticos, por exemplo em /static/ajuda/<slug>/img/... (copiando no build ou servindo a pasta direto, como for mais natural na stack).
- Crie um carregador que:
  - lê todas as pastas de manuais (ignorando as que começam com "_", como _modelo);
  - interpreta o front-matter (slug, titulo, modulo, modulo_nome, ordem, resumo, palavras_chave, publico, versao, atualizado_em, contextos);
  - renderiza o Markdown para HTML, aceitando HTML embutido (as âncoras <a id="..."></a>), imagens, tabelas, citações e o bloco "> [!WARNING]" (exibir como um aviso amarelo/laranja);
  - reescreve os caminhos relativos img/... para a URL pública da imagem;
  - gera a lista de seções (h2) para o sumário lateral;
  - guarda o resultado em cache em memória e recarrega quando o arquivo muda, pelo menos em desenvolvimento;
  - valida: slug único, módulo conhecido, seção citada em "contextos" precisa existir como âncora. Se algo estiver errado, registre um aviso no log, mas não derrube o app.

## 2. Central de Ajuda (lugar único, para descobrir e consultar)
- Rota GET /admin/ajuda: página no layout padrão do admin (topbar com o título "Ajuda"). Mostra:
  - um campo de busca no topo (filtro no navegador por título, resumo e palavras-chave, sem acento e sem diferenciar maiúsculas);
  - os manuais agrupados por módulo, na MESMA ordem e com os mesmos nomes do menu lateral (Agenda, Financeiro, Clientes, Relatórios, Serviços, Produtos, Profissionais, Divulgação, Configurar), com um grupo opcional "Primeiros passos" no topo; módulo sem manual não aparece;
  - um card por manual, com título, resumo, módulo e "Atualizado em dd/mm/aaaa".
- Rota GET /admin/ajuda/<slug>: página do manual, com:
  - trilha "Ajuda › Financeiro › Cashback de Clientes";
  - sumário lateral fixo (desktop) com as seções h2 e destaque da seção visível; no celular, o sumário vira um <details> no topo;
  - imagens com largura máxima de 100%, borda e sombra suaves, clicáveis para abrir em tamanho real (lightbox simples ou nova aba);
  - links de âncora nos títulos dos passos (#passo-4), para poder compartilhar um passo específico;
  - no rodapé: "Este manual ajudou? Sim / Não" (por enquanto só registra no log ou numa tabela simples, se já houver um padrão de eventos; se não houver, deixe um TODO);
  - 404 amigável para slug inexistente.
- Use os tokens visuais que já estão em admin.css (--sidebar-bg #1B2D6E, --accent #17C3D8, --card-bg, --border, --radius, --shadow, fonte Inter). Nada de CSS novo fora do padrão: reaproveite as classes de card que já existem.

## 3. Pontos de entrada na navegação
- Sidebar: adicione "Ajuda" no RODAPÉ da sidebar (.sidebar__footer), acima de "Planos →" e "Sair", com um ícone de interrogação no mesmo estilo dos outros (stroke 2, 24x24). Não crie um grupo novo no meio do menu de operação. Ajuda é apoio, não fluxo de trabalho. Funciona com a sidebar recolhida (tooltip "Ajuda", igual aos outros itens com data-tooltip).
- Topbar: um botão-ícone "?" em .admin-topbar, à esquerda do nome do usuário, com title/aria-label "Ajuda". Ele abre o painel lateral de ajuda (item 4) com os manuais relacionados à tela atual, ou leva a /admin/ajuda se não houver nenhum.
- Destaque "Novo": quando houver manual com atualizado_em nos últimos 14 dias, mostre um pontinho na cor --accent no item "Ajuda" da sidebar até o usuário abrir a Central (guarde a última visita em localStorage).

## 4. Ajuda contextual (dentro da própria funcionalidade)
Objetivo: o usuário tira a dúvida sem sair da tela e SEM perder o que está preenchendo (a tela de comanda tem formulário não salvo).
- Crie um componente reutilizável de "link de ajuda", chamado no template como help_link("comanda-gerar-cashback") (macro, include ou helper, conforme a stack). Ele procura o contexto pelo id nos front-matters e desenha um link discreto "ⓘ Como funciona o cashback?", em fonte pequena, cor --accent-dark, sem tirar o foco do campo.
- Ao clicar, abre um PAINEL LATERAL (drawer à direita, ~480px no desktop e tela cheia no celular). O painel carrega só a seção indicada (secao: gerar|aplicar|onde-ver), via um endpoint leve como GET /admin/ajuda/<slug>/secao/<ancora> que devolve o HTML parcial. Tem botão "Abrir manual completo" (vai para /admin/ajuda/<slug>#<ancora>, em nova aba) e fecha com Esc, clique fora ou no X. Foco preso dentro do painel enquanto aberto, role="dialog", aria-modal. NÃO navegue para fora da página.
- Insira os 3 contextos do manual de cashback (veja o front-matter "contextos"):
  1. comanda-gerar-cashback: ao lado do label do checkbox #cashbackGerarChk ("Gerar cashback pra cliente nesta comanda"), nas telas de nova comanda e de edição;
  2. comanda-aplicar-cashback: dentro do quadro verde "Cashback disponível", perto do checkbox "Aplicar cashback" (só aparece quando o quadro aparece);
  3. cliente-resumo-cashback: na linha "Cashback disponível" do bloco "Resumo do Cliente" no cadastro da cliente (um ícone ⓘ pequeno ao lado do rótulo basta).
- O botão "?" da topbar usa o mesmo painel: lista os manuais que têm algum contexto com a rota atual (casando /admin/financeiro/comandas/<id> com /admin/financeiro/comandas/132, por exemplo).

## 5. Qualidade
- Acessibilidade: contraste AA, foco visível, alt das imagens vindo do Markdown, navegação por teclado no painel e no sumário.
- Responsivo: teste em 375px e em 1366px.
- Testes automatizados no padrão do projeto, cobrindo: carregador (front-matter válido e inválido, slug duplicado, âncora inexistente), GET /admin/ajuda (200, lista o manual), GET /admin/ajuda/cashback-clientes (200, contém "Observações importantes"), slug inexistente (404), endpoint de seção (200 e HTML só da seção) e exigência de login (as páginas de ajuda seguem a mesma autenticação do /admin).
- Não altere nenhuma regra de negócio de comanda, cliente ou cashback nesta tarefa. Só leitura de conteúdo e inclusão dos links.

## 6. Documente para os próximos manuais
Crie <app>/content/ajuda/README.md explicando: copiar _modelo/, preencher o front-matter, nomear prints como NN-descricao.jpg em img/, usar <a id="..."></a> antes de cada h2 e h3 que vá receber link, e (opcional) declarar "contextos" + chamar help_link("<id>") no template da tela. Inclua a lista de módulos válidos.

## Critérios de aceite
- [ ] "Ajuda" aparece no rodapé da sidebar (aberta e recolhida) e o "?" aparece na topbar em todas as telas do admin.
- [ ] /admin/ajuda lista "Cashback de Clientes" em Financeiro; a busca por "credito" (sem acento) encontra o manual.
- [ ] /admin/ajuda/cashback-clientes mostra as 4 seções, os 12 prints e o aviso com as 3 observações; o sumário destaca a seção visível.
- [ ] Na tela de comanda, "Como funciona o cashback?" abre o painel com a seção "Como gerar cashback" sem recarregar a página e sem perder o que foi digitado no formulário.
- [ ] No cadastro da cliente, o ⓘ de "Cashback disponível" abre a seção "Onde ver o cashback".
- [ ] Copiar _modelo/ para uma pasta nova com slug "teste-ajuda" faz o manual aparecer na Central sem nenhuma mudança de código (depois apague a pasta de teste).
- [ ] Testes passando.

Ao terminar, me mostre um resumo do que mudou, os arquivos criados ou alterados e como rodar localmente para eu conferir.
```

---

## Achados durante a documentação (fora do escopo, tratar em tarefa separada)

1. **Dívida da cliente ignora o cashback aplicado.** Uma comanda de R$ 100,00 fechada sem pagamento e com R$ 5,00 de cashback aplicado mostra saldo de R$ 95,00, mas "Dívida transferida ao cliente: R$ 100,00", e soma R$ 100,00 ao saldo devedor do cadastro. Em Contas a Receber, a conta da mesma comanda sai certa (R$ 95,00).
2. **O aviso amarelo "Ao fechar, R$ X serão lançados como dívida" não recalcula** quando "Aplicar cashback" é marcado.
3. **Excluir uma comanda não exclui a Conta a Receber gerada por ela.** A conta fica órfã e pendente, e precisa ser excluída à mão.
