"""Read-only smoke check for the prepared Revix PostgreSQL backend."""
import os
import sys
from pathlib import Path
from sqlalchemy import text

if os.getenv("REVIX_DATABASE_BACKEND") != "postgresql":
    sys.exit("Set REVIX_DATABASE_BACKEND=postgresql for the smoke check")
if not os.getenv("DATABASE_URL"):
    sys.exit("DATABASE_URL is required")

sys.path.insert(0, str(Path(__file__).resolve().parent / "legacy"))
from database.models import engine
from security.store import Store

expected = {
    "users", "sessions", "audit", "password_recovery", "ordens_servico",
    "livro_caixa", "bg_recebimentos", "bg_sequencias", "bg_eventos",
    "agenda_contas", "nfse_prestador_config", "nfse_documento_os",
}
with engine.connect() as conn:
    names = set(conn.execute(text(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = 'revix' AND table_type = 'BASE TABLE'"
    )).scalars())
    if missing := expected - names:
        sys.exit("Missing tables: " + ", ".join(sorted(missing)))
store = Store("unused-in-postgres-mode")
print(f"PASS: {len(expected)} required tables exist")
print("PASS: auth initialized =", store.initialized())
print("No records modified")
