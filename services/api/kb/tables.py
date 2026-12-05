"""Tables of the official PDFs, transcribed by the vision model and checked against the page text.

Why: the knowledge base is built from the PDF's text layer. Ruled tables read fine (D02), but in
grids with empty cells the values slide into the wrong columns (D01 Tabelle 1, the schedule) and
two-column tables without rules interleave line by line (D05, conditions by age group). The
vision model sees the page as a person does and writes each table as rows of (column, value).

Checked, never trusted: every row label and cell value must occur in the page's own text layer
(case, spaces and hyphens ignored); cells that do not are dropped and listed in the file, so a
cell the model invented never reaches an answer. Marks the PDF draws as graphics (check marks)
are kept as they are. The result is stored per document in kb/tables/<doc>.json with the PDF's
hash, so a new PDF version needs a new transcription. Ingest turns each table row into a chunk of
its own source (D01T, D01T-FR, D01T-IT, D05T: "... - Tabellen (transkribiert)").

    python -m kb.tables              # transcribe the pages in PAGES (Nebius key needed)
    python -m kb.tables --doc D05    # one document
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DIR = Path(__file__).resolve().parent / "tables"
RENDER_DPI = 150
MAX_SIDE = 2200
MAX_TOKENS = 8000
GRAPHIC_MARKS = {"✓", "✔", "×", "x", "X", "•", "–", "—", "-", "+", "(✓)"}

# Pages whose tables the text layer garbles (found with pdfplumber: grids with >30% empty cells,
# or two columns without rules). The FR and IT editions of D01 share D01's page numbers.
_D01_PAGES = [6, 21, 33, 34, 35, 37, 39]
PAGES: dict[str, tuple[str, list[int]]] = {
    "D01": ("D01", _D01_PAGES),
    "D01-FR": ("D01-FR", _D01_PAGES),
    "D01-IT": ("D01-IT", _D01_PAGES),
    "D05": ("D05", [7, 8, 9, 10, 11]),
}

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["tables"],
    "properties": {
        "tables": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["title", "rows"],
                "properties": {
                    "title": {"type": "string"},
                    "rows": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["label", "cells"],
                            "properties": {
                                "label": {"type": "string"},
                                "cells": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "additionalProperties": False,
                                        "required": ["column", "value"],
                                        "properties": {
                                            "column": {"type": "string"},
                                            "value": {"type": "string"},
                                        },
                                    },
                                },
                            },
                        },
                    },
                },
            },
        }
    },
}

PROMPT = (
    "This is one page of an official Swiss vaccination document. Transcribe every TABLE on it "
    "(ignore running text, headers and footers). Tables may be drawn without lines, e.g. two "
    "columns headed by age groups with rows of disease groups, or may continue from the "
    "previous page without a caption. Return JSON only.\n"
    "- title: the table's caption as printed (e.g. 'Tabelle 1: Synopsis ...'), or the heading "
    "above it.\n"
    "- One entry in rows per table row; label = the row's first cell (e.g. the vaccine or the "
    "disease group). If a row group has a heading row, put the heading in front of the label "
    "('Kardio-vaskuläre Erkrankungen › ...') only if the label alone is ambiguous.\n"
    "- cells: for every NON-EMPTY cell of the row, column = the column header as printed "
    "(combine multi-level headers, e.g. 'Jahre 25'), value = the cell text EXACTLY as printed, "
    "same language and spelling, footnote numbers kept (e.g. 'dTpa 13) 14)'). A cell spanning "
    "several columns: one entry per column it covers. Check marks as '✓'.\n"
    "- Never guess, translate, summarise or add text that is not printed in the table."
)


def _norm(text: str) -> str:
    return re.sub(r"[\s\-­‐-—]+", "", text).lower()


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.lower()))


def _found(value: str, page_norm: str, page_words: set[str]) -> str | None:
    """'verbatim' if the text occurs as is; 'words' if every word and number of it occurs on the
    page (a cell spread over several lines interleaves with its neighbours in the text layer);
    None if the page lacks any of them: then the model wrote something that is not printed."""
    if _norm(value) in page_norm:
        return "verbatim"
    words = _words(value)
    return "words" if words and words <= page_words else None


_render_lock = threading.Lock()


def render(pdf_path: Path, page: int) -> tuple[str, str]:
    """(JPEG data URL of the page, the page's text layer). pdfium is not thread-safe: one at a
    time; the model calls run in parallel."""
    import pdfplumber

    with _render_lock, pdfplumber.open(pdf_path) as pdf:
        p = pdf.pages[page - 1]
        img = p.to_image(resolution=RENDER_DPI).original.convert("RGB")
        text = p.extract_text() or ""
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode(), text


def check(tables: list[dict], page_text: str) -> tuple[list[dict], list[str], float]:
    """Keep what the page's text layer contains; (tables, dropped cells, share kept)."""
    page_norm, page_words = _norm(page_text), _words(page_text)
    kept, dropped, total, ok = [], [], 0, 0
    for table in tables:
        rows = []
        for row in table.get("rows") or []:
            label = str(row.get("label") or "").strip()
            cells = []
            for cell in row.get("cells") or []:
                value = str(cell.get("value") or "").strip()
                column = str(cell.get("column") or "").strip()
                if not value:
                    continue
                total += 1
                how = "mark" if value in GRAPHIC_MARKS else _found(value, page_norm, page_words)
                if how:
                    ok += 1
                    cells.append({"column": column, "value": value, "check": how})
                else:
                    dropped.append(f"{label} / {column}: {value}")
            parts = [x.strip() for x in label.split("›") if x.strip()]
            if cells and parts and all(_found(x, page_norm, page_words) for x in parts):
                rows.append({"label": label, "cells": cells})
            elif cells:
                dropped.append(f"row label not on the page: {label}")
        if rows:
            kept.append({"title": str(table.get("title") or "").strip(), "rows": rows})
    return kept, dropped, (ok / total if total else 0.0)


def transcribe_page(pdf_path: Path, page: int, previous_columns: list[str]) -> dict:
    from llm import client

    url, text = render(pdf_path, page)
    prompt = PROMPT
    if previous_columns:  # a table continued from the previous page has no header row here
        prompt += (
            "\n- If a table on this page continues the table of the previous page, its columns "
            "are, from left to right: " + " | ".join(previous_columns) + ". Use these names."
        )
    messages = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": url}},
            ],
        }
    ]
    t0 = time.perf_counter()
    result = client.chat_json("table", messages, SCHEMA, max_tokens=MAX_TOKENS)
    tables, dropped, share = check(result.data.get("tables") or [], text)
    return {
        "page": page,
        "model": result.model,
        "seconds": round(time.perf_counter() - t0, 1),
        "verified_share": round(share, 3),
        "tables": tables,
        "dropped": dropped,
    }


def _columns(page_result: dict) -> list[str]:
    """Column names of the last table of a page, in order of first use."""
    if not page_result["tables"]:
        return []
    names: list[str] = []
    for row in page_result["tables"][-1]["rows"]:
        for cell in row["cells"]:
            if cell["column"] not in names:
                names.append(cell["column"])
    return names


def transcribe(source_id: str) -> Path:
    """Pages in order (a continued table needs the previous page's columns)."""
    from kb.ingest import DOCS_DIR, DOCUMENTS

    doc_id, pages = PAGES[source_id]
    pdf_path = DOCS_DIR / DOCUMENTS[doc_id].file
    results: list[dict] = []
    for n in pages:
        follows = results and results[-1]["page"] == n - 1
        results.append(transcribe_page(pdf_path, n, _columns(results[-1]) if follows else []))
    out = {
        "doc": doc_id,
        "file": pdf_path.name,
        "pdf_sha256": hashlib.sha256(pdf_path.read_bytes()).hexdigest(),
        "checked": "cells against the page text layer (automatic); human review: pending",
        "pages": results,
    }
    DIR.mkdir(exist_ok=True)
    target = DIR / f"{doc_id}.json"
    target.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return target


def load(doc_id: str, pdf_sha256: str) -> list[tuple[int, str, str]]:
    """(page, title, row text) for every transcribed row of this exact PDF; [] if none."""
    path = DIR / f"{doc_id}.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("pdf_sha256") != pdf_sha256:
        return []  # transcribed from another version of the PDF
    rows = []
    for page in data["pages"]:
        for table in page["tables"]:
            for row in table["rows"]:
                cells = "; ".join(f"{c['column']}: {c['value']}" for c in row["cells"])
                rows.append((page["page"], table["title"], f"{row['label']} — {cells}"))
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--doc", action="append", choices=sorted(PAGES))
    args = parser.parse_args(argv)
    ids = args.doc or sorted(PAGES)
    with ThreadPoolExecutor(max_workers=len(ids)) as pool:
        paths = list(pool.map(transcribe, ids))
    for source_id, path in zip(ids, paths, strict=True):
        data = json.loads(path.read_text(encoding="utf-8"))
        for page in data["pages"]:
            rows = sum(len(t["rows"]) for t in page["tables"])
            print(
                f"{source_id} p{page['page']}: {len(page['tables'])} tables, {rows} rows,"
                f" verified {page['verified_share']:.0%}, dropped {len(page['dropped'])},"
                f" {page['model'].split('/')[-1]} {page['seconds']} s"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
