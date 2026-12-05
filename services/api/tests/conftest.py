"""Shared fixtures. DB tests need TEST_DATABASE_URL and run in a throwaway schema."""

import os
import uuid
from collections.abc import Iterator

import pytest
from dotenv import dotenv_values

from app.settings import ROOT_ENV

# Environment first (CI), then the repo-root .env (local runs without exporting anything).
TEST_DATABASE_URL = (
    os.environ.get("TEST_DATABASE_URL") or dotenv_values(ROOT_ENV).get("TEST_DATABASE_URL") or ""
).replace("postgresql+psycopg://", "postgresql://", 1)

requires_db = pytest.mark.skipif(not TEST_DATABASE_URL, reason="TEST_DATABASE_URL not set")


@pytest.fixture(autouse=True)
def _offline_ai(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """No test calls Nebius, whatever the local .env holds: the AI seams use their mocks."""
    from llm.client import get_llm_settings

    monkeypatch.setenv("NEBIUS_API_KEY", "")
    get_llm_settings.cache_clear()
    yield
    get_llm_settings.cache_clear()


@pytest.fixture(autouse=True)
def _no_sign_in(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Sign-in is off in tests, whatever the local .env holds; test_auth.py turns it on."""
    from app.auth import get_auth_settings

    monkeypatch.setenv("AUTH_USERS", "")
    get_auth_settings.cache_clear()
    yield
    get_auth_settings.cache_clear()


@pytest.fixture(autouse=True)
def _offline_voice(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """No test calls ElevenLabs, whatever the local .env holds; test_voice.py sets a fake key."""
    from app.routes.voice import get_voice_settings

    monkeypatch.setenv("ELEVENLABS_API_KEY", "")
    get_voice_settings.cache_clear()
    yield
    get_voice_settings.cache_clear()


@pytest.fixture
def db_conn() -> Iterator["object"]:
    """Connection whose search_path points at a fresh schema; dropped afterwards.

    Never touches existing tables, so it is safe even against a shared dev database.
    """
    import psycopg

    schema = f"test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as conn:
        conn.execute(f'CREATE SCHEMA "{schema}"')
        conn.execute(f'SET search_path TO "{schema}", public')
        try:
            yield conn
        finally:
            conn.execute(f'DROP SCHEMA "{schema}" CASCADE')
