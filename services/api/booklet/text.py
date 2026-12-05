"""Booklet entries typed by the pharmacist -> ExtractResult, the same way as a photo.

When a photo cannot be read, the pharmacist types (or pastes) the entries in any form:
"Boostrix 12.03.2019", "Grippe Okt 2024", "FSME-Immun 3x, letzte 2021". The text model fills the
same row schema as the vision model (booklet/reader.py), and the same code in booklet/entries.py
decides dates, vaccines, flags and duplicates, so a typed entry and a photographed one end up as
identical records. Differences: source = "manual", ids t1, t2, ... (photo records are p1-1, ...)
and no page. Nothing is stored.

A count is that many doses ("Shingrix 2 Dosen 2024 lt. Pat.", "FSME 3x, letzte 2021"): the model
keeps one row with the count in its note (it must not invent dates), and code makes it that many
records with the date as typed, after duplicates were merged (Timur's runs 05.12: one record made
the engine call a complete Shingrix series incomplete). A year-only date fits every dose of the
count; a day or month can be one dose's date only, so the copies are marked for checking.
"""

from __future__ import annotations

import re
from datetime import date

from booklet import entries, reader
from contracts.booklet import BookletEntryDraft, ExtractResult
from contracts.enums import DatePrecision, Lang
from contracts.records import VaccinationRecord
from llm.client import chat_json
from llm.glossary import find

MAX_CHARS = 4000  # a whole booklet typed out is ~1500 characters
MAX_TOKENS = 2500

LANG_NAMES = {"de": "German", "fr": "French", "it": "Italian", "rm": "Romansh", "en": "English"}
MAX_COUNT = 6  # "3x", "2 Dosen": counts of a series; a larger number is not a dose count
# "2 Dosen", "3x", "3 ×", "2 doses", "2 dosi", "2 Impfungen"; never "1/2" or a date's digits.
_COUNT = re.compile(
    r"(?<![\d/.,])([2-9])\s*(?:x|×|mal|dosen|dosis|doses|dose|dosi|impfungen|vaccinations|"
    r"vaccins|injections|shots)(?![a-zà-ÿ])",
    re.IGNORECASE,
)


def prompt(today: date, lang: Lang) -> str:
    return (
        "A Swiss pharmacist typed the entries of a patient's vaccination booklet as text "
        f"(mostly {LANG_NAMES.get(lang, 'German')}, any format, maybe one entry per line). "
        "Return JSON only, in the given schema: one entry per vaccine dose that is written. "
        "Copy text exactly as typed; do not interpret medically and do not add doses. "
        "sec: the vaccine or disease the typed line names (e.g. 'Grippe', 'Tetanus'), else ''. "
        "prod: the product or vaccine name as typed, without the date; a disease name counts "
        "('Grippe', 'Tetanus'). src: 'hand'. "
        "d_raw: the date exactly as typed; d: ISO YYYY-MM-DD, YYYY-MM if only month and year, "
        "YYYY if only a year, null if there is no date. Two-digit years: choose the century so "
        f"that the date is not after today ({today.isoformat()}). "
        "If a line gives several doses with one date or a count only ('3x', '3 Dosen'), make "
        "one entry with that text in d_raw and the count in note; never invent dates. "
        "Put marks such as 'lt. Pat.', 'recopié', '1/2', 'Booster' in note. "
        "conf: 0..1 for how clearly the date is given. "
        "birth: the date of birth exactly as typed (e.g. '14.05.1958'), else null."
    )


_DATE_TOKEN = r"(?:(?:\d{1,2}[./]){1,2})?(?:19|20)\d{2}"
_LIST = re.compile(
    rf"(?P<product>[^\d,;]+?)\s+(?:(?P<count>[2-6])\s*(?:x|×|Dosen|doses|dosi)\s*)?"
    rf"(?P<dates>{_DATE_TOKEN}(?:\s*(?:und|et|and|e|,|;)\s*{_DATE_TOKEN})+)"
    r"(?:\s+(?P<note>lt\. Pat\.?))?",
    re.I,
)
_RANGE = re.compile(
    r"(?P<product>[^\d,;]+?)\s+(?P<count>[2-6])\s*[x×]\s*(?P<range>(?:19|20)\d{2}\s*[–-]\s*(?:19|20)\d{2})"
    rf"(?:,?\s*Booster\s+(?P<booster>{_DATE_TOKEN}))?",
    re.I,
)


def explicit_rows(line: str) -> list[BookletEntryDraft]:
    match = _LIST.fullmatch(line) or _RANGE.fullmatch(line)
    if not match or len(find(match["product"], "*").vaccines) != 1:
        return []

    def row(raw, note):
        return BookletEntryDraft(prod=match["product"], d_raw=raw, note=note, conf=1)

    fields = match.groupdict()
    if fields.get("range"):
        rows = [row(None, fields["range"]) for _ in range(int(match["count"]))]
        if fields.get("booster"):
            rows.append(row(fields["booster"], "Booster"))
        return rows
    dates = re.findall(_DATE_TOKEN, match["dates"])
    if match["count"] and int(match["count"]) != len(dates):
        return []
    return [row(raw, fields.get("note")) for raw in dates]


def extract(text: str, lang: Lang, today: date, snapshot_id: str) -> ExtractResult:
    """Raises llm.client.LLMUnavailable if the text model and its fallback both fail."""
    warnings: list[str] = []
    text = text.strip()
    if len(text) > MAX_CHARS:
        text, warnings = text[:MAX_CHARS], ["text_too_long"]
    if not text:
        return ExtractResult(entries=[], warnings=["no_entries"], snapshot_id=snapshot_id)
    explicit, remaining = [], []
    for line in text.splitlines():
        certain = explicit_rows(line.strip())
        if certain:
            explicit.extend(certain)
        else:
            remaining.append(line)
    page = reader.draft({})
    if remaining:
        rest = "\n".join(remaining)
        messages = [{"role": "user", "content": f"{prompt(today, lang)}\n\nTyped entries:\n{rest}"}]
        result = chat_json("booklet_text", messages, reader.SCHEMA, max_tokens=MAX_TOKENS)
        page = reader.draft(result.data)
    # A typed line names its vaccine ("grippe 2025"): with no product that name is the product,
    # so the glossary decides the vaccine instead of flagging an unknown product.
    rows = [
        r if r.prod or not r.sec else r.model_copy(update={"prod": r.sec}) for r in page.entries
    ]
    page = page.model_copy(update={"entries": rows})
    records, birth, birth_raw, more = reader.assemble([(0, page)], today)
    for i, row in enumerate(explicit):
        records.append(entries.to_record(row, 0, i + len(rows) + 1, birth, today))
    records = [
        r.model_copy(update={"id": f"t{n}", "page": None, "source": "manual"})
        for n, r in enumerate(expand_counts(records), start=1)
    ]
    warnings += more
    if not records:
        warnings.append("no_entries")
    return ExtractResult(
        entries=records,
        birth_date=birth,
        birth_date_raw=birth_raw,
        warnings=warnings,
        snapshot_id=snapshot_id,
    )


def typed_count(record: VaccinationRecord) -> int:
    """The number of doses a typed row states ("2 Dosen"), 1 if none."""
    text = " ".join(t for t in (record.note_raw, record.date_raw, record.product_raw) if t)
    m = _COUNT.search(text)
    n = int(m.group(1)) if m else 1
    return n if 1 < n <= MAX_COUNT else 1


def expand_counts(records: list[VaccinationRecord]) -> list[VaccinationRecord]:
    """A dated row with a count -> that many records with the typed date, notes "1/2", "2/2"."""
    out: list[VaccinationRecord] = []
    for r in records:
        n = typed_count(r) if r.date is not None else 1
        if n == 1:
            out.append(r)
            continue
        flags = list(r.flags)
        if r.date_precision != DatePrecision.YEAR and "low_confidence_date" not in flags:
            flags.append("low_confidence_date")  # the typed day is one dose's date only
        for k in range(1, n + 1):
            note = f"{k}/{n}" + (f" · {r.note_raw}" if r.note_raw else "")
            out.append(r.model_copy(update={"note_raw": note, "flags": flags}))
    return out
