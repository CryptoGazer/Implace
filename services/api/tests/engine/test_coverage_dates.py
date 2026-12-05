"""OKP coverage by date: from 1 Jan 2027 the pharmacy vaccinates from 16 without a medical
order (D03 2.1, p. 3-4); before that day the same vaccination is paid only on medical order."""

from datetime import date

from contracts import Coverage, CoverageChange
from engine.assess import assess
from tests.engine.helpers import dose, person

SENIOR = person("1950-01-01", "m", residence_canton="ZH")
FLU_2024 = [dose("influenza", "2024-10-20")]
RULE = "coverage.pharmacy_without_order"


def flu(as_of: date):
    res = assess(SENIOR, FLU_2024, as_of, "ZH")
    return next(v for v in res.vaccines if v.vaccine == "influenza"), res


def test_before_2027_paid_only_on_medical_order_with_the_change_announced() -> None:
    v, res = flu(date(2026, 12, 5))
    assert v.coverage == Coverage.COVERED_ONLY_WITH_MEDICAL_ORDER
    assert v.coverage_change == CoverageChange(
        coverage=Coverage.COVERED, valid_from=date(2027, 1, 1)
    )
    assert f"{RULE}:0" in v.citations and f"{RULE}:1" in v.citations
    assert res.citations[f"{RULE}:1"].doc == "D03"


def test_from_2027_paid_without_order() -> None:
    v, _ = flu(date(2027, 1, 4))
    assert v.coverage == Coverage.COVERED
    assert v.coverage_change is None
    assert f"{RULE}:0" in v.citations


def test_not_covered_stays_not_covered_without_a_change() -> None:
    res = assess(person("1940-01-01"), [], date(2026, 12, 5), "ZH")
    rsv = next(v for v in res.vaccines if v.vaccine == "rsv")
    assert rsv.coverage == Coverage.NOT_COVERED and rsv.coverage_change is None
