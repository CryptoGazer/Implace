"""Context fix (llm/facts.py, questions.with_stated): what a message states about the patient,
as answers to the engine's own follow-up questions. No network: the model replies are stubbed."""

import json
import re
from pathlib import Path

from contracts import Lang
from contracts.enums import Intent, VaccineId
from contracts.questions import ParsedQuestion
from engine import facts as F
from llm import client, questions
from llm import facts as stated
from llm.client import LLMResult, LLMUnavailable
from llm.questions import with_stated

ROOT = Path(__file__).resolve().parents[3]


def parsed(**kw) -> ParsedQuestion:
    return ParsedQuestion(**{"intent": "decision", "q_de": "Frage", **kw})


def reading(facts=None, vaccines=()) -> stated.Reading:
    return stated.Reading(dict(facts or {}), [VaccineId(v) for v in vaccines])


# --- the catalog is the engine's questions, word for word the screen's -------------------------


def test_every_fact_the_engine_asks_is_in_the_catalog() -> None:
    source = "\n".join(p.read_text() for p in (ROOT / "services/api/engine").rglob("*.py"))
    ids = (getattr(F, c) for c in set(re.findall(r"\bF\.([A-Z_]+)\b", source)))
    named = {i for i in ids if isinstance(i, str) and "{" not in i}  # patterns come per vaccine
    named |= set(re.findall(r'fact\("([a-z_0-9]+)"\)', source))
    assert named <= set(F.QUESTIONS_DE)
    assert {f.format(vaccine=v) for f in (F.THIS_SEASON,) for v in ("influenza", "covid19")} <= set(
        F.QUESTIONS_DE
    )


def test_catalog_questions_are_the_screens_word_for_word() -> None:
    de = json.loads((ROOT / "apps/web/src/messages/de.json").read_text("utf-8"))["question"]
    assert F.QUESTIONS_DE == de


def test_prompt_lists_the_questions_a_message_may_answer() -> None:
    text = stated.prompt("x")
    assert all(f"- {fact}: {F.QUESTIONS_DE[fact]}" in text for fact in stated.answerable())


def test_questions_on_a_documents_list_are_left_to_the_pharmacist() -> None:
    # RSV risk (D05 table 3) and the maternal criteria: confirmed on the list the screen shows.
    listed = {"rsv_high_risk", "rsv_very_high_risk", "maternal_rsv_eligible"}
    assert listed <= stated.on_a_list()
    assert not listed & set(stated.answerable())
    assert not listed & set(
        stated.schema()["properties"]["facts"]["items"]["properties"]["fact"]["enum"]
    )
    r = stated.to_reading(
        {
            "facts": [
                {"fact": "rsv_very_high_risk", "value": True},
                {"fact": "chronic_disease", "value": True},
            ],
            "vaccines": [],
        }
    )
    assert r.facts == {"chronic_disease": True}


# --- the model's reply is checked against the catalog, never guessed ---------------------------


def test_reading_keeps_catalog_facts_only() -> None:
    r = stated.to_reading(
        {
            "facts": [
                {"fact": "tbe_risk_area", "value": True},
                {"fact": "travel_africa", "value": True},  # not an engine question
                {"fact": "pregnant", "value": "no"},  # not a boolean
                {"fact": "tbe_risk_area", "value": False},  # a duplicate: the first stays
                "garbage",
            ],
            "vaccines": ["tbe", "yellow_fever", "tbe"],
        }
    )
    assert r.facts == {"tbe_risk_area": True}
    assert r.vaccines == [VaccineId.TBE]


def test_topic_of_a_question_comes_from_its_id() -> None:
    assert stated.topic("tbe_risk_area") == VaccineId.TBE
    assert stated.topic("influenza_this_season") == VaccineId.INFLUENZA
    assert stated.topic("zoster_other_doses") == VaccineId.ZOSTER
    assert stated.topic("pregnant") is None  # concerns many vaccines


# --- the two model readings reconciled ---------------------------------------------------------


def test_no_reading_leaves_the_parse_as_it_was() -> None:
    p = parsed(conds=["pregnancy"], fact_updates={"pregnant": True})
    assert with_stated(p, None) == p


def test_a_correction_rewrites_the_earlier_answer() -> None:
    p = with_stated(parsed(vaccines=["tbe"]), reading({"tbe_risk_area": True}))
    assert p.fact_updates == {"tbe_risk_area": True} and p.vaccines == [VaccineId.TBE]


def test_a_statement_alone_continues_the_conversation() -> None:
    # "Entschuldigung, er war zweimal im Wald": the parse said out_of_scope (K2, Pasha's case).
    p = parsed(intent="out_of_scope")
    out = with_stated(p, reading({"tbe_risk_area": True}))
    assert out.intent == Intent.DECISION and out.vaccines == [VaccineId.TBE]
    out = with_stated(p, reading({"influenza_this_season": True}, ["influenza"]))
    assert out.vaccines == [VaccineId.INFLUENZA]
    assert with_stated(p, reading()).intent == Intent.OUT_OF_SCOPE  # nothing stated: as before


def test_a_named_vaccine_is_not_replaced_by_the_topic() -> None:
    out = with_stated(parsed(vaccines=["influenza"]), reading({"pregnant": False}, ["dtp"]))
    assert out.vaccines == [VaccineId.INFLUENZA]


def test_a_reference_question_states_nothing_about_the_patient() -> None:
    # "Was gilt allgemein für Schwangere?" in a conversation about a man (N03).
    p = parsed(intent="reference", conds=["pregnancy"], sex="f", fact_updates={"pregnant": True})
    out = with_stated(p, reading())
    assert out.fact_updates == {} and out.conds == [] and out.sex is None
    assert out.intent == Intent.REFERENCE


def test_a_statement_the_parse_called_reference_is_about_the_patient() -> None:
    # "Si, enfant il a reçu toutes les vaccinations de base contre le tétanos." (T13, T30 FR)
    p = parsed(intent="reference", vaccines=["dtp"])
    out = with_stated(p, reading({"dtp_basic_complete": True}))
    assert out.intent == Intent.DECISION and out.fact_updates == {"dtp_basic_complete": True}
    assert out.vaccines == [VaccineId.DTP]


def test_a_condition_the_facts_reading_does_not_confirm_is_asked() -> None:
    # "Ihre Tochter ist schwanger…": the parse saw a pregnancy, the facts reading not (N04).
    p = parsed(conds=["pregnancy"], fact_updates={"pregnant": True})
    out = with_stated(p, reading())
    assert out.conds == [] and out.fact_updates == {}
    confirmed = with_stated(p, reading({"pregnant": True}))
    assert confirmed.conds == ["pregnancy"] and confirmed.fact_updates == {"pregnant": True}


def test_parse_runs_the_facts_reading_beside_it(monkeypatch) -> None:
    roles: list[str] = []

    def fake_chat(role, messages, schema, max_tokens):
        roles.append(role)
        return LLMResult(
            {"intent": "out_of_scope", "vaccines": [], "other_vaccines": [], "age": None,
             "canton": None, "conds": [], "asks": [], "q_de": "x", "sex": None},
            "m", 0.1, False,
        )  # fmt: skip

    monkeypatch.setattr(questions, "chat_json", fake_chat)
    monkeypatch.setattr(questions, "live", lambda: True)
    monkeypatch.setattr(stated, "read", lambda text: reading({"tbe_risk_area": True}))
    p, _ = questions.parse_with_trace("Er war doch oft im Wald.", Lang.DE)
    assert roles == ["parse"] and p.fact_updates == {"tbe_risk_area": True}
    assert p.intent == Intent.DECISION and p.vaccines == [VaccineId.TBE]


def test_a_facts_reading_outage_does_not_cost_the_parse(monkeypatch) -> None:
    def down(text):
        raise LLMUnavailable("both models failed")

    monkeypatch.setattr(
        questions, "chat_json", lambda *a, **k: LLMResult(
            {"intent": "decision", "vaccines": ["influenza"], "other_vaccines": [], "age": 30,
             "canton": None, "conds": ["pregnancy"], "asks": [], "q_de": "x", "sex": "f"},
            "m", 0.1, False,
        ),
    )  # fmt: skip
    monkeypatch.setattr(questions, "live", lambda: True)
    monkeypatch.setattr(stated, "read", down)
    p, _ = questions.parse_with_trace("Schwangere Frau, 30, Grippe?", Lang.DE)
    assert p.conds == ["pregnancy"] and p.fact_updates == {"pregnant": True}


def test_the_facts_role_uses_the_parse_models() -> None:
    s = client.get_llm_settings()
    assert client.route("facts", s) == client.route("parse", s)
    assert client.hedge_after("facts", s) == client.hedge_after("parse", s)
