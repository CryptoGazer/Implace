"""PDF -> clean text lines that keep their font size and weight (headings are found by font).

Cleaning, so that quotes are verbatim and search sees the words the documents use:
- rotated margin text (D01 "Richtlinien und Empfehlungen") and tiny print are dropped;
- two-column pages (D01) are read column by column, inside the margins (page numbers sit there);
- tables with two or more columns become one line per row, cells joined by " | ": read as
  plain lines, D02's "Impfindikationen | Impfschemata" rows interleave and no quote survives;
  one-column boxes (D01's grey recommendation boxes) are read as ordinary text;
- running headers and footers are dropped: a line at the edge of a page that repeats on many
  pages once digits are masked ("Seite 3 von 7", "3/21", the RSV bulletin's browser line);
- lines that are only a page number are dropped;
- per-document patterns drop what text extraction cannot represent (D04 table rows: its check
  marks are graphics, so "GR 16 * * *" would read as the opposite of the table).
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

MIN_SIZE = 6.0  # smaller print is margin decoration, not content
EDGE = 2  # running headers and footers: the first or last 2 lines of a page (D01: 2-line header)
BOLD_FONT = re.compile(r"bold|semibold|black|heavy", re.IGNORECASE)
PAGE_NUMBER = re.compile(r"^(\d{1,3}|\d{1,3}\s*/\s*\d{1,3}|seite \d+ von \d+)$", re.IGNORECASE)
BULLET = re.compile(r"^[•▪◦●■\-–]\s")
# Words after a line-end hyphen that mean the hyphen is real: "Basis- und ergänzende Impfungen",
# "pré- et post-exposition", "pre- e post-esposizione".
KEEP_HYPHEN_BEFORE = {
    "und", "oder", "bzw.", "bzw", "sowie", "resp.", "bis", "als", "wie", "u.",  # de
    "et", "ou",  # fr
    "e", "o", "ed", "od",  # it
}  # fmt: skip


@dataclass(frozen=True)
class Line:
    page: int  # 1-based
    text: str
    size: float  # dominant font size of the line
    bold: float  # share of bold characters, 0..1
    table: bool = False  # a table row ("cell | cell"), never a heading


@dataclass(frozen=True)
class Layout:
    columns: int = 1  # 2 = read the left column, then the right one
    margin: float = 0.0  # points cut off left and right (page numbers live there in D01)
    drop: tuple[str, ...] = ()  # regexes of lines to drop


def join_lines(lines: list[str]) -> str:
    """Lines -> text: hyphenation joined ("mög-" + "lich"), bullets on their own line."""
    out = ""
    for text in lines:
        text = text.strip()
        if not text:
            continue
        if not out:
            out = text
        elif BULLET.match(text):
            out += "\n" + text
        elif re.search(r"\w-$", out) and text[:1].islower():
            first = text.split(" ", 1)[0]
            out = out + " " + text if first in KEEP_HYPHEN_BEFORE else out[:-1] + text
        elif re.search(r"\w-$", out):
            out += text  # "Hepatitis-B-" + "Impfung"
        else:
            out += " " + text
    return out


def _style(chars: list[dict]) -> tuple[float, float]:
    chars = [c for c in chars if c.get("text", "").strip()]
    if not chars:
        return 0.0, 0.0
    size = Counter(round(float(c["size"]), 1) for c in chars).most_common(1)[0][0]
    bold = sum(bool(BOLD_FONT.search(c.get("fontname", ""))) for c in chars) / len(chars)
    return size, round(bold, 2)


def _table_rows(table) -> list[str]:  # noqa: ANN001 (pdfplumber Table)
    rows = []
    for row in table.extract():
        cells = [join_lines((c or "").split("\n")) for c in row]
        cells = [c for c in cells if c]
        if cells:
            rows.append(" | ".join(cells))
    return rows


def read_pdf(path: Path, layout: Layout = Layout()) -> list[list[Line]]:
    """Raw lines per page, in reading order. Needs pdfplumber (dev group: used by ingest only)."""
    import pdfplumber

    pages: list[list[Line]] = []
    with pdfplumber.open(path) as pdf:
        for number, page in enumerate(pdf.pages, 1):
            page = page.filter(
                lambda o: (
                    o.get("object_type") != "char"
                    or (o.get("upright", True) and float(o.get("size", 0)) >= MIN_SIZE)
                )
            )
            w, h = float(page.width), float(page.height)
            tables = [
                t
                for t in page.find_tables()
                if t.bbox[1] >= 0 and t.bbox[3] <= h and any(r.count("|") for r in _table_rows(t))
            ]
            boxes = [t.bbox for t in tables]

            def outside(o: dict, boxes: list = boxes) -> bool:
                if o.get("object_type") != "char":
                    return True
                return not any(
                    x0 - 1 <= o["x0"]
                    and o["x1"] <= x1 + 1
                    and top - 1 <= o["top"]
                    and o["bottom"] <= bottom + 1
                    for x0, top, x1, bottom in boxes
                )

            text_page = page.filter(outside) if boxes else page
            # A table across the page (D01 p6, Tabelle 1) means the page is not in two columns.
            ncols = 1 if any(x1 - x0 > 0.6 * w for x0, _, x1, _ in boxes) else layout.columns
            left, right = layout.margin, w - layout.margin
            step = (right - left) / ncols
            columns: list[list[tuple[float, Line]]] = [[] for _ in range(ncols)]
            for col in range(ncols):
                box = (left + col * step, 0, left + (col + 1) * step, h)
                for raw in text_page.crop(box).extract_text_lines(return_chars=True):
                    size, bold = _style(raw.get("chars", []))
                    text = re.sub(r"\s+", " ", raw.get("text", "")).strip()
                    if text and size:
                        columns[col].append((raw["top"], Line(number, text, size, bold)))
            for t in tables:
                center = (t.bbox[0] + t.bbox[2]) / 2
                col = min(ncols - 1, max(0, int((center - left) // step)))
                size, _ = _style(page.crop(t.bbox).chars)
                for i, row in enumerate(_table_rows(t)):
                    line = Line(number, row, size, 0.0, table=True)
                    columns[col].append((t.bbox[1] + i * 0.001, line))
            pages.append([line for col in columns for _, line in sorted(col, key=lambda x: x[0])])
    return pages


def _mask(text: str) -> str:
    return re.sub(r"\d+", "#", text.lower()).strip()


def _edges(lines: list[Line]) -> list[Line]:
    return lines[:EDGE] + lines[-EDGE:]


def boilerplate(pages: list[list[Line]], share: float = 0.4) -> set[str]:
    """Masked edge lines that occur on at least `share` of the pages (and on 3 or more).

    Only page edges count: repeated lines inside the page are structure, e.g. D02 repeats
    "Impfung bei Personen mit erhöhtem Risiko" in every vaccine section.
    """
    if len(pages) < 3:
        return set()
    seen = Counter(key for lines in pages for key in {_mask(line.text) for line in _edges(lines)})
    need = max(3, share * len(pages))
    return {key for key, n in seen.items() if n >= need}


def clean(pages: list[list[Line]], layout: Layout = Layout()) -> list[list[Line]]:
    repeated = boilerplate(pages)
    drop = [re.compile(p) for p in layout.drop]
    out = []
    for lines in pages:
        n = len(lines)
        out.append(
            [
                line
                for i, line in enumerate(lines)
                if not ((i < EDGE or i >= n - EDGE) and _mask(line.text) in repeated)
                and not PAGE_NUMBER.match(line.text)
                and not any(p.search(line.text) for p in drop)
            ]
        )
    return out
