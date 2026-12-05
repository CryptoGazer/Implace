"""/api/ask as the counter assistant: parse -> rules engine and/or RAG (PLAN 7, GSK slides 9-10)."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from contracts import AskResult, ParsedQuestion, seams
from contracts.fixtures import load_b2


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


def parsed(**kw) -> ParsedQuestion:
    base = {"intent": "decision", "vaccines": [], "q_de": "x"}
    return ParsedQuestion.model_validate({**base, **kw})


def fake_parse(monkeypatch, **kw) -> None:
    monkeypatch.setattr(seams, "parse_question", lambda text, lang: parsed(**kw))


def quiet_rag(monkeypatch) -> None:
    """Every decision also asks the documents (Timur 2026-12-05); here they add nothing, so the
    test sees the engine's answer alone."""
    silent = AskResult(kind="rag", answer="", snapshot_id="snap-test")
    monkeypatch.setattr(seams, "answer_rag", lambda q, lang, chunks, **kw: silent)


def ask(client: TestClient, **body) -> dict:
    res = client.post("/api/ask", json={"question": "?", "lang": "de", **body})
    assert res.status_code == 200, res.text
    return res.json()


def test_decision_from_age_in_question(client, monkeypatch) -> None:
    fake_parse(monkeypatch, vaccines=["pneumococcal"], age=67, canton="NE")
    quiet_rag(monkeypatch)
    data = ask(client)
    assert data["kind"] == "rules"
    [pcv] = data["assessment"]["vaccines"]
    assert pcv["vaccine"] == "pneumococcal" and pcv["permission"] == "CONFLICT"
    assert data["parsed"]["age"] == 67


def test_decision_uses_booklet_and_session_canton(client, monkeypatch) -> None:
    fake_parse(monkeypatch, vaccines=["zoster"])
    quiet_rag(monkeypatch)
    req = load_b2().request.model_dump(mode="json")
    data = ask(client, profile=req["profile"], records=req["records"], pharmacy_canton="NE")
    [zoster] = data["assessment"]["vaccines"]
    assert zoster["status"] == "SERIES_IN_PROGRESS" and zoster["due_date"] == "2026-12-15"
    assert all("zoster" in q["vaccines"] for q in data["assessment"]["questions"])


def test_conditions_and_answers_reach_the_engine(client, monkeypatch) -> None:
    fake_parse(monkeypatch, vaccines=["influenza"], age=40, canton="ZH", conds=["pregnancy"])
    quiet_rag(monkeypatch)
    data = ask(client, facts={"immunodeficiency": True})
    [flu] = data["assessment"]["vaccines"]
    assert {"PREGNANCY", "IMMUNODEFICIENCY"} <= set(flu["doctor_reasons"])


def test_no_vaccine_named_returns_all(client, monkeypatch) -> None:
    fake_parse(monkeypatch, age=70, canton="ZH")
    quiet_rag(monkeypatch)
    assert len(ask(client)["assessment"]["vaccines"]) >= 7


def test_reference_question_goes_to_rag(client, monkeypatch) -> None:
    fake_parse(monkeypatch, intent="reference", vaccines=["zoster"])
    rag = AskResult(kind="rag", answer="RAG text", snapshot_id="s")
    monkeypatch.setattr(seams, "answer_rag", lambda q, lang, chunks, **kw: rag)
    data = ask(client)
    assert data["assessment"] is None
    assert data["kind"] == "rag" and data["answer"] == "RAG text"


def test_coadministration_gets_rules_and_rag(client, monkeypatch) -> None:
    fake_parse(
        monkeypatch,
        vaccines=["influenza", "zoster"],
        age=55,
        canton="ZH",
        asks=["coadministration", "coverage"],
    )
    rag = AskResult(kind="rag", answer="RAG text", snapshot_id="s")
    monkeypatch.setattr(seams, "answer_rag", lambda q, lang, chunks, **kw: rag)
    data = ask(client)
    assert data["kind"] == "rules" and data["answer"] == "RAG text"
    assert [v["vaccine"] for v in data["assessment"]["vaccines"]] == ["influenza", "zoster"]


def test_decision_without_age_asks_for_it(client, monkeypatch) -> None:
    fake_parse(monkeypatch, vaccines=["zoster"], canton="ZH")
    quiet_rag(monkeypatch)
    data = ask(client)
    assert data["assessment"] is None and data["kind"] == "unknown"
    assert data["missing"] == ["age"]


def test_decision_without_canton_asks_for_it(client, monkeypatch) -> None:
    fake_parse(monkeypatch, vaccines=["zoster"], age=70)
    quiet_rag(monkeypatch)
    assert ask(client)["missing"] == ["canton"]


def test_out_of_scope_is_refused(client, monkeypatch) -> None:
    fake_parse(monkeypatch, intent="out_of_scope")
    quiet_rag(monkeypatch)
    data = ask(client)
    assert data["kind"] == "unknown" and data["assessment"] is None


def test_vaccine_outside_our_codes_goes_to_the_documents_not_the_engine(
    client, monkeypatch
) -> None:
    fake_parse(monkeypatch, other_vaccines=["Gelbfieber"], age=40, canton="ZH")
    nothing = AskResult(kind="unknown", answer="", snapshot_id="snap-1")
    monkeypatch.setattr(seams, "answer_rag", lambda q, lang, chunks, **kw: nothing)
    data = ask(client)
    assert data["kind"] == "unknown" and data["assessment"] is None
    assert data["answer"]  # where to check instead
    assert data["parsed"]["other_vaccines"] == ["Gelbfieber"]


def test_known_and_unknown_vaccines_together(client, monkeypatch) -> None:
    fake_parse(
        monkeypatch, vaccines=["influenza"], other_vaccines=["Gelbfieber"], age=70, canton="ZH"
    )
    quiet_rag(monkeypatch)
    data = ask(client)
    assert [v["vaccine"] for v in data["assessment"]["vaccines"]] == ["influenza"]
    assert data["parsed"]["other_vaccines"] == ["Gelbfieber"]
