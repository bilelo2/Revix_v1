# Estoque, prejuízo automático, exclusão de movimentação e valores com vírgula

Data: 2026-12-22. Estado: aguardando aprovação do usuário.

## Intenção

O dono da oficina (único usuário atual) quer: (1) ver o prejuízo calculado sozinho no
Financeiro; (2) poder excluir uma movimentação lançada por engano; (3) controlar o estoque
de peças e insumos, com entrada por nota fiscal e relatórios; (4) digitar valores em reais com
vírgula (ex.: 10,21) em qualquer campo de valor, principalmente nas peças da O.S.

## Metas

- Prejuízo do mês e do acumulado aparece destacado, sem o usuário calcular.
- Excluir movimentação de caixa com confirmação; some das somas e relatórios; fica na auditoria.
- Estoque disponível no menu para **todos os perfis**, em web e app Android.
- Itens com preço de compra e de venda; entradas (nota fiscal ou avulsa), saídas e ajustes.
- Relatórios: posição do estoque, movimentos por período, abaixo do mínimo, notas fiscais.
- Formato de exibição R$ 1.234,56 (o atual do sistema) em todo lugar; entrada aceita
  "10,21", "1.234,56" e "10.21".

## Não metas (nesta etapa)

- Baixa automática do estoque ao lançar peças na O.S. (as peças da O.S. continuam texto livre).
- Lançamento automático da nota fiscal como saída no caixa.
- Leitura de XML de NF-e, código de barras, multi-depósito, custo médio/FIFO.
- Excluir fisicamente dados: tudo que sai é marcado como excluído.

## Anti-metas

- Mecânico ver preços de compra/venda (hoje ele nunca vê valores; continua assim).
- Saldo de estoque negativo, ou saldo divergente do histórico de movimentos.
- Valor digitado com vírgula virar centavos errados (10,21 virar 1021 ou 10,2).

## Abordagens consideradas

1. **Estoque como tabelas novas, saldo calculado do histórico de movimentos** (escolhida).
   Mais simples de auditar e de corrigir; saldo nunca diverge. Custo: soma na leitura, irrelevante
   no volume de uma oficina.
2. Saldo gravado no item e atualizado a cada movimento. Leitura mais rápida, mas risco de
   divergir em falhas e concorrência.
3. Ligar o estoque às peças da O.S. já agora. Mais completo, porém muda a O.S. (hoje texto
   livre) e o orçamento; fica para uma segunda etapa.

Aprovação do usuário sobre a abordagem: pendente (proposta feita na conversa; ele não objetou
ao desenho, só pediu a entrada com vírgula).

## Desenho

### Financeiro

- `livro_caixa` ganha `excluida` (0/1). Todas as leituras e somas filtram `excluida=0`.
- `DELETE /api/finance/entries/{id}`: exige `finance.write`; marca excluída, registra evento
  `caixa_excluido` com o id; 404 se não existe ou já excluída. Recebimentos de O.S. **não** são
  excluíveis aqui (têm regras próprias).
- Web: botão "Excluir" em cada linha da tabela de movimentação, com confirmação. App: opção
  equivalente na tela de financeiro.
- Prejuízo: o cartão "Resultado do mês" e "Saldo do caixa" passam a mostrar, quando o valor é
  negativo, rótulo "Prejuízo do mês" / "Prejuízo acumulado", o valor em módulo e cor vermelha;
  positivo mantém "Resultado". Cálculo continua no que já existe (recebido + entradas − saídas).

### Valores com vírgula

- Web: componente único `MoneyInput` (texto, `inputMode="decimal"`), que interpreta "10,21",
  "1.234,56" e "10.21" e entrega número com 2 casas; exibe com vírgula. Substitui `type="number"`
  de valores em: peças e serviços da O.S., desconto, recebimento, lançamento de caixa, agenda de
  contas, impostos e todos os campos de preço do estoque. Quantidades continuam numéricas.
- App: já aceita vírgula (`Formatos.numero`); os campos novos do estoque usam o mesmo.
- Backend continua recebendo número decimal em JSON; arredondamento em centavos como hoje.

### Estoque

Tabelas (por oficina, `TenantMixin`):
- `estoque_itens`: id, codigo (único por oficina), nome, unidade (un, L, kg, m, cx), preco_compra
  e preco_venda (centavos, inteiros), minimo (decimal), ativo, versao.
- `estoque_notas`: id, fornecedor, numero, serie, data_emissao, data_entrada, valor_total
  (centavos), observacao, excluida. Único (oficina, fornecedor, numero, serie) para evitar
  nota duplicada.
- `estoque_movimentos`: id, item_id, tipo (ENTRADA, SAIDA, AJUSTE), quantidade (decimal com
  sinal), preco_unitario (centavos), data, nota_id (opcional), motivo, usuario_id, excluido.
- Saldo do item = soma das quantidades dos movimentos não excluídos.

Regras:
- Entrada por nota: cabeçalho + itens (item, quantidade, preço de compra). Soma dos itens deve
  fechar com o valor total da nota. Ao entrar, o preço de compra do item é atualizado para o da
  nota; o preço de venda só muda se o usuário informar.
- Saída: não pode passar do saldo; motivo obrigatório (uso na O.S. com número opcional, venda
  balcão, perda, outro).
- Ajuste: quantidade final contada; gera movimento com a diferença e motivo obrigatório.
- Excluir nota: só se nenhuma saída posterior consumir o saldo que ela gerou; marca excluída e
  seus movimentos viram excluídos.
- Sem item hard-delete: item vira inativo.

Permissões:
- Novas: `estoque.read` e `estoque.move` para **todos** os perfis; `estoque.precos` (ver preços,
  cadastrar item, lançar nota, relatórios com valores, excluir nota) para administrador, gerente,
  financeiro e atendimento. Mecânico: lista itens e saldos e registra saída/ajuste, sem preços
  (campos de preço não vão na resposta da API para ele, como já é feito com a O.S.).
- Menu "inicio" inclui Estoque para todos; chave de menu `estoque`.

API (prefixo `/api/estoque`): `GET /itens`, `POST /itens`, `PUT /itens/{id}`,
`POST /movimentos` (saída/ajuste), `POST /notas`, `GET /notas`, `DELETE /notas/{id}`,
`GET /relatorios/posicao`, `/relatorios/movimentos?de=&ate=&item=`,
`/relatorios/abaixo-minimo`, `/relatorios/notas?de=&ate=&fornecedor=`. Relatórios com
exportação CSV no cliente, como o resto do sistema.

Telas web: página "Estoque" com abas Itens, Movimentar, Notas fiscais, Relatórios. App Android:
Estoque com lista de itens e saldos, registrar saída/ajuste e entrada de nota (campos
equivalentes, seguindo o padrão das telas do Financeiro). Relatórios no app: posição e
abaixo do mínimo; os demais ficam no site.

## Testes e verificação

Backend (pytest, mesmo padrão dos testes existentes): saldo pelo histórico; saída acima do saldo
recusada; nota duplicada recusada; soma da nota; excluir nota com saída posterior recusado;
isolamento entre oficinas; mecânico sem preços; exclusão de caixa some das somas e gera evento.
Web: vitest para `MoneyInput` (10,21 → 10.21; 1.234,56 → 1234.56; 10.21 → 10.21; lixo → vazio) e
prejuízo. Verificação manual no navegador e no emulador antes de publicar.

## Deixado para quem constrói

Layout exato das telas, textos de rótulos, unidades extras. Cada decisão de implementação
fora do acima segue os padrões do código existente.
