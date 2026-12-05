"""HTTP layer: every contract endpoint answers on mocks; health works without a DB."""

import tempfile

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.routes.booklet import MAX_IMAGE_BYTES
from app.settings import get_settings
from contracts import ExtractResult, seams
from contracts.fixtures import load_b2
from tests.conftest import TEST_DATABASE_URL, requires_db


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("DATABASE_URL", "")
    get_settings.cache_clear()
    return TestClient(create_app())


def test_health_without_db(client: TestClient) -> None:
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "db": "unconfigured", "vector": None}


def test_assess_runs_the_engine_on_b2(client: TestClient) -> None:
    body = load_b2().request.model_dump(mode="json")
    res = client.post("/api/assess", json=body)
    assert res.status_code == 200
    data = res.json()
    assert data["snapshot_id"].startswith("rules-")
    assert len(data["vaccines"]) == 7
    assert "rsv_high_risk" in [q["fact"] for q in data["questions"]]


def test_assess_answers_remove_questions(client: TestClient) -> None:
    body = load_b2().request.model_dump(mode="json")
    body["facts"] = {"rsv_high_risk": True}
    data = client.post("/api/assess", json=body).json()
    assert "rsv_high_risk" not in [q["fact"] for q in data["questions"]]


def test_assess_rejects_bad_input(client: TestClient) -> None:
    body = load_b2().request.model_dump(mode="json")
    del body["pharmacy_canton"]
    assert client.post("/api/assess", json=body).status_code == 422


def test_assess_rejects_unknown_vaccine(client: TestClient) -> None:
    body = load_b2().request.model_dump(mode="json")
    body["records"][0]["antigens"] = ["flu"]
    assert client.post("/api/assess", json=body).status_code == 422


def photo(size: int = 10) -> list:
    return [("images", ("p1.jpg", b"x" * size, "image/jpeg"))]


def fake_reader(monkeypatch: pytest.MonkeyPatch) -> list:
    seen: list = []

    def read(images: list[bytes]) -> ExtractResult:
        seen.extend(images)
        return ExtractResult(entries=[], snapshot_id="kb-test")

    monkeypatch.setattr(seams, "extract_booklet", read)
    return seen


def test_booklet_upload_without_reader_is_unavailable(client: TestClient) -> None:
    # The mock reader would hand back booklet B2 for any photo: never show that as a result.
    assert client.post("/api/booklet/extract", files=photo()).status_code == 503


def test_booklet_upload_goes_to_the_reader(client, monkeypatch) -> None:
    seen = fake_reader(monkeypatch)
    res = client.post("/api/booklet/extract", files=photo())
    assert res.status_code == 200 and seen == [b"x" * 10]


def test_booklet_demo_is_its_own_endpoint(client: TestClient) -> None:
    data = client.get("/api/booklet/demo").json()
    assert len(data["entries"]) == 7 and data["birth_date"] == "1959-08-02"


def test_phone_photo_stays_in_memory(client, monkeypatch) -> None:
    fake_reader(monkeypatch)

    def to_disk(self) -> None:
        raise AssertionError("upload spooled to a temporary file")

    monkeypatch.setattr(tempfile.SpooledTemporaryFile, "rollover", to_disk)
    res = client.post("/api/booklet/extract", files=photo(8 * 1024 * 1024))
    assert res.status_code == 200


def test_oversized_photo_is_rejected(client, monkeypatch) -> None:
    fake_reader(monkeypatch)
    res = client.post("/api/booklet/extract", files=photo(MAX_IMAGE_BYTES + 1))
    assert res.status_code == 413


def test_every_assess_citation_opens_as_source(client: TestClient) -> None:
    body = load_b2().request.model_dump(mode="json")
    citations = client.post("/api/assess", json=body).json()["citations"]
    assert any(cid.startswith("canton.") for cid in citations)
    for cid, c in citations.items():
        res = client.get(f"/api/source/{cid}")
        assert res.status_code == 200, cid
        assert res.json()["text"] == c["quote"]


def test_ask_returns_answer(client, monkeypatch) -> None:
    # A connected parser (a fresh parse, not the cached B2 mock, which is a 503: test_ask_steps).
    parse = load_b2().parsed.model_copy()
    monkeypatch.setattr(seams, "parse_question", lambda text, lang: parse)
    res = client.post("/api/ask", json={"question": "Pneumo in NE?", "lang": "fr"})
    assert res.status_code == 200
    assert res.json()["kind"] in {"rules", "rag", "unknown"}


def test_source_known_and_unknown(client: TestClient) -> None:
    assert client.get("/api/source/D01:p15:1.5a").json()["page"] == 15
    assert client.get("/api/source/nope").status_code == 404


def test_server_timing_header(client: TestClient) -> None:
    assert client.get("/api/health").headers["server-timing"].startswith("app;dur=")


def test_server_timing_on_404(client: TestClient) -> None:
    assert "server-timing" in client.get("/api/source/nope").headers


def test_openapi_lists_all_routes(client: TestClient) -> None:
    paths = set(client.get("/openapi.json").json()["paths"])
    expected = {
        "/api/health",
        "/api/assess",
        "/api/booklet/extract",
        "/api/ask",
        "/api/source/{chunk_id}",
        "/api/explainer/{vaccine}",
        "/api/admin/sources",
        "/api/admin/sources/{source_id}/check",
        "/api/admin/versions",
        "/api/admin/changes/{change_id}",
        "/api/admin/changes/{change_id}/approve",
        "/api/admin/snapshots/{snapshot_id}/activate",
    }
    assert expected <= paths


def test_cors_allows_localhost_3000(client: TestClient) -> None:
    res = client.options(
        "/api/assess",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "POST"},
    )
    assert res.headers["access-control-allow-origin"] == "http://localhost:3000"


@requires_db
def test_health_with_db(monkeypatch: pytest.MonkeyPatch) -> None:
    import psycopg

    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    get_settings.cache_clear()
    res = TestClient(create_app()).get("/api/health")
    assert res.json() == {"status": "ok", "db": "ok", "vector": True}


def test_health_with_unreachable_db(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://nobody@127.0.0.1:1/none")
    get_settings.cache_clear()
    res = TestClient(create_app()).get("/api/health")
    assert res.status_code == 200
    assert res.json()["db"] == "error"
