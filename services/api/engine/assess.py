"""Engine entry points: one vaccine (`evaluate_vaccine`) and the whole booklet (`assess`)."""

from datetime import date
from functools import cache

from contracts import (
    AssessResult,
    Citation,
    FollowUpQuestion,
    Profile,
    VaccinationRecord,
    VaccinationStatus,
    VaccineAssessment,
)
from engine import canton, coverage, followup, safety
from engine.context import Ctx
from engine.outcome import Outcome
from engine.rulebook import RuleBook
from engine.vaccines import (
    covid19,
    dtp,
    influenza,
    meningococcal,
    pneumococcal,
    rsv,
    tbe,
    zoster,
)

EVALUATORS = {
    "dtp": dtp.evaluate,
    "influenza": influenza.evaluate,
    "covid19": covid19.evaluate,
    "pneumococcal": pneumococcal.evaluate,
    "zoster": zoster.evaluate,
    "rsv": rsv.evaluate,
    "tbe": tbe.evaluate,
    "men_acwy": meningococcal.evaluate_acwy,
    "men_b": meningococcal.evaluate_b,
}
# Shown only when indicated or present in the booklet.
OPTIONAL = {"men_acwy", "men_b"}


@cache
def rulebook() -> RuleBook:
    return RuleBook.load()


def snapshot_id() -> str:
    return f"rules-{rulebook().digest}"


def evaluate_vaccine(
    vaccine: str,
    profile: Profile,
    records: list[VaccinationRecord],
    as_of: date,
    canton_code: str,
    answers: dict[str, bool | None],
) -> Outcome:
    """Indication and schedule of one vaccine; `asked` lists the unknown facts it consulted."""
    ctx = Ctx.build(profile, records, as_of, canton_code, rulebook(), answers)
    out = EVALUATORS[vaccine](ctx)
    out.asked = set(ctx.asked)
    return out


def evaluate_full(
    vaccine: str,
    profile: Profile,
    records: list[VaccinationRecord],
    as_of: date,
    canton_code: str,
    answers: dict[str, bool | None],
) -> Outcome:
    """Indication and schedule, then referral, canton permission and coverage."""
    ctx = Ctx.build(profile, records, as_of, canton_code, rulebook(), answers)
    out = EVALUATORS[vaccine](ctx)
    mine = [r for r in ctx.records if vaccine in r.antigens]
    if mine and not ctx.doses(vaccine) and out.indicated and out.actionable:
        out.status = VaccinationStatus.UNREADABLE_ENTRY  # entries exist but carry no date
        out.reason("UNDATED_ENTRY")
    safety.apply(ctx, out)
    canton.apply(ctx, out, has_doses=bool(ctx.doses(vaccine)))
    coverage.apply(ctx, out)
    out.asked = set(ctx.asked)
    return out


def find_citation(chunk_id: str) -> Citation | None:
    """The citation behind an id from an assessment: `<rule_id>:<n>` of a rule or a canton."""
    base, _, _ = chunk_id.rpartition(":")
    book = rulebook()
    if base in book.rules:
        return next((c for c in book.citations(base) if c.id == chunk_id), None)
    parts = base.split(".")
    if len(parts) == 3 and parts[0] == "canton":
        rule = canton.find_rule(parts[1], parts[2])
        if rule is not None and chunk_id == f"{base}:0":
            return canton.citation(book, rule)
    return None


def _shown(vaccine: str, out: Outcome, records: list[VaccinationRecord]) -> bool:
    if vaccine not in OPTIONAL:
        return True
    return out.indicated or any(vaccine in r.antigens for r in records)


def assess(
    profile: Profile,
    records: list[VaccinationRecord],
    as_of: date,
    pharmacy_canton: str,
    facts: dict[str, bool | None] | None = None,
) -> AssessResult:
    supplied = facts or {}
    answers = {fact: value for fact, value in supplied.items() if value is not None}
    book = rulebook()

    def run(given: dict[str, bool]) -> dict[str, Outcome]:
        current_facts = {**supplied, **given}
        outs = {
            v: evaluate_full(v, profile, records, as_of, pharmacy_canton, current_facts)
            for v in EVALUATORS
        }
        return {v: o for v, o in outs.items() if _shown(v, o, records)}

    outcomes = run(answers)
    pending = followup.questions(run, answers, outcomes)
    for fact, _, affected in pending:
        if fact in supplied and supplied[fact] is None:
            for vaccine in affected:
                outcomes[vaccine] = Outcome(vaccine, reasons=["RISK_UNKNOWN"])
    citations: dict[str, Citation] = {}
    vaccines, conflicts = [], []
    for v, out in outcomes.items():
        ids = []
        for rule_id in out.rule_ids:
            if rule_id in book.rules:
                for c in book.citations(rule_id):
                    citations[c.id] = c
                    ids.append(c.id)
        for c in out.extra_citations:
            citations[c.id] = c
            ids.append(c.id)
        conflicts += out.conflict_details
        vaccines.append(
            VaccineAssessment(
                vaccine=v,
                status=out.status,
                due_date=out.due_date,
                permission=out.permission,
                coverage=out.coverage,
                coverage_change=out.coverage_change,
                doctor_required=bool(out.doctor_reasons),
                doctor_reasons=out.doctor_reasons,
                reasons=out.reasons,
                rule_ids=out.rule_ids,
                calculation=out.calculation,
                citations=ids,
                conflicts=out.conflicts,
            )
        )
    questions = []
    for fact, prio, affected in pending:
        if fact in supplied:
            continue
        conditions, cite = followup.checklist(book, fact)
        questions.append(
            FollowUpQuestion(
                id=fact,
                fact=fact,
                priority=prio,
                vaccines=affected,
                conditions=conditions,
                citation=cite,
            )
        )
    return AssessResult(
        vaccines=vaccines,
        questions=questions,
        conflicts=conflicts,
        citations=citations,
        snapshot_id=snapshot_id(),
    )
