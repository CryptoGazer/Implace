"""Pneumococcal: one conjugate (PCV) dose from 65 or in a risk group (D01 1.5 d, 3.1 h).

Earlier doses are classified by the product name read from the booklet; the result is a
status, never a brand.
"""

from contracts import VaccinationRecord, VaccinationStatus
from engine import facts as F
from engine.context import Ctx
from engine.dates import add, record_range
from engine.history import no_doses_known
from engine.outcome import Outcome

AGE = "pneumococcal.indication.age_65"
RISK = "pneumococcal.indication.risk"
PRIOR = "pneumococcal.prior_vaccines"

REASON = {"pcv13": "PCV13_ONLY", "pcv15": "PCV15_ONLY", "ppv23": "PPV23_ONLY"}


def classify(record: VaccinationRecord, types: dict[str, list[str]]) -> str | None:
    name = (record.product_raw or "").lower()
    for kind, aliases in types.items():
        if any(a in name for a in aliases):
            return kind
    return None


def evaluate(ctx: Ctx) -> Outcome:
    out = Outcome("pneumococcal")
    min_age = ctx.book.params(AGE)["min_age"]
    by_age = ctx.age >= min_age
    if by_age:
        out.use(AGE)
        out.reason("AGE_65_PLUS")
        out.indicated = True
    elif ctx.fact(F.CHRONIC_DISEASE) or ctx.fact(F.IMMUNODEFICIENCY):
        out.use(RISK)
        out.reason("RISK_GROUP")
        out.indicated = True
    if not out.indicated:
        out.status = VaccinationStatus.NOT_INDICATED
        return out

    p = ctx.book.params(PRIOR)
    doses = ctx.doses("pneumococcal")
    if not doses:
        if not no_doses_known(ctx, out):
            return out
        out.status = VaccinationStatus.CATCH_UP_NEEDED
        out.reason("NO_PCV")
        return out

    kinds = [(d, classify(d, p["types"])) for d in doses]
    out.use(PRIOR)
    higher = [record for record, kind in kinds if kind == "pcv_high"]
    if higher:
        # The age-based rule closes only with a dose at or after the 65th birthday.
        # For partial dates use the earliest possible day to establish that the rule applies.
        if not by_age or any(ctx.age_at(record_range(record)[0]) >= min_age for record in higher):
            out.status = VaccinationStatus.UP_TO_DATE
            out.reason("HIGHER_VALENT_PCV_DONE")
        elif higher[-1] is doses[-1]:
            first, last = record_range(higher[-1])
            age_at_dose = ctx.age_at(first)
            if age_at_dose == ctx.age_at(min(last, ctx.as_of)):
                out.step("age_at_last_dose", age_at_dose, PRIOR)
        # An earlier or imprecisely dated dose is not proof of the age-based rule. It may
        # have been given for risk, so keep INFO_MISSING rather than suggesting a repeat.
        return out
    if any(k is None for _, k in kinds):
        out.reason("PRODUCT_UNKNOWN")
        return out  # INFO_MISSING: the pharmacist has to read the product

    record, kind = kinds[-1]
    last = record_range(record)[1]
    due = add(last, months=p["gap_months"])
    out.reason(REASON[kind])
    out.step("last_dose", f"{last.isoformat()} ({kind.upper()})", PRIOR)
    out.step("add_interval", f"+{p['gap_months']}m", PRIOR)
    out.step("due", due.isoformat())
    out.due_date = due
    if due <= ctx.as_of:
        out.status = VaccinationStatus.CATCH_UP_NEEDED
    else:
        out.status = VaccinationStatus.UP_TO_DATE
        out.reason("MIN_INTERVAL_NOT_REACHED")
    return out
