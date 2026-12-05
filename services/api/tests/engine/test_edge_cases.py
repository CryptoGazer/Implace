"""Edge cases from the project audit (PROJECT-AUDIT.md, Z-07 to Z-22): dates after the
assessment day, contradicting answers, undated entries, cantonal limits, short intervals."""

import shutil
from datetime import timedelta

from contracts import DoctorReason, Permission, VaccinationRecord, VaccinationStatus
from engine.assess import assess, evaluate_full, evaluate_vaccine
from engine.rulebook import RULES_DIR, RuleBook
from tests.engine.helpers import AS_OF, dose, person


def undated(vaccine: str) -> VaccinationRecord:
    return dose(vaccine, "2020-01-01").model_copy(
        update={"id": f"{vaccine}-undated", "date": None, "date_precision": None}
    )


def full(vaccine, profile, records, canton="ZH", facts=None):
    return evaluate_full(vaccine, profile, records, AS_OF, canton, facts or {})


# Z-07: a record dated after the assessment day did not exist yet
def test_record_after_assessment_day_is_ignored() -> None:
    tomorrow = (AS_OF + timedelta(days=1)).isoformat()
    out = evaluate_vaccine("rsv", person("1946-01-01"), [dose("rsv", tomorrow)], AS_OF, "ZH", {})
    assert out.status == VaccinationStatus.CATCH_UP_NEEDED


# Z-08: what the profile states now beats an older follow-up answer
def test_profile_condition_beats_older_answer() -> None:
    p = person("1956-01-01", "m", conditions=["immunodeficiency"])
    out = full("influenza", p, [dose("influenza", "2025-10-20")], facts={"immunodeficiency": False})
    assert DoctorReason.IMMUNODEFICIENCY in out.doctor_reasons


# Z-18: follow-up-only cantons still have an age limit, and only a dated dose is a first dose
def test_follow_up_only_canton_keeps_min_age() -> None:
    teen = person("2012-01-01", residence_canton="GR")
    out = full("dtp", teen, [dose("dtp", "2016-01-01")], canton="GR")
    assert out.permission == Permission.NOT_ALLOWED


def test_undated_entry_is_not_a_first_dose() -> None:
    p = person("1956-01-01", "m", residence_canton="GR")
    out = full("pneumococcal", p, [undated("pneumococcal")], canton="GR")
    assert out.permission == Permission.FOLLOW_UP_ONLY
    assert "FIRST_DOSE_BY_DOCTOR" in out.reasons


# Z-22: undated entries do not document a vaccination history
def test_undated_entries_keep_unknown_history() -> None:
    p = person("1956-01-01", "m")
    out = full("zoster", p, [undated("tbe")])
    assert DoctorReason.UNKNOWN_STATUS in out.doctor_reasons


# Z-20: an unknown residence canton is unknown, not a risk area
def test_unknown_residence_canton_asks_about_tbe_area() -> None:
    out = evaluate_vaccine("tbe", person("1980-01-01", residence_canton="XX"), [], AS_OF, "ZH", {})
    assert out.status != VaccinationStatus.CATCH_UP_NEEDED
    assert "tbe_risk_area" in out.asked


# Z-21: RSV for 18-64 with a very high risk (D05 p. 6, item 3)
def test_rsv_asks_about_very_high_risk_from_18() -> None:
    out = evaluate_vaccine("rsv", person("1976-01-01"), [], AS_OF, "ZH", {})
    assert "rsv_very_high_risk" in out.asked


def test_rsv_very_high_risk_at_50_is_indicated() -> None:
    out = evaluate_vaccine(
        "rsv", person("1976-01-01"), [], AS_OF, "ZH", {"rsv_very_high_risk": True}
    )
    assert out.indicated and out.status == VaccinationStatus.CATCH_UP_NEEDED


def test_rsv_not_indicated_under_18() -> None:
    out = evaluate_vaccine("rsv", person("2010-01-01"), [], AS_OF, "ZH", {})
    assert out.status == VaccinationStatus.NOT_INDICATED and not out.asked


# Z-19: a series is complete only when the doses are far enough apart
def test_zoster_doses_one_day_apart_are_not_a_complete_series() -> None:
    p = person("1950-01-01")
    out = evaluate_vaccine(
        "zoster", p, [dose("zoster", "2025-03-01"), dose("zoster", "2025-03-02")], AS_OF, "ZH", {}
    )
    assert out.status == VaccinationStatus.INFO_MISSING
    assert "INTERVAL_TOO_SHORT" in out.reasons


def test_zoster_month_precision_two_months_apart_is_complete() -> None:
    p = person("1950-01-01")
    out = evaluate_vaccine(
        "zoster", p, [dose("zoster", "2022-03"), dose("zoster", "2022-05")], AS_OF, "ZH", {}
    )
    assert out.status == VaccinationStatus.UP_TO_DATE


def test_men_b_doses_one_week_apart_are_not_a_complete_series() -> None:
    teen = person("2010-06-01")
    recs = [dose("men_b", "2025-01-01"), dose("men_b", "2025-01-08")]
    out = evaluate_vaccine("men_b", teen, recs, AS_OF, "ZH", {})
    assert out.status == VaccinationStatus.INFO_MISSING


# Z-17: the snapshot id covers the cantonal rules too
def test_digest_changes_with_cantonal_rules(tmp_path) -> None:
    rules = tmp_path / "rules"
    shutil.copytree(RULES_DIR, rules)
    before = RuleBook.load(rules).digest
    data = (rules / "cantons.json").read_text(encoding="utf-8")
    (rules / "cantons.json").write_text(data.replace('"min_age": 16', '"min_age": 17', 1), "utf-8")
    assert RuleBook.load(rules).digest != before


# Z-03: every citation id an assessment returns can be resolved again
def test_every_assessment_citation_resolves() -> None:
    from engine.assess import find_citation

    p = person("1959-08-02", "m", residence_canton="NE")
    res = assess(p, [dose("zoster", "2026-10-15")], AS_OF, "NE")
    assert res.citations
    for cid, c in res.citations.items():
        assert find_citation(cid) == c
    assert find_citation("nope:0") is None
