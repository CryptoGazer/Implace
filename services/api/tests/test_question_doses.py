"""Doses named in the question count as what the person reports (Timur's runs 05.12, bug 20).

"Mein Patient hat am 15.11.2024 die erste Shingrix-Dosis erhalten" without a booklet made the
engine ask whether there was any zoster dose; "letzte dT am 18.10.2021" made it call dT a
catch-up due now. The typed-booklet reader reads the question like a typed line; its dated doses
join the booklet as self-reported: they count for the schedule, the doctor stays for what is due.
"""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import question_doses
from app.main import create_app
from contracts import AskResult, ExtractResult, ParsedQuestion, VaccinationRecord, seams
from contracts.fixtures import MOCK_SNAPSHOT_ID
from llm.client import LLMUnavailable

FACTS = {"immunodeficiency": False, "autoimmune": False, "chronic_disease": False}
ZOSTER_Q = ("Mein Patient ist 69 Jahre alt und hat am 15.11.2024 die erste Shingrix-Dosis "
            "erhalten. Kann ich ihm heute die zweite Dosis geben?")  # fmt: skip
FIRST_ZOSTER = VaccinationRecord(id="t1", antigens=["zoster"], product_raw="Shingrix",
                                 date=date(2024, 11, 15), date_raw="15.11.2024")  # fmt: skip


@pytest.fixture
def client() -> TestClient:
    question_doses.read.cache_clear()
    return TestClient(create_app())


@pytest.fixture
def reader(monkeypatch):
    """The typed-booklet reader, faked: what it returns and how often it was called."""
    calls: list[str] = []
    state = {"entries": [FIRST_ZOSTER], "snapshot": "snap-test", "fail": False}

    def fake(text, lang, as_of):
        calls.append(text)
        if state["fail"]:
            raise LLMUnavailable("down")
        return ExtractResult(entries=state["entries"], snapshot_id=state["snapshot"])

    monkeypatch.setattr(seams, "extract_booklet_text", fake)
    silent = AskResult(kind="rag", answer="", snapshot_id="snap-test")
    monkeypatch.setattr(seams, "answer_rag", lambda q, lang, chunks, **kw: silent)
    return calls, state


def zoster(client, question=ZOSTER_Q, records=()) -> dict:
    p = ParsedQuestion(intent="decision", vaccines=["zoster"], age=69, q_de=question)
    res = client.post("/api/decide", json={
        "question": question, "lang": "de", "parsed": p.model_dump(mode="json"),
        "records": [r.model_dump(mode="json") for r in records], "facts": FACTS,
        "pharmacy_canton": "ZH"})  # fmt: skip
    assert res.status_code == 200, res.text
    return next(v for v in res.json()["assessment"]["vaccines"] if v["vaccine"] == "zoster")


def test_a_dose_in_the_question_makes_the_second_due_with_the_doctor(client, reader) -> None:
    out = zoster(client)
    assert out["status"] == "SERIES_IN_PROGRESS"
    assert out["due_date"] == "2025-01-15"
    assert "SELF_REPORTED_DOSE" in out["reasons"]
    assert "UNKNOWN_STATUS" in out["doctor_reasons"]


def test_a_question_without_a_date_is_not_read(client, reader) -> None:
    calls, _ = reader
    zoster(client, "Braucht der 69-jährige Patient eine Impfung gegen Gürtelrose?")
    assert calls == []


def test_the_question_is_read_once_for_all_its_follow_up_answers(client, reader) -> None:
    calls, _ = reader
    zoster(client)
    zoster(client)
    assert len(calls) == 1


def test_a_reader_outage_is_a_503_not_an_answer_without_the_dose(client, reader) -> None:
    # Live 05.12: Nebius timed out, the answer came without "letzte dT 2021": "catch-up now".
    calls, state = reader
    state["fail"] = True
    p = ParsedQuestion(intent="decision", vaccines=["zoster"], age=69, q_de=ZOSTER_Q)
    res = client.post("/api/decide", json={
        "question": ZOSTER_Q, "lang": "de", "parsed": p.model_dump(mode="json"), "records": [],
        "facts": FACTS, "pharmacy_canton": "ZH"})  # fmt: skip
    assert res.status_code == 503
    state["fail"] = False  # the retry reads the question again: the outage was not remembered
    assert "SELF_REPORTED_DOSE" in zoster(client)["reasons"]
    assert len(calls) == 2


def test_the_reader_mock_never_passes_for_doses(client, reader) -> None:
    _, state = reader
    state["snapshot"] = MOCK_SNAPSHOT_ID
    assert "SELF_REPORTED_DOSE" not in zoster(client)["reasons"]


def test_undated_doses_from_the_question_are_dropped(client, reader) -> None:
    _, state = reader
    state["entries"] = [FIRST_ZOSTER.model_copy(update={"date": None})]
    assert "SELF_REPORTED_DOSE" not in zoster(client)["reasons"]


def test_undated_booklet_dose_and_dated_report(client, reader):
    booklet = FIRST_ZOSTER.model_copy(update={"date": None})
    assert zoster(client, records=[booklet])["status"] == "SERIES_IN_PROGRESS"


def test_a_dose_already_in_the_booklet_stays_documented(client, reader) -> None:
    booklet = FIRST_ZOSTER.model_copy(update={"id": "p1-1", "source": "label"})
    out = zoster(client, records=[booklet])
    assert "SELF_REPORTED_DOSE" not in out["reasons"]
    assert "UNKNOWN_STATUS" not in out["doctor_reasons"]


@pytest.mark.parametrize(
    "told", [("2024-11-01", "month", "Nov. 2024"), ("2024-01-01", "year", "2024")]
)
def test_a_booklet_dose_told_less_precisely_is_not_a_second_dose(client, reader, told) -> None:
    # Booklet 15.11.2024, question "Shingrix im November 2024": one dose, not a finished series.
    day, precision, raw = told
    _, state = reader
    told_dose = {"date": date.fromisoformat(day), "date_precision": precision, "date_raw": raw}
    state["entries"] = [FIRST_ZOSTER.model_copy(update=told_dose)]
    booklet = FIRST_ZOSTER.model_copy(update={"id": "p1-1", "source": "label"})
    out = zoster(client, records=[booklet])
    assert out["status"] == "SERIES_IN_PROGRESS"
    assert "SELF_REPORTED_DOSE" not in out["reasons"]


def decide_json(client, question, records=()) -> dict:
    p = ParsedQuestion(intent="decision", vaccines=["zoster"], age=69, q_de=question)
    res = client.post("/api/decide", json={
        "question": question, "lang": "de", "parsed": p.model_dump(mode="json"),
        "records": [r.model_dump(mode="json") if hasattr(r, "model_dump") else r
                    for r in records],
        "facts": FACTS, "pharmacy_canton": "ZH"})  # fmt: skip
    assert res.status_code == 200, res.text
    return res.json()


def test_the_answer_says_which_doses_it_read_from_the_question(client, reader) -> None:
    # CTX-2: the screen keeps them for the next question about the same person.
    told = decide_json(client, ZOSTER_Q)["told"]
    assert [(d["antigens"], d["date"], d["evidence"]) for d in told] == [
        (["zoster"], "2024-11-15", "self_reported")
    ]


def test_a_further_question_counts_a_dose_an_earlier_question_named(client, reader) -> None:
    # CTX-2: "erste Shingrix am 15.11.2024" first, then "Und wann die zweite?" without a date.
    told = decide_json(client, ZOSTER_Q)["told"]
    later = decide_json(client, "Und wann ist die zweite Dosis fällig?", records=told)
    out = next(v for v in later["assessment"]["vaccines"] if v["vaccine"] == "zoster")
    assert out["status"] == "SERIES_IN_PROGRESS" and out["due_date"] == "2025-01-15"
    assert "SELF_REPORTED_DOSE" in out["reasons"]
    assert later["told"] == []  # nothing new in the further question


def test_a_dose_told_again_is_not_counted_twice(client, reader) -> None:
    told = decide_json(client, ZOSTER_Q)["told"]
    again = decide_json(client, ZOSTER_Q, records=told)
    assert again["told"] == []
    out = next(v for v in again["assessment"]["vaccines"] if v["vaccine"] == "zoster")
    assert out["status"] == "SERIES_IN_PROGRESS"  # one dose, not a finished series


BOOKLET_DT = VaccinationRecord(id="p1-1", antigens=["dtp"], product_raw="dT", source="label",
                               date=date(2015, 3, 1), date_raw="01.03.2015")  # fmt: skip
TOLD_DT = VaccinationRecord(id="t1", antigens=["dtp"], product_raw="dT",
                            date=date(2021, 10, 18), date_raw="18.10.2021")  # fmt: skip
DT_Q = "Kunde, 69, letzte dT am 18.10.2021. Braucht er eine Auffrischung?"


def dt_json(client, question=DT_Q, records=(), **extra) -> dict:
    p = ParsedQuestion(intent="decision", vaccines=["dtp"], age=69, q_de=question)
    res = client.post("/api/decide", json={
        "question": question, "lang": "de", "parsed": p.model_dump(mode="json"),
        "records": [r.model_dump(mode="json") for r in records], "facts": FACTS,
        "pharmacy_canton": "ZH", **extra})  # fmt: skip
    assert res.status_code == 200, res.text
    return res.json()


def test_a_question_dose_that_differs_from_the_booklet_is_marked(client, reader) -> None:
    # Task 4: booklet dT 2015, question "letzte dT 2021": the screen asks which is right.
    _, state = reader
    state["entries"] = [TOLD_DT]
    told = dt_json(client, records=[BOOKLET_DT])["told"]
    assert [d["date"] for d in told] == ["2021-10-18"]
    assert "differs_from_records" in told[0]["flags"]


def test_a_question_dose_of_another_vaccine_is_not_marked(client, reader) -> None:
    _, state = reader
    state["entries"] = [TOLD_DT]
    zoster_booklet = FIRST_ZOSTER.model_copy(update={"id": "p2-1", "source": "label"})
    told = dt_json(client, records=[zoster_booklet])["told"]
    assert told and "differs_from_records" not in told[0]["flags"]


def test_doses_the_screen_already_holds_are_not_read_again(client, reader) -> None:
    # After the pharmacist chose "booklet" the question's dose must not come back on its own.
    calls, state = reader
    state["entries"] = [TOLD_DT]
    data = dt_json(client, records=[BOOKLET_DT], question_doses_given=True)
    assert calls == [] and data["told"] == []
    out = next(v for v in data["assessment"]["vaccines"] if v["vaccine"] == "dtp")
    assert "SELF_REPORTED_DOSE" not in out["reasons"]
