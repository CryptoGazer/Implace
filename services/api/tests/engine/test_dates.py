"""Age and date arithmetic (PLAN 1.2: ages per D02 section 3; partial dates as ranges)."""

from datetime import date

from contracts import DatePrecision, VaccinationRecord
from engine.dates import add, age_on, record_range


def test_age_counts_completed_years() -> None:
    assert age_on(date(1959, 8, 2), date(2026, 12, 5)) == 67
    assert age_on(date(1959, 8, 2), date(2024, 8, 1)) == 64
    assert age_on(date(1959, 8, 2), date(2024, 8, 2)) == 65  # "ab 65" = from the 65th birthday


def test_age_leap_day_birthday() -> None:
    assert age_on(date(2008, 2, 29), date(2024, 2, 28)) == 15
    assert age_on(date(2008, 2, 29), date(2024, 2, 29)) == 16
    assert age_on(date(2008, 2, 29), date(2025, 3, 1)) == 17


def test_add_years_and_months_clamps_month_end() -> None:
    assert add(date(2004, 9, 7), years=20) == date(2024, 9, 7)
    assert add(date(2026, 10, 15), months=2) == date(2026, 12, 15)
    assert add(date(2026, 12, 31), months=2) == date(2027, 2, 28)


def _rec(d: date, precision: DatePrecision) -> VaccinationRecord:
    return VaccinationRecord(id="r", antigens=["dtp"], date=d, date_precision=precision)


def test_record_range_by_precision() -> None:
    assert record_range(_rec(date(2004, 9, 7), DatePrecision.DAY)) == (
        date(2004, 9, 7),
        date(2004, 9, 7),
    )
    assert record_range(_rec(date(2013, 6, 1), DatePrecision.MONTH)) == (
        date(2013, 6, 1),
        date(2013, 6, 30),
    )
    assert record_range(_rec(date(1977, 1, 1), DatePrecision.YEAR)) == (
        date(1977, 1, 1),
        date(1977, 12, 31),
    )
