# Revix — Auditoria consolidada (2026-12-20)

Base auditada: `origin/main` @ `23bcd7f` (cópia limpa). Modo somente leitura. Nenhum commit.
5 agentes: Banco, Segurança, Android, Frontend, QA/DevOps. Achados principais conferidos à mão.

## 1. Ações imediatas (antes de qualquer outra coisa)

| # | Severidade | Achado | Ação |
|---|---|---|---|
| 1 | CRÍTICA | Senha do certificado A1 (`cert_password` em `nfse_local.json`) no histórico (`4d92758`, `c37688d`). Ainda presente no arquivo atual das branches `feature/postgresql-fresh-start`, `fix/vercel-fastapi-login`, `chore/supabase-connection-check`. | Trocar senha / reemitir certificado. Depois limpar histórico (`git filter-repo`) + force-push em todas as branches. |
| 2 | ALTA | `main` local está 7 commits atrás e ainda **rastreia** `backend/nfse_local.json` com a senha. | Não commitar desta pasta. Atualizar `main`, tirar senha do arquivo, `git rm --cached`. |
| 3 | ALTA | Railway: dados em `BG_DATA_DIR` (padrão dentro do código). Sem volume, cada deploy apaga bancos, fotos, sessões e segredo de refresh. | Confirmar volume + `BG_DATA_DIR` + `BG_REFRESH_SECRET` no painel. |
| 4 | ALTA | `POST /api/setup` sem auth enquanto não inicializado. Banco apagado = qualquer um cria admin. | Exigir token de instalação. |
| 5 | MÉDIA | Banco SQLite versionado: `backend/legacy/dados/backups/antes_migracao_20261019T222201982051.db` (1 OS, 2 recebimentos). | Confirmar se é dado real; remover do repo e do histórico. |
| 6 | — | Alteração local não commitada em `backend/main.py`: duas linhas soltas (`desconto_tipo`, `desconto_valor = Field(...)`) fora de modelo. | Descartar ou mover para o modelo certo. |

## 2. Auditoria anterior: o que confere

| Afirmação | Veredito |
|---|---|
| PR #2 não serve para merge | **CONFIRMADO.** Branch `feature/postgresql-fresh-start`: base antiga (antes do multi-oficina), 12 commits atrás, conflito em 7 arquivos, schema de oficina única, sem `tenant_id`, faltam 11 tabelas. |
| `init_postgres.py` incompleto | **PARCIAL.** Só existe na branch. Na `main` só há `check_postgres.py` (`SELECT 1`). |
| Componentes presos ao SQLite | **CONFIRMADO e pior:** 100% SQLite. Nenhum caminho para PG na `main`. |
| Senha do A1 no histórico | **CONFIRMADO.** |
| Android: URL `example.invalid` | **CONFIRMADO e pior:** o `gradle.properties` versionado já fixa a URL inválida; release não valida. |
| Android: keystore fora do repo | **CONFIRMADO.** Nenhum segredo versionado. |
| Frontend: tokens em `sessionStorage` | **CONFIRMADO.** |
| 23 / 5 / 6 arquivos de teste | **CONFIRMADO.** Android sem `androidTest`. |
| Sem CI | **CONFIRMADO.** Não existe `.github/`. |
| Sem config Railway/Vercel versionada | **CONFIRMADO.** |

## 3. Testes rodados de verdade

- Backend: **127 testes ok, 0 falhas** (+102 subtests), 49,8 s. `pytest` não está em `requirements-dev.txt`.
- Frontend: `tsc` ok, `build` ok (chunk 515 kB), **18 testes vitest ok**.
- Android: não compilado (JDK 17 disponível).

## 4. Achados novos (fora da auditoria anterior)

### Banco / backend
- 21 tabelas em dois arquivos: `oficina.db` e `usuarios.db`. Sem transação entre eles.
- Isolamento só na aplicação (coluna `tenant_id` + filtro ORM). Sem RLS — no Supabase, acesso direto vê todas as oficinas.
- Código usa recursos do SQLite: `BEGIN IMMEDIATE`, `INSERT OR IGNORE/REPLACE`, `PRAGMA`, datas como TEXT/REAL.
- Fotos e PDF do portal em disco local.
- Backup cai no mesmo disco dos dados; fotos fora do backup global; agendamento só no Windows. Na prática, sem backup externo.
- `/api/health` só checa `usuarios.db`.
- Sem `.env.example`.

### Segurança
- Sem rate limit por IP no login (só bloqueio por conta → spraying e bloqueio de contas alheias).
- `validate-dps`: `xsd_path` vem do cliente.
- Certificado fiscal é global, não por oficina.
- `.gitignore` raiz sem `*.pfx`, `*.p12`, `*.jks`, `*.pem`, `.env.*`.
- Pontos fortes: token opaco com hash, refresh com rotação e detecção de reuso, scrypt, CORS restrito, tenant sempre da sessão, upload de fotos bem validado.

### Android
- Room com `fallbackToDestructiveMigration()` + `exportSchema = false`: atualização de schema **apaga a fila offline**.
- `POST /photos` sem idempotência no backend: retry pode duplicar foto.
- Login com oficina vazia cai na oficina padrão (`main.py:360`).
- `security-crypto` alpha e descontinuado.
- Contrato com API: os 9 endpoints existem e batem.

### Frontend
- Tela de Backups morta: front libera para admin da oficina, backend exige conta de plataforma.
- Telas de NFS-e visíveis para gerente/financeiro, backend exige admin; 403 engolido.
- Sem `VITE_API_BASE_URL`, front chama `/api` na própria Vercel e recebe HTML. Portal `/v/` idem.
- Upload de foto não incrementa `versao`: salvar OS com lista velha apaga registro de foto alheia.
- Conflito de versão volta como 422, front não recarrega.
- Permissão é por papel (administrador, gerente, atendimento, mecânico, financeiro), não por nome.

### Mobile Ionic (`mobile/`, não versionado)
- Esqueleto Capacitor duplicando login e OS. Pode ser arquivado.

## 5. Plano revisado

- **Fase 0 (agora):** itens 1–6 da seção 1.
- **Fase A:** CI (backend pytest, frontend vitest+build, android unit+lint, gitleaks). Proteção de branch.
- **Fase B — PostgreSQL:** reconstruir a partir da `main` atual. Alembic. Um banco só. `tenant_id NOT NULL` em tudo + RLS (`SET LOCAL app.tenant_id`) em schema privado. Fotos/PDF no Supabase Storage. ETL SQLite→PG com contagem por tenant. Backup = PITR Supabase + export por oficina. Usar a branch do PR #2 só como referência (`pg_compat`, advisory locks).
- **Fase C — Backend:** rate limit no login, token no `/api/setup`, idempotência em `/photos`, `versao` no upload de foto, 409 para conflito, tenant obrigatório no login, health completo.
- **Fase D — Web:** permissões de Backup e NFS-e, falhar build sem `VITE_API_BASE_URL`, `vercel.json` para `/v/*`.
- **Fase E — Android:** falhar release com URL `.invalid`, migrações Room reais (`exportSchema = true`), keystore, APK assinado.
- **Fase F — Homologação:** duas oficinas simultâneas, restart, restauração de backup.

## Decisões pendentes do usuário

1. Destino dos dados: banco limpo ou migrar SQLite existente? (Recomendado: avaliar o SQLite de produção do Railway primeiro.)
2. Repositório é público? Se sim, a senha do A1 está exposta agora.
3. Autoriza reescrever o histórico do git (force-push)?
