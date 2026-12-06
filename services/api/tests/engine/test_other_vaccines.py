"""Zoster, pneumococcal, TBE, RSV, meningococcal on the golden booklets (PLAN 1.5)."""

from datetime import date

import pytest

from contracts import VaccinationRecord, VaccinationStatus
from engine.assess import evaluate_vaccine
from tests.engine.helpers import AS_OF, dose, person

B2 = person("1959-08-02", "m", residence_canton="NE")
B3 = person("1948-06-11", residence_canton="BE")


def ev(vaccine, profile, records, facts=None):
    return evaluate_vaccine(vaccine, profile, records, AS_OF, "ZH", facts or {})


def product(vaccine: str, when: str, name: str) -> VaccinationRecord:
    return dose(vaccine, when).model_copy(update={"product_raw": name})


# Zoster
def test_b2_zoster_second_dose_two_months_after_first() -> None:
    out = ev("zoster", B2, [dose("zoster", "2026-10-15")])
    assert out.status == VaccinationStatus.SERIES_IN_PROGRESS
    assert out.due_date == date(2026, 12, 15)
    assert [s.step for s in out.calculation] == ["dose_1", "add_interval", "due"]


def test_b3_zoster_complete() -> None:
    out = ev("zoster", B3, [dose("zoster", "2022-03-04"), dose("zoster", "2022-05-13")])
    assert out.status == VaccinationStatus.UP_TO_DATE


def test_zoster_not_indicated_at_55_without_immunodeficiency() -> None:
    out = ev("zoster", person("1971-01-01", "m"), [], {"immunodeficiency": False})
    assert out.status == VaccinationStatus.NOT_INDICATED


def test_zoster_never_vaccinated_at_70_needs_catch_up() -> None:
    # A booklet without zoster entries; without any booklet see test_no_booklet.py.
    out = ev("zoster", person("1956-01-01", "m"), [dose("dtp", "2020-03-01")])
    assert out.status == VaccinationStatus.CATCH_UP_NEEDED


# Pneumococcal
def test_b2_pneumococcal_one_pcv_dose_needed() -> None:
    out = ev("pneumococcal", B2, [dose("dtp", "2004-09-07")])  # B2's booklet has no PCV
    assert out.status == VaccinationStatus.CATCH_UP_NEEDED and out.indicated


def test_b3_ppv23_only_needs_pcv() -> None:
    out = ev("pneumococcal", B3, [product("pneumococcal", "2013-10-09", "Pneumovax 23")])
    assert out.status == VaccinationStatus.CATCH_UP_NEEDED
    assert "PPV23_ONLY" in out.reasons


def test_pcv20_after_65_is_up_to_date() -> None:
    out = ev("pneumococcal", B3, [product("pneumococcal", "2024-11-01", "PCV20")])
    assert out.status == VaccinationStatus.UP_TO_DATE


@pytest.mark.parametrize(
    ("given", "status"),
    [
        ("2023-06-01", "INFO_MISSING"),
        ("2025-05-31", "INFO_MISSING"),
        ("2025-06-01", "UP_TO_DATE"),
        ("2025", "INFO_MISSING"),  # the possible date range crosses the 65th birthday
        ("2025-06", "UP_TO_DATE"),
    ],
)
def test_higher_valent_pcv_credit_checks_age_at_dose(given, status):
    profile = person("1960-06-01", "m")
    record = product("pneumococcal", given, "PCV20")
    out = ev("pneumococcal", profile, [record])
    assert out.status == status
    assert out.due_date is None
    assert ("HIGHER_VALENT_PCV_DONE" in out.reasons) == (status == "UP_TO_DATE")


def test_a_confirmed_pcv_after_65_takes_precedence_over_an_older_dose():
    records = [
        product("pneumococcal", "2023-10-01", "PCV20"),
        product("pneumococcal", "2025-06-01", "PCV21"),
    ]
    out = ev("pneumococcal", person("1960-06-01", "m"), records)
    assert out.status == VaccinationStatus.UP_TO_DATE


def test_high_valent_pcv_credit_still_works_for_an_adult_in_a_risk_group():
    profile = person("1980-06-01", "m")
    out = ev(
        "pneumococcal",
        profile,
        [product("pneumococcal", "2025-06-01", "PCV20")],
        {"chronic_disease": True},
    )
    assert out.status == VaccinationStatus.UP_TO_DATE
    assert "HIGHER_VALENT_PCV_DONE" in out.reasons


def test_pcv13_less_than_a_year_ago_waits() -> None:
    out = ev("pneumococcal", B3, [product("pneumococcal", "2026-06-01", "Prevenar 13")])
    assert out.status == VaccinationStatus.UP_TO_DATE
    assert out.due_date == date(2027, 6, 1)


def test_unknown_pneumococcal_product_is_info_missing() -> None:
    out = ev("pneumococcal", B3, [product("pneumococcal", "2020-01-01", "???")])
    assert out.status == VaccinationStatus.INFO_MISSING


# TBE
def test_b1_tbe_booster_due_ten_years_after_third_dose() -> None:
    records = [dose("tbe", d) for d in ("2015-04-03", "2015-05-08", "2016-01-19")]
    out = ev("tbe", person("1992-03-14", residence_canton="ZH"), records)
    assert out.status == VaccinationStatus.BOOSTER_DUE
    assert out.due_date == date(2026, 1, 19)


def test_b3_tbe_booster_overdue_since_2018() -> None:
    records = [dose("tbe", d) for d in ("1999-04-12", "1999-05-17", "2000-03-06", "2008-05-20")]
    out = ev("tbe", B3, records)
    assert out.status == VaccinationStatus.BOOSTER_DUE
    assert out.due_date == date(2018, 5, 20)


def test_b4_tbe_third_dose_missing_is_catch_up() -> None:
    records = [dose("tbe", "2020-04-02"), dose("tbe", "2020-05-04")]
    out = ev("tbe", person("1981-01-23", "m", residence_canton="VS"), records)
    assert out.status == VaccinationStatus.CATCH_UP_NEEDED


@pytest.mark.parametrize(
    ("dates", "name", "status", "too_short"),
    [
        (("2026-11-01", "2026-11-02", "2026-11-03"), None, "INFO_MISSING", True),
        (("2025-01-01", "2025-01-15", "2025-06-15"), "FSME-Immun", "UP_TO_DATE", False),
        (("2025-01-01", "2025-01-15", "2025-06-14"), "FSME-Immun", "INFO_MISSING", True),
        (("2025-01-01", "2025-02-01", "2025-08-01"), "Encepur", "INFO_MISSING", True),
        (("2025-01-01", "2025-02-01", "2025-11-01"), "Encepur", "UP_TO_DATE", False),
        (("2025-01-01", "2025-01-08", "2025-01-22"), "Encepur", "INFO_MISSING", False),
        (("2010", "2010", "2011"), "FSME-Immun", "INFO_MISSING", False),
        (("2020-01", "2020-03", "2021-02"), "Encepur", "UP_TO_DATE", False),
    ],
)
def test_tbe_series_checks_product_intervals_and_date_precision(dates, name, status, too_short):
    profile = person("1981-01-23", "m", residence_canton="ZH")
    records = [product("tbe", d, name) if name else dose("tbe", d) for d in dates]
    out = ev("tbe", profile, records)
    assert out.status == status
    assert ("INTERVAL_TOO_SHORT" in out.reasons) == too_short
    if status == "INFO_MISSING":
        assert out.due_date is None
        assert "tbe.booster.10y" not in out.rule_ids


def test_b2_tbe_no_records_asks_about_other_doses() -> None:
    out = ev("tbe", B2, [])
    assert out.status == VaccinationStatus.INFO_MISSING
    assert "tbe_other_doses" in out.asked
    assert out.indicated  # NE is a TBE risk area


def test_ticino_resident_is_asked_about_risk_areas() -> None:
    out = ev("tbe", person("1980-01-01", residence_canton="TI"), [])
    assert "tbe_risk_area" in out.asked


# RSV
def test_b2_rsv_at_67_depends_on_high_risk() -> None:
    out = ev("rsv", B2, [])
    assert out.status == VaccinationStatus.INFO_MISSING
    assert "rsv_high_risk" in out.asked


def test_b3_rsv_recommended_from_75() -> None:
    out = ev("rsv", B3, [])
    assert out.status == VaccinationStatus.CATCH_UP_NEEDED and out.indicated


def test_rsv_single_dose_done() -> None:
    out = ev("rsv", B3, [dose("rsv", "2025-10-20")])
    assert out.status == VaccinationStatus.UP_TO_DATE


# Meningococcal
B5 = person("2007-09-30", residence_canton="VD")


def test_b5_menb_second_dose_due() -> None:
    out = ev("men_b", B5, [dose("men_b", "2026-09-12")])
    assert out.status == VaccinationStatus.SERIES_IN_PROGRESS
    assert out.due_date == date(2026, 10, 12)


def test_b5_menacwy_done() -> None:
    out = ev("men_acwy", B5, [dose("men_acwy", "2019-06-04")])
    assert out.status == VaccinationStatus.UP_TO_DATE


def test_menacwy_not_indicated_from_20() -> None:
    out = ev("men_acwy", person("1981-01-23", "m"), [dose("men_acwy", "2005-06-22")])
    assert out.status == VaccinationStatus.NOT_INDICATED
