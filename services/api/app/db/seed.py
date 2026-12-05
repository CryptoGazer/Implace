"""Seed the source registry from 04_Sources_metadata.xlsx and create the empty snapshot snap-0000.

Run: `uv run python -m app.db.seed` (after migrate).
"""

import sys
from dataclasses import dataclass
from pathlib import Path

import openpyxl
import psycopg

from app.settings import get_settings

EMPTY_SNAPSHOT_ID = "snap-0000"
SOURCES_XLSX = Path(__file__).resolve().parents[4] / "data" / "04_Sources_metadata.xlsx"

# Kind and authority rank per source (PLAN 5A hierarchy: 1 federal, 2 cantonal text,
# 3 pharmaSuisse, 4 product/patient information, 5 international signals).
# Booklets (B*) are fictional patient data, not knowledge: they are not seeded.
SOURCE_CLASS: dict[str, tuple[str, int]] = {
    "D01": ("federal_guideline", 1),
    "D02": ("federal_law", 1),
    "D03": ("federal_law", 1),
    "D04": ("association", 3),
    "D05": ("federal_guideline", 1),
    "T01": ("cantonal", 2),
    "L01": ("patient_info", 4),
    "L02": ("product_info", 4),
    "L03": ("federal_guideline", 1),
    "L04": ("federal_law", 1),
}


@dataclass(frozen=True)
class SourceSeed:
    id: str
    title: str
    publisher: str | None
    kind: str
    authority_rank: int
    url: str | None
    lang: str | None
    version_label: str | None


def load_sources(xlsx: Path) -> list[SourceSeed]:
    sheet = openpyxl.load_workbook(xlsx, read_only=True).active
    rows = list(sheet.iter_rows(values_only=True))
    header = [str(h) for h in rows[0]]
    col = {name: header.index(name) for name in header}
    seeds = []
    for row in rows[1:]:
        source_id = row[col["ID"]]
        if source_id not in SOURCE_CLASS:
            continue
        kind, rank = SOURCE_CLASS[source_id]
        url = row[col["Source URL"]]
        seeds.append(
            SourceSeed(
                id=source_id,
                title=row[col["Title"]],
                publisher=row[col["Publisher / author"]],
                kind=kind,
                authority_rank=rank,
                url=url if url and str(url).startswith("http") else None,
                lang=row[col["Language"]],
                version_label=row[col["Date / version"]],
            )
        )
    return seeds


def seed(conn: psycopg.Connection, sources: list[SourceSeed]) -> None:
    """Upsert sources and make sure an active snapshot #0 exists. Idempotent."""
    with conn.transaction():
        for s in sources:
            conn.execute(
                "INSERT INTO sources (id, title, publisher, kind, authority_rank, url, lang,"
                " version_label, check_every) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, '1 day')"
                " ON CONFLICT (id) DO UPDATE SET title = EXCLUDED.title,"
                " publisher = EXCLUDED.publisher, kind = EXCLUDED.kind,"
                " authority_rank = EXCLUDED.authority_rank, url = EXCLUDED.url,"
                " lang = EXCLUDED.lang, version_label = EXCLUDED.version_label",
                [
                    s.id,
                    s.title,
                    s.publisher,
                    s.kind,
                    s.authority_rank,
                    s.url,
                    s.lang,
                    s.version_label,
                ],
            )
        conn.execute(
            "INSERT INTO knowledge_snapshots (id, note, active)"
            " SELECT %s, 'empty snapshot (seed)', NOT EXISTS"
            " (SELECT 1 FROM knowledge_snapshots WHERE active)"
            " ON CONFLICT (id) DO NOTHING",
            [EMPTY_SNAPSHOT_ID],
        )


def main() -> int:
    url = get_settings().database_url
    if not url:
        print("DATABASE_URL is not set (root .env)", file=sys.stderr)
        return 1
    sources = load_sources(SOURCES_XLSX)
    with psycopg.connect(url, autocommit=True) as conn:
        seed(conn, sources)
    print(f"seeded {len(sources)} sources, snapshot {EMPTY_SNAPSHOT_ID}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
