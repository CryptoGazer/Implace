"""Seasonal influenza for people aged 16+ (D01 1.5 c, 3.1 e)."""

from contracts import VaccinationStatus
from engine import facts as F
from engine.context import Ctx
from engine.dates import record_range
from engine.history import season_dose_reported
from engine.outcome import Outcome
from engine.season import in_season, recommended_from

AGE = "influenza.indication.age_65"
RISK = "influenza.indication.risk"
ON_REQUEST = "influenza.on_request"
ANNUAL = "influenza.schedule.annual"
HIGH_DOSE = "influenza.high_dose"


def risk_group(ctx: Ctx) -> bool | None:
    """Any flu risk fact true -> True; all known false -> False; otherwise unknown."""
    values = [
        ctx.fact(f) for f in (F.PREGNANT, F.IMMUNODEFICIENCY, F.CHRONIC_DISEASE, F.RISK_CONTACT)
    ]
    if any(v is True for v in values):
        return True
    return False if all(v is False for v in values) else None


def evaluate(ctx: Ctx) -> Outcome:
    out = Outcome("influenza")
    by_age = ctx.age >= ctx.book.params(AGE)["min_age"]
    risk = risk_group(ctx)
    if by_age:
        out.use(AGE)
        out.reason("AGE_65_PLUS")
    if risk:
        out.use(RISK)
        out.reason("RISK_GROUP")
    out.indicated = by_age or bool(risk)
    if not out.indicated:
        out.status = VaccinationStatus.NOT_INDICATED
        out.use(ON_REQUEST)
        out.reason("ON_REQUEST_POSSIBLE")
        return out

    p = ctx.book.params(ANNUAL)
    this_season = [
        d
        for d in ctx.doses("influenza")
        if in_season(record_range(d)[1], ctx.as_of, p["season_start"])
    ]
    start = recommended_from(ctx.as_of, p["season_start"], p["recommended_from"])
    out.step("season_from", start.isoformat(), ANNUAL)
    if this_season:
        out.status = VaccinationStatus.UP_TO_DATE
        out.reason("DOSE_THIS_SEASON")
        out.step("dose_this_season", record_range(this_season[-1])[0].isoformat())
    elif (reported := season_dose_reported(ctx, out)) is None:
        out.reason("SEASON_UNKNOWN")  # INFO_MISSING: no booklet, nobody asked yet
    elif reported:
        out.status = VaccinationStatus.UP_TO_DATE
        out.reason("DOSE_THIS_SEASON_REPORTED")
    else:
        out.status = VaccinationStatus.BOOSTER_DUE
        out.due_date = start
        out.reason("SEASON_DOSE_DUE")
        out.step("due", start.isoformat())

    hd = ctx.book.params(HIGH_DOSE)
    if ctx.age >= hd["age"] or (ctx.age >= hd["age_with_risk"] and risk):
        out.use(HIGH_DOSE)
        out.reason("HIGH_DOSE_PREFERRED")
    return out
