"""B2 mock (PLAN 1.5) loads through the contract and the seam stubs return it."""

from datetime import date

from contracts import Coverage, Lang, Permission, VaccinationStatus, seams
from contracts.fixtures import load_b2


def _by_vaccine(result):
    return {a.vaccine: a for a in result.vaccines}


def test_b2_fixture_validates() -> None:
    b2 = load_b2()
    assert len(b2.assess.vaccines) == 7
    assert b2.assess.snapshot_id == "mock-b2"
    assert b2.request.pharmacy_canton == "NE"


def test_b2_key_statuses() -> None:
    v = _by_vaccine(load_b2().assess)
    assert v["dtp"].status == VaccinationStatus.BOOSTER_DUE
    assert v["dtp"].due_date == date(2024, 9, 7)
    assert v["zoster"].status == VaccinationStatus.SERIES_IN_PROGRESS
    assert v["zoster"].due_date == date(2026, 12, 15)
    assert len(v["zoster"].calculation) >= 3
    assert v["pneumococcal"].permission == Permission.CONFLICT
    assert v["pneumococcal"].doctor_required is True
    assert v["rsv"].status == VaccinationStatus.INFO_MISSING
    assert v["rsv"].coverage == Coverage.NOT_COVERED
    assert v["tbe"].status == VaccinationStatus.INFO_MISSING


def test_b2_citations_resolve() -> None:
    result = load_b2().assess
    for assessment in result.vaccines:
        for cid in assessment.citations:
            assert cid in result.citations


def test_assess_seam_runs_the_engine() -> None:
    req = load_b2().request
    result = seams.assess(req.profile, req.records, req.as_of, req.pharmacy_canton)
    assert result.snapshot_id.startswith("rules-")
    v = _by_vaccine(result)
    assert v["pneumococcal"].permission == Permission.CONFLICT
    assert v["zoster"].due_date == date(2026, 12, 15)


def test_assess_seam_takes_answers() -> None:
    req = load_b2().request
    result = seams.assess(
        req.profile, req.records, req.as_of, req.pharmacy_canton, facts={"rsv_high_risk": False}
    )
    assert _by_vaccine(result)["rsv"].status == VaccinationStatus.NOT_INDICATED


def test_ask_and_parse_stubs_return_models() -> None:
    assert seams.answer_rag("x", Lang.FR, []).snapshot_id == "mock-b2"
    assert seams.parse_question("x", Lang.DE).q_de
