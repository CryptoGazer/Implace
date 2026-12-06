"""Herpes zoster: 2 doses of the adjuvanted subunit vaccine from 65, or from 50 with
immunodeficiency (D01 1.5 b, 3.1 d)."""

from contracts import VaccinationStatus
from engine import facts as F
from engine.context import Ctx
from engine.dates import add, record_range
from engine.history import no_doses_known
from engine.outcome import Outcome
from engine.series import has_valid_pair, too_short

AGE = "zoster.indication.age_65"
IMMUNO = "zoster.indication.immunodeficiency"
SERIES = "zoster.series.dose2_interval"


def evaluate(ctx: Ctx) -> Outcome:
    out = Outcome("zoster")
    if ctx.age >= ctx.book.params(AGE)["min_age"]:
        out.use(AGE)
        out.reason("AGE_65_PLUS")
        out.indicated = True
    elif ctx.age >= ctx.book.params(IMMUNO)["min_age"] and ctx.fact(F.IMMUNODEFICIENCY):
        out.use(IMMUNO)
        out.reason("IMMUNODEFICIENCY_50_PLUS")
        out.indicated = True
    severe = None
    severe_rule = "zoster.indication.severe"
    if ctx.age >= ctx.book.params(severe_rule)["min_age"] and ctx.fact(F.IMMUNODEFICIENCY):
        severe = ctx.fact("severe_immunodeficiency")
        if severe is not False:
            out.use(severe_rule)
            if severe:
                out.indicated = True
                out.reason("SEVERE_IMMUNODEFICIENCY")
            elif not out.indicated:
                out.reason("RISK_UNKNOWN")
                return out
    if not out.indicated:
        out.status = VaccinationStatus.NOT_INDICATED
        return out

    p = ctx.book.params(SERIES)
    doses = ctx.doses("zoster")
    out.use(SERIES)
    if not doses:
        if not no_doses_known(ctx, out):
            return out
        out.status = VaccinationStatus.CATCH_UP_NEEDED
        out.reason("NO_DOSES")
    elif len(doses) < p["doses"]:
        first = record_range(doses[0])[1]  # latest possible day: never too early
        due = add(first, months=p["interval_months"])
        out.step("dose_1", first.isoformat(), SERIES)
        out.step("add_interval", f"+{p['interval_months']}m", SERIES)
        out.step("due", due.isoformat())
        out.due_date = due
        out.status = VaccinationStatus.SERIES_IN_PROGRESS
        out.reason("SECOND_DOSE_DUE")
    elif not has_valid_pair(
        doses, ctx.book.params(severe_rule)["minimum_months"] if severe else p["interval_months"]
    ):
        too_short(out, doses, p["interval_months"], SERIES)
    else:
        out.status = VaccinationStatus.UP_TO_DATE
        out.reason("SERIES_COMPLETE")
    return out
