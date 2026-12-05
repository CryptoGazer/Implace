"""Full assessment: canton permission, OKP coverage, doctor referral, follow-up questions."""

import pytest

from contracts import (
    AssessResult,
    Coverage,
    DoctorReason,
    Permission,
    VaccinationStatus,
)
from contracts.fixtures import load_b2
from engine.assess import assess
from tests.engine.helpers import AS_OF, dose, person

B2 = load_b2().request
B3 = person("1948-06-11", residence_canton="BE")


def by_vaccine(res: AssessResult) -> dict:
    return {v.vaccine.value: v for v in res.vaccines}


def run(profile, records, canton="ZH", facts=None) -> AssessResult:
    return assess(profile, records, AS_OF, canton, facts)


def b2(facts=None) -> AssessResult:
    return run(B2.profile, B2.records, B2.pharmacy_canton, facts)


# Canton permission
def test_b2_ne_pneumococcal_is_a_source_conflict() -> None:
    res = b2()
    pcv = by_vaccine(res)["pneumococcal"]
    assert pcv.permission == Permission.CONFLICT
    assert DoctorReason.SOURCE_CONFLICT in pcv.doctor_reasons and pcv.doctor_required
    [conflict] = res.conflicts
    assert conflict.id == "NE-pneumococcal"
    assert conflict.resolution == "CANTONAL_TEXT_PREVAILS"
    assert all(s in res.citations for s in conflict.sources)
    assert {res.citations[s].doc for s in conflict.sources} == {"T01", "D04"}


def test_b2_ne_rsv_not_allowed_in_pharmacy() -> None:
    assert by_vaccine(b2())["rsv"].permission == Permission.NOT_ALLOWED


def test_ne_zoster_only_from_65() -> None:
    young = person("1971-01-01", residence_canton="NE", conditions=["immunodeficiency"])
    zoster = by_vaccine(run(young, [], "NE"))["zoster"]
    assert zoster.permission == Permission.NOT_ALLOWED
    assert DoctorReason.CANTON_NOT_ALLOWED in zoster.doctor_reasons


def test_zh_excludes_autoimmune_patients() -> None:
    res = run(B3, [], "ZH", {"autoimmune": True})
    pcv = by_vaccine(res)["pneumococcal"]
    assert pcv.permission == Permission.NOT_ALLOWED
    assert DoctorReason.CANTON_EXCLUSION_AUTOIMMUNE in pcv.doctor_reasons


def test_canton_rule_is_cited() -> None:
    dtp = by_vaccine(b2())["dtp"]
    assert "canton.NE.dtp" in dtp.rule_ids
    assert any(c.startswith("canton.NE.dtp:") for c in dtp.citations)


# OKP coverage
def test_rsv_is_never_covered_for_non_pregnant_adults() -> None:
    rsv = by_vaccine(run(B3, [], "ZH"))["rsv"]
    assert rsv.status == VaccinationStatus.CATCH_UP_NEEDED
    assert rsv.coverage == Coverage.NOT_COVERED


def test_flu_on_request_is_not_covered() -> None:
    young = person("1990-01-01", "m", residence_canton="ZH")
    flu = by_vaccine(
        run(
            young,
            [dose("dtp", "2020-01-01")],
            "ZH",
            {"chronic_disease": False, "risk_contact": False, "immunodeficiency": False},
        )
    )["influenza"]
    assert flu.status == VaccinationStatus.NOT_INDICATED
    assert flu.coverage == Coverage.NOT_COVERED


def test_pregnancy_needs_a_medical_order() -> None:
    p = person("1995-01-01", residence_canton="ZH", pregnant=True)
    flu = by_vaccine(run(p, [dose("dtp", "2020-01-01")], "ZH"))["influenza"]
    assert DoctorReason.PREGNANCY in flu.doctor_reasons
    assert flu.coverage == Coverage.COVERED_ONLY_WITH_MEDICAL_ORDER


def test_no_booklet_at_all_is_unknown_status() -> None:
    pcv = by_vaccine(run(B3, [], "ZH"))["pneumococcal"]
    assert DoctorReason.UNKNOWN_STATUS in pcv.doctor_reasons
    assert pcv.coverage == Coverage.COVERED_ONLY_WITH_MEDICAL_ORDER


def test_up_to_date_vaccine_has_no_doctor_reasons() -> None:
    records = [dose("zoster", "2022-03-04"), dose("zoster", "2022-05-13")]
    zoster = by_vaccine(run(B3, records, "ZH"))["zoster"]
    assert zoster.status == VaccinationStatus.UP_TO_DATE
    assert not zoster.doctor_required


# Follow-up questions
def test_b2_questions_are_ordered_safety_first() -> None:
    facts = [q.fact for q in b2().questions]
    assert facts[0] == "immunodeficiency"
    assert {"rsv_high_risk", "tbe_other_doses"} <= set(facts)
    assert "pregnant" not in facts  # B2 is a man


def test_no_question_when_the_answer_changes_nothing() -> None:
    facts = [q.fact for q in run(B3, [dose("dtp", "2020-01-01")], "ZH").questions]
    assert "chronic_disease" not in facts  # 78: indicated by age anyway
    assert "pregnant" not in facts


@pytest.mark.parametrize(
    ("birth", "sex", "asked"),
    [
        ("1996-01-01", "f", True),  # 30
        ("1969-06-01", "f", True),  # 57: last age asked (rules/safety.yaml ask_until_age)
        ("1968-06-01", "f", False),  # 58
        ("1948-06-11", "f", False),  # 78
        ("1986-01-01", "m", False),
    ],
)
def test_pregnancy_is_asked_only_up_to_57(birth: str, sex: str, asked: bool) -> None:
    facts = [q.fact for q in run(person(birth, sex), [], "ZH").questions]
    assert ("pregnant" in facts) is asked


def test_answer_removes_the_question_and_changes_the_result() -> None:
    res = b2({"rsv_high_risk": True})
    assert "rsv_high_risk" not in [q.fact for q in res.questions]
    assert by_vaccine(res)["rsv"].status == VaccinationStatus.CATCH_UP_NEEDED


# Result shape
def test_b2_result_shape() -> None:
    res = b2()
    assert [v.vaccine.value for v in res.vaccines] == [
        "dtp",
        "influenza",
        "covid19",
        "pneumococcal",
        "zoster",
        "rsv",
        "tbe",
    ]
    assert res.snapshot_id.startswith("rules-")
    for v in res.vaccines:
        assert all(c in res.citations for c in v.citations)


def test_meningococcal_shown_for_adolescents() -> None:
    p = person("2007-09-30", residence_canton="VD")
    names = [v.vaccine.value for v in run(p, [dose("men_b", "2026-09-12")], "VD").vaccines]
    assert {"men_acwy", "men_b"} <= set(names)


def test_unreadable_entry_without_dated_doses() -> None:
    unreadable = dose("tbe", "2015").model_copy(update={"date": None})
    tbe = by_vaccine(run(B3, [dose("dtp", "2020-01-01"), unreadable], "ZH"))["tbe"]
    assert tbe.status == VaccinationStatus.UNREADABLE_ENTRY
