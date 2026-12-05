"""RSV: a single dose from 75, or 65-74 with a high risk (D05)."""

from contracts import VaccinationStatus
from engine import facts as F
from engine.context import Ctx
from engine.outcome import Outcome

AGE = "rsv.indication.age_75"
RISK = "rsv.indication.risk"
DOSE = "rsv.single_dose"


def evaluate(ctx: Ctx) -> Outcome:
    out = Outcome("rsv")
    if ctx.age < ctx.book.params(RISK)["high_risk_from"]:
        out.status = VaccinationStatus.NOT_INDICATED
        return out
    if ctx.doses("rsv"):
        out.use(DOSE)
        out.status = VaccinationStatus.UP_TO_DATE
        out.reason("SINGLE_DOSE_DONE")
        return out

    if ctx.age >= ctx.book.params(AGE)["min_age"]:
        out.use(AGE)
        out.reason("AGE_75_PLUS")
        out.indicated = True
    else:
        risk = ctx.fact(F.RSV_HIGH_RISK)
        if risk is None:
            out.use(RISK)
            out.reason("RISK_UNKNOWN")
            return out
        if not risk:
            out.status = VaccinationStatus.NOT_INDICATED
            return out
        out.use(RISK)
        out.reason("HIGH_RISK_65_74")
        out.indicated = True
    out.use(DOSE)
    out.status = VaccinationStatus.CATCH_UP_NEEDED
    return out
