"""Booklet reader output."""

from datetime import date

from pydantic import BaseModel

from contracts.records import VaccinationRecord


class BookletEntryDraft(BaseModel):
    """Raw entry as the vision model returns it; field names agreed with Pasha."""

    sec: str | None = None
    d_raw: str | None = None
    d: date | None = None
    prod: str | None = None
    lot: str | None = None
    src: str | None = None
    note: str | None = None
    conf: float


class ExtractResult(BaseModel):
    entries: list[VaccinationRecord]
    warnings: list[str] = []
    snapshot_id: str
