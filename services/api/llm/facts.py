"""What a counter message states about the patient, as answers to the engine's own questions.

The context fix for "Weitere Frage" (bugs.md, AGY-B7): a pharmacist who already has an answer
goes back to something said or answered before ("Entschuldigung, er war doch oft im Wald", "elle
n'est finalement pas enceinte", "sie wurde diese Saison schon geimpft"). The model reads the
message and says which of the engine's follow-up questions it answers, and how. The questions
are the engine's (engine/facts.py, word for word what the screen shows, with the criteria the
rules take from the documents); the model never makes up a question. The screen keeps what comes
back (ParsedQuestion.fact_updates) until "Neue Person" and sends it with every later request.

It runs beside the question parse (llm/questions.py), in parallel, so the wait does not grow; a
failure leaves the parse as it was (no facts from the message, the engine asks its questions).
Measured with eval/latency/eval_parse.py --only facts and eval/context/run_context.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cache

from contracts.enums import VaccineId
from engine import facts as F
from llm.client import chat_json


@dataclass
class Reading:
    """The model's reading of one message: facts about the patient, the vaccines they concern."""

    facts: dict[str, bool] = field(default_factory=dict)
    vaccines: list[VaccineId] = field(default_factory=list)


@cache
def on_a_list() -> frozenset[str]:
    """Questions the pharmacist answers on the documents' own list, shown under the question
    (RSV risk, D05 table 3, and the maternal RSV criteria): never answered from a message. Team
    decision with #21 (bugs.md: the pharmacist confirms the RSV criteria); a word like "Asthma"
    is not the list's "Asthma unter kontinuierlicher Behandlung" (the model read it so, 5 of 6)."""
    from engine.assess import rulebook

    listed = {
        rule.params["fact"]
        for rule in rulebook().rules.values()
        if rule.params.get("fact") in F.QUESTIONS_DE and rule.params.get("conditions")
    }
    return frozenset(listed | {F.MATERNAL_RSV_ELIGIBLE})


def answerable() -> list[str]:
    """The engine's questions a message may answer, in the screen's order."""
    return [f for f in F.QUESTIONS_DE if f not in on_a_list()]


@cache
def catalog_text() -> str:
    return "\n".join(f"- {fact}: {F.QUESTIONS_DE[fact]}" for fact in answerable())


@cache
def schema() -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["facts", "vaccines"],
        "properties": {
            "facts": {
                "type": "array",
                "maxItems": len(answerable()),
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["fact", "value"],
                    "properties": {
                        "fact": {"type": "string", "enum": answerable()},
                        "value": {"type": "boolean"},
                    },
                },
            },
            "vaccines": {
                "type": "array",
                "maxItems": len(VaccineId),
                "items": {"type": "string", "enum": [v.value for v in VaccineId]},
            },
        },
    }


def prompt(text: str) -> str:
    return (
        "A pharmacist at a Swiss pharmacy's vaccination counter typed the message below (German, "
        "French, Italian or English). It may be a first question, a further question about the "
        "same patient, or a correction of something said or answered earlier.\n"
        "Return the engine's follow-up questions (catalog below, from the Swiss vaccination "
        "documents) that this message answers for THIS patient, each with true or false.\n"
        "- A correction or change of mind gives the new answer: 'ich habe mich vertan, er war "
        "zweimal im Wald' -> tbe_risk_area true; 'sie ist doch nicht schwanger' -> pregnant "
        "false; 'elle a déjà eu le vaccin contre la grippe cet automne' -> "
        "influenza_this_season true.\n"
        "- A first question counts too: 'Schwangere Kundin, 32' -> pregnant true; 'nimmt "
        "Methotrexat' -> immunodeficiency true; 'wohnt in Bern' -> tbe_risk_area true.\n"
        "- A 'what if' about the patient ('et si elle n'est pas enceinte ?') counts.\n"
        "- A statement that something said about the patient concerned someone else ('das war "
        "ihr Mann, nicht sie') answers that question false for the patient.\n"
        "- Only what the message says. Healthy, fit, an age or a sex alone answer nothing. "
        "General questions about a group ('Was gilt für Schwangere?') and facts about relatives "
        "or other people answer nothing for the patient: 'ihre Tochter ist schwanger', 'ihr "
        "Mann hat Diabetes' are never the patient's.\n"
        "- A disease answers the question it fits: asthma, COPD, diabetes, a heart or kidney "
        "disease -> chronic_disease true.\n"
        "- Asking about a vaccine ('Und die Pneumokokken-Impfung?', 'Et le zona ?') answers "
        "nothing. *_other_doses and *_this_season are true only if the message says the patient "
        "already received that vaccine.\n"
        "- vaccines: only if the message names no vaccine, the vaccines the answered questions "
        "concern (forest -> tbe); else empty.\n"
        "Nothing answered: empty lists. Return JSON only.\n"
        f"Catalog (id: question):\n{catalog_text()}\n"
        f"Message: {text}"
    )


# The vaccine a question belongs to, from its id; only when the model names none (no wording rules).
_TOPIC = {
    F.TBE_RISK_AREA: VaccineId.TBE,
    F.TBE_OTHER_DOSES: VaccineId.TBE,
    F.DTP_BASIC_COMPLETE: VaccineId.DTP,
    F.DTPA_THIS_PREGNANCY: VaccineId.DTP,
    F.RSV_HIGH_RISK: VaccineId.RSV,
    F.RSV_VERY_HIGH_RISK: VaccineId.RSV,
    F.MATERNAL_RSV_ELIGIBLE: VaccineId.RSV,
    F.SEVERE_IMMUNODEFICIENCY: VaccineId.ZOSTER,
}


def topic(fact: str) -> VaccineId | None:
    if fact in _TOPIC:
        return _TOPIC[fact]
    for suffix in ("_this_season", "_other_doses"):
        if fact.endswith(suffix) and fact[: -len(suffix)] in {v.value for v in VaccineId}:
            return VaccineId(fact[: -len(suffix)])
    return None


def to_reading(data: dict) -> Reading:
    """Model JSON -> Reading; ids outside the catalog and duplicates are dropped, not guessed."""
    facts: dict[str, bool] = {}
    for item in data.get("facts") or []:
        if not isinstance(item, dict):
            continue
        fact, value = item.get("fact"), item.get("value")
        if fact in answerable() and isinstance(value, bool) and fact not in facts:
            facts[fact] = value
    known = {v.value for v in VaccineId}
    vaccines = [VaccineId(v) for v in dict.fromkeys(data.get("vaccines") or []) if v in known]
    return Reading(facts, vaccines)


def read(text: str) -> Reading:
    """Raises llm.client.LLMUnavailable if the primary and the fallback model both fail."""
    messages = [{"role": "user", "content": prompt(text)}]
    result = chat_json("facts", messages, schema(), max_tokens=300)
    return to_reading(result.data)
