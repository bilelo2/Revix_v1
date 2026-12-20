# Revix — Migração definitiva de SQLite para Supabase PostgreSQL

Data: 2026-12-20 · Status: aguardando aprovação · Base de código: `origin/main` @ `23bcd7f`

## 1. Intenção

O Revix vai a produção como sistema multi-oficina. Web (React/Vercel) e Android (Kotlin) usam o mesmo backend FastAPI (Railway). Hoje o backend roda 100% em SQLite, em dois arquivos (`oficina.db`, `usuarios.db`) e com fotos em disco local. Isso impede escalar, não dá backup externo e deixa o isolamento entre oficinas só no código da aplicação.

Esta migração move **todos** os dados para um único banco Supabase PostgreSQL, com isolamento por oficina garantido também no próprio banco (RLS), e as fotos/PDFs para o Supabase Storage. Os dados existentes são preservados.

Contexto do usuário (decidido por ele):
- Só ele usa o sistema hoje. Há dados reais no Railway que **devem ser preservados**.
- Migração **definitiva com parada**. Sem período de dois bancos em paralelo.
- Abordagem **A: somente PostgreSQL** (sem adaptador de dois dialetos).
- **Plano grátis** no Supabase. Railway já está **contratado** (plano pago).

## 2. Objetivos, não-objetivos, anti-objetivos

**Objetivos**
1. Um banco PostgreSQL no Supabase com as 21 tabelas atuais, no formato multi-oficina.
2. Isolamento por oficina em duas camadas: filtro ORM existente (`tenancy.py`) **e** RLS no banco.
3. Fotos e PDFs do portal no Supabase Storage, separados por oficina.
4. Dados atuais migrados sem perda, com conferência numérica por oficina.
5. Os 127 testes do backend passando contra PostgreSQL, mais testes novos de RLS.
6. Backup diário fora do Supabase, com restauração testada.
7. Backend sem estado em disco (pode trocar de host sem perder nada).

**Não-objetivos** (são projetos separados, depois deste)
- Correções do backend vindas da auditoria (rate limit no login, token no `/api/setup`, idempotência em `/photos`, `versao` no upload, 409 em conflito, tenant obrigatório no login).
- Ajustes do frontend web e do Android.
- Certificado fiscal por oficina (continua global, como hoje).
- Pipeline de CI completo (este projeto só garante que os testes rodam em PostgreSQL e deixa um job de backend pronto; o CI de web/Android é outro projeto).

**Anti-objetivos** (falha mesmo que "funcione")
- Qualquer mudança no contrato HTTP usado por web e Android (rotas, campos, códigos de status, formatos). Os dois clientes devem funcionar sem nova versão.
- Perder qualquer linha, foto ou numeração de OS.
- Uma oficina conseguir ler ou gravar dado de outra, por qualquer caminho, inclusive SQL direto com o papel da aplicação.
- Tabelas do Revix expostas pela API automática do Supabase (PostgREST).
- Segredos (service key, senha do banco) no repositório.

## 3. Restrições

- **Supabase grátis:** 500 MB de banco, 1 GB de Storage, 5 GB de egress/mês, sem backup automático, pausa após 1 semana sem atividade, no máximo 2 projetos ativos (um produção, um teste).
- **Railway:** contratado. Depois da migração o serviço não deve depender de volume.
- **Conexão:** a conexão direta do Supabase é só IPv6 no plano grátis. Usar o pooler (Supavisor) em **modo sessão** (IPv4). Se o construtor optar por modo transação, precisa desligar prepared statements no psycopg e garantir que `SET LOCAL` fica dentro de uma transação.
- **Ambiente local do usuário:** Windows, Python 3.14, sem Docker, sem `psql`. Testes locais usam o projeto Supabase de teste.
- **Stack existente:** SQLAlchemy 2, psycopg 3 (já em `requirements.txt`), Pillow, FastAPI.
- **Repositório:** pode ser público (não confirmado). Backups devem ser criptografados.
- **Pré-requisito:** a limpeza de histórico do git (senha do certificado A1) acontece **antes** de criar a branch deste projeto, para não precisar rebasear depois.

## 4. Abordagens consideradas

| | Abordagem | Ganha | Custa | Decisão |
|---|---|---|---|---|
| A | Somente PostgreSQL, Alembic, RLS, testes em PG | Um caminho de código; RLS testado de verdade | Reescrever trechos específicos do SQLite; precisa de PG para desenvolver | **Escolhida pelo usuário** |
| B | Dois bancos via adaptador (ideia do PR #2): SQLite em dev/teste, PG em produção | Menos trabalho agora | Dois dialetos para sempre; bugs só em produção; RLS nunca testado | Rejeitada |
| C | Migrar módulo a módulo com os dois bancos no ar | Sem parada | Muito mais código e risco de divergência | Rejeitada: o sistema pode parar |

A branch `feature/postgresql-fresh-start` (PR #2) **não** é base: é de antes do multi-oficina, tem conflito em 7 arquivos e schema de oficina única. Serve só como referência de ideias (advisory locks, `smoke_pg.py`).

## 5. Desenho

### 5.1 Banco e schema

- Um banco, schema **`revix`**. Não incluir `revix` em "Exposed schemas" do Supabase.
- Schema gerenciado por **Alembic** (`backend/alembic/`). A primeira revisão cria tudo; as migrações SQLite atuais (`migrations/*.py`, `bg_migrations*`) deixam de existir no caminho de produção.
- Tabelas (origem → destino), todas em `revix`:
  - de `oficina.db`: `ordens_servico`, `livro_caixa`, `bg_recebimentos`, `bg_eventos`, `bg_sequencias`, `agenda_contas`, `nfse_prestador_config`, `nfse_documento_os`, `fotos`, `portal_links`, `portal_rate_limits`.
  - de `usuarios.db`: `tenants`, `tenant_config`, `users`, `sessions`, `audit`, `password_recovery`, `refresh_tokens`, `idempotency_keys`.
  - `bg_migrations`, `bg_migrations_estado`, `bg_datas_quarentena`: não são recriadas (substituídas pelo Alembic). O conteúdo de `bg_datas_quarentena` é migrado para uma tabela `revix.datas_quarentena` só se houver linhas.
- Regras de tipo:
  - `tenant_id BIGINT NOT NULL REFERENCES revix.tenants(id)` em **toda tabela que hoje tem `tenant_id`**: as 9 de `TENANT_TABLES` em `tenancy.py` **mais** `users`, `sessions`, `audit`, `refresh_tokens`, `password_recovery`, `idempotency_keys`, `portal_links`. Todas recebem RLS. *(decisão do Claude: o anti-objetivo pede isolamento por qualquer caminho)*
  - `portal_rate_limits` não tem `tenant_id` e não recebe RLS; `revix_app` só acessa via função `SECURITY DEFINER` do portal. *(decisão do Claude)*
  - **Plataforma (`PLATFORM_TENANT_ID = 0`, `store.py:46`):** criar a linha reservada `tenants.id = 0` ("plataforma", não aparece em listagens de oficinas, não aceita login de oficina). Usuários, sessões e auditoria da plataforma continuam com `tenant_id = 0`; a FK fica válida. *(decisão do Claude: preserva a semântica atual)*
  - Datas/horas: `TIMESTAMPTZ` (UTC). Datas puras: `DATE`. Valores monetários: `NUMERIC(14,2)`.
  - Chaves e uniques compostos iguais aos atuais (ex.: `UNIQUE(tenant_id, username)`; numeração de OS única por oficina).
  - `nfse_prestador_config`: remover o `CHECK(id=1)` de oficina única e usar `UNIQUE(tenant_id)`.
- Os dois bancos viram um: tudo numa transação. `revix_platform._compensar` (compensação manual entre bancos) é removido.

### 5.2 Papéis do banco

- `revix_owner`: dono do schema, usado só pelo Alembic e pelo script de migração.
- `revix_app`: usado pelo backend nas rotas de oficina. **Sem** `BYPASSRLS`, não é dono das tabelas. `FORCE ROW LEVEL SECURITY` em todas as tabelas de domínio.
- `revix_platform`: usado só por `platform_session()` e pelo login de plataforma (provisionamento de oficinas, login de plataforma, backups administrativos). Políticas próprias. Acesso: `tenants`, `tenant_config` (allowlist atual) **mais** o necessário para `platform_login` e `criar_tenant`: ler `users`/`sessions` com `tenant_id = 0`; inserir em `users`, `audit` e `bg_sequencias` de uma oficina recém-criada. Sem leitura de dados de domínio (OS, caixa, fotos) de nenhuma oficina. *(decisão do Claude)*
- Nunca usar o papel `postgres` nem a `service_role` na aplicação.

### 5.3 RLS

- `tenant_session(tenant_id)` abre a transação e executa `SET LOCAL app.tenant_id = :tid` antes de qualquer consulta.
- Política em cada tabela de domínio: `USING (tenant_id = current_setting('app.tenant_id')::bigint)` e o mesmo em `WITH CHECK`. Sem a variável definida, a consulta falha (não devolve tudo).
- Consultas antes de saber a oficina (pré-autenticação):
  - Login: o slug da oficina é resolvido em `tenants` (legível por `revix_app`, só colunas não sensíveis); depois define `app.tenant_id` e consulta `users`.
  - Validação de access token e refresh token (busca por hash): função `SECURITY DEFINER` `revix.resolver_sessao(hash)` / `revix.resolver_refresh(hash)` que devolve só `tenant_id` e o id da sessão. O resto da validação roda já dentro da oficina.
  - Portal público `/v/{token}`: função `SECURITY DEFINER` `revix.resolver_portal(token_hash)` com o mesmo padrão.
  - Login sem slug (legado): continua caindo na oficina padrão, como hoje. *(contrato preservado)*
  - Recuperação de senha sem slug (`store.py:722`, busca `username` em todas as oficinas): função `SECURITY DEFINER` `revix.resolver_recuperacao(username)` que devolve só a lista de `tenant_id` candidatos; o resto roda dentro de cada oficina. Mesmo comportamento HTTP de hoje. *(decisão do Claude)*
  - Toda função `SECURITY DEFINER`: `SET search_path = revix, pg_temp`, devolve só ids, e tem teste provando que não vaza mais nada.
- O filtro ORM de `tenancy.py` continua (defesa em profundidade).

### 5.4 Pontos do código que dependem do SQLite

O construtor deve trocar todos. Lista conhecida:
- `BEGIN IMMEDIATE` (em `legacy/security/store.py` e serviços de OS) → transação normal + `SELECT ... FOR UPDATE` na linha disputada, ou `pg_advisory_xact_lock` quando não há linha.
- `INSERT OR IGNORE` / `INSERT OR REPLACE` → `ON CONFLICT DO NOTHING` / `DO UPDATE`.
- `PRAGMA`, `sqlite_master`, `sqlite3.backup` → removidos.
- Numeração de OS (`bg_sequencias`): manter por oficina, com `FOR UPDATE` na linha da sequência (não usar `SEQUENCE` global, para preservar a numeração atual por oficina).
- Conexões `sqlite3` diretas (fora do ORM) em `store.py`, `idempotency.py`, `fotos_store.py`, `portal.py`, `agenda_financeira.py`, `fiscal_registry.py`, `tenancy.py`, `revix_platform.py` → engine SQLAlchemy único, `DATABASE_URL` obrigatório.
- `config.py`: `DATA_DIR`, `DB_PATH`, `AUTH_DB_PATH`, `IMG_DIR` deixam de existir em produção.
- `BG_REFRESH_SECRET` passa a ser **obrigatório** (o backend não sobe sem ele); acaba o arquivo `.bg_refresh_secret`.
- `/api/health`: passa a checar o PostgreSQL e o acesso ao Storage.

### 5.5 Fotos e PDFs (Supabase Storage)

- Bucket privado `revix-fotos`. Caminho: `<tenant_id>/<numero_os>/<uuid>.jpg`. PDFs do portal: bucket privado `revix-portal`, `<tenant_id>/<link_id>.pdf` (sai do BLOB em `portal_links`).
- Acesso só pelo backend, com a service key guardada no Railway. Nenhum cliente fala direto com o Storage.
- Entrega das imagens: o backend responde com URL assinada de curta duração (ex.: 5 min) ou faz proxy; o construtor escolhe, desde que o formato que web e Android recebem hoje não mude.
- Redução no upload (para caber em 1 GB): lado maior até 1600 px, JPEG qualidade ~80, alvo ≤ 300 KB. Validações atuais (8 MB, 20 por OS, 25 MP, Pillow `verify`) continuam antes da redução.
- `fotos_store.permite_path` passa a validar a chave do Storage (prefixo da oficina + registro em `fotos`).
- Interface `ArmazenamentoFotos` com duas implementações: Supabase (produção) e memória/disco temporário (testes).

### 5.6 Script de migração (ETL)

`backend/scripts/migrar_sqlite_para_pg.py`:
1. Abre `oficina.db` e `usuarios.db` **somente leitura**.
2. Recusa rodar se o schema `revix` de destino já tiver dados.
3. Converte tipos. Linhas com data inválida vão para `datas_quarentena` e entram no relatório. **Fuso por coluna** *(decisão do Claude)*: carimbos gravados pelo código com `utcnow()`/`time.time()` (sessões, tokens, auditoria, eventos, `criado_em`) → UTC; datas digitadas pelo usuário (abertura/entrega de OS, vencimentos da agenda, lançamentos de caixa) → `America/Sao_Paulo`. O construtor confirma cada coluna lendo o código que a grava e lista a regra no relatório. No ensaio, conferir 5 registros por tabela na tela (antes e depois) para pegar deslocamento de 3 h.
4. Insere tudo numa transação, preservando IDs; ajusta as sequências (`setval`).
5. Envia fotos e PDFs ao Storage, reduzindo as fotos pela mesma regra do upload; registra o mapeamento caminho antigo → chave nova.
6. Confere: contagem de linhas por tabela e por oficina; soma de valores em `livro_caixa` e `bg_recebimentos` por oficina; número de fotos por OS; maior número de OS por oficina.
7. Gera relatório (arquivo local, fora do repo) e só faz `COMMIT` se tudo bater.

Sessões e refresh tokens são migrados (o usuário não precisa logar de novo), mas tokens expirados são descartados.

### 5.7 Testes

- Os testes passam a usar `DATABASE_URL_TEST`. Cada execução cria um schema temporário próprio (ex.: `revix_test_<aleatório>`), roda o Alembic nele e o apaga no fim, para não sujar o projeto de teste.
- Local: projeto Supabase de teste. CI: container `postgres` na mesma versão maior do Supabase.
- Storage nos testes: implementação em memória.
- Testes novos obrigatórios:
  - RLS: com o papel `revix_app` e `app.tenant_id` da oficina A, SQL direto não lê nem grava linhas da oficina B; sem `app.tenant_id`, qualquer consulta de domínio falha.
  - Funções `resolver_*` não vazam dados além do `tenant_id`.
  - Concorrência: duas atualizações da mesma OS com a mesma `versao` → uma falha (mesmo código de status de hoje).
  - Numeração de OS sem buracos nem duplicatas sob concorrência, por oficina.
  - ETL: migra um par de SQLite de exemplo (com duas oficinas) e as conferências batem.
- Os testes atuais de comportamento (API, auth, tenancy, OS, fotos, idempotência, portal etc.) devem passar sem mudar o que verificam; só a infraestrutura de banco muda.
- Testes que verificam código SQLite que deixa de existir (migrações SQLite, `DATA_DIR`, `sqlite_master`, backup via `sqlite3` — ex.: `test_migration_single_tenant.py`, `test_fase3_migration_datas.py`, `test_backup_manager_shallow_data_dir.py`) são **substituídos**: o que eles protegem (dados de oficina única viram oficina padrão, quarentena de datas inválidas) passa a ser testado no ETL. Os demais são removidos, com a lista no PR. *(decisão do Claude)*
- "Suíte verde" em cada etapa = todos os testes mantidos + os novos daquela etapa.
- Adicionar `pytest` ao `requirements-dev.txt`.

### 5.8 Backup

- Workflow GitHub Actions agendado (diário, de madrugada no horário de Brasília):
  - `pg_dump` do schema `revix` com um papel só de leitura.
  - Criptografado com chave pública (`age`); a chave privada fica só com o usuário, fora do repo.
  - Guardado como artifact, retenção de 90 dias.
- Fotos: workflow semanal que baixa o bucket, empacota, criptografa e anexa a uma release privada; manter as 4 últimas.
- A conexão diária também evita a pausa por inatividade do Supabase grátis.
- Procedimento de restauração documentado em `docs/` e **executado uma vez** no projeto de teste antes da troca.
- `backup_diario.py` e a parte SQLite de `backup_manager.py` são removidos. *(decisão do Claude)*
- O workflow registra cada execução numa tabela `revix.backups_registro` (data, tamanho, status, id do artifact). `GET /api/admin/backups` lista essa tabela no mesmo formato de hoje.
- `POST /api/admin/backups` grava um pedido em `backups_registro`; o workflow, além do agendamento diário, roda de hora em hora só para atender pedidos pendentes. Assim o Railway não precisa de token do GitHub. Mesmo formato de resposta de hoje. Não há rota de download/restauração (restauração é manual, pelo procedimento documentado).
- `backup_tenant` (export JSON por oficina) continua, gravando o JSON no Storage (`revix-backups/<tenant_id>/`).

### 5.9 Dia da troca (runbook)

1. Ensaio completo no projeto de teste com cópia dos SQLite de produção; relatório limpo.
2. Colocar o backend em manutenção (parar o serviço no Railway).
3. Baixar `oficina.db`, `usuarios.db` e a pasta de imagens do volume do Railway.
4. Rodar o ETL contra o Supabase de produção; conferir o relatório.
5. Configurar no Railway: `DATABASE_URL` (papel `revix_app`), `DATABASE_URL_PLATFORM`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `BG_REFRESH_SECRET`.
6. Fazer deploy da nova versão. Teste de fumaça: login web, login Android, listar OS, abrir OS, enviar foto, abrir link do portal.
7. Rodar o backup manualmente uma vez.
8. **Rollback** *(decisão do usuário)*: só nos **3 primeiros dias** após a troca — redeploy da versão anterior apontando para o volume SQLite intacto, aceitando perder o que foi gravado no PostgreSQL nesse período. Depois de 3 dias, não há volta: problemas são corrigidos no PostgreSQL. Sem script reverso PG → SQLite. O volume SQLite é mantido por 30 dias só como arquivo de consulta.

## 6. Variáveis de ambiente novas

| Variável | Onde | Obrigatória |
|---|---|---|
| `DATABASE_URL` | Railway | sim (papel `revix_app`, pooler modo sessão) |
| `DATABASE_URL_PLATFORM` | Railway | sim (papel `revix_platform`) |
| `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` | Railway | sim |
| `BG_REFRESH_SECRET` | Railway | sim |
| `DATABASE_URL_TEST` | local / CI | só testes |
| `BACKUP_DATABASE_URL`, `BACKUP_AGE_RECIPIENT` | GitHub Secrets | sim |

Criar `backend/.env.example` com todas, sem valores.

## 7. Ordem de entrega

1. Alembic + schema + papéis + RLS; testes rodando em PG (sem mudar código de negócio).
2. Trocar acesso a dados: auth, tenancy, plataforma, idempotência.
3. OS, financeiro, agenda, fiscal, portal.
4. Storage de fotos e PDFs.
5. ETL + ensaio com dados reais.
6. Backup + restauração testada.
7. Troca em produção.

Cada etapa termina com a suíte inteira verde.

## 8. Fica a critério do construtor

- Nomes exatos de módulos, funções e revisões Alembic.
- URL assinada vs proxy para imagens (sem mudar o contrato).
- Parâmetros finos da redução de foto, desde que ~≤300 KB e legível para uso técnico.
- Detalhes do schema temporário de teste e do container de CI.
- Como baixar os arquivos do volume do Railway (CLI ou outro meio).
