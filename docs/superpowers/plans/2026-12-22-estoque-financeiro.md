# Estoque, prejuízo, exclusão de caixa e valores com vírgula — plano

> Execução nativa (uma sessão), tarefa por tarefa, teste antes do código.

**Goal:** implementar o desenho aprovado em `docs/superpowers/specs/2026-12-22-estoque-financeiro-design.md`.

**Architecture:** tabelas novas (`estoque_itens`, `estoque_notas`, `estoque_movimentos`) registradas como
modelos de tenant; saldo calculado do histórico; `livro_caixa.excluida` adicionada por ALTER idempotente.
Serviços em `backend/legacy/database/estoque.py`; rotas em `backend/main.py`.

**Tech Stack:** FastAPI/SQLAlchemy (SQLite), React/TS/vitest, Android Compose/Retrofit/Hilt.

**Spec:** `docs/superpowers/specs/2026-12-22-estoque-financeiro-design.md`

## Global Constraints
- Valores em centavos inteiros no banco do estoque; API em reais (número) com 2 casas.
- Exibição R$ 1.234,56; entrada aceita `10,21`, `1.234,56`, `10.21`.
- Mecânico nunca recebe preços de compra/venda nem valor de nota.
- Nada é apagado fisicamente; exclusões são marcas + evento de auditoria.
- Só publicar na `main` com confirmação do usuário.

## Review Focus
- Vírgula: `10,21` não vira 1021 nem 10,2; `1.234,56` não vira 1,23456.
- Saída acima do saldo; saldo com decimais (0,1+0,2) sem erro de ponto flutuante.
- Nota duplicada (mesmo fornecedor/número/série) e nota cujo total não fecha.
- Excluir nota após saídas que consumiram o saldo dela.
- Oficina A nunca enxerga item/nota/movimento da B.

### Task 1: Financeiro no backend
Files: `models.py` (coluna `excluida` + ALTER), `services.py`, `main.py`, `tests/test_financeiro_estoque.py`.
- Testes: excluir some de `/finance/entries` e do `summary`; evento `caixa_excluido`; 404 repetido; 403 para atendimento/mecânico; outra oficina 404.
- `listar_livro_caixa` e `calcular_totais_financeiros` filtram `excluida=0`; `excluir_lancamento_caixa(tenant_id, id, token)`; `DELETE /api/finance/entries/{id}` (`finance.write`).

### Task 2: Estoque no backend
Files: `models.py`, `estoque.py` (novo), `main.py`, `store.py` (permissões), `backup_manager.py`, `tests/test_estoque.py`.
- Permissões `estoque.read`/`estoque.move` (todos), `estoque.precos` (admin, gerente, financeiro, atendimento); menu `estoque`.
- Serviços: `listar_itens`, `salvar_item`, `registrar_nota`, `listar_notas`, `excluir_nota`, `movimentar` (SAIDA/AJUSTE), relatórios `posicao`, `movimentos`, `abaixo_minimo`, `notas`.
- Rotas `/api/estoque/...`; resposta do mecânico sem campos de preço.
- Testes cobrindo o Review Focus e o isolamento.

### Task 3: Campo de valor com vírgula (web)
Files: `frontend/src/money.ts` (`parseMoney`, `formatMoneyInput`), `components/MoneyInput.tsx`, `money.test.ts`; aplicar em `OrderModal`, `Finance`, `FinanceAgenda`, `FinanceIntegrations`.

### Task 4: Financeiro e Estoque (web)
Files: `pages/Finance.tsx` (prejuízo, botão Excluir), `pages/Estoque.tsx` (abas Itens, Movimentar, Notas, Relatórios com CSV), `AppAutenticado.tsx`, `components/Shell.tsx`, `api.ts`, `types.ts`.

### Task 5: App Android
Files: `OfficeApi.kt`, `OfficeModels.kt`, `Finance.kt` (prejuízo, excluir), `Estoque.kt` (lista, saída/ajuste, nota), navegação e menus; mecânico sem preços.

### Task 6: Verificação
pytest completo, tsc, vitest, build Android; teste no navegador e emulador; commit; pedir confirmação para publicar.
