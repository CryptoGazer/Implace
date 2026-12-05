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
    if ctx.age >= ctx.book.params(AGE)["min_age"]:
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
    if any(k == "pcv_high" for _, k in kinds):
        out.status = VaccinationStatus.UP_TO_DATE
        out.reason("HIGHER_VALENT_PCV_DONE")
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
