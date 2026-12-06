"""Logic found in Timur's live runs (chat 2026-12-05): a catch-up has no future due date, nobody
is asked about a pregnancy that cannot be, and a canton question needs no birth date."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from contracts import ParsedQuestion, VaccinationStatus, seams
from engine.assess import assess
from tests.engine.helpers import dose, person

AS_OF = date(2026, 12, 5)


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


def ask(client, monkeypatch, question: str, lang: str = "de", **parsed) -> dict:
    base = {"intent": "decision", "vaccines": [], "q_de": question}
    p = ParsedQuestion.model_validate({**base, **parsed})
    monkeypatch.setattr(seams, "parse_question", lambda text, lang: p.model_copy())
    nothing = {"kind": "unknown", "answer": "", "snapshot_id": "snap-test"}
    from contracts import AskResult

    monkeypatch.setattr(seams, "answer_rag", lambda q, lang, chunks, **kw: AskResult(**nothing))
    res = client.post(
        "/api/ask", json={"question": question, "lang": lang, "pharmacy_canton": "GE"}
    )
    assert res.status_code == 200, res.text
    return res.json()


# 3. A catch-up of the dT basic series is due now, not at the next booster date.
def test_dt_catch_up_has_no_future_due_date() -> None:
    res = assess(
        person("1958-03-01"),
        [dose("dtp", "2019-03-12")],
        AS_OF,
        "ZH",
        {"dtp_basic_complete": False, "immunodeficiency": False, "autoimmune": False},
    )
    dtp = next(v for v in res.vaccines if v.vaccine == "dtp")
    assert dtp.status == VaccinationStatus.CATCH_UP_NEEDED
    assert dtp.due_date is None


# 4a. No pregnancy question for a child.
@pytest.mark.parametrize("birth", ["2016-06-01", "2020-01-01"])
def test_children_are_not_asked_about_pregnancy(birth) -> None:
    res = assess(person(birth, "f"), [], AS_OF, "ZH", {})
    assert "pregnant" not in [q.fact for q in res.questions]


def test_a_woman_of_30_is_still_asked() -> None:
    res = assess(person("1996-01-01", "f"), [dose("dtp", "2020-01-01")], AS_OF, "ZH", {})
    assert "pregnant" in [q.fact for q in res.questions]


# 4b. A man named as such in the question is not asked about a pregnancy.
@pytest.mark.parametrize(
    "question,lang",
    [
        ("Mann 55 unter Chemotherapie, Gürtelrose-Impfung?", "de"),
        ("Herr Keller, 40 Jahre, Grippe?", "de"),
        ("Un homme de 40 ans, grippe ?", "fr"),
        ("A 40-year-old man wants a flu shot", "en"),
    ],
)
def test_a_man_is_not_asked_about_pregnancy(client, monkeypatch, question, lang) -> None:
    data = ask(client, monkeypatch, question, lang, vaccines=["influenza"], age=40)
    assert "pregnant" not in [q["fact"] for q in data["assessment"]["questions"]]


@pytest.mark.parametrize(
    "question",
    ["Frau 40, Grippe?", "Patientin 40 Jahre, Grippe?", "Mannheim: Patientin 40, Grippe?"],
)
def test_women_and_unknowns_are_still_asked(client, monkeypatch, question) -> None:
    data = ask(client, monkeypatch, question, vaccines=["influenza"], age=40)
    assert "pregnant" in [q["fact"] for q in data["assessment"]["questions"]]


@pytest.mark.parametrize(
    "question,lang",
    [
        ("Sie ist 32 Jahre alt und pflegt ihren Vater. Ist die Grippeimpfung fällig?", "de"),
        ("She is 32 and cares for her father. Is a flu shot due?", "en"),
        ("Elle a 32 ans et s'occupe de son père. Le vaccin contre la grippe ?", "fr"),
    ],
)
def test_a_father_she_cares_for_does_not_make_her_a_man(client, monkeypatch, question, lang):
    # P5, live on the stand 06.12: the parse left the sex open, then the route's own word check
    # read "Vater" / "father" / "père" as the patient and dropped the pregnancy question.
    data = ask(client, monkeypatch, question, lang, vaccines=["influenza"], age=32)
    assert "pregnant" in [q["fact"] for q in data["assessment"]["questions"]]


# 8. "May a pharmacy in GE give RSV?" is answered from the cantonal table, without a birth date.
@pytest.mark.parametrize("lang,word", [("de", "Genf"), ("fr", "de Genève"), ("en", "Geneva")])
def test_a_canton_question_needs_no_birth_date(client, monkeypatch, lang, word) -> None:
    data = ask(
        client,
        monkeypatch,
        "RSV in der Apotheke?",
        lang,
        vaccines=["rsv"],
        asks=["pharmacy_permission"],
        canton="GE",
    )
    assert data["missing"] == []
    assert word in data["answer"] and "16" in data["answer"]
    assert data["citations"] and data["citations"][0]["doc"] == "T01"


def test_a_canton_question_names_a_refusal(client, monkeypatch) -> None:
    data = ask(
        client,
        monkeypatch,
        "RSV in Graubünden?",
        "de",
        vaccines=["rsv"],
        asks=["pharmacy_permission"],
        canton="GR",
    )
    assert data["missing"] == [] and "nicht" in data["answer"]


def test_a_decision_without_age_still_asks_for_it(client, monkeypatch) -> None:
    data = ask(client, monkeypatch, "Braucht sie RSV?", vaccines=["rsv"], asks=["indication"])
    assert data["missing"] == ["age"]


# 4c. The parse's sex field (stated words only) reaches the profile.
def test_parsed_sex_reaches_the_profile(client, monkeypatch) -> None:
    man = ask(client, monkeypatch, "Patient 40, Grippe?", vaccines=["influenza"], age=40, sex="m")
    assert "pregnant" not in [q["fact"] for q in man["assessment"]["questions"]]
    woman = ask(client, monkeypatch, "Patient 40, Grippe?", vaccines=["influenza"], age=40, sex="f")
    assert "pregnant" in [q["fact"] for q in woman["assessment"]["questions"]]
