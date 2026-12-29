#!/usr/bin/env python3
"""Create the local Postgres database from DATABASE_URL and apply schema.sql."""

from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import urlparse, urlunparse

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = Path(__file__).with_name("schema.sql")
sys.path.insert(0, str(ROOT / "backend"))

from dotenv import load_dotenv  # noqa: E402
from psycopg import sql  # noqa: E402

load_dotenv(ROOT / ".env")

from app.config import settings  # noqa: E402
import psycopg  # noqa: E402


def admin_url(database_url: str) -> tuple[str, str]:
    parsed = urlparse(database_url)
    db_name = (parsed.path or "/").lstrip("/")
    if not db_name:
        raise SystemExit("DATABASE_URL must include a database name, e.g. .../qatestinghub")
    admin = parsed._replace(path="/postgres")
    return urlunparse(admin), db_name


def main() -> None:
    if not settings.database_url:
        raise SystemExit("DATABASE_URL is not set. Copy .env.example to .env first.")
    if not SCHEMA.exists():
        raise SystemExit(f"Schema file not found: {SCHEMA}")

    maintenance_url, db_name = admin_url(settings.database_url)
    print(f"Creating database '{db_name}' if it does not exist...")

    with psycopg.connect(maintenance_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,))
            if cur.fetchone() is None:
                cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db_name)))
                print(f"Created database '{db_name}'.")
            else:
                print(f"Database '{db_name}' already exists.")

    schema_sql = SCHEMA.read_text(encoding="utf-8")
    print(f"Applying {SCHEMA.relative_to(ROOT)}...")
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        conn.execute(schema_sql)
        n = conn.execute("SELECT COUNT(*) FROM roles").fetchone()[0]
    print(f"Done. '{db_name}' is ready ({n} role row(s)).")


if __name__ == "__main__":
    main()
