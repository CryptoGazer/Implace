"""COVID-19 for people aged 16+ (D01 1.5 e, 3.1 k)."""

from contracts import VaccinationStatus
from engine import facts as F
from engine.context import Ctx
from engine.dates import add, record_range
from engine.history import season_dose_reported
from engine.outcome import Outcome
from engine.season import in_season, recommended_from

AGE = "covid19.indication.age_65"
RISK = "covid19.indication.risk"
INTERVAL = "covid19.schedule.min_interval"


def evaluate(ctx: Ctx) -> Outcome:
    out = Outcome("covid19")
    by_age = ctx.age >= ctx.book.params(AGE)["min_age"]
    risk = None
    if not by_age and ctx.age >= ctx.book.params(RISK)["min_age"]:
        values = [ctx.fact(F.CHRONIC_DISEASE), ctx.fact(F.IMMUNODEFICIENCY), ctx.fact(F.PREGNANT)]
        risk = True if any(v is True for v in values) else None
        if all(v is False for v in values):
            risk = False
    if by_age:
        out.use(AGE)
        out.reason("AGE_65_PLUS")
    if risk:
        out.use(RISK)
        out.reason("RISK_GROUP")
    out.indicated = by_age or bool(risk)
    if not out.indicated:
        out.status = VaccinationStatus.NOT_INDICATED
        return out

    p = ctx.book.params(INTERVAL)
    doses = ctx.doses("covid19")
    season_from = recommended_from(ctx.as_of, p["season_start"], p["recommended_from"])
    if doses and in_season(record_range(doses[-1])[1], ctx.as_of, p["season_start"]):
        out.status = VaccinationStatus.UP_TO_DATE
        out.reason("DOSE_THIS_SEASON")
        out.step("last_dose", record_range(doses[-1])[0].isoformat(), INTERVAL)
        return out

    reported = season_dose_reported(ctx, out)
    if reported is None:
        out.reason("SEASON_UNKNOWN")  # INFO_MISSING: no booklet, nobody asked yet
        out.step("season_from", season_from.isoformat(), INTERVAL)
        return out
    if reported:
        out.status = VaccinationStatus.UP_TO_DATE
        out.reason("DOSE_THIS_SEASON_REPORTED")
        return out

    due = season_from
    if doses:
        # Latest possible day of the last dose: never vaccinate before 6 months have passed.
        last = record_range(doses[-1])[1]
        earliest = add(last, months=p["min_interval_months"])
        out.step("last_dose", last.isoformat(), INTERVAL)
        out.step("add_interval", f"+{p['min_interval_months']}m", INTERVAL)
        out.step("earliest_next", earliest.isoformat())
        due = max(due, earliest)
    out.step("season_from", season_from.isoformat(), INTERVAL)
    out.step("due", due.isoformat())
    out.due_date = due
    if due <= ctx.as_of:
        out.status = VaccinationStatus.BOOSTER_DUE
        out.reason("SEASON_DOSE_DUE")
    else:
        out.status = VaccinationStatus.UP_TO_DATE
        out.reason("MIN_INTERVAL_NOT_REACHED")
    return out
