"""Doses named in the question ("hat am 15.11.2024 die erste Shingrix-Dosis erhalten", "letzte dT
am 18.10.2021") join the booklet as what the person reports (Timur's runs 05.12, bug 20).

The typed-booklet reader (seams.extract_booklet_text) reads the question like a typed line. Only
dated doses count, marked self_reported: the engine plans from them but they document nothing,
so what is due stays with the doctor (D03: unknown status). A question without any date is not
read; one question is read once for all its follow-up answers; a model outage is a 503.
"""

import re
from datetime import date
from functools import lru_cache

from contracts import Evidence, Lang, VaccinationRecord, seams
from contracts.fixtures import MOCK_SNAPSHOT_ID
from engine.dates import record_range

# A year (1950-2099) or a day.month: what a dose's date needs. "69 Jahre" or "heute" is no date.
DATE = re.compile(r"\b(19[5-9]\d|20\d\d)\b|\b\d{1,2}\.\s?\d{1,2}\.")


@lru_cache(maxsize=256)
def read(question: str, lang: Lang, today: date) -> tuple[VaccinationRecord, ...]:
    if not DATE.search(question):
        return ()
    # An outage raises LLMUnavailable (503, "try again"): an answer without the dose the question
    # names would be wrong ("letzte dT 2021" -> "catch-up now"), and lru_cache keeps no failure.
    found = seams.extract_booklet_text(question, lang, today)
    if found.snapshot_id == MOCK_SNAPSHOT_ID:
        return ()  # no key: the B2 fixture is not what the question says
    return tuple(
        r.model_copy(update={"id": f"q{n}", "evidence": Evidence.SELF_REPORTED, "source": "manual"})
        for n, r in enumerate((r for r in found.entries if r.date is not None), start=1)
    )


def _same(a: VaccinationRecord, b: VaccinationRecord) -> bool:
    """One dose told twice: a shared antigen and dates that overlap ("Nov. 2024" or "2024" in the
    question, 15.11.2024 in the booklet). Two doses must never come of one."""
    if a.date is None or b.date is None or not set(a.antigens) & set(b.antigens):
        return False
    (a0, a1), (b0, b1) = record_range(a), record_range(b)
    return a0 <= b1 and b0 <= a1


# A question's dose of a vaccine the records also hold, on another date ("letzte dT 2021", the
# booklet says 2015): the screen shows both and asks which is right, or both (bugs.md task 4).
DIFFERS = "differs_from_records"


def told_doses(
    records: list[VaccinationRecord], question: str, lang: Lang, today: date
) -> list[VaccinationRecord]:
    """The question's doses the records do not already hold. The answer returns them (AskResult
    .told) so that the screen sends them with the next question about the same person (CTX-2):
    "letzte dT am 18.10.2021", then "Und die Grippe?" still knows the dT. A dose of a vaccine the
    records hold on another date is marked DIFFERS: never counted silently from the later one."""
    out = []
    for d in read(question, lang, today):
        if any(_same(d, r) for r in records):
            continue
        if any(r.date is not None and set(r.antigens) & set(d.antigens) for r in records):
            d = d.model_copy(update={"flags": [*d.flags, DIFFERS]})
        out.append(d)
    return out


def with_question_doses(
    records: list[VaccinationRecord], question: str, lang: Lang, today: date
) -> list[VaccinationRecord]:
    """The booklet plus the question's doses it does not already hold."""
    return [*records, *told_doses(records, question, lang, today)]
