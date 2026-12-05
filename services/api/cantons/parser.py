"""Strict parser for 02_Cantonal_table.xlsx -> CantonData Pydantic models & JSON snapshot."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import openpyxl

from .models import (
    CantonConditions,
    CantonData,
    CantonRule,
    National2027Rule,
    Permission,
    Prescription,
    SourceRef,
    VaccineId,
)

SWISS_CANTONS: frozenset[str] = frozenset(
    {
        "AG", "AI", "AR", "BE", "BL", "BS", "FR", "GE", "GL", "GR", "JU", "LU", "NE",
        "NW", "OW", "SG", "SH", "SO", "SZ", "TG", "TI", "UR", "VD", "VS", "ZG", "ZH",
    }
)

VACCINE_MAP: dict[str, VaccineId] = {
    "Influenza": "influenza",
    "COVID-19": "covid19",
    "TBE (FSME)": "tbe",
    "Herpes zoster (shingles)": "zoster",
    "Diphtheria-tetanus-pertussis booster (± polio)": "dtp_booster",
    "Pneumococcal": "pneumococcal",
    "Meningococcal": "meningococcal",
    "RSV": "rsv",
}

PERMISSION_MAP: dict[str, Permission] = {
    "Allowed": "allowed",
    "Not in cantonal list": "not_listed",
    "Follow-up doses only": "follow_up_only",
}

PRESCRIPTION_MAP: dict[str, Prescription] = {
    "No, if the canton's general conditions are met (see Cantons)": "none_if_general_conditions",
    "Yes, doctor only": "doctor_only",
    "Yes for the first dose (doctor)": "first_dose_doctor",
}

REQUIRED_RULES_COLUMNS: tuple[str, ...] = (
    "Canton",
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
)

REQUIRED_CANTONS_COLUMNS: tuple[str, ...] = (
    "Canton",
    "Canton name",
    "General conditions",
    "Source",
    "Source URL",
    "Source date",
    "Second check",
    "Status",
)

REQUIRED_NATIONAL_COLUMNS: tuple[str, ...] = (
    "Topic",
    "Rule from 01.01.2027",
    "Source",
)


class CantonsParseError(ValueError):
    """Raised whenever the Excel workbook contains an unexpected or unknown value."""


def _require_str(value: Any, *, sheet: str, row_num: int, col: str) -> str:
    if value is None:
        raise CantonsParseError(f"{sheet} row {row_num}: missing required value in '{col}'")
    text = str(value)
    if not text.strip():
        raise CantonsParseError(f"{sheet} row {row_num}: empty required value in '{col}'")
    return text


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text if text.strip() else None


def _parse_canton_code(value: Any, *, sheet: str, row_num: int) -> str:
    code = _require_str(value, sheet=sheet, row_num=row_num, col="Canton").strip()
    if code not in SWISS_CANTONS:
        raise CantonsParseError(f"{sheet} row {row_num}: unknown canton code {code!r}")
    return code


def _map_fixed[T](value: Any, mapping: dict[str, T], *, sheet: str, row_num: int, col: str) -> T:
    raw = _require_str(value, sheet=sheet, row_num=row_num, col=col)
    if raw not in mapping:
        raise CantonsParseError(
            f"{sheet} row {row_num}: unknown value {raw!r} in '{col}' "
            f"(expected one of {sorted(mapping)})"
        )
    return mapping[raw]


def _parse_min_age(value: Any, *, sheet: str, row_num: int) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise CantonsParseError(f"{sheet} row {row_num}: invalid Min. age {value!r}")
    if isinstance(value, int):
        return value
    raw = str(value).strip()
    if not raw:
        return None
    if not raw.isdigit():
        raise CantonsParseError(f"{sheet} row {row_num}: non-integer Min. age {value!r}")
    return int(raw)


def _read_header_index(ws: Any, sheet_name: str, required: tuple[str, ...]) -> dict[str, int]:
    header_row = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), None)
    if not header_row:
        raise CantonsParseError(f"Sheet '{sheet_name}' has no header row")
    headers = [str(cell).strip() if cell is not None else "" for cell in header_row]
    index = {name: i for i, name in enumerate(headers) if name}
    missing = [col for col in required if col not in index]
    if missing:
        raise CantonsParseError(f"Sheet '{sheet_name}' missing required columns: {missing}")
    return index


def _is_blank_row(row: tuple[Any, ...]) -> bool:
    return all(cell is None or (isinstance(cell, str) and not cell.strip()) for cell in row)


def _parse_rules(wb: openpyxl.Workbook) -> list[CantonRule]:
    sheet_name = "Rules"
    if sheet_name not in wb.sheetnames:
        raise CantonsParseError(f"Missing required sheet '{sheet_name}'")
    ws = wb[sheet_name]
    col = _read_header_index(ws, sheet_name, REQUIRED_RULES_COLUMNS)

    rules: list[CantonRule] = []
    seen_pairs: set[tuple[str, VaccineId]] = set()

    for row_num, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if _is_blank_row(row):
            continue
        canton = _parse_canton_code(row[col["Canton"]], sheet=sheet_name, row_num=row_num)
        vaccine = _map_fixed(row[col["Vaccine"]], VACCINE_MAP, sheet=sheet_name, row_num=row_num, col="Vaccine")
        pair = (canton, vaccine)
        if pair in seen_pairs:
            raise CantonsParseError(f"{sheet_name} row {row_num}: duplicate rule for {pair}")
        seen_pairs.add(pair)

        permission = _map_fixed(
            row[col["Pharmacist may vaccinate"]],
            PERMISSION_MAP,
            sheet=sheet_name,
            row_num=row_num,
            col="Pharmacist may vaccinate",
        )
        min_age = _parse_min_age(row[col["Min. age"]], sheet=sheet_name, row_num=row_num)
        prescription = _map_fixed(
            row[col["Prescription needed"]],
            PRESCRIPTION_MAP,
            sheet=sheet_name,
            row_num=row_num,
            col="Prescription needed",
        )
        note = _optional_str(row[col["Vaccine-specific note"]])
        pharmasuisse_permission = _map_fixed(
            row[col["pharmaSuisse 11.11.2026"]],
            PERMISSION_MAP,
            sheet=sheet_name,
            row_num=row_num,
            col="pharmaSuisse 11.11.2026",
        )
        status = _require_str(row[col["Status"]], sheet=sheet_name, row_num=row_num, col="Status")
        source = SourceRef(
            title=_require_str(row[col["Source"]], sheet=sheet_name, row_num=row_num, col="Source"),
            url=_require_str(row[col["Source URL"]], sheet=sheet_name, row_num=row_num, col="Source URL"),
            date=_require_str(row[col["Source date"]], sheet=sheet_name, row_num=row_num, col="Source date"),
        )

        rules.append(
            CantonRule(
                canton=canton,
                vaccine=vaccine,
                permission=permission,
                min_age=min_age,
                prescription=prescription,
                note=note,
                pharmasuisse_permission=pharmasuisse_permission,
                status=status,
                source=source,
            )
        )

    return rules


def _parse_cantons(wb: openpyxl.Workbook) -> list[CantonConditions]:
    sheet_name = "Cantons"
    if sheet_name not in wb.sheetnames:
        raise CantonsParseError(f"Missing required sheet '{sheet_name}'")
    ws = wb[sheet_name]
    col = _read_header_index(ws, sheet_name, REQUIRED_CANTONS_COLUMNS)

    cantons: list[CantonConditions] = []
    seen: set[str] = set()

    for row_num, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if _is_blank_row(row):
            continue
        canton = _parse_canton_code(row[col["Canton"]], sheet=sheet_name, row_num=row_num)
        if canton in seen:
            raise CantonsParseError(f"{sheet_name} row {row_num}: duplicate canton {canton!r}")
        seen.add(canton)

        cantons.append(
            CantonConditions(
                canton=canton,
                canton_name=_require_str(
                    row[col["Canton name"]], sheet=sheet_name, row_num=row_num, col="Canton name"
                ),
                general_conditions=_require_str(
                    row[col["General conditions"]], sheet=sheet_name, row_num=row_num, col="General conditions"
                ),
                second_check=_optional_str(row[col["Second check"]]),
                status=_require_str(row[col["Status"]], sheet=sheet_name, row_num=row_num, col="Status"),
                source=SourceRef(
                    title=_require_str(row[col["Source"]], sheet=sheet_name, row_num=row_num, col="Source"),
                    url=_require_str(row[col["Source URL"]], sheet=sheet_name, row_num=row_num, col="Source URL"),
                    date=_require_str(row[col["Source date"]], sheet=sheet_name, row_num=row_num, col="Source date"),
                ),
            )
        )

    return cantons


def _parse_national_2027(wb: openpyxl.Workbook) -> list[National2027Rule]:
    sheet_name = "National_2027"
    if sheet_name not in wb.sheetnames:
        raise CantonsParseError(f"Missing required sheet '{sheet_name}'")
    ws = wb[sheet_name]
    col = _read_header_index(ws, sheet_name, REQUIRED_NATIONAL_COLUMNS)

    items: list[National2027Rule] = []
    for row_num, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if _is_blank_row(row):
            continue
        items.append(
            National2027Rule(
                topic=_require_str(row[col["Topic"]], sheet=sheet_name, row_num=row_num, col="Topic"),
                rule=_require_str(
                    row[col["Rule from 01.01.2027"]], sheet=sheet_name, row_num=row_num, col="Rule from 01.01.2027"
                ),
                source=_require_str(row[col["Source"]], sheet=sheet_name, row_num=row_num, col="Source"),
            )
        )

    return items


def load_cantons(path: str | Path) -> CantonData:
    """Parse 02_Cantonal_table.xlsx into validated Pydantic models."""
    xlsx_path = Path(path)
    if not xlsx_path.exists():
        raise FileNotFoundError(f"Cantonal table not found: {xlsx_path}")

    wb = openpyxl.load_workbook(xlsx_path, data_only=True, read_only=True)
    try:
        return CantonData(
            rules=_parse_rules(wb),
            cantons=_parse_cantons(wb),
            national_2027=_parse_national_2027(wb),
        )
    finally:
        wb.close()


def load_cantons_json(path: str | Path) -> CantonData:
    """Load a previously exported CantonData JSON snapshot."""
    return CantonData.model_validate_json(Path(path).read_text(encoding="utf-8"))


def export_cantons_json(xlsx_path: str | Path, json_path: str | Path) -> CantonData:
    """Parse the Excel table and write a formatted JSON snapshot."""
    data = load_cantons(xlsx_path)
    out = Path(json_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(data.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description="Parse 02_Cantonal_table.xlsx to JSON snapshot.")
    parser.add_argument(
        "--input",
        default="data/02_Cantonal_table.xlsx",
        help="Path to 02_Cantonal_table.xlsx",
    )
    parser.add_argument(
        "--output",
        default="services/api/cantons/snapshot.json",
        help="Path to write JSON snapshot",
    )
    args = parser.parse_args()
    data = export_cantons_json(args.input, args.output)
    conflicts = sum(1 for r in data.rules if r.has_conflict)
    print(
        f"Exported {len(data.rules)} rules, {len(data.cantons)} cantons, "
        f"{len(data.national_2027)} national_2027 items ({conflicts} conflicts) -> {args.output}"
    )


if __name__ == "__main__":
    main()
"""Strict parser for 02_Cantonal_table.xlsx -> contracts.cantons.CantonData."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import openpyxl

from contracts.cantons import (
    CantonConditions,
    CantonData,
    CantonPermission,
    CantonRule,
    CantonVaccine,
    NationalRule,
    Prescription,
    SourceRef,
)

SWISS_CANTONS: frozenset[str] = frozenset(
    {
        "AG",
        "AI",
        "AR",
        "BE",
        "BL",
        "BS",
        "FR",
        "GE",
        "GL",
        "GR",
        "JU",
        "LU",
        "NE",
        "NW",
        "OW",
        "SG",
        "SH",
        "SO",
        "SZ",
        "TG",
        "TI",
        "UR",
        "VD",
        "VS",
        "ZG",
        "ZH",
    }
)

VACCINE_MAP: dict[str, CantonVaccine] = {
    "Influenza": CantonVaccine.INFLUENZA,
    "COVID-19": CantonVaccine.COVID19,
    "TBE (FSME)": CantonVaccine.TBE,
    "Herpes zoster (shingles)": CantonVaccine.ZOSTER,
    "Diphtheria-tetanus-pertussis booster (± polio)": CantonVaccine.DTP,
    "Pneumococcal": CantonVaccine.PNEUMOCOCCAL,
    "Meningococcal": CantonVaccine.MENINGOCOCCAL,
    "RSV": CantonVaccine.RSV,
}

PERMISSION_MAP: dict[str, CantonPermission] = {
    "Allowed": CantonPermission.ALLOWED,
    "Not in cantonal list": CantonPermission.NOT_LISTED,
    "Follow-up doses only": CantonPermission.FOLLOW_UP_ONLY,
}

PRESCRIPTION_MAP: dict[str, Prescription] = {
    "No, if the canton's general conditions are met (see Cantons)": (
        Prescription.NONE_IF_GENERAL_CONDITIONS
    ),
    "Yes, doctor only": Prescription.DOCTOR_ONLY,
    "Yes for the first dose (doctor)": Prescription.FIRST_DOSE_DOCTOR,
}

REQUIRED_RULES_COLUMNS: tuple[str, ...] = (
    "Canton",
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
)

REQUIRED_CANTONS_COLUMNS: tuple[str, ...] = (
    "Canton",
    "Canton name",
    "General conditions",
    "Source",
    "Source URL",
    "Source date",
    "Second check",
    "Status",
)

REQUIRED_NATIONAL_COLUMNS: tuple[str, ...] = (
    "Topic",
    "Rule from 01.01.2027",
    "Source",
)


class CantonsParseError(ValueError):
    """Raised whenever the Excel workbook contains an unexpected or unknown value."""


def _require_str(value: Any, *, sheet: str, row_num: int, col: str) -> str:
    if value is None:
        raise CantonsParseError(f"{sheet} row {row_num}: missing required value in '{col}'")
    text = str(value)
    if not text.strip():
        raise CantonsParseError(f"{sheet} row {row_num}: empty required value in '{col}'")
    return text


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text if text.strip() else None


def _parse_canton_code(value: Any, *, sheet: str, row_num: int) -> str:
    code = _require_str(value, sheet=sheet, row_num=row_num, col="Canton").strip()
    if code not in SWISS_CANTONS:
        raise CantonsParseError(f"{sheet} row {row_num}: unknown canton code {code!r}")
    return code


def _map_fixed[T](value: Any, mapping: dict[str, T], *, sheet: str, row_num: int, col: str) -> T:
    raw = _require_str(value, sheet=sheet, row_num=row_num, col=col)
    if raw not in mapping:
        raise CantonsParseError(
            f"{sheet} row {row_num}: unknown value {raw!r} in '{col}' "
            f"(expected one of {sorted(mapping)})"
        )
    return mapping[raw]


def _parse_min_age(value: Any, *, sheet: str, row_num: int) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise CantonsParseError(f"{sheet} row {row_num}: invalid Min. age {value!r}")
    if isinstance(value, int):
        return value
    raw = str(value).strip()
    if not raw:
        return None
    if not raw.isdigit():
        raise CantonsParseError(f"{sheet} row {row_num}: non-integer Min. age {value!r}")
    return int(raw)


def _read_header_index(ws: Any, sheet_name: str, required: tuple[str, ...]) -> dict[str, int]:
    header_row = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), None)
    if not header_row:
        raise CantonsParseError(f"Sheet '{sheet_name}' has no header row")
    headers = [str(cell).strip() if cell is not None else "" for cell in header_row]
    index = {name: i for i, name in enumerate(headers) if name}
    missing = [col for col in required if col not in index]
    if missing:
        raise CantonsParseError(f"Sheet '{sheet_name}' missing required columns: {missing}")
    return index


def _is_blank_row(row: tuple[Any, ...]) -> bool:
    return all(cell is None or (isinstance(cell, str) and not cell.strip()) for cell in row)


def _parse_rules(wb: openpyxl.Workbook) -> list[CantonRule]:
    sheet_name = "Rules"
    if sheet_name not in wb.sheetnames:
        raise CantonsParseError(f"Missing required sheet '{sheet_name}'")
    ws = wb[sheet_name]
    col = _read_header_index(ws, sheet_name, REQUIRED_RULES_COLUMNS)

    rules: list[CantonRule] = []
    seen_pairs: set[tuple[str, CantonVaccine]] = set()

    for row_num, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if _is_blank_row(row):
            continue
        canton = _parse_canton_code(row[col["Canton"]], sheet=sheet_name, row_num=row_num)
        vaccine = _map_fixed(
            row[col["Vaccine"]], VACCINE_MAP, sheet=sheet_name, row_num=row_num, col="Vaccine"
        )
        pair = (canton, vaccine)
        if pair in seen_pairs:
            raise CantonsParseError(f"{sheet_name} row {row_num}: duplicate rule for {pair}")
        seen_pairs.add(pair)

        permission = _map_fixed(
            row[col["Pharmacist may vaccinate"]],
            PERMISSION_MAP,
            sheet=sheet_name,
            row_num=row_num,
            col="Pharmacist may vaccinate",
        )
        min_age = _parse_min_age(row[col["Min. age"]], sheet=sheet_name, row_num=row_num)
        prescription = _map_fixed(
            row[col["Prescription needed"]],
            PRESCRIPTION_MAP,
            sheet=sheet_name,
            row_num=row_num,
            col="Prescription needed",
        )
        note = _optional_str(row[col["Vaccine-specific note"]])
        pharmasuisse_permission = _map_fixed(
            row[col["pharmaSuisse 11.11.2026"]],
            PERMISSION_MAP,
            sheet=sheet_name,
            row_num=row_num,
            col="pharmaSuisse 11.11.2026",
        )
        status = _require_str(row[col["Status"]], sheet=sheet_name, row_num=row_num, col="Status")
        source = SourceRef(
            title=_require_str(row[col["Source"]], sheet=sheet_name, row_num=row_num, col="Source"),
            url=_require_str(
                row[col["Source URL"]], sheet=sheet_name, row_num=row_num, col="Source URL"
            ),
            date_raw=_require_str(
                row[col["Source date"]], sheet=sheet_name, row_num=row_num, col="Source date"
            ),
        )

        rules.append(
            CantonRule(
                canton=canton,
                vaccine=vaccine,
                permission=permission,
                min_age=min_age,
                prescription=prescription,
                note=note,
                pharmasuisse_permission=pharmasuisse_permission,
                status=status,
                source=source,
            )
        )

    return rules


def _parse_cantons(wb: openpyxl.Workbook) -> list[CantonConditions]:
    sheet_name = "Cantons"
    if sheet_name not in wb.sheetnames:
        raise CantonsParseError(f"Missing required sheet '{sheet_name}'")
    ws = wb[sheet_name]
    col = _read_header_index(ws, sheet_name, REQUIRED_CANTONS_COLUMNS)

    conditions: list[CantonConditions] = []
    seen: set[str] = set()

    for row_num, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if _is_blank_row(row):
            continue
        canton = _parse_canton_code(row[col["Canton"]], sheet=sheet_name, row_num=row_num)
        if canton in seen:
            raise CantonsParseError(f"{sheet_name} row {row_num}: duplicate canton {canton!r}")
        seen.add(canton)

        conditions.append(
            CantonConditions(
                canton=canton,
                name=_require_str(
                    row[col["Canton name"]], sheet=sheet_name, row_num=row_num, col="Canton name"
                ),
                general_conditions=_require_str(
                    row[col["General conditions"]],
                    sheet=sheet_name,
                    row_num=row_num,
                    col="General conditions",
                ),
                second_check=_optional_str(row[col["Second check"]]),
                status=_require_str(
                    row[col["Status"]], sheet=sheet_name, row_num=row_num, col="Status"
                ),
                source=SourceRef(
                    title=_require_str(
                        row[col["Source"]], sheet=sheet_name, row_num=row_num, col="Source"
                    ),
                    url=_require_str(
                        row[col["Source URL"]], sheet=sheet_name, row_num=row_num, col="Source URL"
                    ),
                    date_raw=_require_str(
                        row[col["Source date"]],
                        sheet=sheet_name,
                        row_num=row_num,
                        col="Source date",
                    ),
                ),
            )
        )

    return conditions


def _parse_national_2027(wb: openpyxl.Workbook) -> list[NationalRule]:
    sheet_name = "National_2027"
    if sheet_name not in wb.sheetnames:
        raise CantonsParseError(f"Missing required sheet '{sheet_name}'")
    ws = wb[sheet_name]
    col = _read_header_index(ws, sheet_name, REQUIRED_NATIONAL_COLUMNS)

    items: list[NationalRule] = []
    for row_num, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if _is_blank_row(row):
            continue
        items.append(
            NationalRule(
                topic=_require_str(
                    row[col["Topic"]], sheet=sheet_name, row_num=row_num, col="Topic"
                ),
                rule=_require_str(
                    row[col["Rule from 01.01.2027"]],
                    sheet=sheet_name,
                    row_num=row_num,
                    col="Rule from 01.01.2027",
                ),
                source=_require_str(
                    row[col["Source"]], sheet=sheet_name, row_num=row_num, col="Source"
                ),
            )
        )

    return items


def load_cantons(path: str | Path) -> CantonData:
    """Parse 02_Cantonal_table.xlsx into validated contracts.cantons.CantonData models."""
    xlsx_path = Path(path)
    if not xlsx_path.exists():
        raise FileNotFoundError(f"Cantonal table not found: {xlsx_path}")

    wb = openpyxl.load_workbook(xlsx_path, data_only=True, read_only=True)
    try:
        return CantonData(
            rules=_parse_rules(wb),
            conditions=_parse_cantons(wb),
            national=_parse_national_2027(wb),
        )
    finally:
        wb.close()


def load_cantons_json(path: str | Path) -> CantonData:
    """Load a previously exported CantonData JSON snapshot."""
    return CantonData.model_validate_json(Path(path).read_text(encoding="utf-8"))


def export_cantons_json(xlsx_path: str | Path, json_path: str | Path) -> CantonData:
    """Parse the Excel table and write a formatted JSON snapshot."""
    data = load_cantons(xlsx_path)
    out = Path(json_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(data.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return data


def main() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    parser = argparse.ArgumentParser(description="Parse 02_Cantonal_table.xlsx to JSON snapshot.")
    parser.add_argument(
        "--input",
        default=str(repo_root / "data" / "02_Cantonal_table.xlsx"),
        help="Path to 02_Cantonal_table.xlsx",
    )
    parser.add_argument(
        "--output",
        default=str(repo_root / "services" / "api" / "rules" / "cantons.json"),
        help="Path to write JSON snapshot",
    )
    args = parser.parse_args()
    data = export_cantons_json(args.input, args.output)
    conflicts = sum(1 for r in data.rules if r.permission != r.pharmasuisse_permission)
    print(
        f"Exported {len(data.rules)} rules, {len(data.conditions)} cantons, "
        f"{len(data.national)} national rules ({conflicts} conflicts) -> {args.output}"
    )


if __name__ == "__main__":
    main()

