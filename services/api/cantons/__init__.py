"""Parser for 02_Cantonal_table.xlsx producing contracts.cantons.CantonData."""

from cantons.parser import (
    CantonsParseError,
    export_cantons_json,
    load_cantons,
    load_cantons_json,
)

__all__ = [
    "CantonsParseError",
    "export_cantons_json",
    "load_cantons",
    "load_cantons_json",
]
