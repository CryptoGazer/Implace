"""Influenza and COVID-19 on the golden booklets (PLAN 1.5) and counter cases (12.2)."""

from datetime import date

from contracts import VaccinationStatus
from engine.assess import evaluate_vaccine
from tests.engine.helpers import AS_OF, dose, person


def ev(vaccine, profile, records, facts=None):
    return evaluate_vaccine(vaccine, profile, records, AS_OF, "ZH", facts or {})


def test_b2_flu_due_for_2026_27_season() -> None:
    out = ev(
        "influenza",
        person("1959-08-02", "m"),
        [dose("influenza", "2024-10-21"), dose("influenza", "2025-11-03")],
    )
    assert out.status == VaccinationStatus.BOOSTER_DUE
    assert out.due_date == date(2026, 10, 15)
    assert out.indicated


def test_flu_dose_this_season_is_up_to_date() -> None:
    out = ev("influenza", person("1950-01-01", "m"), [dose("influenza", "2026-10-20")])
    assert out.status == VaccinationStatus.UP_TO_DATE


def test_b3_flu_high_dose_preferred_from_75() -> None:
    out = ev("influenza", person("1948-06-11"), [dose("influenza", "2025-10-21")])
    assert out.status == VaccinationStatus.BOOSTER_DUE
    assert "HIGH_DOSE_PREFERRED" in out.reasons


def test_b1_flu_not_indicated_and_asks_about_risks() -> None:
    out = ev("influenza", person("1992-03-14"), [])
    assert out.status == VaccinationStatus.NOT_INDICATED
    assert {"pregnant", "chronic_disease", "risk_contact"} <= out.asked


def test_flu_indicated_with_chronic_disease() -> None:
    booklet = [dose("dtp", "2020-03-01")]  # documented, no flu dose this season
    out = ev("influenza", person("1971-01-01", "m"), booklet, {"chronic_disease": True})
    assert out.indicated and out.status == VaccinationStatus.BOOSTER_DUE


def test_b2_covid_due_six_months_after_last_dose_in_season() -> None:
    out = ev("covid19", person("1959-08-02", "m"), [dose("covid19", "2025-11-03")])
    assert out.status == VaccinationStatus.BOOSTER_DUE
    assert out.due_date == date(2026, 10, 15)
    assert any(s.step == "earliest_next" and s.value == "2026-05-03" for s in out.calculation)


def test_covid_min_interval_pushes_due_date() -> None:
    out = ev("covid19", person("1950-01-01", "m"), [dose("covid19", "2026-07-01")])
    assert out.due_date == date(2027, 1, 1)
    assert out.status == VaccinationStatus.UP_TO_DATE  # not yet: 6 months have not passed


def test_b1_covid_not_indicated_under_65_without_risk() -> None:
    out = ev(
        "covid19",
        person("1992-03-14"),
        [dose("covid19", "2021-06-01")],
        {"chronic_disease": False, "immunodeficiency": False, "pregnant": False},
    )
    assert out.status == VaccinationStatus.NOT_INDICATED
