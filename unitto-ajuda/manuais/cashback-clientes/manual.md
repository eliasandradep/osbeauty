---
slug: cashback-clientes
titulo: Cashback de Clientes
modulo: financeiro            # agrupa na Central de Ajuda (mesma taxonomia do menu lateral)
modulo_nome: Financeiro
ordem: 10
resumo: Gere um crédito em % para a cliente ao fechar uma comanda e aplique esse saldo como desconto numa comanda futura.
palavras_chave: [cashback, crédito, desconto, fidelidade, comanda, resgate, bônus]
publico: [admin, recepcao]
versao: 1
atualizado_em: 2026-12-03

# Pontos de ajuda contextual: onde o link "Como funciona?" aparece dentro do sistema
# e para qual seção deste manual ele leva.
contextos:
  - id: comanda-gerar-cashback
    telas: ["/admin/financeiro/comandas/nova", "/admin/financeiro/comandas/<id>"]
    perto_de: "checkbox #cashbackGerarChk (Gerar cashback pra cliente nesta comanda)"
    secao: gerar
    rotulo: "Como funciona o cashback?"
  - id: comanda-aplicar-cashback
    telas: ["/admin/financeiro/comandas/<id>"]
    perto_de: "quadro verde 'Cashback disponível' com o checkbox 'Aplicar cashback'"
    secao: aplicar
    rotulo: "Como funciona?"
  - id: cliente-resumo-cashback
    telas: ["/admin/clientes/<id>"]
    perto_de: "linha 'Cashback disponível' no bloco 'Resumo do Cliente'"
    secao: onde-ver
    rotulo: "O que é isso?"
---

# Cashback de Clientes

O cashback é um crédito em porcentagem que a cliente ganha ao fechar uma comanda. Você marca **Gerar cashback**, informa o percentual e o sistema calcula o valor em reais sobre o total da comanda.

O crédito vale por **30 dias corridos** a partir da data da comanda que o gerou. Nesse prazo, ele pode ser aplicado como desconto numa comanda futura da mesma cliente — sempre o total disponível, de uma vez.

O saldo e o histórico aparecem na própria comanda (quadro **Resumo**) e no cadastro da cliente (**Resumo do Cliente** e seção **Comandas**).

> Os prints usam uma cliente de teste ("Cliente Demonstração Cashback"), com comandas de R$ 100,00 e cashback de 5%.

<a id="gerar"></a>
## Como gerar cashback para uma cliente

<a id="passo-1"></a>
### 1. Abra a lista de comandas

No menu lateral, clique em **Financeiro > Comandas**. Use o filtro **Cliente** e clique em **Buscar** para encontrar as comandas dela.

![Listagem de comandas filtrada pela cliente](img/01-listagem-comandas.jpg)

*A listagem filtrada mostra a comanda #110, ainda Aberta, com total de R$ 100,00.*

<a id="passo-2"></a>
### 2. Abra a comanda

Clique no lápis (**Editar**) da comanda. Se a cliente ainda não tiver comanda, use **+ Criar > Nova Venda / Comanda**.

![Tela de edição da comanda, sem cashback marcado](img/02-comanda-aberta.jpg)

*O checkbox "Gerar cashback pra cliente nesta comanda" fica logo abaixo do campo Desconto (R$).*

<a id="passo-3"></a>
### 3. Marque "Gerar cashback"

Marque **Gerar cashback pra cliente nesta comanda**. Aparece o campo **Percentual de cashback (%)**.

![Checkbox marcado e campo de percentual visível](img/03-marcar-gerar-cashback.jpg)

*Abaixo do campo aparece o aviso "Válido por 30 dias corridos a partir da data desta comanda".*

<a id="passo-4"></a>
### 4. Informe o percentual e feche a comanda

Digite o percentual (por exemplo, `5,00`). Mude o **Status** para **Fechada** e clique em **Salvar comanda**.

![Comanda salva como Fechada](img/04-comanda-fechada.jpg)

*Aparece a mensagem "Comanda atualizada." e o status passa a Fechada.*

<a id="passo-5"></a>
### 5. Confira o cashback gerado

Na mesma tela, veja o quadro **Resumo**, à direita. Abaixo do saldo aparece a linha verde com o cashback gerado.

![Quadro Resumo com o cashback gerado](img/05-resumo-cashback-gerado.png)

*"Cashback gerado pra cliente: 5,00% (R$ 5,00) — válido até 02/01/2027": 30 dias após a comanda de 03/12/2026.*

<a id="onde-ver"></a>
## Onde ver o cashback da cliente

<a id="passo-6"></a>
### 6. Resumo do Cliente

Em **Clientes > Listagem**, abra o cadastro da cliente. No bloco **Resumo do Cliente**, à direita, procure a linha **Cashback disponível**.

![Resumo do Cliente com Cashback disponível](img/06-cliente-resumo.jpg)

*"Cashback disponível: 5,00%" e, logo abaixo, "Gerado (não vencido): R$ 5,00".*

<a id="passo-7"></a>
### 7. Seção Comandas do cadastro

Ainda no cadastro, clique em **Comandas** para expandir a seção. Cada comanda que gerou cashback tem uma linha verde embaixo dela.

![Seção Comandas com a linha verde de cashback gerado](img/07-cliente-comandas-gerou.jpg)

*A comanda #110 traz "+ Gerou 5,00% de cashback (R$ 5,00, válido até 02/01/2027)".*

<a id="aplicar"></a>
## Como aplicar (resgatar) o cashback acumulado

<a id="passo-8"></a>
### 8. Crie uma nova comanda para a mesma cliente

Em **Financeiro > Comandas**, clique em **+ Nova Comanda**. Selecione a cliente em **Cadastro do cliente**, insira o serviço e salve com o Status **Aberta**.

![Nova comanda criada, ainda Aberta](img/08-nova-comanda.jpg)

*A comanda #111 foi criada com um serviço de R$ 100,00, ainda sem cashback aplicado.*

<a id="passo-9"></a>
### 9. Marque "Aplicar cashback"

Role até o quadro verde **Cashback disponível** — ele só aparece quando a cliente tem saldo válido. Marque **Aplicar cashback**.

![Aplicar cashback marcado e linha Cashback aplicado no Resumo](img/09-aplicar-cashback.jpg)

*O Resumo ganha a linha "Cashback aplicado: R$ 5,00" e o saldo cai de R$ 100,00 para R$ 95,00.*

<a id="passo-10"></a>
### 10. Feche a comanda

Mude o **Status** para **Fechada** e clique em **Salvar comanda**.

![Comanda fechada com o cashback aplicado](img/10-comanda-fechada-com-cashback.jpg)

*A comanda #111 fica Fechada, com "Cashback aplicado: R$ 5,00" e saldo final de R$ 95,00.*

<a id="passo-11"></a>
### 11. Confira que o saldo de cashback zerou

Volte ao cadastro da cliente. A linha **Cashback disponível** some do Resumo do Cliente, e a comanda que usou o crédito ganha uma linha laranja na seção **Comandas**.

![Resumo do Cliente sem a linha de cashback](img/11-cliente-resumo-zerado.jpg)

*O Resumo do Cliente não exibe mais "Cashback disponível": o saldo foi todo usado.*

![Seção Comandas com a linha laranja de cashback usado](img/12-cliente-comandas-usou.jpg)

*A comanda #111 traz "− Usou 5,00% de cashback acumulado (R$ 5,00 de desconto)".*

<a id="observacoes"></a>
## Observações importantes

> [!WARNING]
> - O cashback vence 30 dias corridos após a data da comanda que o gerou — passado esse prazo, ele some sozinho do saldo disponível.
> - Aplicar cashback é tudo ou nada: usa o total disponível na hora, não dá pra usar só uma parte.
> - Se a comanda que gerou ou que usou o cashback for excluída, o cashback é desfeito automaticamente (devolvido ou removido).
