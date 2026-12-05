"""dT boosters on the golden booklets (PLAN 1.5)."""

from datetime import date

from contracts import DoctorReason, VaccinationStatus
from engine.assess import evaluate_vaccine
from tests.engine.helpers import AS_OF, dose, person


def dtp(profile, records, facts=None, canton="ZH"):
    return evaluate_vaccine("dtp", profile, records, AS_OF, canton, facts or {})


def test_b2_booster_overdue_after_dose_at_45() -> None:
    out = dtp(
        person("1959-08-02", "m"),
        [dose("dtp", "1977", "transcribed"), dose("dtp", "1984-05-14"), dose("dtp", "2004-09-07")],
    )
    assert out.status == VaccinationStatus.BOOSTER_DUE
    assert out.due_date == date(2024, 9, 7)
    assert [s.step for s in out.calculation] == [
        "last_dose",
        "age_at_last_dose",
        "add_interval",
        "due",
    ]
    # GSK mentor (chat.md 2026-12-05 09:50): every booklet entry was made by a professional,
    # so a copied ('recopié') dose counts towards the basic series like any other.
    assert "BASIC_SERIES_NOT_DOCUMENTED" not in out.reasons
    assert "dtp_basic_complete" not in out.asked


def test_self_reported_entries_count_towards_basic_series() -> None:
    out = dtp(
        person("1948-06-11"),
        [
            dose("dtp", "1968", "self_reported"),
            dose("dtp", "1990-07-02"),
            dose("dtp", "2010-03-16"),
        ],
    )
    assert "dtp_basic_complete" not in out.asked


def test_two_entries_still_ask_about_the_basic_series() -> None:
    out = dtp(person("1959-08-02", "m"), [dose("dtp", "1984-05-14"), dose("dtp", "2004-09-07")])
    assert "BASIC_SERIES_NOT_DOCUMENTED" in out.reasons
    assert "dtp_basic_complete" in out.asked


def test_b3_dose_before_65_gives_20_years_not_10() -> None:
    out = dtp(
        person("1948-06-11"),
        [
            dose("dtp", "1968", "self_reported"),
            dose("dtp", "1990-07-02"),
            dose("dtp", "2010-03-16"),
        ],
    )
    assert out.status == VaccinationStatus.UP_TO_DATE
    assert out.due_date == date(2030, 3, 16)


def test_b4_dose_at_25_due_after_20_years() -> None:
    records = [dose("dtp", d) for d in ("1981-03-01", "1981-05-01", "1981-07-01", "1986-06-01")]
    records += [dose("dtp", "1996"), dose("dtp", "2006-09-14")]
    out = dtp(person("1981-01-23", "m"), records)
    assert out.status == VaccinationStatus.BOOSTER_DUE
    assert out.due_date == date(2026, 9, 14)
    assert "dtp_basic_complete" not in out.asked


def test_b1_up_to_date_until_2037() -> None:
    records = [dose("dtp", d) for d in ("1992-06-16", "1992-08-20", "1992-10-22", "1993-11-05")]
    records += [dose("dtp", "1997-09-12"), dose("dtp", "2006-10-03"), dose("dtp", "2017-05-22")]
    out = dtp(person("1992-03-14"), records)
    assert out.status == VaccinationStatus.UP_TO_DATE
    assert out.due_date == date(2037, 5, 22)


def test_b5_adolescent_booster_next_at_25() -> None:
    records = [dose("dtp", d) for d in ("2007-12-01", "2008-02-01", "2008-04-01", "2008-12-01")]
    records += [dose("dtp", "2011-09-01"), dose("dtp", "2019-06-04")]
    out = dtp(person("2007-09-30"), records)
    assert out.status == VaccinationStatus.UP_TO_DATE
    assert out.due_date == date(2032, 9, 30)


def test_basic_series_incomplete_means_catch_up_with_doctor() -> None:
    out = dtp(
        person("1959-08-02", "m"),
        [dose("dtp", "1984-05-14"), dose("dtp", "2004-09-07")],
        facts={"dtp_basic_complete": False},
    )
    assert out.status == VaccinationStatus.CATCH_UP_NEEDED
    assert DoctorReason.CATCH_UP_BASIC_DTP in out.doctor_reasons


def test_no_dtp_record_is_an_unknown_status_per_d01() -> None:
    # D01 2.3: one dose, then tetanus antibodies, or count as unvaccinated; D03: doctor.
    out = dtp(person("1980-01-01"), [dose("tbe", "2020-04-02")])
    assert out.status == VaccinationStatus.CATCH_UP_NEEDED
    assert "DTP_STATUS_UNKNOWN" in out.reasons
