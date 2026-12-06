"""RSV: a single dose from 75, 65-74 with a high risk, 18-64 with a very high risk (D05)."""

from contracts import VaccinationStatus
from engine import facts as F
from engine.context import Ctx
from engine.outcome import Outcome

AGE = "rsv.indication.age_75"
RISK = "rsv.indication.risk"
DOSE = "rsv.single_dose"
HIGH = "rsv.risk.high_65_74"  # D05 Table 3, right column
VERY_HIGH = "rsv.risk.very_high_18_64"  # D05 Table 3, left column


def evaluate(ctx: Ctx) -> Outcome:
    out = Outcome("rsv")
    if ctx.age >= 18 and ctx.fact(F.PREGNANT):
        eligible = ctx.fact("maternal_rsv_eligible")
        out.use("rsv.maternal")
        if eligible is not False:
            out.reason("RSV_MATERNAL")
            if eligible:
                out.indicated = True
                out.status = VaccinationStatus.CATCH_UP_NEEDED
            return out
    risk = ctx.book.params(RISK)
    if ctx.age < risk["very_high_risk_from"]:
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
        # 65-74: high risk (D05 item 2); 18-64: very high risk (D05 item 3)
        high = ctx.age >= risk["high_risk_from"]
        fact = F.RSV_HIGH_RISK if high else F.RSV_VERY_HIGH_RISK
        at_risk = ctx.fact(fact)
        if at_risk is False:
            out.status = VaccinationStatus.NOT_INDICATED
            return out
        out.use(RISK)
        out.use(HIGH if high else VERY_HIGH)
        if at_risk is None:
            out.reason("RISK_UNKNOWN")
            return out
        out.reason("HIGH_RISK_65_74" if high else "VERY_HIGH_RISK_18_64")
        out.indicated = True
    out.use(DOSE)
    out.status = VaccinationStatus.CATCH_UP_NEEDED
    return out
