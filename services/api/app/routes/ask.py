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

from app.canton_answer import canton_answer, canton_question
from app.question_doses import told_doses
from app.reference_answers import booklet_reference, flu_pharmacy_coverage
from app.settings import as_of
from contracts import (
    AskRequest,
    AskResult,
    Evidence,
    Intent,
    ParsedQuestion,
    ParseResult,
    Plan,
    Profile,
    VaccinationRecord,
    seams,
)
from contracts.fixtures import MOCK_SNAPSHOT_ID, load_b2
from engine.assess import rulebook
from engine.context import Ctx, existing
from engine.dates import age_on, record_range
from engine.facts import CONDITION_FACTS
from llm.client import LLMUnavailable
from llm.glossary import sex_named
from llm.rag import dont_know

router = APIRouter()
MAX_CONTEXT_AGES = 3  # keep total counts even when only the latest ages are useful


def _profile(req: AskRequest, parsed: ParsedQuestion, today: date) -> Profile | None:
    # The sex the question's words state (parsed.sex: "Frau", "Monsieur"...); the glossary's word
    # check stays as the fallback for a parse without the field. A man is never asked about a
    # pregnancy, but a relative is not the patient: "pflegt ihren Vater" leaves it open (P5).
    sex = parsed.sex or sex_named(req.question, req.lang)
    if req.profile is not None:
        conditions = list(dict.fromkeys([*req.profile.conditions, *parsed.conds]))
        # A canton or town in the question is where the person lives (TBE risk area).
        residence = req.profile.residence_canton or parsed.canton
        return req.profile.model_copy(
            update={"conditions": conditions, "sex": req.profile.sex or sex,
                    "residence_canton": residence}
        )  # fmt: skip
    if parsed.age is None:
        return None
    # Only the age is known: any birth date that gives this completed age on `today` will do.
    return Profile(
        birth_date=today - relativedelta(years=parsed.age),
        residence_canton=parsed.canton,
        conditions=parsed.conds,
        sex=sex,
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
    given = req.question_doses_given
    told = [] if given else told_doses(req.records, req.question, req.lang, today)
    result = seams.assess(
        profile, [*req.records, *told], today, canton, facts={**req.facts, **parsed.fact_updates}
    )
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
        kind="rules",
        answer="",
        parsed=parsed,
        assessment=result,
        told=told,
        snapshot_id=result.snapshot_id,
    )


def reference_records(
    req: AskRequest, profile: Profile | None, today: date
) -> list[VaccinationRecord]:
    return existing(req.records, today, profile.birth_date if profile else None)


def reference_facts(
    req: AskRequest, parsed: ParsedQuestion, profile: Profile | None, today: date
) -> dict[str, bool | None]:
    given = {**req.facts, **parsed.fact_updates}
    if profile is None:
        return given
    ctx = Ctx.build(profile, [], today, pharmacy_canton(req, parsed) or "", rulebook(), given)
    # Keep explicitly skipped answers and the same precedence as the engine for profile facts.
    return {**given, **ctx.known}


def person_context(req: AskRequest, parsed: ParsedQuestion, today: date) -> str | None:
    """Who is at the counter, for the documents' answer (Timur's live runs, 05.12): age, sex,
    conditions, cantons and, for the vaccines asked about, the age at each dose in the booklet.
    Never a name (the API has none) and never a date: given the dates, the model computed a
    next dose itself and got it wrong ("nächste 18.10.2031", the engine says 2041: P7); the age
    at a dose is what picks the rule ("last dose before 65: 20 years"). None for a question
    about no one, which keeps the general answer."""
    profile = _profile(req, parsed, today)
    facts = reference_facts(req, parsed, profile, today)
    records = reference_records(req, profile, today)
    parts: list[str] = []
    if profile is not None:
        parts.append(f"age {age_on(profile.birth_date, today)}")
        if profile.sex in ("f", "m"):
            parts.append("woman" if profile.sex == "f" else "man")
        conditions = [str(c) for c in profile.conditions if facts.get(CONDITION_FACTS[c]) is True]
        if conditions:
            parts.append("conditions: " + ", ".join(conditions))
        if profile.residence_canton:
            parts.append(f"lives in canton {profile.residence_canton}")
    if parts and req.pharmacy_canton:
        parts.append(f"pharmacy in canton {req.pharmacy_canton}")
    vaccines = parsed.vaccines or sorted({v for record in records for v in record.antigens})
    for vaccine in vaccines:
        matching = [r for r in records if vaccine in r.antigens]
        booklet = [r for r in matching if r.evidence != Evidence.SELF_REPORTED]
        dated = sorted((r for r in booklet if r.date is not None), key=lambda r: record_range(r)[0])
        if dated:
            count = f"{vaccine}: {len(dated)} dated booklet entries"
            if profile:
                ages = [
                    str(age_on(profile.birth_date, max(profile.birth_date, record_range(r)[0])))
                    for r in dated[-MAX_CONTEXT_AGES:]
                ]
                count += f" (latest at ages {', '.join(ages)})"
            parts.append(count)
        if undated := len(booklet) - len(dated):
            parts.append(f"{vaccine}: {undated} undated booklet entries (dates unknown)")
        if reported := len(matching) - len(booklet):
            parts.append(f"{vaccine}: {reported} self-reported entries")
    labels = {True: "yes", False: "no", None: "unknown"}
    answers = [
        f"{fact.replace('_', ' ')}: {labels[value]}"
        for fact, value in facts.items()
        if fact in RISK_WORDS or fact in req.facts or fact in parsed.fact_updates
    ]
    if answers:
        parts.append("patient facts: " + "; ".join(answers))
    return "; ".join(parts) or None


# Words of the documents' risk-group sections for a "yes" to a follow-up question: the search
# then finds the section for this person (COVID for a 41-year-old with a chronic disease found
# only the ">= 65" section, Timur's run 05.12). German: the search text is the German question.
RISK_WORDS = {
    "chronic_disease": "Risikogruppe chronische Krankheit erhöhtes Komplikationsrisiko",
    "immunodeficiency": "Immundefizienz Immunsuppression Risikogruppe",
    "pregnant": "Schwangerschaft",
    "autoimmune": "Autoimmunerkrankung",
    "tbe_risk_area": "FSME-Risikogebiet",
    "rsv_high_risk": "erhöhtes Risiko RSV Risikogruppe",
    "rsv_very_high_risk": "sehr hohes Risiko RSV Risikogruppe",
    "infant_contact": "Kontakt mit Säuglingen",
    "risk_contact": "Kontakt mit Risikopersonen",
}


def search_text(parsed: ParsedQuestion, facts: dict[str, bool | None]) -> str:
    risks = [RISK_WORDS[f] for f, yes in facts.items() if yes and f in RISK_WORDS]
    return " ".join([parsed.q_de, *risks]).strip()


def _rag(req: AskRequest, parsed: ParsedQuestion, today: date) -> AskResult:
    coverage = flu_pharmacy_coverage(req.question, parsed, req.lang, today)
    if coverage is not None:
        return coverage
    profile = _profile(req, parsed, today)
    facts = reference_facts(req, parsed, profile, today)
    answer = booklet_reference(
        parsed,
        req.lang,
        profile,
        reference_records(req, profile, today),
        today,
        pharmacy_canton(req, parsed),
        facts,
    )
    if answer is not None:
        return answer
    chunks = seams.search_kb(
        req.question,
        search_text(parsed, facts),
        today,
        parsed.vaccines,
        lang=req.lang,
        asks=parsed.asks,
    )
    context = person_context(req, parsed, today)
    result = seams.answer_rag(req.question, req.lang, chunks, context=context)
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
    if req.parsed is None:
        seams.warm_search(req.question)  # embedded while the model parses it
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
