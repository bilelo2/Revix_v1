# Migração SQLite → Supabase PostgreSQL — Plano de Implementação

> **Para agentes:** SUB-SKILL OBRIGATÓRIA: usar superpowers:subagent-driven-development ou superpowers:executing-plans para executar este plano tarefa a tarefa. Os passos usam checkbox (`- [ ]`).

**Goal:** Mover todo o backend do Revix de dois arquivos SQLite para um único Supabase PostgreSQL com RLS por oficina, fotos/PDFs no Supabase Storage, backup externo e migração dos dados atuais.

**Architecture:** Um engine SQLAlchemy único (`db.py`) com dois papéis (`revix_app`, `revix_platform`). `tenant_session` abre transação e faz `SET LOCAL app.tenant_id`; RLS no banco + filtro ORM existente. Schema versionado por Alembic. Fotos atrás de uma interface `ArmazenamentoFotos`. ETL único lê os SQLite e grava tudo numa transação com conferência.

**Tech Stack:** Python 3.12+, FastAPI, SQLAlchemy 2, psycopg 3, Alembic, Pillow, supabase-py (Storage), pytest, GitHub Actions, `age`.

**Spec:** `docs/superpowers/specs/2026-12-20-migracao-postgresql-design.md` (aprovado). Auditoria: `docs/AUDITORIA_2026-12-20.md`.

## Global Constraints

- Contrato HTTP de web e Android **não muda** (rotas, campos, status, formatos).
- Schema `revix`, fora de "Exposed schemas" do Supabase. Nunca `postgres` nem `service_role` no banco.
- `tenant_id BIGINT NOT NULL REFERENCES revix.tenants(id)` + RLS + `FORCE ROW LEVEL SECURITY` em: `ordens_servico, livro_caixa, bg_recebimentos, bg_eventos, bg_sequencias, nfse_prestador_config, nfse_documento_os, agenda_contas, fotos, users, sessions, audit, refresh_tokens, password_recovery, idempotency_keys, portal_links`. `portal_rate_limits` sem RLS. `tenants.id = 0` reservado à plataforma.
- Datas/horas: `TIMESTAMPTZ` (UTC) para carimbos do sistema; `DATE` para datas digitadas; valores monetários `NUMERIC(14,2)`. Numeração de OS por oficina com `FOR UPDATE` em `bg_sequencias` (sem `SEQUENCE` global).
- Pooler Supabase em **modo sessão**. `BG_REFRESH_SECRET` obrigatório.
- Fotos: lado maior ≤ 1600 px, JPEG ~80, alvo ≤ 300 KB; limites atuais (8 MB, 20 por OS, 25 MP, Pillow `verify`) antes da redução. Buckets privados `revix-fotos`, `revix-portal`, `revix-backups`; chave `<tenant_id>/...`.
- Backup: `pg_dump` diário do schema `revix` + `age`, retenção 90 dias; fotos semanais, 4 últimas.
- Rollback só nos 3 primeiros dias; sem script reverso. Segredos nunca no repositório.
- Trabalhar numa branch nova a partir de `origin/main` **atualizado**, depois da limpeza de histórico (Tarefa 0).

## Review Focus

1. **Datas como texto hoje (`data`, `finalizada_em`, `previsao`)**: o JSON de saída continua `"YYYY-MM-DD"`; nenhuma data muda de dia por fuso (Tarefa 7).
2. **Duas oficinas criando OS ao mesmo tempo**: numeração sem buraco nem duplicata (Tarefa 7).
3. **Conexão do pooler reaproveitada**: `app.tenant_id` de uma requisição nunca vaza para a seguinte (Tarefa 2).
4. **Foto corrompida, vazia ou PNG com transparência** no upload com redução (Tarefa 10).
5. **ETL rodado duas vezes** ou contra destino não vazio: recusa sem alterar nada (Tarefa 12).

---

### Tarefa 0: Pré-requisitos (manual, sem código)

**Files:** nenhum.

- [ ] **Step 1:** Com autorização explícita do usuário, trocar/reemitir o certificado A1 e limpar o histórico (`git filter-repo --path backend/nfse_local.json --invert-paths` e o `.db` em `backend/legacy/dados/backups/`), force-push em todas as branches. Registrar a autorização no PR.
- [ ] **Step 2:** `git fetch origin && git switch -c feature/postgresql-rls origin/main` (descartar as 2 linhas soltas de `backend/main.py` local; trazer o commit `3b0ab3b` do design e o plano).
- [ ] **Step 3:** Criar 2 projetos Supabase (`revix-prod`, `revix-test`), os buckets e os papéis (Tarefa 2 cria o SQL). Guardar URLs/chaves só em variáveis de ambiente/GitHub Secrets.
- [ ] **Step 4:** Verificar: `git log --all -S"cert_password" --oneline -- backend/nfse_local.json` não retorna nada.

---

### Tarefa 1: Engine único, config e infraestrutura de teste em PostgreSQL

**Files:**
- Create: `backend/db.py`, `backend/alembic.ini`, `backend/alembic/env.py`, `backend/tests/conftest.py`, `backend/.env.example`
- Modify: `backend/config.py`, `backend/requirements.txt` (alembic, supabase), `backend/requirements-dev.txt` (pytest), `backend/tests/_fase3_common.py`

**Interfaces:**
- Produces: `db.engine_app() -> Engine` (usa `DATABASE_URL`), `db.engine_platform() -> Engine` (usa `DATABASE_URL_PLATFORM`), `db.schema_teste` (fixture). `config.DATABASE_URL`, `config.DATABASE_URL_PLATFORM`, `config.SUPABASE_URL`, `config.SUPABASE_SERVICE_KEY`, `config.BG_REFRESH_SECRET` (levanta `RuntimeError` se vazio, exceto sob pytest). Removidos de `config.py`: `DATA_DIR`, `DB_PATH`, `AUTH_DB_PATH`, `IMG_DIR`.
- `conftest.py`: fixture de sessão que cria schema `revix_test_<hex>` em `DATABASE_URL_TEST`, roda `alembic upgrade head` nele e o apaga no fim; define `search_path` e as variáveis que `config` lê.

- [ ] **Step 1:** Teste `tests/test_db_infra.py::test_schema_temporario_isolado`: duas execuções da fixture geram schemas diferentes e `SELECT 1` funciona pelo `engine_app()`; `test_config_exige_refresh_secret`: fora de pytest, `BG_REFRESH_SECRET` vazio → `RuntimeError`.
- [ ] **Step 2:** Rodar: `pytest backend/tests/test_db_infra.py -v` → FAIL (módulos inexistentes).
- [ ] **Step 3:** Implementar `db.py` (engine psycopg 3, `pool_pre_ping=True`, `prepare_threshold=None`), `alembic/env.py` lendo `DATABASE_URL_OWNER` e `-x schema=...`, `conftest.py` e `config.py`. `.env.example` com todas as variáveis da seção 6 do spec, sem valores.
- [ ] **Step 4:** Rodar de novo → PASS.
- [ ] **Step 5:** Commit `feat(db): engine único, config e fixture de schema temporário`.

---

### Tarefa 2: Schema Alembic, papéis, RLS e funções `SECURITY DEFINER`

**Files:**
- Create: `backend/alembic/versions/0001_schema_inicial.py`, `backend/alembic/versions/0002_rls_e_funcoes.py`, `backend/tests/test_rls.py`

**Interfaces:**
- Produces (SQL): tabelas da seção 5.1 do spec (21 menos as 3 de migração) no schema alvo; papéis `revix_app`, `revix_platform` (criados fora do Alembic por `docs/supabase-setup.sql`, que a Tarefa 0 executa; o Alembic só faz `GRANT`); `revix.resolver_sessao(hash text) -> (tenant_id bigint, session_id bigint)`, `revix.resolver_refresh(hash text) -> (tenant_id, user_id, familia)`, `revix.resolver_portal(token_hash text) -> (tenant_id, link_id)`, `revix.resolver_recuperacao(username text) -> setof bigint`. Todas com `SET search_path = revix, pg_temp`.
- Linha `tenants(id=0, slug='plataforma')` inserida pela 0001.

- [ ] **Step 1:** Escrever `test_rls.py` com papel `revix_app`: `test_sem_app_tenant_falha` (SELECT em `ordens_servico` sem `SET LOCAL` → erro); `test_oficina_a_nao_ve_b` (insere linhas de A e B como dono; com `app.tenant_id=A` o SELECT devolve só A; INSERT com `tenant_id=B` falha por `WITH CHECK`); `test_app_tenant_nao_vaza_entre_transacoes` (commit e nova transação na mesma conexão → variável vazia); `test_resolver_nao_vaza` (cada função devolve só ids); `test_platform_nao_le_dominio` (`revix_platform` não lê `ordens_servico`/`fotos`); `test_todas_tabelas_de_dominio_tem_rls` (consulta `pg_class.relrowsecurity/relforcerowsecurity` para a lista de Global Constraints).
- [ ] **Step 2:** Rodar `pytest backend/tests/test_rls.py -v` → FAIL.
- [ ] **Step 3:** Implementar as duas revisões. Política: `USING (tenant_id = current_setting('app.tenant_id')::bigint) WITH CHECK (idem)`; `current_setting(...)` sem `missing_ok` para falhar quando ausente. `UNIQUE(tenant_id, username)` em `users`; `UNIQUE(tenant_id)` em `nfse_prestador_config`; unique composto `(tenant_id, numero)` em `ordens_servico`.
- [ ] **Step 4:** Rodar → PASS.
- [ ] **Step 5:** Commit `feat(db): schema revix, papéis, RLS e funções de resolução`.

---

### Tarefa 3: `tenancy.py` sobre PostgreSQL (`SET LOCAL` + sessão de plataforma)

**Files:**
- Modify: `backend/tenancy.py`, `backend/tests/test_raw_sql_guard.py`, `backend/tests/test_tenant_isolation_files.py`, `backend/tests/test_tenant_isolation_finance.py`
- Create: `backend/tests/test_tenancy_pg.py`

**Interfaces:**
- Consumes: `db.engine_app()`, `db.engine_platform()`.
- Produces: `tenant_session(tenant_id: int) -> ContextManager[Session]` (abre transação, executa `SET LOCAL app.tenant_id`, mantém o filtro `with_loader_criteria` e a recusa de SQL cru), `platform_session()` (engine de plataforma), `TENANT_TABLES` ampliada com `users, sessions, audit, refresh_tokens, password_recovery, idempotency_keys, portal_links`. `TenantModel` passa a usar `revix.tenants`.

- [ ] **Step 1:** `test_tenancy_pg.py`: `test_tenant_session_define_app_tenant` (dentro do contexto `SELECT current_setting('app.tenant_id')` devolve o id); `test_tenant_invalido_levanta` (0, -1, `True` → `PermissionError`); `test_commit_nao_reaproveita_tenant` (após sair do contexto, nova conexão não enxerga a variável); `test_platform_session_recusa_dominio` (mantém o teste atual).
- [ ] **Step 2:** Rodar → FAIL.
- [ ] **Step 3:** Implementar. Os testes de isolamento existentes continuam, trocando só o setup de banco.
- [ ] **Step 4:** `pytest backend/tests/test_tenancy_pg.py backend/tests/test_raw_sql_guard.py backend/tests/test_tenant_isolation_files.py -v` → PASS.
- [ ] **Step 5:** Commit `feat(tenancy): sessões PostgreSQL com SET LOCAL`.

---

### Tarefa 4: Autenticação (`Store`) em SQLAlchemy/PostgreSQL

**Files:**
- Modify: `backend/legacy/security/store.py`, `backend/main.py` (instanciação `Store`), `backend/tests/test_fase3_refresh.py`, `backend/tests/test_tenant_login.py`, `backend/tests/test_password_policy.py`
- Create: `backend/tests/test_store_concorrencia.py`

**Interfaces:**
- Consumes: `tenant_session`, `platform_session`, funções `resolver_*`.
- Produces: `Store()` sem argumento de caminho; mesmos métodos públicos de hoje (`login`, `refresh`, `identity`, `logout`, `create_user`, `confirm_password_recovery`, `platform_login`, `bootstrap_tenant`, ...) com as mesmas assinaturas e exceções.

- [ ] **Step 1:** `test_store_concorrencia.py`: `test_refresh_concorrente_rotaciona_uma_vez` (duas threads com o mesmo refresh: uma recebe novo par, a outra reuso detectado e família revogada — mesmo comportamento de `test_fase3_refresh.py`); `test_login_bloqueio_5_falhas` (15 min); `test_recuperacao_sem_slug_usa_resolver` (acha `tenant_id` pela função e confirma só na oficina certa).
- [ ] **Step 2:** Rodar → FAIL.
- [ ] **Step 3:** Substituir `sqlite3`/`BEGIN IMMEDIATE` por `SELECT ... FOR UPDATE` na linha de sessão/refresh/usuário; `INSERT OR IGNORE` → `ON CONFLICT DO NOTHING`; `lastrowid` → `RETURNING id`. Pré-autenticação: `resolver_sessao`, `resolver_refresh`, slug em `tenants`; plataforma usa `platform_session` (`tenant_id = 0`). Remover `_rotation_cipher` baseado em arquivo; usar `config.BG_REFRESH_SECRET`.
- [ ] **Step 4:** `pytest backend/tests -k "refresh or login or password or recuperar or store" -v` → PASS.
- [ ] **Step 5:** Commit `feat(auth): Store em PostgreSQL com RLS`.

---

### Tarefa 5: Idempotência em PostgreSQL

**Files:**
- Modify: `backend/idempotency.py`, `backend/tests/test_fase3_idempotency.py`

**Interfaces:**
- Produces (mesmas assinaturas): `verificar(tenant_id, chave, user_id, endpoint, request_hash)`, `registrar(tenant_id, chave, status_code, corpo, selo)`, `descartar(tenant_id, chave, selo)`.

- [ ] **Step 1:** Adicionar `test_chave_concorrente_uma_so_executa`: 8 threads, mesma chave → exatamente uma recebe "executar", as demais "em andamento" ou resposta gravada.
- [ ] **Step 2:** Rodar `pytest backend/tests/test_fase3_idempotency.py -v` → FAIL.
- [ ] **Step 3:** Trocar por `tenant_session`; `BEGIN IMMEDIATE` → `INSERT ... ON CONFLICT DO NOTHING RETURNING` + `SELECT ... FOR UPDATE`; manter a lease (`BG_IDEMPOTENCY_LEASE_SECONDS`).
- [ ] **Step 4:** Rodar → PASS.
- [ ] **Step 5:** Commit `feat(idempotencia): PostgreSQL`.

---

### Tarefa 6: Plataforma e oficinas (`revix_platform.py`)

**Files:**
- Modify: `backend/revix_platform.py`, `backend/tests/test_platform_provisioning.py`

**Interfaces:**
- Produces (mesmas assinaturas): `criar_tenant(nome, admin, slug=None, actor_id=None)`, `listar_tenants()`, `obter_tenant(id)`, `atualizar_tenant(...)`, `branding(tenant_id)`, `branding_publico(tenant_id)`, `criar_admin_plataforma(...)`.

- [ ] **Step 1:** Adicionar `test_criar_tenant_atomico`: falha forçada ao inserir o admin → nenhuma linha em `tenants`, `tenant_config`, `bg_sequencias` (substitui a antiga `_compensar`); `test_tenant_0_nao_listado`.
- [ ] **Step 2:** Rodar → FAIL.
- [ ] **Step 3:** Uma transação só em vez de duas bases com compensação; remover `_compensar`. Slug com `INSERT ... ON CONFLICT (slug) DO NOTHING RETURNING` e retry de sufixo.
- [ ] **Step 4:** `pytest backend/tests/test_platform_provisioning.py -v` → PASS.
- [ ] **Step 5:** Commit `feat(plataforma): provisionamento transacional em PostgreSQL`.

---

### Tarefa 7: Ordens de serviço, caixa, recebimentos e sequências (ORM)

**Files:**
- Modify: `backend/legacy/database/models.py` (remover bloco de migração SQLite e `create_all`), `backend/legacy/database/services.py`, `backend/main.py`, `backend/tests/test_api.py`, `backend/tests/test_fase3_pagination.py`, `backend/tests/test_fase1_revisao.py`
- Delete: `backend/migrations/` (substituído pelo Alembic; o ETL cobre os dados legados)
- Create: `backend/tests/test_os_pg.py`

**Interfaces:**
- Produces: modelos com `Numeric(14,2)`, `Date`, `DateTime(timezone=True)`; `services` continuam devolvendo datas como string `"YYYY-MM-DD"` e valores como `float`/centavos exatamente como hoje (conversão na borda do serviço).

- [ ] **Step 1:** `test_os_pg.py`: `test_numeracao_concorrente_sem_buraco` (2 oficinas × 20 criações paralelas → cada oficina tem 1..20 sem repetição); `test_versao_conflito_mesmo_status` (duas atualizações com a mesma `versao` → a segunda recebe o mesmo erro/código de hoje, 422); `test_data_sai_como_string_iso` (OS criada com `data='2026-12-20'` volta `'2026-12-20'` no JSON, sem deslocamento); `test_total_e_desconto_inalterados` (valores de `test_api.py`).
- [ ] **Step 2:** Rodar → FAIL.
- [ ] **Step 3:** Remover `BEGIN IMMEDIATE`; numeração via `SELECT valor FROM bg_sequencias ... FOR UPDATE` na mesma transação; ajustar tipos; remover imports de `migrations.*`.
- [ ] **Step 4:** `pytest backend/tests/test_os_pg.py backend/tests/test_api.py backend/tests/test_fase3_pagination.py backend/tests/test_fase1_revisao.py -v` → PASS.
- [ ] **Step 5:** Commit `feat(os): OS, caixa e sequências em PostgreSQL`.

---

### Tarefa 8: Agenda financeira e fiscal

**Files:**
- Modify: `backend/agenda_financeira.py`, `backend/fiscal_registry.py`, `backend/tests/test_tenant_isolation_finance.py`, `backend/tests/test_certificate_config.py`
- Create: `backend/tests/test_agenda_fiscal_pg.py`

**Interfaces:**
- Produces (mesmas assinaturas): `list_contas, create_conta, update_conta, mark_paid, delete_conta, alerts` e `get_document, set_document, get_config, save_config`.

- [ ] **Step 1:** `test_agenda_fiscal_pg.py`: `test_duas_oficinas_tem_config_fiscal_propria` (remove o `CHECK(id=1)`); `test_agenda_vencimento_date` (vencimento `2026-12-31` volta igual); `test_mark_paid_duas_vezes_falha_como_hoje` (usa `rowcount`).
- [ ] **Step 2:** Rodar → FAIL.
- [ ] **Step 3:** Trocar `_connect/_initialize/_database` por `tenant_session`; `lastrowid` → `RETURNING id`.
- [ ] **Step 4:** Rodar → PASS.
- [ ] **Step 5:** Commit `feat(financeiro): agenda e fiscal em PostgreSQL`.

---

### Tarefa 9: Portal QR em PostgreSQL

**Files:**
- Modify: `backend/portal.py`, `backend/tests/test_portal.py`
- Create: `backend/tests/test_portal_pg.py`

**Interfaces:**
- Consumes: `resolver_portal`, `ArmazenamentoFotos` (Tarefa 10) para o PDF.
- Produces (mesmas assinaturas): `criar_link, listar_links, revogar_link, resolver(token), verificar_limite(ip, token_hash), guardar_sticker, obter_sticker`. O PDF vai para `revix-portal/<tenant_id>/<link_id>.pdf`; `portal_links` deixa de ter o BLOB.

- [ ] **Step 1:** `test_portal_pg.py`: `test_rate_limit_atomico` (N threads no mesmo IP: nunca passa do limite); `test_resolver_token_de_outra_oficina_nao_expoe_dados`; `test_sticker_roundtrip_no_storage`.
- [ ] **Step 2:** Rodar → FAIL.
- [ ] **Step 3:** Rate limit com `INSERT ... ON CONFLICT DO UPDATE ... RETURNING contagem`; `BEGIN IMMEDIATE` removido.
- [ ] **Step 4:** `pytest backend/tests/test_portal.py backend/tests/test_portal_pg.py -v` → PASS.
- [ ] **Step 5:** Commit `feat(portal): PostgreSQL e Storage`.

---

### Tarefa 10: Fotos no Supabase Storage com redução

**Files:**
- Create: `backend/armazenamento.py`, `backend/tests/test_armazenamento.py`
- Modify: `backend/fotos_store.py`, `backend/main.py` (upload e entrega), `backend/legacy/utils/photos.py`, `backend/tests/test_fase3_technical_photos.py`, `backend/tests/test_tenant_isolation_files.py`

**Interfaces:**
- Produces: `class ArmazenamentoFotos(Protocol)`: `salvar(bucket: str, chave: str, dados: bytes, content_type: str) -> None`, `ler(bucket, chave) -> bytes`, `url_assinada(bucket, chave, segundos: int = 300) -> str`, `apagar(bucket, chave) -> None`, `listar(bucket, prefixo) -> list[str]`; `SupabaseStorage`, `MemoriaStorage`; `armazenamento() -> ArmazenamentoFotos` (memória sob pytest); `reduzir_foto(dados: bytes) -> bytes` (JPEG, lado maior ≤ 1600, qualidade ~80).
- `fotos_store`: `registrar_foto, listar_paths, sincronizar_os, permite_path(tenant_id, chave)` agora sobre chaves do Storage.

- [ ] **Step 1:** `test_armazenamento.py`: `test_reduz_para_300kb` (imagem sintética 4000×3000 → ≤ 300 KB e lado ≤ 1600); `test_png_com_transparencia_vira_jpeg`; `test_foto_corrompida_rejeitada` (mesmo erro de hoje); `test_foto_vazia_rejeitada`; `test_permite_path_exige_prefixo_da_oficina`; `test_oficina_b_nao_le_chave_da_a`.
- [ ] **Step 2:** Rodar → FAIL.
- [ ] **Step 3:** Implementar. Manter o formato de URL/resposta que web e Android recebem (se hoje é caminho relativo, o endpoint de entrega continua servindo no mesmo caminho e faz proxy ou redireciona para a URL assinada).
- [ ] **Step 4:** `pytest backend/tests/test_armazenamento.py backend/tests/test_fase3_technical_photos.py backend/tests/test_tenant_isolation_files.py -v` → PASS.
- [ ] **Step 5:** Commit `feat(fotos): Supabase Storage e redução no upload`.

---

### Tarefa 11: Backup externo e rotas de backup

**Files:**
- Create: `.github/workflows/backup.yml`, `backend/alembic/versions/0003_backups_registro.py`, `docs/restauracao.md`, `backend/tests/test_backup_pg.py`
- Modify: `backend/backup_manager.py`, `backend/main.py` (rotas `/api/admin/backups`), `backend/legacy/utils/backup.py`
- Delete: `backend/backup_diario.py`, `backend/tests/test_backup_manager_shallow_data_dir.py`

**Interfaces:**
- Produces: tabela `revix.backups_registro(id, pedido_em, status, tamanho, artifact_id, concluido_em)`; `backup_manager.backup_tenant(tenant_id)` (JSON no bucket `revix-backups`), `list_global_backups(*, platform_admin) -> list[dict]` e `pedir_backup_global(*, platform_admin) -> dict` no formato de hoje.

- [ ] **Step 1:** `test_backup_pg.py`: `test_post_backup_registra_pedido_pendente`; `test_get_backups_lista_registro_no_formato_atual`; `test_backup_global_exige_plataforma` (mantém `GLOBAL_BACKUP_DENIED`); `test_backup_tenant_inclui_so_dados_da_oficina`.
- [ ] **Step 2:** Rodar → FAIL.
- [ ] **Step 3:** Implementar. Workflow: `cron` diário + a cada hora para pedidos pendentes; `pg_dump --schema=revix` com `BACKUP_DATABASE_URL`, `age -r $BACKUP_AGE_RECIPIENT`, `upload-artifact` (90 dias), atualiza `backups_registro`; job semanal das fotos. `docs/restauracao.md` com o passo a passo.
- [ ] **Step 4:** `pytest backend/tests/test_backup_pg.py -v` → PASS. Em seguida, executar o workflow manualmente no projeto de teste e restaurar o dump (critério: contagens por oficina iguais).
- [ ] **Step 5:** Commit `feat(backup): backup externo e registro`.

---

### Tarefa 12: ETL SQLite → PostgreSQL

**Files:**
- Create: `backend/scripts/migrar_sqlite_para_pg.py`, `backend/tests/fixtures/make_sqlite_legado.py`, `backend/tests/test_etl.py`

**Interfaces:**
- Produces: `migrar(oficina_db: Path, usuarios_db: Path, imagens_dir: Path, destino_url: str, *, dry_run: bool = False) -> RelatorioMigracao` (`.ok: bool`, `.contagens`, `.somas`, `.quarentena`, `.fotos`, `.divergencias`); CLI `python -m scripts.migrar_sqlite_para_pg --oficina ... --usuarios ... --imagens ... [--dry-run]`.
- `make_sqlite_legado.criar(dir) -> tuple[Path, Path, Path]`: gera `oficina.db`, `usuarios.db` e imagens com 2 oficinas, 1 linha de data inválida, 1 refresh expirado, fotos por OS.

- [ ] **Step 1:** `test_etl.py`: `test_migra_duas_oficinas_e_confere_contagens`; `test_somas_caixa_e_recebimentos_por_oficina_batem`; `test_maior_numero_de_os_preservado_e_proxima_os_continua`; `test_data_invalida_vai_para_quarentena`; `test_tokens_expirados_descartados`; `test_fotos_reduzidas_e_mapeadas`; `test_recusa_destino_nao_vazio_sem_alterar` (rodar duas vezes: segunda levanta erro e o banco fica igual); `test_falha_no_meio_faz_rollback_total`; `test_fuso_por_coluna` (carimbo do sistema em UTC; data digitada sem deslocamento de dia).
- [ ] **Step 2:** Rodar → FAIL.
- [ ] **Step 3:** Implementar conforme a seção 5.6 do spec: SQLite aberto `mode=ro`; transação única; `setval` das sequências; tabela de regra de fuso por coluna no topo do módulo (confirmada lendo o código que grava cada coluna); relatório em arquivo fora do repo.
- [ ] **Step 4:** Rodar → PASS.
- [ ] **Step 5:** Commit `feat(etl): migração SQLite para PostgreSQL`.

---

### Tarefa 13: Limpeza, health, utilitários e CI

**Files:**
- Modify: `backend/main.py` (`/api/health`), `backend/recuperar_acesso.py`, `backend/check_postgres.py`, `README.md`
- Create: `.github/workflows/backend.yml`
- Delete: referências restantes a `sqlite3`, `DATA_DIR`, `BG_DATA_DIR`

**Interfaces:**
- `/api/health` → `{'ok': True, 'initialized': bool}` (mesmo formato) e status 503 se o PostgreSQL ou o Storage falharem.

- [ ] **Step 1:** `tests/test_health_pg.py::test_health_503_sem_banco` e `::test_health_ok`; `test_nenhum_sqlite_restante`: `grep` em `backend/` (exceto `scripts/`, `tests/fixtures/`) não acha `import sqlite3`.
- [ ] **Step 2:** Rodar → FAIL.
- [ ] **Step 3:** Ajustar `recuperar_acesso.py` para PostgreSQL (papel de plataforma); README com variáveis novas e remoção de "4 testes"; workflow `backend.yml` (Python 3.12, serviço `postgres`, `alembic upgrade head`, `pytest backend/tests -q`).
- [ ] **Step 4:** `pytest backend/tests -q` inteiro → PASS (todos os testes mantidos + novos).
- [ ] **Step 5:** Commit `chore: remove SQLite, health e CI do backend`.

---

### Tarefa 14: Ensaio e troca em produção (manual, com o usuário)

**Files:** `docs/runbook-troca.md` (cópia da seção 5.9 do spec com os comandos reais).

- [ ] **Step 1:** Baixar `oficina.db`, `usuarios.db` e `imagens/` do volume do Railway; **ensaio** com `--dry-run` e depois real no `revix-test`; relatório com `ok = True`; comparar na tela 5 registros por tabela (antes/depois).
- [ ] **Step 2:** Restaurar um backup no `revix-test` e repetir as contagens.
- [ ] **Step 3:** Janela de troca: parar o serviço, baixar de novo os arquivos, rodar o ETL no `revix-prod`, configurar variáveis no Railway, deploy, teste de fumaça (login web, login Android, listar/abrir OS, enviar foto, abrir link do portal), rodar o backup uma vez.
- [ ] **Step 4:** Manter o volume SQLite intacto: rollback possível por 3 dias; arquivo de consulta por 30.
- [ ] **Step 5:** Commit do runbook `docs: runbook da troca`.
