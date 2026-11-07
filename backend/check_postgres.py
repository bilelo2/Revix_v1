"""Read-only Supabase PostgreSQL connectivity check. No schema/data changes."""
import os
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


def main() -> int:
    raw = os.environ.get("DATABASE_URL", "").strip()
    if not raw:
        print("ERROR: DATABASE_URL is not configured.")
        return 2

    try:
        url = make_url(raw)
        if url.get_backend_name() != "postgresql":
            print("ERROR: DATABASE_URL must be a PostgreSQL connection URL.")
            return 2

        # Preserve URL-encoded credentials and pooler host while using psycopg 3.
        url = url.set(drivername="postgresql+psycopg")
        engine = create_engine(
            url,
            pool_pre_ping=True,
            connect_args={"connect_timeout": 10, "sslmode": "require"},
        )
        try:
            with engine.connect() as connection:
                result = connection.execute(text("SELECT 1")).scalar_one()
            if result != 1:
                print("ERROR: Unexpected PostgreSQL test result.")
                return 1
            print("SUCCESS: PostgreSQL connection established; SELECT 1 returned 1.")
            print("No tables or data were modified.")
            return 0
        finally:
            engine.dispose()
    except Exception as exc:
        # Do not print exception details: driver errors can contain connection data.
        print(f"ERROR: PostgreSQL connection test failed ({type(exc).__name__}).")
        return 1


if __name__ == "__main__":
    sys.exit(main())
