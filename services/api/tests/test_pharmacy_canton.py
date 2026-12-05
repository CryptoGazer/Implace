"""The pharmacy's canton decides what the pharmacy may give (README of the case: "each canton
decides which vaccines its pharmacies may give"). A canton or town in the question is where the
person lives: it matters only for the TBE risk area (all of Switzerland except Ticino). Only a
question about the pharmacy rule itself ("may a pharmacy in GE give RSV?") is about that canton.
Found live (chat 2026-12-05): "Patientin aus Zürich" in an AG pharmacy was told RSV is allowed."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from contracts import AskResult, ParsedQuestion, seams

FACTS = {"immunodeficiency": False, "autoimmune": False, "rsv_high_risk": True,
         "dtp_basic_complete": True, "chronic_disease": False}  # fmt: skip
OLD_DT = [
    {"id": "d1", "antigens": ["dtp"], "date": "2004-09-07", "source": "label", "confidence": 1}
]


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


def decide(client, monkeypatch, pharmacy: str | None, vaccine: str, *, canton: str | None,
           asks: list[str] | None = None, profile: dict | None = None) -> dict:  # fmt: skip
    p = ParsedQuestion(intent="decision", vaccines=[vaccine], age=70, canton=canton,
                       asks=asks or [], q_de="x")  # fmt: skip
    silent = AskResult(kind="rag", answer="", snapshot_id="snap-test")
    monkeypatch.setattr(seams, "answer_rag", lambda q, lang, chunks, **kw: silent)
    body = {"question": "x", "lang": "de", "parsed": p.model_dump(mode="json"), "records": OLD_DT,
            "facts": FACTS, "pharmacy_canton": pharmacy, "profile": profile}  # fmt: skip
    res = client.post("/api/decide", json=body)
    assert res.status_code == 200, res.text
    return res.json()


def permission(data: dict, vaccine: str) -> str:
    return next(v for v in data["assessment"]["vaccines"] if v["vaccine"] == vaccine)["permission"]


@pytest.mark.parametrize(
    "pharmacy,lives_in,vaccine,expected",
    [
        ("ZH", "GR", "dtp", "ALLOWED"),  # GR: follow-up doses only
        ("ZH", "AG", "rsv", "ALLOWED"),  # AG: not on the list
        ("ZH", "VD", "dtp", "ALLOWED"),  # VD: follow-up doses only
        ("AG", "ZH", "rsv", "NOT_ALLOWED"),  # the dangerous one: AG may not, ZH may
        ("GR", "ZH", "dtp", "FOLLOW_UP_ONLY"),
    ],
)
def test_the_pharmacy_canton_decides_not_where_the_person_lives(
    client, monkeypatch, pharmacy, lives_in, vaccine, expected
) -> None:
    data = decide(client, monkeypatch, pharmacy, vaccine, canton=lives_in)
    assert permission(data, vaccine) == expected


def tbe(client, monkeypatch, lives_in: str) -> dict:
    # The birth date came from the wheel: the screen sends a profile, the place is in the question.
    p = ParsedQuestion(intent="decision", vaccines=["tbe"], canton=lives_in, q_de="x")
    silent = AskResult(kind="rag", answer="", snapshot_id="snap-test")
    monkeypatch.setattr(seams, "answer_rag", lambda q, lang, chunks, **kw: silent)
    res = client.post("/api/decide", json={
        "question": "x", "lang": "de", "parsed": p.model_dump(mode="json"), "records": [],
        "facts": FACTS, "pharmacy_canton": "ZH",
        "profile": {"birth_date": "1956-03-01", "conditions": []}})  # fmt: skip
    return res.json()["assessment"]


def test_living_outside_ticino_needs_no_tbe_area_question(client, monkeypatch) -> None:
    a = tbe(client, monkeypatch, "ZH")
    assert "tbe_risk_area" not in [q["fact"] for q in a["questions"]]
    assert a["vaccines"][0]["status"] != "NOT_INDICATED"


def test_living_in_ticino_asks_about_stays_in_risk_areas(client, monkeypatch) -> None:
    a = tbe(client, monkeypatch, "TI")
    assert "tbe_risk_area" in [q["fact"] for q in a["questions"]]


def test_a_question_about_another_cantons_rule_is_about_that_canton(client, monkeypatch) -> None:
    # "Darf eine Apotheke in Graubünden RSV impfen?": no person, so the cantonal table for GR.
    p = ParsedQuestion(intent="decision", vaccines=["rsv"], canton="GR",
                       asks=["pharmacy_permission"], q_de="x")  # fmt: skip
    body = {"question": "x", "lang": "de", "parsed": p.model_dump(mode="json"), "records": [],
            "facts": {}, "pharmacy_canton": "ZH"}  # fmt: skip
    data = client.post("/api/decide", json=body).json()
    assert "Graubünden" in data["answer"] and "nicht" in data["answer"]


def test_may_i_give_it_here_to_someone_from_elsewhere_is_about_this_pharmacy(
    client, monkeypatch
) -> None:
    # "Patientin aus Chur, 70, darf ich ihr hier Tetanus geben?": a person, so the pharmacy (ZH).
    data = decide(client, monkeypatch, "ZH", "dtp", canton="GR", asks=["pharmacy_permission"])
    assert permission(data, "dtp") == "ALLOWED"


def test_without_a_pharmacy_canton_the_named_one_is_the_best_guess(client, monkeypatch) -> None:
    # API clients that send no pharmacy canton (the screen always sends one): as before.
    data = decide(client, monkeypatch, None, "dtp", canton="GR")
    assert permission(data, "dtp") == "FOLLOW_UP_ONLY"
