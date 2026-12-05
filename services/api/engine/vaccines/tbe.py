"""Tick-borne encephalitis: 3 doses, booster every 10 years, for risk areas (D01 3.1 a)."""

from contracts import VaccinationStatus
from engine import facts as F
from engine.canton import known_canton
from engine.context import Ctx
from engine.dates import add, record_range
from engine.outcome import Outcome

AREA = "tbe.indication.risk_area"
SERIES = "tbe.series"
BOOSTER = "tbe.booster.10y"


def _in_risk_area(ctx: Ctx) -> bool | None:
    canton = (ctx.profile.residence_canton or "").upper()
    if known_canton(canton) and canton not in ctx.book.params(AREA)["excluded_cantons"]:
        return True
    return ctx.fact(F.TBE_RISK_AREA)  # Ticino or unknown residence: ask about stays


def evaluate(ctx: Ctx) -> Outcome:
    out = Outcome("tbe")
    if _in_risk_area(ctx):
        out.use(AREA)
        out.reason("RISK_AREA")
        out.indicated = True
    else:
        out.status = VaccinationStatus.NOT_INDICATED
        return out

    doses = ctx.doses("tbe")
    if not doses:
        other = ctx.fact(F.TBE_OTHER_DOSES)
        if other is False:
            out.use(SERIES)
            out.status = VaccinationStatus.CATCH_UP_NEEDED
            out.reason("NO_DOSES")
        else:
            out.reason("NO_RECORDS" if other is None else "DOSES_NOT_DOCUMENTED")
        return out

    if len(doses) < 3:
        # An interrupted series is continued, not restarted (0, 1 and 6-12 months).
        p = ctx.book.params(SERIES)
        last = record_range(doses[-1])[1]
        if len(doses) == 1:
            due = add(last, months=p["dose2_after_months"])
        else:
            due = add(record_range(doses[0])[1], months=p["dose3_after_months"])
        out.step(f"dose_{len(doses)}", last.isoformat(), SERIES)
        out.step("due", max(due, last).isoformat(), SERIES)
        out.due_date = max(due, last)
        out.status = VaccinationStatus.CATCH_UP_NEEDED
        out.reason("SERIES_INCOMPLETE")
        return out

    years = ctx.book.params(BOOSTER)["years"]
    last = max(record_range(d)[0] for d in doses)
    due = add(last, years=years)
    out.step("last_dose", last.isoformat(), BOOSTER)
    out.step("add_interval", f"+{years}y", BOOSTER)
    out.step("due", due.isoformat())
    out.due_date = due
    out.status = VaccinationStatus.BOOSTER_DUE if due <= ctx.as_of else VaccinationStatus.UP_TO_DATE
    return out
