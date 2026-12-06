"""Influenza and COVID-19 on the golden booklets (PLAN 1.5) and counter cases (12.2)."""

from datetime import date

import pytest

from contracts import VaccinationStatus
from engine.assess import assess, evaluate_vaccine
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


@pytest.mark.parametrize("vaccine", ["influenza", "covid19"])
@pytest.mark.parametrize(
    ("answer", "status"),
    [(True, "UP_TO_DATE"), (False, "BOOSTER_DUE"), (None, "INFO_MISSING")],
)
def test_an_unrelated_record_does_not_override_the_season_answer(vaccine, answer, status):
    profile = person("1950-01-01", "m")
    fact = f"{vaccine}_this_season"
    for records in ([], [dose("dtp", "2010")]):
        result = assess(profile, records, AS_OF, "ZH", {fact: answer})
        card = next(v for v in result.vaccines if v.vaccine == vaccine)
        assert card.status == status
        assert all(q.fact != fact for q in result.questions)


@pytest.mark.parametrize("vaccine", ["influenza", "covid19"])
def test_documented_season_dose_still_wins_over_a_negative_answer(vaccine):
    out = ev(
        vaccine,
        person("1950-01-01", "m"),
        [dose(vaccine, "2026-10-20")],
        {f"{vaccine}_this_season": False},
    )
    assert out.status == VaccinationStatus.UP_TO_DATE
    assert "DOSE_THIS_SEASON" in out.reasons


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
