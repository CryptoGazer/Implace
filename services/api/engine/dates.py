"""Date arithmetic for the engine.

Ages follow D02 section 3: "ab 65 Jahren" means from the 65th birthday on, so an age is the
number of completed years. Partial booklet dates become a range [earliest, latest]: the engine
uses the earliest day when asking "is a booster due?" (never miss one) and the latest day for
minimum intervals (never vaccinate too early).
"""

import calendar
from datetime import date

from dateutil.relativedelta import relativedelta

from contracts import DatePrecision, VaccinationRecord


def age_on(birth: date, on: date) -> int:
    """Completed years on `on` (a 29 February birthday counts from 1 March in common years)."""
    years = on.year - birth.year
    if (on.month, on.day) < (birth.month, birth.day):
        years -= 1
    return years


def add(d: date, *, years: int = 0, months: int = 0) -> date:
    """Calendar addition; month ends are clamped (31 Dec + 2 months = 28 Feb)."""
    return d + relativedelta(years=years, months=months)


def record_range(record: VaccinationRecord) -> tuple[date, date]:
    """Earliest and latest possible administration day of a record with a date."""
    d = record.date
    if d is None:
        raise ValueError(f"record {record.id} has no date")
    if record.date_precision == DatePrecision.YEAR:
        return date(d.year, 1, 1), date(d.year, 12, 31)
    if record.date_precision == DatePrecision.MONTH:
        last = calendar.monthrange(d.year, d.month)[1]
        return date(d.year, d.month, 1), date(d.year, d.month, last)
    return d, d
