"""The route for vaccinations typed from the booklet (design: BookletText), for when the
photos were not read: POST /api/booklet/text goes through seams.extract_booklet_text and returns
the same ExtractResult as the photos, so the rest of the flow does not care where records came
from. The reader itself is tested in test_booklet_text.py (Pasha)."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from contracts import ExtractResult, VaccinationRecord, seams
from contracts.booklet import MAX_TEXT_CHARS

TYPED = "Tetanus/Diphtherie 03.2015\nGürtelrose 2023, 2 Dosen"


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


def fake_reader(monkeypatch) -> list:
    seen: list = []

    def read(text: str, lang: str, as_of: date) -> ExtractResult:
        seen.append((text, lang, as_of))
        record = VaccinationRecord(id="t1", date="2015-03-01", antigens=["dtp"], source="manual")
        return ExtractResult(entries=[record], warnings=[], snapshot_id="kb-test")

    monkeypatch.setattr(seams, "extract_booklet_text", read)
    return seen


def test_typed_vaccinations_go_to_the_reader(client, monkeypatch) -> None:
    seen = fake_reader(monkeypatch)
    res = client.post("/api/booklet/text", json={"text": TYPED, "lang": "fr"})
    assert res.status_code == 200, res.text
    assert res.json()["entries"][0]["source"] == "manual"
    text, lang, as_of = seen[0]
    assert text == TYPED and lang == "fr" and isinstance(as_of, date)


def test_without_the_reader_typed_text_is_unavailable(client) -> None:
    # Like the photos: the mock answers booklet B2 for any text, never show that as a reading.
    res = client.post("/api/booklet/text", json={"text": TYPED, "lang": "de"})
    assert res.status_code == 503
    assert res.json() == {"detail": "Booklet reader not connected"}


@pytest.mark.parametrize("text", ["", "   \n ", "x" * (MAX_TEXT_CHARS + 1)])
def test_empty_or_endless_text_is_refused(client, monkeypatch, text) -> None:
    fake_reader(monkeypatch)
    res = client.post("/api/booklet/text", json={"text": text, "lang": "de"})
    assert res.status_code == 422


def test_the_route_is_in_the_contract(client) -> None:
    schema = client.get("/openapi.json").json()
    assert "/api/booklet/text" in schema["paths"]
    assert "BookletTextRequest" in schema["components"]["schemas"]
