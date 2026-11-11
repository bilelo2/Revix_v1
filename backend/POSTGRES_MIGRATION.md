# PostgreSQL integration status (staging only)

A PostgreSQL compatibility layer was added to `legacy/pg_compat.py`. Authentication, agenda, fiscal records and SQLAlchemy OS/finance are now routed to PostgreSQL when `REVIX_DATABASE_BACKEND=postgresql`. Existing SQLite is still the default.

**Not production-ready:** this branch has not passed end-to-end tests, PostgreSQL backups are not configured, local OS photos are not durable, and the app's recovery secret must be configured on Railway.

### Staging checklist

1. Use an isolated Railway **staging** service with this branch. Never enable `REVIX_DATABASE_BACKEND` on the production service yet.
2. Configure `DATABASE_URL` (Session pooler URI), `REVIX_DATABASE_BACKEND=postgresql`, and a stable random `BG_RECOVERY_SECRET` (at least 32 characters) as **private backend secrets**, never in Vercel.
3. Confirm the intended Supabase DB already has 12 tables in the `revix` schema. Do **not** re-run `init_postgres.py`.
4. Run `/app/.venv/bin/python smoke_pg.py` in staging; this is read-only.
5. Verify `/api/health`, initial administrator setup, login, logout, access permissions, password reset/recovery, OS creation/edition/discount, finance, agenda and fiscal settings, plus persistence after restart. Use only fictional sample data. Do not expose staging setup publicly during tests.
6. Configure PostgreSQL backups/restore tests and durable attachment storage before production use.
7. Keep the pull request in draft until tests pass. The app currently returns HTTP 503 for legacy backup endpoints in PostgreSQL mode instead of pretending to create a valid backup.

### Notes
- The adapter targets the SQL used in this repository; it is not a generic SQLite-to-Postgres emulator.
- Staging runs real SQL writes after first admin setup, unlike the read-only smoke test.
- Supabase Auth users are **not** the same as Revix `revix.users`; do not manually create Supabase Auth users.

---
# Revix – PostgreSQL fresh start (PREPARATION ONLY)

This branch prepares an isolated PostgreSQL schema on the already configured Supabase database. **It is not ready to replace the SQLite-backed API.**

## Current status
- Railway `DATABASE_URL` has been tested independently with `SELECT 1`.
- `backend/legacy/database/models.py` now has an explicit PostgreSQL schema-preparation mode, with the normal SQLite behavior unchanged.
- `backend/init_postgres.py` creates fresh application tables in the **revix** schema only, and refuses to run unless the schema has no tables.
- Nothing creates default accounts or migrates old data.
- The table layout reflects the application's current ORM and raw SQLite modules, but it has not yet been fully integration-tested.

## Before attempting initialization
1. Review schema and take a Supabase database backup.
2. Ensure `DATABASE_URL` points to the intended fresh Supabase project, never expose it to Vercel.
3. Review the table definitions (especially financial/fiscal fields).
4. Use a separate test environment/service. Do not replace the production start command.
5. To initialize *manually*, using the backend as current directory:
   ```sh
   REVIX_CONFIRM_EMPTY_SCHEMA=YES /app/.venv/bin/python init_postgres.py
   ```
   This **writes** tables, unlike `check_postgres.py`.

## Production blockers (must be implemented and tested before switching)
- `security/store.py` runs sqlite3 directly, uses `?` placeholders, PRAGMA, SQLite transactions and `.lastrowid`; move to PostgreSQL while preserving password hashing, token sessions, admin bootstrap and recovery-key persistence.
- `database/services.py` uses `BEGIN IMMEDIATE` and cross-database reads against `users`; replace with PostgreSQL-safe transactions and queries.
- `agenda_financeira.py` and `fiscal_registry.py` run direct SQLite commands and require PostgreSQL replacements.
- `backup_manager.py` only creates SQLite copies; replace with a suitable PostgreSQL backup/restore strategy before handling real data.
- Recovery secret `.bg_recovery_secret` is a local file, so persist it as a secret in an environment variable or secure secret store with rotation and recovery procedures.
- Test all workflows, including setup/login/logout, OS, discounts, finance, agenda, fiscal settings, user recovery, multi-replica concurrency, redeploy persistence, CORS and frontend API URL.
- Do not enable `REVIX_DATABASE_BACKEND=postgresql` for the running API until all blockers are complete.

## Supabase security
- The `revix` schema keeps application tables outside the Supabase exposed `public` schema.
- Database credentials remain on Railway only.
- RLS for any future Data API exposure must be designed before granting Supabase API roles access; the current backend uses a trusted PostgreSQL role.

This is intentionally a staged change, not a completed migration.
