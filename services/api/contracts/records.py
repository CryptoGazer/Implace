"""Patient situation and vaccination records. Held in memory only, never stored."""

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field

from contracts.enums import DatePrecision, Evidence, VaccineId


class Profile(BaseModel):
    birth_date: dt.date
    sex: Literal["f", "m", "x"] | None = None
    residence_canton: str | None = Field(default=None, min_length=2, max_length=2)
    conditions: list[str] = []
    pregnant: bool | None = None


class VaccinationRecord(BaseModel):
    """One dose, read from a booklet or entered by hand."""

    id: str
    antigens: list[VaccineId]
    product_raw: str | None = None
    date_raw: str | None = None
    date: dt.date | None = None
    date_precision: DatePrecision = DatePrecision.DAY
    source: Literal["label", "handwritten", "manual"] = "manual"
    evidence: Evidence = Evidence.DOCUMENTED
    confidence: float = Field(default=1.0, ge=0, le=1)
    page: int | None = None
    bbox: list[float] | None = None
    flags: list[str] = []
    confirmed_by_user: bool = False
