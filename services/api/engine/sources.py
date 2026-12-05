"""Text of the official PDFs, used to prove that every rule quote is verbatim.

D01 is set in two columns, so each page is read whole and also column by column; a quote must
appear in one of these readings. Extracted text is cached in services/api/.cache/pdf_text.
"""

from functools import cache
from pathlib import Path

import pdfplumber

from engine.rulebook import normalize

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
CACHE_DIR = Path(__file__).resolve().parents[1] / ".cache" / "pdf_text"


def _extract(pdf_path: Path) -> str:
    parts = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            w, h = page.width, page.height
            parts.append(page.extract_text() or "")
            parts.append(page.crop((0, 0, w / 2, h)).extract_text() or "")
            parts.append(page.crop((w / 2, 0, w, h)).extract_text() or "")
    return "\n\n".join(parts)


@cache
def document_text(doc_id: str, relative_file: str) -> str:
    """Normalized text of a source PDF (see `normalize`)."""
    cached = CACHE_DIR / f"{doc_id}.txt"
    if cached.exists():
        return cached.read_text(encoding="utf-8")
    text = normalize(_extract(DATA_DIR / relative_file))
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cached.write_text(text, encoding="utf-8")
    return text
