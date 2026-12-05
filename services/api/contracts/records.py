"""Patient situation and vaccination records. Held in memory only, never stored."""

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field

from contracts.enums import Condition, DatePrecision, Evidence, VaccineId


class Profile(BaseModel):
    birth_date: dt.date
    sex: Literal["f", "m", "x"] | None = None
    residence_canton: str | None = Field(default=None, min_length=2, max_length=2)
    conditions: list[Condition] = []
    pregnant: bool | None = None


class VaccinationRecord(BaseModel):
    """One dose, read from a booklet or entered by hand.

    Common flags: year_only, month_only, illegible_date, low_confidence_date, section_mismatch
    (e.g. COVID written on the flu page), self_reported ('lt. Pat.'), transcribed ('recopié'),
    unknown_product, not_tracked (vaccine outside VaccineId, e.g. cholera), differs_from_records
    (a dose the question named, on another date than the records of the same vaccine).
    """

    id: str
    antigens: list[VaccineId]
    product_raw: str | None = None
    lot: str | None = None
    date_raw: str | None = None
    date: dt.date | None = None
    date_precision: DatePrecision = DatePrecision.DAY
    source: Literal["label", "handwritten", "manual"] = "manual"
    evidence: Evidence = Evidence.DOCUMENTED
    confidence: float = Field(default=1.0, ge=0, le=1)
    section_raw: str | None = None  # section heading of the booklet page, as printed
    note_raw: str | None = None  # marks next to the entry: '1/2', '1re dose', 'lt. Pat.', 'recopié'
    page: int | None = None
    bbox: list[float] | None = None
    flags: list[str] = []
    confirmed_by_user: bool = False
