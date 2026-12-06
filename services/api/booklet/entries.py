"""Vision-model rows -> VaccinationRecord, by code: dates, vaccines, evidence, sanity checks.

The model copies what is written (d_raw, prod, sec, note) and proposes a date (d). Code decides:
- The date comes from the raw text whenever code can parse it, precision included: '1977' is a
  year, '?.06.2013' a month (a day the model filled in for '?' is dropped). The model's `d` is
  used only when the raw text cannot be parsed; a disagreement lowers the confidence.
- Two-digit years take the century that puts the date after the birth and not after today.
- The vaccines come from the product name through llm/glossary.py (brands included), else from
  the page's section heading. A product on the wrong page (COVID on the flu page) keeps its own
  vaccine and gets `section_mismatch`. Vaccines outside our list stay as records with no
  antigens and `not_tracked`, so the pharmacist still sees them.
- 'lt. Pat.' and 'recopié' set the evidence; what that means for a decision is the engine's call.
- A date in the future, before the birth, or equal to the sticker's EXP lowers the confidence.
Any flag makes the UI ask the pharmacist to check the row (apps/web context-panel.tsx).
"""

from __future__ import annotations

import calendar
import difflib
import re
from dataclasses import dataclass, field
from datetime import date
from functools import cache

from contracts.booklet import BookletEntryDraft
from contracts.enums import DatePrecision, Evidence, VaccineId
from contracts.products import eligible_antigens
from contracts.records import VaccinationRecord
from llm import glossary
from llm.glossary import fold

# Confidence caps. The UI marks rows below 0.85 for checking; these sit well under it.
LOW = 0.6  # date unsure (illegible part, model and raw text disagree)
SUSPECT = 0.3  # date implausible (future, before birth, the sticker's EXP)

_MONTHS = {
    **dict.fromkeys(
        ["jan", "januar", "janner", "janvier", "janv", "gennaio", "gen", "january", "schaner"], 1
    ),
    **dict.fromkeys(
        ["feb", "februar", "fevrier", "fevr", "fev", "febbraio", "february", "favrer"], 2
    ),
    **dict.fromkeys(["mar", "marz", "maerz", "mars", "marzo", "march"], 3),
    **dict.fromkeys(["apr", "april", "avril", "avr", "aprile", "avrigl"], 4),
    **dict.fromkeys(["mai", "may", "maggio", "mag", "matg"], 5),
    **dict.fromkeys(["jun", "juni", "juin", "giugno", "giu", "june", "zercladur"], 6),
    **dict.fromkeys(["jul", "juli", "juillet", "juil", "luglio", "lug", "july", "fanadur"], 7),
    **dict.fromkeys(["aug", "august", "aout", "agosto", "ago", "avust"], 8),
    **dict.fromkeys(
        ["sep", "sept", "september", "septembre", "settembre", "set", "sett", "settember"], 9
    ),
    **dict.fromkeys(["okt", "oct", "oktober", "octobre", "ottobre", "ott", "october"], 10),
    **dict.fromkeys(["nov", "november", "novembre"], 11),
    **dict.fromkeys(["dez", "dec", "dezember", "decembre", "dicembre", "dic", "december"], 12),
}
_YMD = re.compile(r"(?<!\d)((?:19|20)\d\d)-(\d{1,2})-(\d{1,2})(?!\d)")
_DMY = re.compile(
    r"(?<!\d)(\?+|\d{1,2})\s*[./\-\s]\s*(\?+|\d{1,2})\s*[./\-\s]\s*(\d{4}|\d{2})(?!\d)"
)
_MY = re.compile(r"(?<!\d)(\d{1,2})\s*[./\-]\s*((?:19|20)\d\d)(?!\d)")
_NAMED = re.compile(r"(?:(?<!\d)(\d{1,2})\s*\.?\s+)?([a-z]{3,9})\.?\s+(\d{4}|\d{2})(?!\d)")
_YEAR = re.compile(r"(?<!\d)((?:19|20)\d\d)(?!\d)")
_ISO = re.compile(r"((?:19|20)\d\d)(?:-(\d{1,2})(?:-(\d{1,2}))?)?")
_EXP = re.compile(
    r"(?:exp|verw|verfall|ablauf|scad|use\s*by)\w*\.?\s*:?\s*(\d{1,2})\s*[./-]\s*(\d{4}|\d{2})"
)
_SELF = re.compile(
    r"\b(?:lt|laut|gem(?:a|ae)ss)\.?\s*pat|\bselon\s+(?:le\s+|la\s+)?pat|\bd\s*apres\s+(?:le\s+|la\s+)?pat"
    r"|\bsecondo\s+(?:il\s+|la\s+)?paz|\b(?:riferit|dichiarat)\w*\s+(?:dal|dalla)\s+paz|\ba\s+detta\s+del"
    r"|\bacc(?:ording|\.)?\s*to\s+(?:the\s+)?pat|\bper\s+(?:the\s+)?patient|\bpatient\s+(?:says|said|states|reports?)"
    r"|\banamnes|\bpatient\s+report|\bself\W?report|\bm(?:u|ue)ndlich"
)
_COPY = re.compile(
    r"\b(?:recopi|retranscri|(?:u|ue)bertrag|abgeschrieben|nachgetragen|trascritt|ricopiat"
    r"|copied|transcribed)"
)
# Old Swiss handwriting "Di-Te(-Per) Anatoxal": too ambiguous for questions ("di te" is Italian).
_DITE = re.compile(r"\bdi\s*te\b|\bdite")
# What may stand next to an out-of-list vaccine without naming another one: 'Polio Sabin oral'
# is polio alone, 'QuTe Pen Polio' (a misread 'DiTePer Polio') is a combination of the page.
_FILLER = frozenset(
    "oral orale sabin salk inaktiviert inactive vaccin vaccine vaccino impfung impfstoff vakzin "
    "dose dosis dosi lot exp charge".split()
)
_TETANUS = re.compile(r"tetan|starrkrampf")
_DIPHTHERIA = re.compile(
    r"diph|dipht|difter|\btd|\bdt|dtp|dtap|tdap|boostrix|revaxis|adacel|repevax|infanrix|tetravac"
    r"|pentavac|hexyon|vaxelis|pediacel|ditanrix|\bdi\s*te|dite"
)


@dataclass(frozen=True)
class Parsed:
    date: date
    precision: DatePrecision
    flags: tuple[str, ...] = ()


def _century(yy: int, birth: date | None, today: date) -> int:
    year = 2000 + yy if 2000 + yy <= today.year else 1900 + yy
    if birth and year < birth.year and year + 100 <= today.year:
        year += 100
    return year


def _day(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def parse_date(raw: str | None, birth: date | None, today: date) -> Parsed | None:
    """The date in the raw booklet text, or None. Day, month or year precision."""
    text = fold(raw or "").strip()
    if not text:
        return None
    if m := _YMD.search(text):
        d = _day(int(m[1]), int(m[2]), int(m[3]))
        return Parsed(d, DatePrecision.DAY) if d else None
    if m := _DMY.search(text):
        day, month, year = m.groups()
        y = int(year) if len(year) == 4 else _century(int(year), birth, today)
        if "?" in month:
            return Parsed(date(y, 1, 1), DatePrecision.YEAR, ("illegible_date",))
        if not 1 <= int(month) <= 12:
            return None
        if "?" in day:
            return Parsed(date(y, int(month), 1), DatePrecision.MONTH, ("illegible_date",))
        d = _day(y, int(month), int(day))
        return Parsed(d, DatePrecision.DAY) if d else None
    if (m := _MY.search(text)) and 1 <= int(m[1]) <= 12:
        return Parsed(date(int(m[2]), int(m[1]), 1), DatePrecision.MONTH, ("month_only",))
    for m in _NAMED.finditer(text):
        month = _MONTHS.get(m[2]) or _MONTHS.get(m[2][:3])
        if not month:
            continue
        y = int(m[3]) if len(m[3]) == 4 else _century(int(m[3]), birth, today)
        if m[1]:
            d = _day(y, month, int(m[1]))
            return Parsed(d, DatePrecision.DAY) if d else None
        return Parsed(date(y, month, 1), DatePrecision.MONTH, ("month_only",))
    if m := _YEAR.search(text):
        return Parsed(date(int(m[1]), 1, 1), DatePrecision.YEAR, ("year_only",))
    return None


def parse_iso(value: str | None) -> Parsed | None:
    """The model's normalized date: YYYY-MM-DD, YYYY-MM or YYYY."""
    m = _ISO.fullmatch((value or "").strip())
    if not m:
        return None
    y, mo, d = int(m[1]), m[2], m[3]
    if d:
        day = _day(y, int(mo), int(d))
        return Parsed(day, DatePrecision.DAY) if day else None
    if mo:
        return Parsed(date(y, int(mo), 1), DatePrecision.MONTH) if 1 <= int(mo) <= 12 else None
    return Parsed(date(y, 1, 1), DatePrecision.YEAR)


def _agree(code: Parsed, model: Parsed) -> bool:
    if code.date.year != model.date.year:
        return False
    if code.precision == DatePrecision.YEAR:
        return True
    if code.date.month != model.date.month:
        return False
    return code.precision == DatePrecision.MONTH or code.date == model.date


def date_range(p: Parsed) -> tuple[date, date]:
    """Earliest and latest possible day."""
    if p.precision == DatePrecision.YEAR:
        return date(p.date.year, 1, 1), date(p.date.year, 12, 31)
    if p.precision == DatePrecision.MONTH:
        last = calendar.monthrange(p.date.year, p.date.month)[1]
        return p.date.replace(day=1), p.date.replace(day=last)
    return p.date, p.date


def evidence_of(text: str) -> tuple[Evidence, list[str]]:
    t = fold(text)
    if _SELF.search(t):
        return Evidence.SELF_REPORTED, ["self_reported"]
    if _COPY.search(t):
        return Evidence.TRANSCRIBED, ["transcribed"]
    return Evidence.DOCUMENTED, []


def _combination(product: str, found: glossary.Found, section: str | None) -> bool:
    """Out-of-list vaccines (polio, Hib) that the page heading names too, next to words we cannot
    read: most likely a combination vaccine of the page, not that vaccine alone."""
    if not set(found.other_keys) <= set(glossary.find(section or "", "*").other_keys):
        return False
    rest = fold(product)
    for name in found.others:
        rest = rest.replace(fold(name), " ")
    words = re.findall(r"[a-z]{3,}", rest)
    return any(w not in _FILLER and not glossary.find(w, "*").others for w in words)


@cache
def _vocabulary() -> dict[str, tuple[str, str]]:
    """Single words of the glossary (6+ letters) -> (kind, value), for misread product names."""
    words: dict[str, tuple[str, str]] = {}
    for kind, table in (("vaccine", glossary.VACCINE_TERMS), ("other", glossary.OTHER_TERMS)):
        for value, spec in table.items():
            for raw in spec.split(","):
                term = fold(raw.strip().rpartition(":")[2].rstrip("*"))
                if " " not in term and len(term) >= 6 and term.isalpha():
                    words.setdefault(term, (kind, value))
    return words


def _fuzzy(product: str) -> tuple[str, str] | None:
    """A product word one or two letters off a glossary word ('Boostrlx', 'Engerlx')."""
    vocabulary = _vocabulary()
    for word in re.findall(r"[a-z]{6,}", fold(product)):
        close = difflib.get_close_matches(word, vocabulary, n=1, cutoff=0.84)
        if close:
            return vocabulary[close[0]]
    return None


def antigens_of(product: str | None, section: str | None) -> tuple[list[VaccineId], list[str]]:
    """Vaccines of one row: the product decides, the page's section heading fills in."""
    found = glossary.find(product or "", "*")
    vaccines = list(found.vaccines)
    if not vaccines and _DITE.search(fold(product or "")):
        vaccines = [VaccineId.DTP]
    page = glossary.find(section or "", "*").vaccines
    flags: list[str] = []
    if vaccines:
        if page and not set(vaccines) & set(page):
            flags.append("section_mismatch")
    elif found.others and page and _combination(product or "", found, section):
        vaccines = list(page)  # 'QuTe Pen Polio' on the diphtheria-tetanus-pertussis-polio page
        flags.append("unknown_product")
    elif found.others:
        flags.append("not_tracked")
    elif hit := _fuzzy(product or ""):
        kind, value = hit
        if kind == "other":
            flags += ["fuzzy_product", "not_tracked"]
        else:
            vaccines = [VaccineId(v) for v in value.split("+")]
            flags.append("fuzzy_product")
            if page and not set(vaccines) & set(page):
                flags.append("section_mismatch")
    else:
        vaccines = list(page)  # unreadable or unknown product: the page says what it is for
        flags.append("unknown_product")
    folded = fold(product or "")
    if vaccines == [VaccineId.DTP] and _TETANUS.search(folded) and not _DIPHTHERIA.search(folded):
        flags.append("tetanus_only")
    credited = eligible_antigens(product, vaccines)
    if credited != vaccines:
        flags.append("not_tracked")
    return credited, flags


@dataclass
class RowDate:
    date: date | None
    precision: DatePrecision
    confidence: float
    flags: list[str] = field(default_factory=list)


def resolve_date(e: BookletEntryDraft, birth: date | None, today: date) -> RowDate:
    """The row's date from its raw text (code) and the model's `d`, plus sanity checks."""
    conf = e.conf
    code, model = parse_date(e.d_raw, birth, today), parse_iso(e.d)
    if code:
        best, flags = code, list(code.flags)
        if model and not _agree(code, model):
            flags.append("low_confidence_date")
            conf = min(conf, LOW)
        if "illegible_date" in flags:
            conf = min(conf, LOW)
    elif model:
        best, flags = model, ["low_confidence_date"]
        conf = min(conf, LOW)
    else:
        return RowDate(None, DatePrecision.DAY, min(conf, SUSPECT), ["illegible_date"])

    first, last = date_range(best)
    if first > today:
        flags.append("future_date")
    if birth and last < birth:
        flags.append("before_birth")
    if best.precision != DatePrecision.YEAR:
        text = fold(" ".join(x or "" for x in (e.prod, e.lot, e.note, e.d_raw)))
        exp = {(_century(int(y), None, today) if len(y) == 2 else int(y), int(mo))
               for mo, y in _EXP.findall(text)}  # fmt: skip
        if (best.date.year, best.date.month) in exp:
            flags.append("exp_as_date")
    if {"future_date", "before_birth", "exp_as_date"} & set(flags):
        conf = min(conf, SUSPECT)
    if conf < LOW and "low_confidence_date" not in flags:
        flags.append("low_confidence_date")
    return RowDate(best.date, best.precision, conf, flags)


def to_record(
    e: BookletEntryDraft, page: int, n: int, birth: date | None, today: date
) -> VaccinationRecord:
    """One model row -> one record for the pharmacist to confirm."""
    when = resolve_date(e, birth, today)
    antigens, vaccine_flags = antigens_of(e.prod, e.sec)
    evidence, evidence_flags = evidence_of(" ".join(x or "" for x in (e.note, e.prod, e.d_raw)))
    flags = list(dict.fromkeys(when.flags + vaccine_flags + evidence_flags))
    return VaccinationRecord(
        id=f"p{page}-{n}",
        antigens=antigens,
        product_raw=_clean(e.prod),
        lot=_clean(e.lot),
        date_raw=_clean(e.d_raw),
        date=when.date,
        date_precision=when.precision,
        source="label" if e.src == "label" else "handwritten",
        evidence=evidence,
        confidence=round(when.confidence, 2),
        section_raw=_clean(e.sec),
        note_raw=_clean(e.note),
        page=page,
        flags=flags,
    )


def _clean(value: str | None) -> str | None:
    value = (value or "").strip()
    return value if value and value.lower() not in {"null", "none", "-", "n/a"} else None


def dedupe(records: list[VaccinationRecord]) -> tuple[list[VaccinationRecord], int]:
    """The same dose read twice (one page photographed twice, or a row repeated) counts once."""
    best: dict[tuple, VaccinationRecord] = {}
    partial_counts: dict[tuple, int] = {}
    order: list[tuple] = []
    for r in records:
        if r.date is None:
            key: tuple = ("undated", r.id)
        else:
            what = tuple(sorted(r.antigens)) or (fold(r.product_raw or ""),)
            key = (what, r.date, r.date_precision)
            if r.date_precision != DatePrecision.DAY:
                page_key = (r.page, key, r.lot, fold(r.product_raw or ""))
                partial_counts[page_key] = partial_counts.get(page_key, 0) + 1
                key = (*key, r.lot, page_key[-1], partial_counts[page_key])
        if key not in best:
            order.append(key)
            best[key] = r
        elif r.confidence > best[key].confidence:
            best[key] = r
    return [best[k] for k in order], len(records) - len(order)


def birth_of(raws: list[str | None], today: date) -> tuple[date | None, str | None, list[str]]:
    """Birth date from the personal-data page(s): (date, raw text, warnings).

    A date from today on is dropped: the prompt gives today's date (for two-digit years), and the
    model has copied it as the birth date of a page that shows none (eval, booklet B3).
    """
    texts, days = [], set()
    for text in dict.fromkeys(r.strip() for r in raws if r and r.strip()):
        p = parse_date(text, None, today)
        if p and p.date >= today:
            continue
        texts.append(text)
        if p and p.precision == DatePrecision.DAY:
            days.add(p.date)
    if not texts:
        return None, None, []
    raw = " / ".join(texts)
    if len(days) == 1:
        return days.pop(), raw, []
    return None, raw, ["birth_date_conflict" if days else "birth_date_unclear"]
