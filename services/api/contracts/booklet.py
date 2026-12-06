"""Booklet reader output (PLAN section 6).

The vision model fills BookletPageDraft for one photo (two pages). Code then normalizes dates,
maps products to antigens with the glossary, sets flags and returns VaccinationRecord objects.
Field names are short on purpose: they are output tokens, and output tokens are the slow part.
"""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from contracts.enums import Lang
from contracts.records import VaccinationRecord


class BookletEntryDraft(BaseModel):
    """One filled table row exactly as the vision model returns it."""

    model_config = ConfigDict(extra="forbid")

    sec: str | None = None  # section heading of the page the row is on, as printed
    d_raw: str | None = None  # administration date exactly as written, e.g. '19/1.16', '?.06.2013'
    # Model's normalization, re-checked in code: YYYY-MM-DD, YYYY-MM (day illegible) or YYYY.
    # A plain string on purpose: `date` would reject the year-only rows that real booklets have.
    d: str | None = None
    prod: str | None = None  # product / vaccine name as written
    lot: str | None = None
    src: Literal["label", "hand"] | None = None  # printed sticker or handwriting
    note: str | None = None  # dose marks and remarks: '1/2', '1re dose', 'lt. Pat.', 'recopié'
    conf: float = Field(ge=0, le=1)  # confidence for the date


class BookletPageDraft(BaseModel):
    """Vision-model output for one photo."""

    model_config = ConfigDict(extra="forbid")

    birth: str | None = None  # date of birth exactly as written, if this photo shows it
    entries: list[BookletEntryDraft] = []


class ExtractResult(BaseModel):
    """What POST /api/booklet/extract returns. Nothing here is stored."""

    entries: list[VaccinationRecord]
    # Read from the personal-data page; a proposal for the profile that the pharmacist confirms.
    birth_date: date | None = None
    birth_date_raw: str | None = None
    # The holder's sex if the personal-data page states it ("Geschlecht: m"), else None; like the
    # birth date a proposal: a question that states another sex makes the screen ask (bug 18).
    sex: Literal["f", "m"] | None = None
    # The canton of the address's town on the personal-data page, if the glossary knows the town
    # (bug 18: TBE risk area). Only the canton: the address itself never leaves the reader. A
    # canton the question names wins over it (the booklet's address may be old).
    residence_canton: str | None = Field(default=None, min_length=2, max_length=2)
    # Codes, e.g. page_unreadable:2, birth_date_unclear, timeout_page:3.
    warnings: list[str] = []
    snapshot_id: str


# A booklet holds a few dozen entries; a few thousand characters is far more than any.
MAX_TEXT_CHARS = 4000


class BookletTextRequest(BaseModel):
    """What POST /api/booklet/text takes: the vaccinations typed from the booklet, one per line,
    when the photos were not (fully) read. Answered with an ExtractResult, like the photos."""

    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TEXT_CHARS)
    ]
    lang: Lang = Lang.DE
