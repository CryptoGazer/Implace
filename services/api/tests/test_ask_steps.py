"""The assistant in steps, so the screen can hide the waiting (Implace flow, steps 1 -> 6):
/api/parse reads the question while the pharmacist drops the booklet, /api/decide runs the
engine again on every follow-up answer, /api/reference fetches the documents' answer once.
/api/ask stays the same three steps in one call."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from contracts import AskResult, ParsedQuestion, seams
from contracts.enums import AskTopic, Lang
from llm import rag
from llm.client import LLMUnavailable


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


def parsed(**kw) -> ParsedQuestion:
    base = {"intent": "decision", "vaccines": [], "q_de": "x"}
    return ParsedQuestion.model_validate({**base, **kw})


def fake_parse(monkeypatch, **kw) -> None:
    monkeypatch.setattr(seams, "parse_question", lambda text, lang: parsed(**kw))


def forbid(monkeypatch, name: str) -> None:
    def boom(*a, **k):
        raise AssertionError(f"{name} must not run here")

    monkeypatch.setattr(seams, name, boom)


def fake_rag(monkeypatch, text: str = "RAG text") -> None:
    rag = AskResult(kind="rag", answer=text, snapshot_id="s")
    monkeypatch.setattr(seams, "answer_rag", lambda q, lang, chunks, **kw: rag)


def post(client: TestClient, path: str, **body) -> dict:
    res = client.post(path, json={"question": "?", "lang": "de", **body})
    assert res.status_code == 200, res.text
    return res.json()


@pytest.mark.parametrize(
    "kw,plan",
    [
        ({"vaccines": ["zoster"]}, "rules+rag"),
        ({}, "rules+rag"),
        ({"vaccines": ["influenza", "zoster"]}, "rules+rag"),
        ({"intent": "reference", "vaccines": ["zoster"]}, "rag"),
        ({"intent": "out_of_scope"}, "unknown"),
        ({"other_vaccines": ["Gelbfieber"]}, "rag"),
    ],
    ids=["one vaccine", "none named", "two vaccines", "reference", "out of scope", "outside"],
)
def test_parse_returns_what_the_assistant_will_do(client, monkeypatch, kw, plan) -> None:
    fake_parse(monkeypatch, **kw)
    forbid(monkeypatch, "answer_rag")
    data = post(client, "/api/parse")
    assert data["plan"] == plan
    assert data["parsed"]["intent"] == kw.get("intent", "decision")
    assert data["snapshot_id"]


@pytest.mark.parametrize("path", ["/api/parse", "/api/ask"])
def test_a_model_outage_is_an_honest_503(client, monkeypatch, path) -> None:
    def down(text, lang):
        raise LLMUnavailable("both models failed")

    monkeypatch.setattr(seams, "parse_question", down)
    res = client.post(path, json={"question": "?", "lang": "de"})
    assert res.status_code == 503
    assert res.json() == {"detail": "Language model unavailable"}


def test_decide_reuses_the_parsed_question(client, monkeypatch) -> None:
    forbid(monkeypatch, "parse_question")
    forbid(monkeypatch, "answer_rag")
    given = parsed(vaccines=["influenza", "zoster"], age=70, canton="ZH").model_dump(mode="json")
    data = post(client, "/api/decide", parsed=given, facts={"immunodeficiency": False})
    assert data["kind"] == "rules"
    assert [v["vaccine"] for v in data["assessment"]["vaccines"]] == ["influenza", "zoster"]
    assert data["answer"] == ""


def test_decide_without_age_asks_for_it(client, monkeypatch) -> None:
    forbid(monkeypatch, "parse_question")
    given = parsed(vaccines=["zoster"]).model_dump(mode="json")
    data = post(client, "/api/decide", parsed=given, pharmacy_canton="ZH")
    assert data["missing"] == ["age"] and data["assessment"] is None


def test_reference_answers_once_from_the_documents(client, monkeypatch) -> None:
    forbid(monkeypatch, "parse_question")
    fake_rag(monkeypatch)
    given = parsed(intent="reference", vaccines=["zoster"]).model_dump(mode="json")
    data = post(client, "/api/reference", parsed=given)
    assert data["kind"] == "rag" and data["answer"] == "RAG text"
    assert data["parsed"]["vaccines"] == ["zoster"]


def test_two_vaccines_get_the_documents_answer_whatever_the_parser_put_in_asks(
    client, monkeypatch
) -> None:
    # DE and FR parses of the same question differed in `asks`; the vaccine count does not.
    fake_parse(monkeypatch, vaccines=["influenza", "zoster"], age=70, canton="ZH", asks=[])
    fake_rag(monkeypatch)
    data = post(client, "/api/ask")
    assert data["kind"] == "rules" and data["answer"] == "RAG text"


def test_one_vaccine_also_gets_the_documents_answer(client, monkeypatch) -> None:
    fake_parse(monkeypatch, vaccines=["zoster"], age=70, canton="ZH")
    fake_rag(monkeypatch)
    data = post(client, "/api/ask")
    assert data["kind"] == "rules" and data["answer"] == "RAG text"


def test_the_mock_documents_answer_is_never_shown(client, monkeypatch) -> None:
    # Until the knowledge base is connected, answer_rag returns the B2 fixture: like the booklet
    # mock (503), it must not reach the pharmacist as if it answered this question.
    forbid(monkeypatch, "parse_question")
    given = parsed(intent="reference", vaccines=["zoster"]).model_dump(mode="json")
    data = post(client, "/api/reference", parsed=given)
    assert data["kind"] == "unknown" and data["answer"] == "" and data["citations"] == []


@pytest.mark.parametrize("path", ["/api/parse", "/api/ask"])
def test_the_mock_parse_is_never_taken_for_the_question(client, path) -> None:
    # Without the model key parse_question returns the B2 fixture whatever was asked: answering
    # from it would answer someone else's question. Honest 503, like the booklet and RAG mocks.
    res = client.post(path, json={"question": "Braucht sie eine FSME-Impfung?", "lang": "de"})
    assert res.status_code == 503
    assert res.json() == {"detail": "Language model unavailable"}


def test_a_vaccine_outside_our_codes_is_looked_up_in_the_documents(client, monkeypatch) -> None:
    # Timur 2026-12-05: D01 answers many of them (BCG, rotavirus); the engine stays out of it.
    fake_parse(monkeypatch, other_vaccines=["BCG"])
    fake_rag(monkeypatch, "D01 says")
    data = post(client, "/api/ask")
    assert data["kind"] == "rag" and data["answer"] == "D01 says"


def test_when_the_documents_do_not_say_the_answer_tells_where_to_check(client, monkeypatch) -> None:
    # Timur 2026-12-05: an honest "not in the documents" with where to look, not an empty answer.
    forbid(monkeypatch, "parse_question")
    nothing = AskResult(kind="unknown", answer="", snapshot_id="snap-1")
    monkeypatch.setattr(seams, "answer_rag", lambda q, lang, chunks, **kw: nothing)
    given = parsed(intent="reference", vaccines=["zoster"], asks=["coverage"])
    data = post(client, "/api/reference", parsed=given.model_dump(mode="json"), lang="fr")
    assert data["kind"] == "unknown"
    assert data["answer"] == rag.dont_know(Lang.FR, [AskTopic.COVERAGE])
