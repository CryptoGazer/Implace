"""No booklet, no documentation: the engine never reads "no entries" as "never vaccinated".

Without any dated record (no booklet, or the pharmacist skipped it) the pharmacist is asked what
the person remembers: a dose they deny makes the catch-up a fact, an unknown history stays
"information missing". The D03 referral for an unknown status stays on every actionable vaccine.
With a booklet, a vaccine missing from it is a missing dose, as before (Pasha, chat 2026-12-05).
dT with an unknown status follows D01: one dose, then tetanus antibodies, or count as unvaccinated.
"""

from datetime import date

import pytest

from contracts import DoctorReason, VaccinationStatus
from engine.assess import assess
from tests.engine.helpers import dose, person

AS_OF = date(2026, 12, 5)
AGED_70 = person("1956-03-01", "m", residence_canton="ZH")
AGED_17 = person("2009-03-01", "f", residence_canton="ZH")
NO_RISKS = {"immunodeficiency": False, "autoimmune": False, "chronic_disease": False}
BOOKLET = [dose("dtp", "2020-03-01")]  # documented, no zoster or pneumococcal entry
MISSING = VaccinationStatus.INFO_MISSING
CATCH_UP = VaccinationStatus.CATCH_UP_NEEDED


def run(profile, records=(), **facts):
    res = assess(profile, list(records), AS_OF, "ZH", {**NO_RISKS, **facts})
    return {v.vaccine: v for v in res.vaccines}, [q.fact for q in res.questions]


@pytest.mark.parametrize("vaccine", ["zoster", "pneumococcal"])
def test_without_a_booklet_no_entry_is_not_no_dose(vaccine) -> None:
    by, asked = run(AGED_70)
    assert by[vaccine].status == MISSING
    assert "NO_RECORDS" in by[vaccine].reasons
    assert f"{vaccine}_other_doses" in asked


@pytest.mark.parametrize("vaccine", ["zoster", "pneumococcal"])
def test_a_denied_dose_makes_the_catch_up_a_fact_still_with_the_doctor(vaccine) -> None:
    by, _ = run(AGED_70, **{f"{vaccine}_other_doses": False})
    assert by[vaccine].status == CATCH_UP
    assert DoctorReason.UNKNOWN_STATUS in by[vaccine].doctor_reasons  # D03: no documentation


@pytest.mark.parametrize("vaccine", ["zoster", "pneumococcal"])
def test_a_remembered_dose_needs_its_record(vaccine) -> None:
    by, _ = run(AGED_70, **{f"{vaccine}_other_doses": True})
    assert by[vaccine].status == MISSING
    assert "DOSES_NOT_DOCUMENTED" in by[vaccine].reasons


@pytest.mark.parametrize("vaccine", ["zoster", "pneumococcal"])
def test_with_a_booklet_a_missing_entry_is_a_missing_dose(vaccine) -> None:
    by, asked = run(AGED_70, BOOKLET)
    assert by[vaccine].status == CATCH_UP
    assert f"{vaccine}_other_doses" not in asked


@pytest.mark.parametrize("vaccine", ["men_acwy", "men_b"])
def test_meningococcal_teenager_without_a_booklet_is_asked_too(vaccine) -> None:
    by, asked = run(AGED_17)
    assert by[vaccine].status == MISSING
    assert f"{vaccine}_other_doses" in asked
    by, _ = run(AGED_17, **{f"{vaccine}_other_doses": False})
    assert by[vaccine].status == CATCH_UP


@pytest.mark.parametrize("vaccine", ["influenza", "covid19"])
def test_without_a_booklet_the_season_dose_is_asked_about(vaccine) -> None:
    by, asked = run(AGED_70)
    assert by[vaccine].status == MISSING
    assert "SEASON_UNKNOWN" in by[vaccine].reasons
    assert f"{vaccine}_this_season" in asked
    by, _ = run(AGED_70, **{f"{vaccine}_this_season": False})
    assert by[vaccine].status == VaccinationStatus.BOOSTER_DUE
    by, _ = run(AGED_70, **{f"{vaccine}_this_season": True})
    assert by[vaccine].status == VaccinationStatus.UP_TO_DATE
    assert "DOSE_THIS_SEASON_REPORTED" in by[vaccine].reasons


@pytest.mark.parametrize("vaccine", ["influenza", "covid19"])
def test_with_a_booklet_the_season_dose_is_read_from_it(vaccine) -> None:
    by, asked = run(AGED_70, BOOKLET)
    assert by[vaccine].status == VaccinationStatus.BOOSTER_DUE
    assert f"{vaccine}_this_season" not in asked


@pytest.mark.parametrize("records", [(), [dose("influenza", "2025-10-20")]])
def test_dt_with_an_unknown_status_follows_d01(records) -> None:
    by, _ = run(AGED_70, records)
    dtp = by["dtp"]
    assert dtp.status == CATCH_UP
    assert "DTP_STATUS_UNKNOWN" in dtp.reasons
    assert "dtp.unknown_status" in {c.split(":")[0] for c in dtp.citations}
    assert DoctorReason.CATCH_UP_BASIC_DTP in dtp.doctor_reasons  # D03: structured assessment
