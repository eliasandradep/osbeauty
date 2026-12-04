# Pacote: Central de Ajuda do Unitto

| Arquivo | Para que serve |
| --- | --- |
| `PROMPT_CLAUDE_CODE.md` | Prompt para colar no Claude Code: cria a Central de Ajuda, a ajuda contextual e publica o manual de Cashback. Usar uma vez. |
| `PROMPT_NOVO_MANUAL.md` | Prompt curto e recorrente para publicar cada manual novo. |
| `manuais/cashback-clientes/` | Manual de Cashback em Markdown + 12 prints anonimizados (nome do salão e do usuário cobertos). |
| `manuais/_modelo/` | Modelo para escrever os próximos manuais. |
| `prototipo/central-de-ajuda.html` | Protótipo navegável do resultado esperado (Central, página do manual e painel contextual na comanda). Abra direto no navegador. |

## Decisão de UX em uma frase
Os dois juntos: uma **Central de Ajuda** única (item "Ajuda" no rodapé da sidebar + "?" na topbar) para descobrir e consultar, e **links "Como funciona?" dentro de cada funcionalidade**. Esses links abrem a mesma seção do manual num painel lateral, sem tirar o usuário da tela. O conteúdo é um arquivo só por manual, e o mesmo texto alimenta os dois lugares.

## Passo a passo
1. Copie esta pasta para dentro do repositório do Unitto.
2. Abra o Claude Code na raiz do repositório e cole o bloco de `PROMPT_CLAUDE_CODE.md`.
3. Para cada manual novo: copie `manuais/_modelo/`, preencha e use `PROMPT_NOVO_MANUAL.md`.
