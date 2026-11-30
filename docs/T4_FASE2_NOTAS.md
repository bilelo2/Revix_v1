# T4 — Fase 2 (fechar módulos com SQL cru e acesso a arquivos): notas

Escopo: apenas `backend/` e `docs/`. Nenhuma alteração no frontend (as mudanças
de `frontend/` presentes no repositório são do integrador). Nenhum commit/push e
nenhum dado real foi tocado: todos os testes usam `tempfile`/`BG_DATA_DIR`.

## O que mudou

### 1. `backend/fiscal_registry.py`
- `nfse_prestador_config` tem `tenant_id` como PK (a antiga CHECK(id=1) não
  volta) e `nfse_documento_os` tem PK composta `(tenant_id, numero_os)`.
- Toda função de dado (`get_document`, `set_document`, `get_config`,
  `save_config`) exige `tenant_id` posicional e valida o valor (fail-closed);
  todo SELECT traz `WHERE tenant_id = ?`. Helpers de conexão são privados.
- As rotas de OS e NFS-e em `backend/main.py` já passavam `u['tenant_id']` desde
  a Fase 1; foi conferido que nenhuma chamada ficou sem tenant.

### 2. `backend/agenda_financeira.py`
- `agenda_contas` ganhou o índice `(tenant_id, vencimento, pago_em)`; a
  migração 001 cria o mesmo índice quando converte um banco legado (e completa
  colunas ausentes da agenda sem apagar dados).
- `list_contas`, `create_conta`, `update_conta`, `mark_paid`, `delete_conta` e
  `alerts` exigem `tenant_id` e filtram por `WHERE tenant_id = ?`. Helpers
  (`_connect`, `_initialize`) são privados. `dias_para_vencer` continua no
  `_serialize` e nas respostas de `/api/finance/agenda[/alerts]`.

### 3/4. Fotos e `backend/fotos_store.py` + migração 002
- Nova tabela `fotos(tenant_id, os_numero, path, publico_no_portal)` com UNIQUE
  `(tenant_id, os_numero, path)` e índice `(tenant_id, os_numero)`. É a fonte de
  autoridade; `ordens_servico.fotos_json` agora é **somente leitura**.
- `backend/migrations/fotos.py` (`002_fotos_por_tenant`): backup prévio dos dois
  bancos em `<DATA_DIR>/backups`, criação da tabela, backfill dos caminhos
  legados de `fotos_json` (marcados `publico_no_portal=0`), validação de
  `tenant_id`/`integrity_check` e marcador idempotente. Caminhos legados são
  canonicalizados com IMG_DIR como base (nunca o CWD) e copiados para
  `IMG_DIR/<tenant_id>/`: se A e B apontam para o mesmo arquivo, cada uma tem
  uma cópia própria. O parser aceita JSON, JSON de JSON e `repr` de lista.
- `backend/legacy/utils/photos.py`: sem `import streamlit`; `save_photos` exige
  `tenant_id`, salva em `IMG_DIR/<tenant_id>/`, usa cache por tenant e registra
  cada arquivo em `fotos`. Token sempre vem da requisição.
- `services.salvar_ou_atualizar_os` valida cada anexo contra a pasta do tenant
  (ou contra anexo legado registrado para o mesmo tenant), sincroniza a tabela
  `fotos` após o commit e **não grava mais** `fotos_json`. Exclusão de OS
  desvincula os anexos. Não existe rota que sirva arquivos de imagem.

### 5. `backend/main.py`
- `GET /api/audit/access` agora exige a permissão `backup` (`tenant_user('backup')`).
- `GET/POST /api/admin/backups` são de plataforma (`global_backup_user()`):
  admin de oficina recebe **403** com mensagem explícita de que o backup global
  contém todas as oficinas. Rotas `/api/admin/nfse/*` continuam restritas a
  `role='administrador'`.
- **Integração pedida pelo frontend:** `POST /api/platform/login` (público,
  mesmo erro genérico do login comum) devolve token com `is_platform=true` e
  `tenant_id=None`; `/api/auth/me`, `/api/auth/logout` e `/api/auth/password`
  usam `me_user()` e aceitam sessão de oficina ou da plataforma. Rotas de
  domínio continuam 403 para token de plataforma (GET/POST/PUT/DELETE testados).
- Simuladores NFS-e (`preview`, `pre-xml`, `readiness`) tomam o CNPJ do prestador
  da configuração do tenant da sessão; um CNPJ de outra oficina enviado no body
  nunca é ecoado.
- `certificate-status` mascara CPF/CNPJ de 14/11 dígitos no Common Name.
- CORS: `PATCH` incluído em `allow_methods`; `Authorization` e `Content-Type`
  continuam em `allow_headers` (preflight de `PATCH /api/platform/tenants/{id}`).

### 6/7. Tokens e backup
- `backend/legacy/security/access.py`: `authorize(permission, token, tenant_id=None)`
  sem fallback de Streamlit; token ausente gera `PermissionError`. `allowed`
  também exige token.
- `backend/backup_manager.py`: `backup_global()` e `list_global_backups()` só
  rodam com `platform_admin=True`; `backup_tenant(tenant_id)`/
  `list_backups(tenant_id)`/`save_tenant_backup(tenant_id, payload)` tratam só
  o tenant informado (incluem arquivos de `IMG_DIR/<tenant_id>/`). O agendador
  (`backup_diario.py`) chama explicitamente a operação global de plataforma.
- `backend/legacy/utils/backup.py`: `create_backup(tenant_id, token)` e
  `ensure_daily_backup(tenant_id, token)` exportam apenas o tenant; não existe
  mais criação de backup global nesse módulo.

## Decisões tomadas
- Config fiscal por tenant (PK = tenant_id) e documento por `(tenant_id, numero_os)`;
  números de OS podem se repetir entre oficinas — a identidade é o par.
- Anexos legados não são apagados: são copiados para o diretório do tenant no
  backfill e continuam legíveis; gravações novas usam diretório por tenant. Um
  arquivo só pode estar vinculado a uma OS por tenant; `publico_no_portal` é
  gravado como 0 em anexos novos e **preservado** em anexos que permanecem na OS.
- Backups globais são operação de plataforma; a exportação por oficina é JSON
  (sem páginas de outros tenants) e não tem rota HTTP ainda.
- Token de plataforma é conta de sessão, não conta de domínio: `/auth/me` e
  gestão da própria conta funcionam; dados de oficina, nunca.

## Correções da revisão da Fase 2

- **ALTO 1:** backfill canonicaliza paths com IMG_DIR como base e `permite_path`
  usa a mesma resolução; anexos migrados aceitos em GET/PUT da OS.
- **MÉDIO 2:** arquivo legado compartilhado é copiado separadamente para
  `IMG_DIR/<A>` e `IMG_DIR/<B>`; cada tenant fica com um caminho próprio
  (teste com a mesma string legada para dois tenants).
- **MÉDIO 3:** `sincronizar_os` preserva `publico_no_portal` dos anexos que
  permanecem; só remove os que saíram da lista.
- **MÉDIO 4:** `create_backup`, `ensure_daily_backup` e `save_photos` têm token
  posicional obrigatório; `authorize(None)` continua recusado e testado.
- **MÉDIO 5:** teste A/B verifica conteúdo de `backup_tenant(A)`: sem cliente,
  chave PIX ou arquivo de fotos de B no payload.
- **BAIXO 6:** `_decode_paths` usa `json.loads` com fallback `ast.literal_eval`.
- **BAIXO 7:** titular do certificado tem CNPJ/CPF mascarado na resposta da API.
- **BAIXO 8:** testes acrescentaram POST/PUT/DELETE/PATCH de token de plataforma,
  `allow_headers` do CORS e simulação com CNPJ de A enviado por B.

## Correções finais da revisão

- `sincronizar_os` desvincula o caminho das demais OS do mesmo tenant antes de
  promover/inserir, preservando `publico_no_portal` (um arquivo, uma OS).
- `mascara_documento_no_titular` detecta CPF/CNPJ mesmo com pontuação
  (`12.345.678/0001-95`) e troca todos os dígitos por `*`.
- A cópia do backfill tem nome determinístico por `(tenant, path original)`;
  reexecução após falha reaproveita a cópia, sem duplicar arquivos ou linhas.

## Pontos em aberto (decisão do usuário)
1. **Leitura de fotos:** não há rota HTTP que sirva arquivos. Quando existir,
   deve exigir token da requisição ou link assinado com expiração; falta definir
   provedor/TTL e se o portal usará `publico_no_portal`.
2. **Download de backups:** `/api/admin/backups` apenas lista/cria cópias
   globais (plataforma). Não há endpoint de download nem de exportação por
   oficina via HTTP; é preciso decidir se a exportação JSON será exposta e como.
3. **Recuperação de senha da plataforma:** `/api/platform/login` usa a conta
   criada no bootstrap; fluxo de recuperação para admin da plataforma não existe.
4. Pendências da Fase 1 que seguem em aberto: reconfiguração local do
   `nfse_local.json` e rotação da senha do certificado A1 (ver
   `docs/T4_FASE1_NOTAS.md` e README).

## Comando e resultado exatos (raiz do repositório)

```
$ python -m unittest discover -s backend/tests -v
...
Ran 66 tests in 12.983s

OK
```

Última execução verificada (após as correções finais): 66 testes, 0 falhas,
0 erros, `LASTEXITCODE=0` (o tempo varia entre execuções). Durante a execução aparece um
`DeprecationWarning` do SQLAlchemy (`datetime.datetime.utcnow()`) e mensagens
de stdout do teste de configuração de certificado — não são falhas.
