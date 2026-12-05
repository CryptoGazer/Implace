"""Apply SQL migrations from db/migrations in order: `uv run python -m app.db.migrate`."""

import sys
from dataclasses import dataclass
from pathlib import Path

import psycopg

from app.settings import get_settings

MIGRATIONS_DIR = Path(__file__).resolve().parents[4] / "db" / "migrations"


@dataclass(frozen=True)
class Migration:
    version: str
    path: Path


def list_migrations(directory: Path) -> list[Migration]:
    """`NNN_name.sql` files sorted by version."""
    files = sorted(p for p in directory.glob("*.sql") if p.name[:3].isdigit())
    return [Migration(version=p.name[:3], path=p) for p in files]


def apply_migrations(conn: psycopg.Connection, directory: Path = MIGRATIONS_DIR) -> list[str]:
    """Apply pending migrations, each in its own transaction. Returns applied versions."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        " version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
    )
    done = {r[0] for r in conn.execute("SELECT version FROM schema_migrations")}
    applied = []
    for migration in list_migrations(directory):
        if migration.version in done:
            continue
        with conn.transaction():
            conn.execute(migration.path.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO schema_migrations (version) VALUES (%s)", [migration.version])
        applied.append(migration.version)
    return applied


def main() -> int:
    url = get_settings().database_url
    if not url:
        print("DATABASE_URL is not set (root .env)", file=sys.stderr)
        return 1
    with psycopg.connect(url, autocommit=True) as conn:
        applied = apply_migrations(conn)
    print(f"applied: {', '.join(applied) or 'nothing (up to date)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
