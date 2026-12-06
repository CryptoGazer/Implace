"""Booklet photos -> ExtractResult: prepare, read all photos in parallel, rows -> records.

The model only copies what is written; booklet/entries.py decides dates, vaccines and flags.
Prompt and schema are the ones the model suite measured (docs/models.md: Qwen3.8-27B 97% of
dates on clean photos, 90% over five photo conditions, 8/8 traps). Nothing is stored: the photos
and the result live in memory for the request only. From the personal-data page the result keeps
the birth date, the sex if written and the canton of the address's town (bug 18); the holder's
name is read only to check that all photos come from one booklet (booklet/holder.py) and is
dropped in the request; of the address only the town is read, turned into a canton in code and
dropped: the street is never read, the town never leaves the reader.

Format-agnostic on purpose: no template per booklet layout. Any booklet is a set of pages with a
section heading and a table of dated rows (printed sticker or handwriting); the photos can come
in any order, a page photographed twice is counted once, and the birth date can be on any photo.
A photo that cannot be read gives a warning; the other photos are still returned.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date

from booklet import entries, holder
from booklet.photos import Prepared, prepare
from contracts.booklet import BookletEntryDraft, BookletPageDraft, ExtractResult
from contracts.records import VaccinationRecord
from llm.client import LLMUnavailable, chat_json

MAX_PHOTOS = 12  # a booklet has a handful of spreads; more is a wrong upload
MAX_TOKENS = 2500  # a full page of 12 rows needs ~1200

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["birth", "entries"],
    "properties": {
        "birth": {
            "type": ["string", "null"],
            "description": "Date of birth exactly as written, if visible",
        },
        "entries": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["sec", "d_raw", "d", "prod", "lot", "src", "note", "conf"],
                "properties": {
                    "sec": {
                        "type": "string",
                        "description": "Section heading of the page the row is on",
                    },
                    "d_raw": {
                        "type": "string",
                        "description": "Administration date exactly as written",
                    },
                    "d": {
                        "type": ["string", "null"],
                        "description": "ISO date YYYY-MM-DD, or YYYY if only a year",
                    },
                    "prod": {"type": "string", "description": "Vaccine / product name as written"},
                    "lot": {"type": ["string", "null"]},
                    "src": {"type": "string", "enum": ["label", "hand"]},
                    "note": {
                        "type": ["string", "null"],
                        "description": "Extra marks: dose number, 'recopié', 'lt. Pat.', illegible",
                    },
                    "conf": {"type": "number", "description": "0..1 confidence for the date"},
                },
            },
        },
    },
}


# The photo schema adds the holder's name, read only for the one-booklet check (booklet/holder.py),
# the sex field as written (holder.sex_of decides f / m / unknown) and the address's town
# (holder.canton_of turns it into a canton, or none). Typed text
# (booklet/text.py) uses SCHEMA: it has no personal-data page.
PHOTO_SCHEMA = {
    **SCHEMA,
    "required": ["holder", "sex", "town", *SCHEMA["required"]],
    "properties": {
        "holder": {
            "type": ["string", "null"],
            "description": "Booklet holder's own name (surname and first name fields of the "
            "personal-data page) exactly as written, or null if this photo does not show it",
        },
        "sex": {
            "type": ["string", "null"],
            "description": "The sex field of the personal-data page (Geschlecht/Sexe/Sesso) "
            "exactly as written, or null if this photo does not show it or it is empty",
        },
        "town": {
            "type": ["string", "null"],
            "description": "Postcode and town of the address on the personal-data page "
            "exactly as written (e.g. '8003 Zürich'), never the street; null if this photo "
            "does not show it",
        },
        **SCHEMA["properties"],
    },
}


def prompt(today: date) -> str:
    return (
        "You read one photo (two pages) of a Swiss vaccination booklet (German/French/Italian). "
        "Return JSON only. One entry per filled table row; a page with an empty table gives no "
        "entries. Copy text exactly as written; do not interpret medically. "
        "IMPORTANT: 'EXP' and 'Lot' on stickers are NOT the administration date; the "
        "administration date is in the Date column. "
        "Keep each row's own section heading even if the product does not match the section. "
        "Two-digit years: choose the century so that the date is not after today "
        f"({today.isoformat()}). "
        "If only a year is written, d is just YYYY. Put marks such as 'lt. Pat.', 'recopié', "
        "'1re dose', '1/2', 'Booster' in note. "
        "If a date or name is (partly) illegible, keep the raw text with '?', never guess the "
        "missing digits, and lower 'conf'. "
        "'holder' is the booklet holder's own name from the personal-data page (Name/Nom/Cognome "
        "and Vorname/Prénom/Nome); null if this photo does not show that page. Never a doctor's "
        "or stamp name. 'sex' is the Geschlecht/Sexe/Sesso field of that page exactly as "
        "written; null if not shown or empty. Never guess it from the name. 'town' is the postcode "
        "and town of that page's address as written, without the street; null if not shown."
    )


@dataclass
class PageTrace:
    """How one photo was read: for logs and the eval, never shown to the pharmacist."""

    index: int
    model: str | None = None
    seconds: float = 0.0
    fallback: bool = False
    error: str | None = None
    usage: dict = field(default_factory=dict)
    rows: int = 0
    draft: BookletPageDraft | None = None  # what the model copied, before any decision


def _text(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def draft(data: dict) -> BookletPageDraft:
    """Model JSON -> page draft. Bad fields are dropped one by one, never the whole page."""
    rows = []
    for e in data.get("entries") or []:
        if not isinstance(e, dict):
            continue
        try:
            conf = min(max(float(e.get("conf")), 0.0), 1.0)
        except (TypeError, ValueError):
            conf = 0.5
        src = e.get("src")
        row = BookletEntryDraft(
            sec=_text(e.get("sec")),
            d_raw=_text(e.get("d_raw")),
            d=_text(e.get("d")),
            prod=_text(e.get("prod")),
            lot=_text(e.get("lot")),
            src=src if src in ("label", "hand") else None,
            note=_text(e.get("note")),
            conf=conf,
        )
        if row.d_raw or row.d or row.prod:  # an empty row is not a dose
            rows.append(row)
    return BookletPageDraft(birth=_text(data.get("birth")), entries=rows)


@dataclass(frozen=True)
class Personal:
    """The personal-data page as read: the name (for holder.warnings only), the sex field and the
    address's town (for holder.canton_of only). Kept out of the draft and the trace, which the
    eval stores."""

    name: str | None = None
    sex: str | None = None
    town: str | None = None


def read_page(photo: Prepared, today: date) -> tuple[BookletPageDraft | None, PageTrace, Personal]:
    """The page draft, how it was read, and the personal-data fields if the photo shows them."""
    trace = PageTrace(photo.index)
    content = [
        {"type": "text", "text": prompt(today)},
        {"type": "image_url", "image_url": {"url": photo.data_url}},
    ]
    t0 = time.perf_counter()
    try:
        result = chat_json(
            "booklet", [{"role": "user", "content": content}], PHOTO_SCHEMA, max_tokens=MAX_TOKENS
        )
    except LLMUnavailable as e:
        trace.seconds, trace.error = time.perf_counter() - t0, str(e)
        return None, trace, Personal()
    page = draft(result.data)
    trace.seconds, trace.model, trace.fallback = result.seconds, result.model, result.fallback_used
    trace.usage, trace.rows, trace.draft = result.usage, len(page.entries), page
    data = result.data
    personal = Personal(_text(data.get("holder")), _text(data.get("sex")), _text(data.get("town")))
    return page, trace, personal


def assemble(pages: list[tuple[int, BookletPageDraft]], today: date) -> tuple[
    list[VaccinationRecord], date | None, str | None, list[str]
]:  # fmt: skip
    """Page drafts as (photo index, draft) -> records, birth date, its raw text and warnings.

    No model call: the eval re-runs it on stored drafts after a rule in entries.py changes.
    """
    birth, birth_raw, warnings = entries.birth_of([page.birth for _, page in pages], today)
    records = [
        entries.to_record(row, index, n, birth, today)
        for index, page in pages
        for n, row in enumerate(page.entries, start=1)
    ]
    records, merged = entries.dedupe(records)
    if merged:
        warnings.append(f"duplicates_merged:{merged}")
    return records, birth, birth_raw, warnings


def extract_with_trace(
    images: list[bytes], today: date, snapshot_id: str, max_side: int | None = None
) -> tuple[ExtractResult, list[PageTrace]]:
    photos = [prepare(data, i + 1, max_side) for i, data in enumerate(images[:MAX_PHOTOS])]
    warnings = [w for p in photos for w in p.warnings]
    if len(images) > MAX_PHOTOS:
        warnings.append("too_many_photos")
    readable = [p for p in photos if p.data_url]
    with ThreadPoolExecutor(max_workers=max(1, len(readable))) as pool:
        pages = list(pool.map(lambda p: read_page(p, today), readable))
    traces = [trace for _, trace, _ in pages]
    for trace in traces:
        if trace.error:
            # One code per photo, so the screen shows one sentence: the model was too slow
            # (worth retrying as it is) or failed otherwise (retake or enter by hand).
            slow = "timed out" in trace.error or "no answer within" in trace.error
            warnings.append(f"{'timeout_page' if slow else 'page_unreadable'}:{trace.index}")

    records, birth, birth_raw, more = assemble(
        [(photo.index, page) for photo, (page, _, _) in zip(readable, pages, strict=True) if page],
        today,
    )
    records = check_poor_photos(records, photos)
    warnings += more
    # Photos of two booklets (a couple's): the screen asks to retake the photo named here.
    warnings += holder.warnings(
        [(photo.index, who.name) for photo, (_, _, who) in zip(readable, pages, strict=True)]
    )
    if readable and not records and not any(t.error for t in traces):
        warnings.append("no_entries")
    result = ExtractResult(
        entries=records,
        birth_date=birth,
        birth_date_raw=birth_raw,
        sex=holder.sex_of([who.sex for _, _, who in pages]),
        residence_canton=holder.canton_of([who.town for _, _, who in pages]),
        warnings=warnings,
        snapshot_id=snapshot_id,
    )
    return result, traces


# Quality warnings (booklet/photos.py) after which the model's confidence means little.
POOR_PHOTO = ("photo_blurry", "photo_dark", "photo_small")


def check_poor_photos(records: list[VaccinationRecord], photos: list) -> list[VaccinationRecord]:
    """Every date read from a blurry, very dark or small photo is marked for checking.

    The model is as sure of a blurred date as of a sharp one: on blurry photos (eval 05.12,
    3 runs) 9-10 of 68 dates were wrong at confidence 0.9-0.95 and not highlighted, and whether a
    smudged date got the highlight changed from run to run (Timur's Comirnaty, chat 05.12). The
    photo check is deterministic, so the highlight no longer depends on the model's mood."""
    poor = {p.index for p in photos if any(w.split(":")[0] in POOR_PHOTO for w in p.warnings)}
    out = []
    for r in records:
        if r.page in poor and r.date is not None and "low_confidence_date" not in r.flags:
            r = r.model_copy(update={"flags": [*r.flags, "low_confidence_date"]})
        out.append(r)
    return out


def extract(images: list[bytes], today: date, snapshot_id: str) -> ExtractResult:
    """Never raises for a bad photo or a model outage: those come back as warnings."""
    return extract_with_trace(images, today, snapshot_id)[0]
