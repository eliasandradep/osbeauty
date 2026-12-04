---
slug: nome-da-funcionalidade        # kebab-case, único; vira a URL /admin/ajuda/<slug>
titulo: Nome da Funcionalidade
modulo: financeiro                  # agenda | financeiro | clientes | relatorios | servicos | produtos | profissionais | divulgacao | configurar | primeiros-passos
modulo_nome: Financeiro
ordem: 20                           # ordem dentro do módulo na Central de Ajuda
resumo: Uma frase dizendo o que a funcionalidade resolve para o usuário.
palavras_chave: [palavra1, palavra2, sinônimo]
publico: [admin, recepcao, profissional]
versao: 1
atualizado_em: AAAA-MM-DD

contextos:                          # opcional: links "Como funciona?" dentro das telas
  - id: identificador-unico
    telas: ["/admin/rota/da/tela"]
    perto_de: "seletor CSS ou descrição do elemento"
    secao: secao-1                  # precisa ser o id de um <a id="..."></a> que exista abaixo
    rotulo: "Como funciona?"
---

# Nome da Funcionalidade

Parágrafo de introdução: o que é, quando usar, regras principais (prazos, limites).

<a id="secao-1"></a>
## Primeira tarefa (ex.: Como configurar)

<a id="passo-1"></a>
### 1. Título do passo no imperativo

O que fazer, citando menus e botões em **negrito**.

![Descrição do que aparece na tela](img/01-nome-do-print.jpg)

*Legenda: o que o usuário deve notar no print.*

<a id="observacoes"></a>
## Observações importantes

> [!WARNING]
> - Regra ou limite que o usuário precisa saber.
