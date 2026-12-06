"""Counter question -> ParsedQuestion (codes only): the "parse" model, then the glossary.

The model only reads: it never answers and never decides. Its prompt stays short (the one
measured in the eval plus other_vaccines), because a long prompt made the fast model miss its
timeout. What the eval showed models get wrong systematically is fixed in code by llm/glossary.py
(vaccine words and brands, out-of-list vaccines, towns, "turns 65 tomorrow", words that
state the sex: the model reads pronouns and context, a word such as "Frau" decides). Everything is
checked against the contract enums here; anything outside them is dropped rather than guessed.
Measure with eval/latency/eval_parse.py (17 counter situations x 5 languages + 60 cantonal).
"""

from __future__ import annotations

import logging
from concurrent.futures import Future, ThreadPoolExecutor

from contracts.enums import AskTopic, Condition, Intent, Lang, VaccineId
from contracts.questions import ParsedQuestion
from engine.facts import CONDITION_FACTS
from llm import facts as stated
from llm import glossary
from llm.client import LLMResult, LLMUnavailable, chat_json, live

log = logging.getLogger("llm")
# The facts reading (llm/facts.py) runs beside the parse; its own pool, apart from the hedges'.
_beside = ThreadPoolExecutor(max_workers=16, thread_name_prefix="facts")

CANTONS = sorted(glossary.CANTON_CODES)

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "intent",
        "vaccines",
        "other_vaccines",
        "age",
        "canton",
        "conds",
        "absent_conditions",
        "asks",
        "q_de",
        "sex",
    ],
    "properties": {
        "intent": {"type": "string", "enum": [i.value for i in Intent]},
        "vaccines": {
            "type": "array",
            "maxItems": len(VaccineId),
            "items": {"type": "string", "enum": [v.value for v in VaccineId]},
        },
        "other_vaccines": {"type": "array", "maxItems": 5, "items": {"type": "string"}},
        "age": {"type": ["integer", "null"]},
        "canton": {"type": ["string", "null"], "enum": [*CANTONS, None]},
        # maxItems + "never guess" in the prompt: without them small models invent conditions.
        "conds": {
            "type": "array",
            "maxItems": len(Condition),
            "items": {"type": "string", "enum": [c.value for c in Condition]},
        },
        "absent_conditions": {
            "type": "array",
            "items": {"type": "string", "enum": [c.value for c in Condition]},
        },
        "asks": {
            "type": "array",
            "maxItems": len(AskTopic),
            "items": {"type": "string", "enum": [a.value for a in AskTopic]},
        },
        "q_de": {"type": "string"},
        "sex": {"type": ["string", "null"], "enum": ["f", "m", None]},
    },
}

PROMPT = (
    "Extract structured facts from a pharmacist's question (any of German, French, Italian, "
    "Romansh, English). Do NOT answer it and do NOT decide anything.\n"
    "Rules:\n"
    "- intent: 'decision' if it is about vaccinating THIS patient (indication, timing, coverage, "
    "pharmacy permission). The patient stands at the counter: which vaccines are recommended, "
    "due or missing for 'her', 'a young woman', 'a 25-year-old', 'today' or for nobody named "
    "is 'decision' too. 'reference' only for knowledge that does not depend on the patient: "
    "doses and intervals of a scheme, co-administration, products, prices, side effects, a "
    "group in general (plural, 'in general', 'in Switzerland'); 'out_of_scope' if it is not "
    "about vaccination.\n"
    "- vaccines: only vaccines the pharmacist asks about for this patient.\n"
    "- other_vaccines: vaccines named in the question that have no code in the list, as written.\n"
    "- conds: the patient's explicitly present conditions (not a relative's); absent_conditions: "
    "explicitly negated for this patient. Never infer absence. Chemotherapy -> "
    "immunosuppressive_therapy.\n"
    "- asks: what the pharmacist asks about, each value at most once.\n"
    "- canton: two-letter code if a canton or Swiss city is named, else null.\n"
    "- q_de: the question in German.\n"
    "- sex: 'f' or 'm' only if the question states the patient's sex (a word, a title, a "
    "pronoun for the patient, a pregnancy). First names and generic words (Patient, patient, "
    "client, Kunde, paziente) do not state it: null.\n"
    "Return JSON only.\n"
    "Question: "
)


def _codes(values: object, allowed: type) -> list:
    """Keep known codes once each, in order; drop anything else instead of guessing."""
    ok = {m.value for m in allowed}
    out: list = []
    for v in values if isinstance(values, list) else []:
        if isinstance(v, str) and v in ok and v not in out:
            out.append(v)
    return out


def to_parsed(data: dict, question: str) -> ParsedQuestion:
    """Model JSON -> contract object, before the glossary; invalid fields become empty."""
    intent = data.get("intent")
    age = data.get("age")
    canton = data.get("canton")
    others = data.get("other_vaccines")
    others = [o.strip() for o in others if isinstance(o, str)] if isinstance(others, list) else []
    conditions = _codes(data.get("conds"), Condition)
    updates = {CONDITION_FACTS[c]: False for c in _codes(data.get("absent_conditions"), Condition)}
    updates.update({CONDITION_FACTS[c]: True for c in conditions})
    return ParsedQuestion(
        intent=intent if intent in {i.value for i in Intent} else Intent.REFERENCE,
        vaccines=_codes(data.get("vaccines"), VaccineId),
        other_vaccines=list(dict.fromkeys(o for o in others if o))[:5],
        age=age if isinstance(age, int) and not isinstance(age, bool) and 0 <= age <= 120 else None,
        canton=canton if canton in glossary.CANTON_CODES else None,
        conds=conditions,
        fact_updates=updates,
        asks=_codes(data.get("asks"), AskTopic),
        q_de=str(data.get("q_de") or "").strip() or question,
        sex=data.get("sex") if data.get("sex") in ("f", "m") else None,
    )


def with_stated(parsed: ParsedQuestion, reading: stated.Reading | None) -> ParsedQuestion:
    """The facts the message states about the patient (the model, llm/facts.py) checked against
    the parse's own reading. No wording rules here: the two model readings are only reconciled.
    - No reading (the model was down): the parse as it was.
    - A condition the parse saw that the facts reading does not confirm is dropped, so the engine
      asks its question: two readings that disagree are asked, never assumed ("ihre Tochter ist
      schwanger" is not the patient's pregnancy).
    - A message with facts about the patient is about the patient: a statement the parse called
      "out of scope" or "reference" continues the conversation as a decision on the vaccines
      those facts concern ("er war doch im Wald", "il a reçu toutes les vaccinations de base").
    - A reference question without any is knowledge, not the patient: no sex for the patient
      ("Was gilt für Schwangere?" in the middle of a conversation about a man).
    """
    if reading is None:
        return parsed
    facts = dict(reading.facts)
    if parsed.intent == Intent.REFERENCE and not facts:
        return parsed.model_copy(update={"fact_updates": {}, "conds": [], "sex": None})
    update: dict = {
        "fact_updates": facts,
        "conds": [c for c in parsed.conds if facts.get(CONDITION_FACTS[c]) is True],
    }
    if facts and parsed.intent in (Intent.OUT_OF_SCOPE, Intent.REFERENCE):
        update["intent"] = Intent.DECISION
        if not parsed.vaccines and not parsed.other_vaccines:
            topics = (stated.topic(f) for f in facts)
            update["vaccines"] = reading.vaccines or list(dict.fromkeys(t for t in topics if t))
    return parsed.model_copy(update=update)


def _read_facts(text: str) -> stated.Reading | None:
    try:
        return stated.read(text)
    except LLMUnavailable as e:
        log.warning("facts reading unavailable, the parse stays as it was: %s", e)
        return None


def _wait(job: Future | None) -> stated.Reading | None:
    if job is None:
        return None
    try:
        return job.result(timeout=20)
    except Exception as e:  # a reading that never comes must not cost the parse
        log.warning("facts reading failed: %s", e)
        return None


def parse_with_trace(text: str, lang: Lang | str) -> tuple[ParsedQuestion, LLMResult]:
    """The final parse plus the raw model result (which model answered, how fast, its JSON)."""
    messages = [{"role": "user", "content": PROMPT + text}]
    beside = _beside.submit(_read_facts, text) if live() else None  # in parallel: no extra wait
    result = chat_json("parse", messages, SCHEMA, max_tokens=600)
    parsed = glossary.apply(to_parsed(result.data, text), text, str(lang))
    return with_stated(parsed, _wait(beside)), result


def parse_question(text: str, lang: Lang) -> ParsedQuestion:
    """Raises llm.client.LLMUnavailable if the primary and the fallback model both fail."""
    return parse_with_trace(text, lang)[0]
