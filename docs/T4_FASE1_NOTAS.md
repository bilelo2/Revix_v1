# T4 — Fase 1 (núcleo multi-tenant): notas de implementação

## Decisões

- **Migração 001** (`backend/migrations/inicial.py`): marcadores por banco em
  `bg_migrations`, backup prévio dos dois bancos em `<DATA_DIR>/backups`, rebuild
  de `users` com `UNIQUE(tenant_id, username)` e recriação das FKs de
  `sessions`/`audit`/`password_recovery` com `foreign_keys=OFF`. Ao final:
  contagens antes/depois, `tenant_id` não nulo, `PRAGMA foreign_key_check` e
  `integrity_check`. `bg_sequencias` passa a PK `(tenant_id, nome)` e `os`
  recebe o máximo das OS existentes (após a migração, primeira OS = máximo + 1).
- **Tenant padrão**: `revix` / `Revix`, configurável por `BG_DEFAULT_TENANT_SLUG`
  e `BG_DEFAULT_TENANT_NOME`. O setup reaproveita esse tenant em vez de criar
  duplicata; `/api/setup` continua 409 em banco inicializado.
- **Fail-closed**: `backend/tenancy.py` aplica `with_loader_criteria` via
  `do_orm_execute` a todos os modelos de domínio registrados, com
  `include_aliases=True`. Sem `current_tenant`, consulta ORM de domínio levanta
  `PermissionError`. SQL cru de domínio foi eliminado dos serviços (resta apenas
  `BEGIN IMMEDIATE`). `new_tenant_row()` exige contexto. `platform_session()`
  só acessa `tenants` e `tenant_config`.
- **Autorização**: `require()` deixou de existir; `/api/auth/me`, `access.py` e
  `Store._identity` usam a mesma `permissions_for(role)`. Rotas de domínio usam
  `tenant_user()`; rotas `/api/platform/*` usam `platform_user()` (`is_platform`).
- **Admin da plataforma**: `is_platform=1`, `tenant_id=0` apenas na sessão;
  identidade devolve `tenant_id=None`, portanto rotas de domínio respondem 403.
  O bootstrap one-shot é `POST /api/platform/bootstrap`, protegido pelo segredo
  de instalação `BG_PLATFORM_BOOTSTRAP_TOKEN` (via `hmac.compare_digest`). Sem o
  segredo, a rota responde 403; depois de criado o admin, responde 409. A chamada
  local `Store.criar_admin_plataforma(...)` continua disponível para scripts.
- **Fiscal/agenda**: a refatoração profunda permanece Fase 2, mas as tabelas
  `nfse_prestador_config`, `nfse_documento_os` e `agenda_contas` receberam
  `tenant_id` mínimo e todas as funções agora exigem tenant posicional; sem
  isso não seria possível garantir "config fiscal vazia" no tenant B.
- **Compatibilidade**: `POST /api/auth/login` sem `tenant` e `POST /api/setup`
  no formato antigo continuam funcionando (tenant padrão), para não quebrar
  ferramentas locais/Streamlit. Fluxos novos devem enviar `tenant`.
- **Arquivo `backend/revix_platform.py`**: renomeado para não sombrear o módulo
  padrão `platform` (que o SQLAlchemy importa). `backend/platform.py` foi
  removido e `main.py` importa `revix_platform` normalmente.
- **Colisão de slug**: checagem e INSERT acontecem sob `BEGIN IMMEDIATE`, com
  retry em `IntegrityError` recalculando o sufixo. A compensação em caso de
  falha removing também `tenant_config` e `bg_sequencias` dos outros bancos.
- **Fail-closed em SQL cru**: `platform_session()` rejeita `TextClause` que
  cite tabelas fora da allowlist, e qualquer SQL cru de domínio é recusado
  também fora do modo plataforma.

## Operação

- Comando de verificação: `python -m unittest discover -s backend/tests -v`
  (raiz do repositório). Todos os testes usam `tempfile`/`BG_DATA_DIR`; nenhum
  banco em `backend/legacy/dados` foi tocado.
- Para criar o admin da plataforma em uma instalação: definir
  `BG_PLATFORM_BOOTSTRAP_TOKEN` e chamar `POST /api/platform/bootstrap` com
  `{token, username, nome, email, password}` (somente uma vez). O token vem de
  `Store.platform_login(username, password)`.

## Recuperar o acesso da plataforma (emergência)

Se o usuário ou a senha do admin da plataforma se perderam: defina no servidor
`BG_PLATFORM_RECOVERY_TOKEN` (segredo aleatório com 24+ caracteres), chame
`POST /api/platform/recover` com `{token, username, nome, email, password, trocar_senha}` e,
em seguida, **remova a variável**. Se o `username` já for de um admin da
plataforma, a senha dele é redefinida (conta reativada e sessões encerradas);
se não, é criado mais um admin da plataforma. Sem a variável, a rota responde 403.
O campo opcional `trocar_senha` (padrão `true`) define se a conta fica com troca de
senha obrigatória no primeiro acesso (`must_change=1`); com `false` a senha informada
já vale como definitiva. Vale tanto para criar quanto para redefinir.
