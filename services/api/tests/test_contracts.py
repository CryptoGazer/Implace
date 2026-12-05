"""Contract models reject what the engine must never produce or accept."""

from datetime import date

import pytest
from pydantic import ValidationError

from contracts import AssessResult, CantonRule, VaccineAssessment


def _assessment(**overrides):
    data = {
        "vaccine": "dtp",
        "status": "BOOSTER_DUE",
        "due_date": date(2024, 9, 7),
        "permission": "ALLOWED",
        "coverage": "COVERED",
        "doctor_required": False,
    }
    data.update(overrides)
    return VaccineAssessment(**data)


def test_valid_assessment_builds() -> None:
    assert _assessment().vaccine == "dtp"


def test_unknown_vaccine_rejected() -> None:
    with pytest.raises(ValidationError):
        _assessment(vaccine="flu")


def test_unknown_status_rejected() -> None:
    with pytest.raises(ValidationError):
        _assessment(status="MAYBE")


def test_assessment_has_no_text_fields() -> None:
    with pytest.raises(ValidationError):
        _assessment(text="Booster is due")


def test_canton_rule_roundtrip() -> None:
    rule = CantonRule(
        canton="AG",
        vaccine="influenza",
        permission="allowed",
        min_age=16,
        prescription="none_if_general_conditions",
        note=None,
        pharmasuisse_permission="allowed",
        status="Confirmed",
        source={
            "title": "Merkblatt Durchführung von Impfungen in Apotheken",
            "url": "https://www.ag.ch/",
            "date_raw": "11.06.2026",
        },
    )
    assert CantonRule.model_validate(rule.model_dump()) == rule
    assert rule.source.date_raw == "11.06.2026"


def test_assess_result_requires_snapshot_id() -> None:
    with pytest.raises(ValidationError):
        AssessResult(vaccines=[], questions=[], conflicts=[], citations={})
