"""Small DB-API compatibility adapter during the Revix SQLite -> PostgreSQL transition.
Only use with the SQL statements in this application, not arbitrary SQLite SQL.
"""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

def is_postgres():
    return os.getenv("REVIX_DATABASE_BACKEND") == "postgresql"

class Row(dict):
    def __init__(self, columns, values):
        super().__init__(zip(columns, values))
        self._values = tuple(values)
    def __getitem__(self, key):
        return self._values[key] if isinstance(key, int) else super().__getitem__(key)

class Result:
    def __init__(self, cur, lastrowid=None):
        self.cur = cur
        self.rowcount = cur.rowcount
        self.lastrowid = lastrowid
    def fetchone(self):
        row = self.cur.fetchone()
        return None if row is None else Row([c.name for c in self.cur.description], row)
    def fetchall(self):
        rows = self.cur.fetchall()
        names = [c.name for c in self.cur.description]
        return [Row(names, r) for r in rows]
    def __iter__(self):
        return iter(self.fetchall())

class PgConn:
    def __init__(self, raw):
        self.raw = raw
    def execute(self, sql, args=()):
        statement = sql.strip()
        if statement.upper() == "BEGIN IMMEDIATE":
            # Serialize critical writers, equivalent to the global SQLite write lock.
            cur = self.raw.execute("SELECT pg_advisory_xact_lock(529101)")
            return Result(cur)
        if statement.upper().startswith("PRAGMA"):
            raise RuntimeError("SQLite PRAGMA is not supported in PostgreSQL mode")
        statement = statement.replace("?", "%s")
        insert_id = statement.lstrip().upper().startswith("INSERT INTO ") and "RETURNING" not in statement.upper()
        if insert_id:
            import re
            match = re.match(r"INSERT\s+INTO\s+([a-zA-Z_][a-zA-Z_0-9]*)", statement, flags=re.I)
            if match and match.group(1).lower() in {"users", "audit", "agenda_contas"}:
                statement += " RETURNING id"
                cur = self.raw.execute(statement, args)
                row = cur.fetchone()
                return ResultWithId(cur, row[0])
        return Result(self.raw.execute(statement, args))
    def executescript(self, sql):
        raise RuntimeError("Schema must be initialized using init_postgres.py")

class ResultWithId(Result):
    def __init__(self, cur, value):
        super().__init__(cur, value)

@contextmanager
def db_connection(sqlite_path=None):
    if is_postgres():
        import psycopg
        from sqlalchemy.engine import make_url
        parsed = make_url(os.environ["DATABASE_URL"])
        if parsed.get_backend_name() != "postgresql":
            raise RuntimeError("Expected a PostgreSQL DATABASE_URL")
        with psycopg.connect(
            host=parsed.host, port=parsed.port or 5432,
            user=parsed.username, password=parsed.password,
            dbname=parsed.database, sslmode="require",
            options="-c search_path=revix,public", connect_timeout=10
        ) as raw:
            yield PgConn(raw)
    else:
        if sqlite_path is None:
            raise RuntimeError("Missing SQLite database path")
        db = sqlite3.connect(sqlite_path, timeout=20)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()
