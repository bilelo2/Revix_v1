# Fase 4/T4 — Portal do cliente via QR

## Decisões

- **Valores são exibidos** (subtotal, `desconto_aplicado`, `total`, `valor_unitario`
  de peças/serviços, orçamento). Continuam proibidos: CPF/CNPJ, dados de outras
  oficinas, usuários internos, auditoria, recebimentos/caixa/saldo/ISS,
  configuração fiscal e links de outros veículos/oficinas. `cliente_nome` também
  não é exibido (não é necessário para o portal).
- **Identidade da oficina**: o único seletor é o `tenant_id` gravado na linha do
  link. Parâmetros de query da URL pública são ignorados. O branding vem de
  `revix_platform.branding_publico()` — o mesmo contrato de
  `/api/tenant/branding`, sem dados fiscais.
- **Token**: `secrets.token_urlsafe(24)`; apenas SHA-256 em
  `portal_links.token_hash`, com índice dedicado e `hmac.compare_digest`. O
  texto claro aparece só na resposta de criação e no QR do adesivo. Nada é
  logado, auditado, idempotizado ou usado em URL de imagem.
- **Adesivo**: o PDF é gerado na criação e guardado como BLOB sensível em
  `portal_links.sticker_pdf`; a rota `/api/portal/links/{id}/sticker.pdf` exige
  `os.write` do tenant e nunca devolve o PDF de outra oficina. É um artefato
  com o segredo dentro da imagem do QR — não é um campo de token em texto.
- **Expiração**: veículo = 180 dias; OS = 30 dias após a **finalização**, medida
  pela coluna `finalizada_em` gravada por `services.py` na transição para
  `FINALIZADA` (nunca pela data de abertura). O vencimento é às 23:59:59 do
  trigésimo dia e é reavaliado no acesso. OS legada sem `finalizada_em` usa o
  instante da consulta como fallback. Revogação acontece na exclusão da OS
  (dentro da transação de `services.py`) e na regeneração do QR (nova linha +
  revogação da antiga na mesma transação; falha faz rollback).
- **Erros**: 404 (inexistente) e 410 (revogado/expirado) devolvem corpos
  byte-a-byte idênticos, em JSON ou HTML, sem oficina/placa/OS.
- **Conteúdo negociado**: `GET /v/{token}` devolve HTML SSR autocontido por
  padrão e JSON quando `Accept: application/json`. Não há segunda rota
  pública de domínio e o guard de rotas continua exigindo tenant em todo
  `/api/*` de domínio.
- **Fotos**: apenas `publico_no_portal=1`, transformadas em data URI JPEG
  redimensionado (≤900 px). Nenhuma URL de imagem carrega o token e nenhuma
  foto de outra oficina é resolvida.
- **Diagnóstico — mitigação aceita (BAIXO 6)**: decisão confirmada. O diagnóstico
  técnico é "liberado" somente após a aprovação do orçamento (status diferente
  de `ORÇAMENTO`), para não expor ao cliente um diagnóstico ainda não
  consolidado pela oficina. O defeito informado, a previsão e as observações
  aparecem sempre que preenchidos. Esta é uma mitigação explícita, aceita na
  revisão, e não uma falha de implementação.
- **Texto livre (BAIXO 7)**: a remoção de CPF/CNPJ em campos livres usa regex
  ampliada (pontos, espaços, hífens, barras e dígitos puros) como **defesa em
  profundidade**; a barreira principal continua sendo a lista branca de campos
  — nenhum documento do cliente é lido do banco para a página pública.
- **Rate limit (MÉDIO 3)**: 30 requisições/token/minuto e 120/IP/minuto em
  SQLite compartilhado (`portal_rate_limits`), com `UPDATE` atômico sob
  `BEGIN IMMEDIATE`. Não há multiplicação de limite por worker e os contadores
  não são locais por processo. Retorno 429 com `Retry-After: 60`.
- **Origem do QR (MÉDIO 4)**: `BG_PORTAL_PUBLIC_URL` é obrigatório em produção e
  validado como origem http(s), sem query/fragmento. A origem **nunca** vem do
  header `Host`. Apenas em dev, `BG_PORTAL_DEV_ALLOW_HOST=1` +
  `BG_PORTAL_ALLOWED_HOSTS` autorizam o fallback. Host envenenado não altera o
  QR nem a URL devolvida na criação.
- **Logs de acesso (ALTO 2)**: `redactar_caminho()` converte tokens em
  `/v/hash:<12 chars do SHA-256>`; o filtro é instalado em `uvicorn.access` e
  `revix.access`, e o middleware próprio registra apenas o caminho já
  redacionado. Exigência operacional: proxy/load balancer também precisa
  desativar ou redacionar access logs de `/v/*` (documentado no README).
- **Frontend (MÉDIO 5)**: `App.tsx` contém apenas a decisão de rota. Tanto
  `AppAutenticado` quanto `PublicPortal` são carregados via `React.lazy`, em
  chunks separados. O chunk público não contém `api.ts`, sessão,
  `Authorization` nem chamadas de login; o bundle autenticado não é baixado em
  `/v/`.

## Migração

`004_portal_links` (`backend/migrations/portal.py`) faz backup dos dois bancos e
cria `portal_links` + índices e `portal_rate_limits`. Também acrescenta
`previsao`, `observacoes` e `finalizada_em` em `ordens_servico`. É idempotente
por marcador em `bg_migrations`.

## Arquivos tocados

- backend: `portal.py`, `migrations/portal.py`, `main.py`,
  `legacy/database/models.py`, `legacy/database/services.py`, `requirements.txt`
- testes: `backend/tests/test_portal.py`, `frontend/src/__tests__/portal.test.tsx`,
  pré-carregamento do chunk lazy em `smoke.test.tsx`/`auth-errors.test.tsx`
- frontend: `src/pages/PublicPortal.tsx`, `src/App.tsx`, `src/AppAutenticado.tsx`

## Correções da revisão (ALTO 1/2, MÉDIO 3/4/5, BAIXO 6/7/8)

- `finalizada_em` substitui `data` no cálculo dos 30 dias; fronteiras 29/31 dias
  e 179/180 dias testadas pela API.
- Logs de acesso redacionados, inclusive em `uvicorn.access`; teste com
  `assertLogs` e filtro direto.
- Rate limit em SQLite com teste concorrente de 4 threads.
- Host poisoning e ausência de `BG_PORTAL_PUBLIC_URL` testados.
- Composição dos chunks verificada no build (ver saída abaixo).

## Correção final (ALTO reabertura / BAIXO 503 e documentação)

- `expirar_os_sql()` agora usa `expira_em < :expira` (estende o prazo) e aceita
  `forcar=True` quando `anterior != 'FINALIZADA'`. `resolver()` reavalia a OS
  **antes** de consultar `expira_em` gravado; reabrir limpa a expiração e
  re-finalizar renova para `agora + 30 dias` às 23:59:59. Teste via API:
  finalizar → antecipar expiração → reabrir → re-finalizar → 200.
- A origem do QR é validada **antes** de `criar_link()`. Sem
  `BG_PORTAL_PUBLIC_URL` a rota devolve `HTTPException(503)` com mensagem clara,
  sem criar linha órfana (teste compara a contagem de links antes/depois).
- `npm test` também foi anexado abaixo.

## Saída dos comandos (anexada na correção)

```text
$ python -m unittest discover -s backend/tests -v
Ran 124 tests in 40.621s
OK
LASTEXITCODE=0

$ npm test
✓ src/__tests__/api.test.ts (8 tests)
✓ src/__tests__/portal.test.tsx (2 tests)
✓ src/__tests__/branding.test.tsx (3 tests)
✓ src/__tests__/smoke.test.tsx (1 test)
✓ src/__tests__/auth-errors.test.tsx (4 tests)
Test Files  5 passed (5)
     Tests  18 passed (18)
  Duration  6.86s
LASTEXITCODE=0

$ npm run build
✓ 2399 modules transformed
dist/assets/PublicPortal-BPY925Ps.js   6.84 kB │ gzip:  2.35 kB
dist/assets/index-C8iOoT4n.js        144.08 kB │ gzip: 46.51 kB
dist/assets/AppAutenticado-BvnqiPeo.js 455.55 kB │ gzip: 128.22 kB
✓ built in 12.59s
LASTEXITCODE=0
```
