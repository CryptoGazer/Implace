"""Health check: API up; database and pgvector when DATABASE_URL is set."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app.settings import get_settings

router = APIRouter()


class Health(BaseModel):
    status: Literal["ok"]
    db: Literal["ok", "unconfigured", "error"]
    vector: bool | None


def _check_db(url: str) -> Health:
    import psycopg

    try:
        with psycopg.connect(url, connect_timeout=3) as conn:
            row = conn.execute("SELECT 1 FROM pg_extension WHERE extname = 'vector'").fetchone()
        return Health(status="ok", db="ok", vector=row is not None)
    except psycopg.Error:
        return Health(status="ok", db="error", vector=None)


@router.get("/health")
def health() -> Health:
    url = get_settings().database_url
    if not url:
        return Health(status="ok", db="unconfigured", vector=None)
    return _check_db(url)
