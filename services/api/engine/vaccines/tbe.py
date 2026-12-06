"""Tick-borne encephalitis: primary series and booster for risk areas (D01 3.1 a)."""

from datetime import timedelta

from contracts import VaccinationRecord, VaccinationStatus
from engine import facts as F
from engine.canton import known_canton
from engine.context import Ctx
from engine.dates import add, record_range
from engine.outcome import Outcome

AREA = "tbe.indication.risk_area"
SERIES = "tbe.series"
INTERVALS = "tbe.series_intervals"
BOOSTER = "tbe.booster.10y"


def _in_risk_area(ctx: Ctx) -> bool | None:
    canton = (ctx.profile.residence_canton or "").upper()
    if known_canton(canton) and canton not in ctx.book.params(AREA)["excluded_cantons"]:
        return True
    return ctx.fact(F.TBE_RISK_AREA)  # Ticino or unknown residence: ask about stays


def _product(record: VaccinationRecord) -> str:
    name = "".join(c for c in (record.product_raw or "").lower() if c.isalnum())
    if "encepur" in name:
        return "encepur"
    if "fsmeimmun" in name or "ticovac" in name:
        return "fsme_immun"
    return "unspecified"


def _primary_confirmed(ctx: Ctx, doses: list[VaccinationRecord], out: Outcome) -> bool:
    """Credit a routine series only when the recorded dates support all minimum intervals."""
    rules = ctx.book.params(INTERVALS)
    primary = doses[:3]
    ranges = [
        (max(first, ctx.profile.birth_date), min(last, ctx.as_of))
        for first, last in map(record_range, primary)
    ]
    (first_min, first_max), (second_min, second_max), (third_min, third_max) = ranges
    product = _product(primary[-1])
    second_gap = timedelta(days=rules["minimum_second_days"])
    third_gap = rules["minimum_third_months_after_second"][product]
    # Without a product name, retain the general schedule's first-to-third minimum as well.
    general_gap = ctx.book.params(SERIES)["dose3_after_months"] if product == "unspecified" else 0
    if (
        second_min >= first_max + second_gap
        and third_min >= add(second_max, months=third_gap)
        and third_min >= add(first_max, months=general_gap)
    ):
        return True

    earliest_second = max(second_min, first_min + second_gap)
    can_fit_routine = (
        earliest_second <= second_max
        and third_max >= add(earliest_second, months=third_gap)
        and third_max >= add(first_min, months=general_gap)
    )
    # Could these be days 0/7/21 of an Encepur express series? If so, the routine booster
    # calculation is not applicable without checking the schedule and its follow-up.
    express_windows = [
        (first.toordinal() - offset, last.toordinal() - offset)
        for (first, last), offset in zip(ranges, rules["express_days"], strict=True)
    ]
    earliest_start = max(first for first, _ in express_windows)
    latest_start = min(last for _, last in express_windows)
    can_fit_express = (
        all(_product(record) != "fsme_immun" for record in primary)
        and earliest_start <= latest_start
    )
    out.use(INTERVALS)
    if not can_fit_routine and not can_fit_express:
        out.reason("INTERVAL_TOO_SHORT")
    return False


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

    if not _primary_confirmed(ctx, doses, out):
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
