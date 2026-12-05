"""Knowledge base over HTTP: /api/source opens a versioned passage (D01@v2:p43:2)."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


def test_knowledge_base_source_by_versioned_id(client: TestClient, monkeypatch) -> None:
    from contracts import SourceChunk
    from kb import store

    chunk = SourceChunk(
        id="D01@v2:p43:2", doc="D01", version="Stand Februar 2026", date="2026-02-01", page=43,
        text="Die gleichzeitige Verabreichung ...",
    )  # fmt: skip
    monkeypatch.setattr(store, "run", lambda fn: chunk)
    res = client.get("/api/source/D01@v2:p43:2")
    assert res.status_code == 200 and res.json()["page"] == 43
    monkeypatch.setattr(store, "run", lambda fn: None)
    assert client.get("/api/source/D01@v2:p99:9").status_code == 404

    def down(fn):
        raise store.KnowledgeBaseUnavailable("no database")

    monkeypatch.setattr(store, "run", down)
    assert client.get("/api/source/D01@v2:p43:2").status_code == 503
