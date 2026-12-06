"""Diphtheria-tetanus(-pertussis) boosters for people aged 16+ (D01 1.4 a, 1.5 a; D03)."""

from contracts import DoctorReason, VaccinationStatus
from engine import facts as F
from engine.context import Ctx
from engine.dates import add, record_range
from engine.outcome import Outcome

INTERVAL = "dtp.booster.interval_by_age_at_last_dose"
BASIC = "dtp.basic.documented_doses"
CATCH_UP = "dtp.catch_up_basic.doctor"
UNKNOWN = "dtp.unknown_status"


def _interval_years(intervals: list[dict], age: int) -> int:
    for row in intervals:
        if age >= row["age_from"] and ("age_to" not in row or age <= row["age_to"]):
            return row["years"]
    raise ValueError(f"no dT interval for age {age}")


def evaluate(ctx: Ctx) -> Outcome:
    out = routine(ctx)
    if ctx.fact(F.PREGNANT):
        out.use("dtp.pregnancy")
        received = ctx.fact("dtpa_this_pregnancy")
        if received is not True:
            out.reason("DTPA_PREGNANCY")
            out.due_date = None
            out.calculation.clear()
            if out.status != VaccinationStatus.CATCH_UP_NEEDED:
                out.status = (
                    VaccinationStatus.INFO_MISSING
                    if received is None
                    else VaccinationStatus.BOOSTER_DUE
                )
    return out


def routine(ctx: Ctx) -> Outcome:
    out = Outcome("dtp", indicated=True)
    doses = ctx.doses("dtp")
    if not doses:
        # D01 2.3: one dose, then tetanus antibodies decide 0-2 more, or count as unvaccinated;
        # a catch-up of the basic immunization needs a medical assessment (D03).
        out.use(UNKNOWN)
        out.status = VaccinationStatus.CATCH_UP_NEEDED
        out.reason("DTP_STATUS_UNKNOWN")
        out.doctor(DoctorReason.CATCH_UP_BASIC_DTP, CATCH_UP)
        return out

    # Earliest possible day of the latest dose: a booster is never reported late.
    last_day = max(record_range(d)[0] for d in doses)
    age_last = ctx.age_at(last_day)
    p = ctx.book.params(INTERVAL)
    out.step("last_dose", last_day.isoformat(), INTERVAL)
    out.step("age_at_last_dose", age_last)
    if age_last < 16:
        next_age = p["adolescent_next_booster_age"]
        out.due_date = add(ctx.profile.birth_date, years=next_age)
        out.step("booster_at_age", next_age, INTERVAL)
    else:
        years = _interval_years(p["intervals"], age_last)
        out.due_date = add(last_day, years=years)
        out.step("add_interval", f"+{years}y", INTERVAL)
    out.step("due", out.due_date.isoformat())
    out.reason("DTP_BOOSTER_INTERVAL_BY_AGE")
    out.status = (
        VaccinationStatus.BOOSTER_DUE if out.due_date <= ctx.as_of else VaccinationStatus.UP_TO_DATE
    )

    # Every booklet entry counts, copied ('recopié') and 'lt. Pat.' ones too: the GSK mentor
    # confirmed they were written by a professional (chat.md 2026-12-05 09:50).
    if len(doses) < ctx.book.params(BASIC)["min_doses"]:
        out.use(BASIC)
        complete = ctx.fact(F.DTP_BASIC_COMPLETE)
        if complete is False:
            out.status = VaccinationStatus.CATCH_UP_NEEDED
            out.due_date = None  # a catch-up is due now, not at the next booster date
            out.reason("BASIC_SERIES_INCOMPLETE")
            out.doctor(DoctorReason.CATCH_UP_BASIC_DTP, CATCH_UP)
        elif complete is None:
            out.reason("BASIC_SERIES_NOT_DOCUMENTED")
    return out
