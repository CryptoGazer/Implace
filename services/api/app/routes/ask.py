"""Counter assistant: the model reads the question, the rules engine decides, RAG explains.

In steps, so the screen can hide the waiting: /api/parse reads the question (and says which
steps follow) while the pharmacist drops the booklet; /api/decide runs the engine, again after
every follow-up answer; /api/reference fetches the documents' answer once. /api/ask is all three.

plan "unknown": out of scope
     "rules":   DECISION, rules engine with the session context (booklet, canton, answers)
     "rag":     REFERENCE, or only vaccines outside our codes: search_kb + answer_rag;
                "not in the documents" comes with where to check (llm.rag.dont_know)
     "rules+rag": DECISION: engine plus the documents' answer ("rules" is no longer planned)
The model never produces a status, date, permission or coverage: those come from the engine.
"""

from datetime import date

from dateutil.relativedelta import relativedelta
from fastapi import APIRouter

from app.canton_answer import canton_answer, canton_question, named_male
from app.settings import as_of
from contracts import (
    AskRequest,
    AskResult,
    Intent,
    ParsedQuestion,
    ParseResult,
    Plan,
    Profile,
    seams,
)
from contracts.fixtures import MOCK_SNAPSHOT_ID, load_b2
from engine.assess import rulebook
from llm.client import LLMUnavailable
from llm.rag import dont_know

router = APIRouter()


def _profile(req: AskRequest, parsed: ParsedQuestion, today: date) -> Profile | None:
    # A man named as such ("Mann 55", "homme") is not asked about a pregnancy.
    male = "m" if named_male(req.question, req.lang) else None
    if req.profile is not None:
        conditions = list(dict.fromkeys([*req.profile.conditions, *parsed.conds]))
        # A canton or town in the question is where the person lives (TBE risk area).
        residence = req.profile.residence_canton or parsed.canton
        return req.profile.model_copy(
            update={"conditions": conditions, "sex": req.profile.sex or male,
                    "residence_canton": residence}
        )  # fmt: skip
    if parsed.age is None:
        return None
    # Only the age is known: any birth date that gives this completed age on `today` will do.
    return Profile(
        birth_date=today - relativedelta(years=parsed.age),
        residence_canton=parsed.canton,
        conditions=parsed.conds,
        sex=male,
    )


def pharmacy_canton(req: AskRequest, parsed: ParsedQuestion) -> str | None:
    """The canton whose rules decide what the pharmacy may give: the pharmacy's own (the screen
    always sends it). A canton named in the question is where the person lives, except in a
    question about a canton's rule with no person in it ("may a pharmacy in GE give RSV?").
    Without a pharmacy canton (other API clients) the named one is the best guess."""
    about_a_person = parsed.age is not None or req.profile is not None
    if parsed.canton and canton_question(parsed) and not about_a_person:
        return parsed.canton
    return req.pharmacy_canton or parsed.canton


def _decide(req: AskRequest, parsed: ParsedQuestion, today: date) -> AskResult:
    profile = _profile(req, parsed, today)
    canton = pharmacy_canton(req, parsed)
    if profile is None and canton and canton_question(parsed):
        # "May a pharmacy in GE give RSV?": the cantonal table answers; no birth date needed.
        snapshot = seams.load_snapshot()
        found = canton_answer(parsed, canton, req.lang, rulebook(), snapshot.id)
        if found is not None:
            return found
    missing = [name for name, value in (("age", profile), ("canton", canton)) if value is None]
    if missing:
        return AskResult(
            kind="unknown",
            answer="",
            parsed=parsed,
            missing=missing,
            snapshot_id=seams.load_snapshot().id,
        )
    result = seams.assess(profile, req.records, today, canton, facts=req.facts)
    if parsed.vaccines:
        asked = set(parsed.vaccines)
        result = result.model_copy(
            update={
                "vaccines": [v for v in result.vaccines if v.vaccine in asked],
                "questions": [q for q in result.questions if asked & set(q.vaccines)],
                "conflicts": [c for c in result.conflicts if c.vaccine in asked],
            }
        )
    return AskResult(
        kind="rules", answer="", parsed=parsed, assessment=result, snapshot_id=result.snapshot_id
    )


def _rag(req: AskRequest, parsed: ParsedQuestion, today: date) -> AskResult:
    chunks = seams.search_kb(req.question, parsed.q_de, today, parsed.vaccines)
    result = seams.answer_rag(req.question, req.lang, chunks)
    if result.snapshot_id == MOCK_SNAPSHOT_ID:
        # Knowledge base not connected yet: like the booklet mock, the B2 fixture never passes
        # for an answer to this question.
        return AskResult(kind="unknown", answer="", snapshot_id=result.snapshot_id)
    if result.kind == "unknown" and not result.answer:
        # Not in the documents: say where to check instead (Timur, 2026-12-05).
        return result.model_copy(update={"answer": dont_know(req.lang, parsed.asks)})
    return result


def plan(parsed: ParsedQuestion) -> Plan:
    if parsed.intent == Intent.OUT_OF_SCOPE:
        return "unknown"
    if parsed.intent == Intent.REFERENCE or (parsed.other_vaccines and not parsed.vaccines):
        # Only vaccines outside our codes (BCG, rotavirus...): the engine has no rules for them,
        # but D01 answers many; RAG says "not in the documents" otherwise (Timur, 2026-12-05).
        return "rag"
    # Every decision also gets the documents' answer, fetched while the pharmacist answers the
    # follow-up questions, so the wait does not grow (Pasha's proposal (d), Timur 2026-12-05).
    return "rules+rag"


def _parsed(req: AskRequest) -> ParsedQuestion:
    if req.parsed:
        return req.parsed
    parsed = seams.parse_question(req.question, req.lang)
    # Without the model key the seam hands back the cached B2 fixture for any question; that is
    # the parse of another question, so it is a model outage, not an answer (as for the booklet).
    if parsed is load_b2().parsed:
        raise LLMUnavailable("question parser not connected")
    return parsed


def _unknown(parsed: ParsedQuestion) -> AskResult:
    return AskResult(kind="unknown", answer="", parsed=parsed, snapshot_id=seams.load_snapshot().id)


@router.post("/parse")
def parse(req: AskRequest) -> ParseResult:
    parsed = _parsed(req)
    return ParseResult(parsed=parsed, plan=plan(parsed), snapshot_id=seams.load_snapshot().id)


@router.post("/decide")
def decide(req: AskRequest) -> AskResult:
    parsed = _parsed(req)
    if plan(parsed) not in ("rules", "rules+rag"):
        return _unknown(parsed)
    return _decide(req, parsed, req.as_of or as_of())


@router.post("/reference")
def reference(req: AskRequest) -> AskResult:
    parsed = _parsed(req)
    if plan(parsed) == "unknown":
        return _unknown(parsed)
    return _rag(req, parsed, req.as_of or as_of()).model_copy(update={"parsed": parsed})


@router.post("/ask")
def ask(req: AskRequest) -> AskResult:
    today = req.as_of or as_of()
    parsed = _parsed(req)
    steps = plan(parsed)
    if steps == "unknown":
        return _unknown(parsed)
    if steps == "rag":
        return _rag(req, parsed, today).model_copy(update={"parsed": parsed})
    decision = _decide(req, parsed, today)
    if steps == "rules+rag" and not (decision.answer and decision.assessment is None):
        # (A canton question already has its answer from the table: no documents' answer over it.)
        rag = _rag(req, parsed, today)
        decision = decision.model_copy(
            update={"answer": rag.answer, "citations": rag.citations, "claims": rag.claims}
        )
    return decision
