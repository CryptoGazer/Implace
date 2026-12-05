"""A dose the person reports ("lt. Pat.", or named in the question) counts for the schedule but is
no documentation: what is due now still needs a doctor (D03: unknown status; chat 05.12 14:33).

Timur's runs 05.12: "letzte dT am 18.10.2021" without a booklet made the engine call dT a
catch-up due now; "erste Shingrix-Dosis am 15.11.2024" made it ask whether there was any zoster
dose at all.
"""

from datetime import date

from contracts import DoctorReason, VaccinationStatus
from engine.assess import assess
from tests.engine.helpers import dose, person

AS_OF = date(2026, 12, 5)
AGED_69 = person("1957-04-18", "m", residence_canton="ZH")
AGED_66 = person("1960-07-22", "f", residence_canton="VD")
NO_RISKS = {"immunodeficiency": False, "autoimmune": False, "chronic_disease": False}
UNKNOWN = DoctorReason.UNKNOWN_STATUS


def run(profile, records, canton="ZH", **facts):
    res = assess(profile, list(records), AS_OF, canton, {**NO_RISKS, **facts})
    return {v.vaccine: v for v in res.vaccines}, [q.fact for q in res.questions]


def test_a_reported_first_zoster_dose_makes_the_second_due_with_the_doctor() -> None:
    by, asked = run(AGED_69, [dose("zoster", "2024-11-15", "self_reported")])
    zoster = by["zoster"]
    assert zoster.status == VaccinationStatus.SERIES_IN_PROGRESS
    assert zoster.due_date == date(2025, 1, 15)
    assert UNKNOWN in zoster.doctor_reasons
    assert "SELF_REPORTED_DOSE" in zoster.reasons
    assert "zoster_other_doses" not in asked


def test_the_same_dose_documented_needs_no_doctor_for_its_status() -> None:
    by, _ = run(AGED_69, [dose("zoster", "2024-11-15")])
    assert UNKNOWN not in by["zoster"].doctor_reasons
    assert "SELF_REPORTED_DOSE" not in by["zoster"].reasons


def test_a_reported_dt_dose_at_61_sets_the_next_booster_20_years_later() -> None:
    by, _ = run(AGED_66, [dose("dtp", "2021-10-18", "self_reported")], "VD",
                dtp_basic_complete=True)  # fmt: skip
    dtp = by["dtp"]
    assert dtp.status == VaccinationStatus.UP_TO_DATE
    assert dtp.due_date == date(2041, 10, 18)
    assert dtp.doctor_reasons == []  # nothing due now: nothing to refer


def test_reported_doses_are_no_booklet_for_the_vaccines_without_doses() -> None:
    # Only a reported dT dose: a missing pneumococcal entry is still "unknown", not "none".
    by, asked = run(AGED_69, [dose("dtp", "2021-10-18", "self_reported")])
    assert by["pneumococcal"].status == VaccinationStatus.INFO_MISSING
    assert "pneumococcal_other_doses" in asked


def test_a_reported_dose_next_to_a_booklet_still_goes_to_the_doctor() -> None:
    booklet = [dose("dtp", "2020-03-01"), dose("zoster", "2024-11-15", "self_reported")]
    by, _ = run(AGED_69, booklet)
    assert UNKNOWN in by["zoster"].doctor_reasons
    assert UNKNOWN not in by["pneumococcal"].doctor_reasons  # the booklet documents its absence
