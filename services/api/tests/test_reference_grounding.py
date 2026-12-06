from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from contracts import AskRequest, AskResult, ParsedQuestion, Profile, seams
from contracts.enums import AskTopic, VaccineId
from llm.glossary import apply
from tests.engine.helpers import dose


def test_reference_context_uses_only_eligible_records_and_latest_facts(monkeypatch):
    today = date(2026, 12, 6)
    parsed = ParsedQuestion(
        intent="decision",
        vaccines=["zoster"],
        q_de="Braucht sie eine Impfung gegen Gürtelrose?",
        fact_updates={"chronic_disease": True},
    )
    req = AskRequest(
        lang="de",
        question=parsed.q_de,
        profile=Profile(birth_date=date(1948, 1, 1)),
        records=[
            dose("zoster", "2028-01-01"),
            dose("zoster", "1940-01-01"),
            dose("zoster", "2025-01-01").model_copy(update={"date": None}),
            dose("zoster", "2019-01-01").model_copy(update={"product_raw": "Zostavax"}),
        ],
        facts={"chronic_disease": False},
    )
    captured = {}

    def search(question, query_de, as_of, vaccines, **kwargs):
        captured["query_de"] = query_de
        return []

    def answer(question, lang, chunks, *, context):
        captured["context"] = context
        return AskResult(kind="rag", answer="checked", snapshot_id="snap-test")

    monkeypatch.setattr(seams, "search_kb", search)
    monkeypatch.setattr(seams, "answer_rag", answer)
    body = req.model_copy(update={"parsed": parsed, "as_of": today}).model_dump(mode="json")
    result = TestClient(create_app()).post("/api/reference", json=body)
    assert result.status_code == 200 and result.json()["answer"] == "checked"
    context = captured["context"]
    assert "zoster: 1 undated booklet entr" in context
    assert "at age" not in context
    assert "chronic disease: yes" in context
    assert "chronic disease: no" not in context
    assert "chronische Krankheit" in captured["query_de"]


@pytest.fixture
def counter(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("This reference answer is backed by the rules and records locally")

    monkeypatch.setattr(seams, "search_kb", unexpected)
    monkeypatch.setattr(seams, "answer_rag", unexpected)
    return TestClient(create_app())


def reference(
    counter, question, lang, *, vaccines=(), asks=(), intent="decision", as_of=None, **kwargs
):
    parsed = ParsedQuestion(intent=intent, vaccines=list(vaccines), asks=list(asks), q_de=question)
    req = AskRequest(
        question=question, lang=lang, parsed=parsed, as_of=as_of or date(2026, 12, 6), **kwargs
    )
    result = counter.post("/api/reference", json=req.model_dump(mode="json"))
    assert result.status_code == 200, result.text
    return result.json()


@pytest.mark.parametrize(
    ("lang", "question", "expected"),
    [
        ("de", "Welche Impfungen braucht diese Person heute?", "2 datierte MMR-Einträge"),
        ("fr", "Quels vaccins lui faut-il aujourd’hui ?", "2 entrées ROR datées"),
    ],
)
def test_b1_reference_keeps_both_mmr_entries(counter, lang, question, expected):
    # B1 Meier: the two MMR entries must survive even in a general catch-up question.
    records = [dose("dtp", d) for d in ("1992-06-16", "1992-08-20", "1992-10-22",
                "1993-11-05", "1997-09-12", "2006-10-03", "2017-05-22")]  # fmt: skip
    records.extend([dose("mmr", "1993-05-28"), dose("mmr", "1997-09-12")])
    data = reference(
        counter,
        question,
        lang,
        records=records,
        asks=["indication"],
        profile=Profile(birth_date=date(1992, 3, 14), residence_canton="ZH"),
        pharmacy_canton="ZH",
    )
    assert data["kind"] == "rag" and expected in data["answer"]
    assert {c["id"] for c in data["citations"]} == {"mmr.reference.documentation:0"}
    assert data["assessment"] is None


@pytest.mark.parametrize(
    ("lang", "question", "expected", "booster"),
    [
        ("de", "Braucht diese Person noch eine FSME-Impfung?", "Grundimmunisierung", "10 Jahre"),
        (
            "fr",
            "Cette personne a-t-elle besoin d’un vaccin contre la FSME ?",
            "primovaccination",
            "10 ans",
        ),
    ],
)
def test_b4_reference_uses_the_series_stage_from_decide(counter, lang, question, expected, booster):
    entered = [
        dose("tbe", d).model_copy(update={"product_raw": "Encepur"})
        for d in ("2020-04-02", "2020-05-04")
    ]
    params = {
        "profile": Profile(birth_date=date(1981, 1, 23), residence_canton="VS"),
        "pharmacy_canton": "VS",
    }
    incomplete = reference(counter, question, lang, vaccines=["tbe"], records=entered, **params)
    assert expected in incomplete["answer"] and booster not in incomplete["answer"]
    assert [c["id"] for c in incomplete["citations"]] == ["tbe.series:0"]
    complete = reference(
        counter,
        question,
        lang,
        vaccines=["tbe"],
        records=[*entered, dose("tbe", "2021-02-04").model_copy(update={"product_raw": "Encepur"})],
        **params,
    )
    assert booster in complete["answer"]
    assert [c["id"] for c in complete["citations"]] == ["tbe.booster.10y:0"]


@pytest.mark.parametrize(
    ("lang", "question", "before", "after"),
    [
        ("de", "Zahlt die Krankenkasse die Grippeimpfung in der Apotheke?", "Erst ab", "Seit"),
        ("fr", "L’assurance couvre-t-elle le vaccin contre la grippe en pharmacie ?",
         "Seulement à partir du", "Depuis"),
        ("it", "L’assicurazione copre il vaccino antinfluenzale in farmacia?", "Solo dal", "Dal"),
        ("en", "Does insurance cover the flu vaccination at a pharmacy?", "Only from", "Since"),
    ],
)  # fmt: skip
def test_pharmacy_flu_coverage_states_the_effective_date(counter, lang, question, before, after):
    params = {"vaccines": ["influenza"], "asks": ["coverage"], "intent": "reference"}
    for today, wording in [(date(2026, 12, 31), before), (date(2027, 1, 1), after)]:
        result = reference(counter, question, lang, as_of=today, **params)
        assert result["answer"].startswith(f"{wording} 01.01.2027")
        assert result["assessment"] is None
        assert {c["id"] for c in result["citations"]} == {
            "coverage.pharmacy_without_order:0",
            "coverage.pharmacy_without_order:1",
        }


def test_reference_and_decide_agree_on_series_and_coverage(counter):
    question = "Welche Impfungen braucht diese Person heute?"
    parsed = ParsedQuestion(intent="decision", q_de=question, asks=["indication"])
    records = [
        dose("mmr", "1961-05-01"),
        dose("mmr", "1987-01-05"),
        dose("tbe", "2020-04-02"),
        dose("tbe", "2020-05-04"),
        dose("tbe", "2028-01-01"),
    ]
    request = AskRequest(
        question=question,
        lang="de",
        parsed=parsed,
        as_of=date(2026, 12, 31),
        profile=Profile(birth_date=date(1958, 1, 1), residence_canton="VS"),
        pharmacy_canton="VS",
        records=records,
    )
    body = request.model_dump(mode="json")
    decision = counter.post("/api/decide", json=body).json()["assessment"]
    found = counter.post("/api/reference", json=body).json()
    cards = {v["vaccine"]: v for v in decision["vaccines"]}
    assert "SERIES_INCOMPLETE" in cards["tbe"]["reasons"]
    assert cards["influenza"]["coverage_change"]["valid_from"] == "2027-01-01"
    assert {c["id"] for c in found["citations"]} == {
        "mmr.reference.documentation:0",
        "tbe.series:0",
    }

    payment = request.model_copy(
        update={
            "question": "Zahlt die Krankenkasse die Grippeimpfung in der Apotheke?",
            "parsed": parsed.model_copy(
                update={
                    "vaccines": [VaccineId.INFLUENZA],
                    "asks": [AskTopic.COVERAGE],
                }
            ),
        }
    )
    body = payment.model_dump(mode="json")
    before = counter.post("/api/ask", json=body).json()
    assert before["assessment"]["vaccines"][0]["coverage"] == "COVERED_ONLY_WITH_MEDICAL_ORDER"
    assert before["answer"].startswith("Erst ab 01.01.2027")
    body["as_of"] = "2027-01-01"
    after = counter.post("/api/ask", json=body).json()
    assert after["assessment"]["vaccines"][0]["coverage"] == "COVERED"
    assert after["answer"].startswith("Seit 01.01.2027")


def test_counter_keeps_the_focused_question_and_a_consistent_follow_up(counter, monkeypatch):
    question = "Er hatte COVID. Ist die Grippeimpfung fällig?"
    follow_up = "Welche Impfungen braucht er heute?"

    def parse_mock(text, lang):
        vaccines = [VaccineId.INFLUENZA] if text == question else []
        return apply(ParsedQuestion(intent="decision", vaccines=vaccines, q_de=text), text, lang)

    monkeypatch.setattr(seams, "parse_question", parse_mock)
    request = AskRequest(
        question=question,
        lang="de",
        as_of=date(2026, 12, 6),
        profile=Profile(birth_date=date(1960, 6, 1), sex="m", residence_canton="ZH"),
        pharmacy_canton="ZH",
        facts={"influenza_this_season": True},
        records=[
            dose("dtp", "2010"),
            dose("pneumococcal", "2023-06-01").model_copy(update={"product_raw": "PCV20"}),
            *(dose("tbe", f"2026-11-0{i}") for i in (1, 2, 3)),
        ],
    )

    def parsed_body(current: AskRequest):
        body = current.model_dump(mode="json")
        response = counter.post("/api/parse", json=body)
        assert response.status_code == 200, response.text
        return {**body, "parsed": response.json()["parsed"]}

    first = counter.post("/api/decide", json=parsed_body(request))
    assert first.status_code == 200, first.text
    first_cards = first.json()["assessment"]["vaccines"]
    assert [(v["vaccine"], v["status"]) for v in first_cards] == [("influenza", "UP_TO_DATE")]

    later_body = parsed_body(request.model_copy(update={"question": follow_up}))
    decision = counter.post("/api/decide", json=later_body)
    assert decision.status_code == 200, decision.text
    cards = {v["vaccine"]: v for v in decision.json()["assessment"]["vaccines"]}
    assert cards["influenza"]["status"] == "UP_TO_DATE"
    for vaccine in ("tbe", "pneumococcal"):
        assert cards[vaccine]["status"] == "INFO_MISSING" and cards[vaccine]["due_date"] is None

    docs = counter.post("/api/reference", json=later_body)
    assert docs.status_code == 200, docs.text
    assert "Impfintervalle prüfen" in docs.json()["answer"]
    assert any(c["id"] == "tbe.series_intervals:0" for c in docs.json()["citations"])
    assert "10 Jahre" not in docs.json()["answer"]
