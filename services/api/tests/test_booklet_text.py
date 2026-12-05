"""Booklet entries typed by the pharmacist -> the same ExtractResult as a photo (no network)."""

from datetime import date

import pytest

from booklet import reader
from booklet import text as typed
from contracts import Lang, seams
from contracts.fixtures import MOCK_SNAPSHOT_ID
from llm.client import LLMResult, LLMSettings, route

TODAY = date(2026, 12, 5)


def row(sec: str, prod: str | None, d_raw: str, d: str | None, note: str | None = None) -> dict:
    return {"sec": sec, "d_raw": d_raw, "d": d, "prod": prod, "lot": None, "src": "hand",
            "note": note, "conf": 0.95}  # fmt: skip


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> dict:
    """Fake text model: returns state['reply']; records what it was asked."""
    state: dict = {"calls": [], "reply": {"birth": None, "entries": []}}

    def fake(role, messages, schema, max_tokens):
        state["calls"].append({"role": role, "schema": schema, "text": messages[0]["content"]})
        return LLMResult(state["reply"], "deepseek", 1.0, False)

    monkeypatch.setattr(typed, "chat_json", fake)
    return state


def test_without_a_key_the_seam_returns_the_mock_the_route_answers_503() -> None:
    assert (
        seams.extract_booklet_text("Boostrix 2019", Lang.DE, TODAY).snapshot_id == MOCK_SNAPSHOT_ID
    )


def test_typed_rows_become_manual_records_like_a_photo(model: dict) -> None:
    model["reply"] = {
        "birth": "14.05.1958",
        "entries": [
            row("Tetanus", "Boostrix", "12.03.2019", "2019-03-12"),
            row("Grippe", None, "Okt 2024", "2024-10"),  # the line's vaccine is the product
            row("Tetanus", "Boostrix", "12.03.2019", "2019-03-12"),  # typed twice
            row("Tetanus", "Tetanus", "ca. 2009", "2009", note="lt. Pat."),
        ],
    }
    res = typed.extract("geb. 14.05.1958\nBoostrix 12.03.2019 ...", Lang.DE, TODAY, "snap-1")
    assert [r.id for r in res.entries] == ["t1", "t2", "t3"]
    assert {r.source for r in res.entries} == {"manual"} and {r.page for r in res.entries} == {None}
    boostrix, flu, tetanus = res.entries
    assert boostrix.antigens == ["dtp"] and boostrix.date == date(2019, 3, 12)
    assert flu.antigens == ["influenza"] and flu.product_raw == "Grippe"
    assert "unknown_product" not in flu.flags and "month_only" in flu.flags
    assert tetanus.evidence == "self_reported"
    assert res.birth_date == date(1958, 5, 14) and res.birth_date_raw == "14.05.1958"
    assert res.warnings == ["duplicates_merged:1"] and res.snapshot_id == "snap-1"
    [call] = model["calls"]
    assert call["role"] == "booklet_text" and call["schema"] is reader.SCHEMA
    assert "Boostrix 12.03.2019" in call["text"] and TODAY.isoformat() in call["text"]


def test_explicit_multiple_dates_survive_in_order(model):
    res = typed.extract("Shingrix 03.2021 und 06.2021", Lang.DE, TODAY, "s")
    assert [r.date for r in res.entries] == [date(2021, 3, 1), date(2021, 6, 1)]


def test_empty_text_needs_no_model_call(model: dict) -> None:
    res = typed.extract("   \n ", Lang.FR, TODAY, "snap-1")
    assert res.entries == [] and res.warnings == ["no_entries"] and model["calls"] == []


def test_text_without_doses_says_so(model: dict) -> None:
    assert typed.extract("Allergie: Penicillin", Lang.DE, TODAY, "s").warnings == ["no_entries"]


def test_too_long_text_is_cut_and_said(model: dict) -> None:
    res = typed.extract("Boostrix 2019\n" * 1000, Lang.DE, TODAY, "s")
    assert res.warnings[0] == "text_too_long"
    assert len(model["calls"][0]["text"]) < typed.MAX_CHARS + 2000


def test_booklet_text_role_has_its_own_timeout() -> None:
    s = LLMSettings(_env_file=None)
    assert route("booklet_text", s) == (
        "deepseek-ai/DeepSeek-V4.1-Flash-1017-fast",
        "moonshotai/Kimi-K3.1-Pro",
        10.0,
    )


def test_a_count_is_that_many_doses_and_completes_the_series(model: dict) -> None:
    """Timur's run 05.12: "Shingrix 2 Dosen 2024 lt. Pat." was one record, so the engine said
    the second dose was due."""
    from contracts import Profile
    from engine.assess import assess

    model["reply"] = {
        "birth": None,
        "entries": [row("Herpes Zoster", "Shingrix", "2024", "2024", note="2 Dosen, lt. Pat.")],
    }
    res = typed.extract("Shingrix 2 Dosen 2024 lt. Pat.", Lang.DE, TODAY, "snap-1")
    assert [r.id for r in res.entries] == ["t1", "t2"]
    assert [r.note_raw for r in res.entries] == [
        "1/2 · 2 Dosen, lt. Pat.",
        "2/2 · 2 Dosen, lt. Pat.",
    ]
    assert all(r.antigens == ["zoster"] and r.date == date(2024, 1, 1) for r in res.entries)
    assert all(r.evidence == "self_reported" for r in res.entries)
    verdict = assess(Profile(birth_date=date(1956, 1, 1)), res.entries, TODAY, "ZH", {})
    zoster = next(v for v in verdict.vaccines if v.vaccine == "zoster")
    assert zoster.status == "UP_TO_DATE"


def test_a_count_with_a_day_marks_the_copies_for_checking(model: dict) -> None:
    model["reply"] = {
        "birth": None,
        "entries": [row("FSME", "FSME-Immun", "3x, letzte 12.05.2021", "2021-05-12", note="3x")],
    }
    res = typed.extract("FSME-Immun 3x, letzte 12.05.2021", Lang.DE, TODAY, "snap-1")
    assert len(res.entries) == 3
    assert all("low_confidence_date" in r.flags for r in res.entries)  # one dose's day only


@pytest.mark.parametrize(
    ("note", "count"),
    [("2 Dosen", 2), ("3x", 3), ("2 doses", 2), ("2 dosi", 2), ("3 ×", 3), ("2. Dosis", 1),
     ("1/2", 1), ("1re dose", 1), (None, 1), ("12 Dosen", 1)],
)  # fmt: skip
def test_typed_count(note: str | None, count: int) -> None:
    from contracts.records import VaccinationRecord

    record = VaccinationRecord(id="t1", antigens=["zoster"], note_raw=note)
    assert typed.typed_count(record) == count
