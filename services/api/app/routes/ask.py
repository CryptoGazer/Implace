"""Counter assistant: the model reads the question, the rules engine decides, RAG explains.

parse_question -> only vaccines outside our sources: "not in our sources" (kind "unknown")
               -> DECISION: rules engine with the session context (booklet, canton, answers)
               -> REFERENCE or a co-administration question: search_kb + answer_rag
               -> OUT_OF_SCOPE: polite refusal (kind "unknown")
The model never produces a status, date, permission or coverage: those come from the engine.
"""

from datetime import date

from dateutil.relativedelta import relativedelta
from fastapi import APIRouter

from app.settings import as_of
from contracts import AskRequest, AskResult, AskTopic, Intent, ParsedQuestion, Profile, seams

router = APIRouter()


def _profile(req: AskRequest, parsed: ParsedQuestion, today: date) -> Profile | None:
    if req.profile is not None:
        conditions = list(dict.fromkeys([*req.profile.conditions, *parsed.conds]))
        return req.profile.model_copy(update={"conditions": conditions})
    if parsed.age is None:
        return None
    # Only the age is known: any birth date that gives this completed age on `today` will do.
    return Profile(
        birth_date=today - relativedelta(years=parsed.age),
        residence_canton=parsed.canton,
        conditions=parsed.conds,
    )


def _decide(req: AskRequest, parsed: ParsedQuestion, today: date) -> AskResult:
    profile = _profile(req, parsed, today)
    canton = parsed.canton or req.pharmacy_canton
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
    return seams.answer_rag(req.question, req.lang, chunks)


@router.post("/ask")
def ask(req: AskRequest) -> AskResult:
    today = req.as_of or as_of()
    parsed = seams.parse_question(req.question, req.lang)
    if parsed.intent == Intent.OUT_OF_SCOPE:
        return AskResult(
            kind="unknown", answer="", parsed=parsed, snapshot_id=seams.load_snapshot().id
        )
    if parsed.other_vaccines and not parsed.vaccines:
        # Only vaccines outside our sources: say so instead of guessing (brief: "I don't know").
        return AskResult(
            kind="unknown", answer="", parsed=parsed, snapshot_id=seams.load_snapshot().id
        )
    if parsed.intent == Intent.REFERENCE:
        return _rag(req, parsed, today).model_copy(update={"parsed": parsed})

    decision = _decide(req, parsed, today)
    if AskTopic.COADMINISTRATION in parsed.asks:
        rag = _rag(req, parsed, today)
        decision = decision.model_copy(
            update={"answer": rag.answer, "citations": rag.citations, "claims": rag.claims}
        )
    return decision
