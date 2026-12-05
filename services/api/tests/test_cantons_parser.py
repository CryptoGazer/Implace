"""Tests for the Swiss cantonal vaccination table parser and JSON snapshot."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import openpyxl
import pytest

from cantons import CantonsParseError, load_cantons, load_cantons_json
from contracts.cantons import CantonData, CantonPermission, CantonVaccine, Prescription

API_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
XLSX_PATH = REPO_ROOT / "data" / "02_Cantonal_table.xlsx"
SNAPSHOT_PATH = API_ROOT / "rules" / "cantons.json"


def _assert_expected_canton_data(data: CantonData) -> None:
    assert isinstance(data, CantonData)
    assert len(data.rules) == 208
    assert len(data.conditions) == 26
    assert len(data.national) == 8

    assert Counter(r.permission for r in data.rules) == {
        CantonPermission.ALLOWED: 171,
        CantonPermission.NOT_LISTED: 32,
        CantonPermission.FOLLOW_UP_ONLY: 5,
    }
    assert Counter(r.min_age for r in data.rules) == {16: 175, None: 32, 65: 1}
    assert Counter(r.prescription for r in data.rules) == {
        Prescription.NONE_IF_GENERAL_CONDITIONS: 171,
        Prescription.DOCTOR_ONLY: 32,
        Prescription.FIRST_DOSE_DOCTOR: 5,
    }

    conflicts = [
        (r.canton, r.vaccine, r.permission, r.pharmasuisse_permission)
        for r in data.rules
        if r.permission != r.pharmasuisse_permission
    ]
    assert conflicts == [
        ("NE", CantonVaccine.PNEUMOCOCCAL, CantonPermission.NOT_LISTED, CantonPermission.ALLOWED),
        ("NE", CantonVaccine.MENINGOCOCCAL, CantonPermission.NOT_LISTED, CantonPermission.ALLOWED),
    ]

    by_key = {(r.canton, r.vaccine): r for r in data.rules}
    assert by_key[("AG", CantonVaccine.COVID19)].note == "Age per product information"
    assert by_key[("AG", CantonVaccine.COVID19)].source.date_raw == "11.06.2026"
    assert by_key[("AR", CantonVaccine.INFLUENZA)].source.date_raw == "06.2026 (v5.0)"
    assert by_key[("NE", CantonVaccine.ZOSTER)].min_age == 65

    cond_by_canton = {c.canton: c for c in data.conditions}
    assert cond_by_canton["AG"].name == "Aargau"
    assert "no pregnant women" in cond_by_canton["AG"].general_conditions
    assert cond_by_canton["AR"].source.date_raw == "06.2026 (v5.0)"


def test_snapshot_loads_and_matches_contract() -> None:
    data = load_cantons_json(SNAPSHOT_PATH)
    _assert_expected_canton_data(data)


@pytest.mark.skipif(not XLSX_PATH.exists(), reason="data pack not present")
def test_excel_matches_snapshot() -> None:
    from_excel = load_cantons(XLSX_PATH)
    _assert_expected_canton_data(from_excel)
    assert from_excel == load_cantons_json(SNAPSHOT_PATH)


def _make_minimal_workbook(
    *,
    permission: str = "Allowed",
    vaccine: str = "Influenza",
    prescription: str = "No, if the canton's general conditions are met (see Cantons)",
    min_age: str | None = "16",
) -> openpyxl.Workbook:
    wb = openpyxl.Workbook()
    ws_rules = wb.active
    assert ws_rules is not None
    ws_rules.title = "Rules"
    ws_rules.append(
        [
            "Key",
            "Canton",
            "Canton name",
            "Vaccine",
            "Pharmacist may vaccinate",
            "Min. age",
            "Prescription needed",
            "Vaccine-specific note",
            "pharmaSuisse 11.11.2026",
            "Status",
            "Source",
            "Source URL",
            "Source date",
        ]
    )
    ws_rules.append(
        [
            f"AG|{vaccine}",
            "AG",
            "Aargau",
            vaccine,
            permission,
            min_age,
            prescription,
            None,
            "Allowed",
            "Confirmed",
            "Merkblatt AG",
            "https://example.ch/ag",
            "11.06.2026",
        ]
    )

    ws_cantons = wb.create_sheet("Cantons")
    ws_cantons.append(
        [
            "Canton",
            "Canton name",
            "General conditions",
            "Source",
            "Source URL",
            "Source date",
            "Second check",
            "Status",
        ]
    )
    ws_cantons.append(
        [
            "AG",
            "Aargau",
            "Healthy persons 16+",
            "Merkblatt AG",
            "https://example.ch/ag",
            "11.06.2026",
            None,
            "Confirmed",
        ]
    )

    ws_nat = wb.create_sheet("National_2027")
    ws_nat.append(["Topic", "Rule from 01.01.2027", "Source"])
    ws_nat.append(["Minimum age", "16 years", "BAG"])
    return wb


def test_unknown_permission_raises_instead_of_guessing(tmp_path: Path) -> None:
    bad_file = tmp_path / "bad_permission.xlsx"
    _make_minimal_workbook(permission="Maybe allowed").save(bad_file)

    with pytest.raises(CantonsParseError, match="unknown value 'Maybe allowed'"):
        load_cantons(bad_file)


def test_unknown_vaccine_raises(tmp_path: Path) -> None:
    bad_file = tmp_path / "bad_vaccine.xlsx"
    _make_minimal_workbook(vaccine="Yellow Fever").save(bad_file)

    with pytest.raises(CantonsParseError, match="unknown value 'Yellow Fever'"):
        load_cantons(bad_file)


def test_non_integer_min_age_raises(tmp_path: Path) -> None:
    bad_file = tmp_path / "bad_age.xlsx"
    _make_minimal_workbook(min_age="sixteen").save(bad_file)

    with pytest.raises(CantonsParseError, match="non-integer Min. age"):
        load_cantons(bad_file)
