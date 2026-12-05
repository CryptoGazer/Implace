"""Apply db/migrations/*.sql in name order, each once, each in its own transaction.

Run from the repo root (uses the API environment, which has psycopg):
    cd services/api && uv run python ../../db/migrate.py          # DATABASE_URL from .env or env
    cd services/api && uv run python ../../db/migrate.py --status
Works the same on local Postgres, Neon or Supabase: the only input is DATABASE_URL.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = Path(__file__).parent / "migrations"


def database_url() -> str:
    url = os.environ.get("DATABASE_URL", "")
    env = ROOT / ".env"
    if not url and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("DATABASE_URL="):
                url = line.split("=", 1)[1].strip()
    if not url:
        sys.exit("DATABASE_URL is not set (env or repo-root .env)")
    return url


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true", help="list applied and pending migrations")
    args = ap.parse_args()

    files = sorted(MIGRATIONS.glob("*.sql"))
    with psycopg.connect(database_url(), autocommit=True) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations "
            "(name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}
        for f in files:
            if f.name in done:
                if args.status:
                    print(f"applied  {f.name}")
                continue
            if args.status:
                print(f"pending  {f.name}")
                continue
            with conn.transaction():
                conn.execute(f.read_text(encoding="utf-8"))
                conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (f.name,))
            print(f"applied  {f.name}")


if __name__ == "__main__":
    main()
