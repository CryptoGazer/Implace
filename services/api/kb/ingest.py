"""`make ingest`: official PDFs -> document_versions -> chunks with full text and embeddings ->
an active knowledge snapshot. Run after `make migrate` and `make seed`.

    uv run python -m kb.ingest                 # all documents, then a snapshot
    uv run python -m kb.ingest --doc D02       # one document
    uv run python -m kb.ingest --rebuild       # re-chunk unchanged PDFs (after a chunker change)
    uv run python -m kb.ingest --dry-run       # chunk only, no database, no API key
    uv run python -m kb.ingest --candidate     # new snapshot not active yet: evaluate it first
    uv run python -m kb.ingest --activate snap-0002   # publish it (or roll back to an older one)

The same path will take a new version from the update center (PLAN 5A): a PDF with a new hash
becomes a new version, the older one keeps its text with valid_to set, and nothing reaches
answers until a snapshot containing it is active. Idempotent: an unchanged PDF is skipped, its
missing embeddings (an interrupted run) are filled in, and no new snapshot is made when the set
of published versions did not change.

T01 (02_Cantonal_table.xlsx) is not ingested here: it is structured data for the rules engine
(cantonal_rules), not text for search.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from kb.chunks import Chunk, chunk_document
from kb.pdf import Layout, clean, read_pdf

ROOT = Path(__file__).resolve().parents[3]
DOCS_DIR = ROOT / "data" / "01_Official_documents"
EMBED_BATCH = 16  # inputs per embeddings request
EMBED_TRIES = 3


@dataclass(frozen=True)
class Source:
    """A source that is not in data/04_Sources_metadata.xlsx (make seed registers those)."""

    title: str
    version_label: str
    url: str | None
    publisher: str = "BAG / EKIF"
    kind: str = "federal_guideline"
    authority_rank: int = 1


@dataclass(frozen=True)
class Document:
    file: str
    published: date | None  # None: not printed on the document
    valid_from: date | None  # when it takes effect, if that differs from publication
    layout: Layout = Layout()
    lang: str = "de"  # chunk language: full-text config and the language of its quotes
    source: Source | None = None  # registered by ingest when it is not in the metadata sheet


# Dates from data/04_Sources_metadata.xlsx and the documents themselves.
DOCUMENTS: dict[str, Document] = {
    "D01": Document(
        "BAG_Schweizerischer_Impfplan_2026_DE.pdf",
        published=date(2026, 2, 1),  # "Stand Februar 2026"
        valid_from=date(2026, 2, 1),
        layout=Layout(columns=2, margin=40),
    ),
    "D02": Document(
        "BAG_KLV_Art12a_Referenzdokument_Impfungen_2027-01-01.pdf",
        published=None,  # publication date not printed; retrieved 02.12.2026
        valid_from=date(2027, 1, 1),  # "Version of 01.01.2027 (replaces version of 01.07.2026)"
    ),
    "D03": Document(
        "BAG_Kommentar_KLV_Aenderungen_2026-07-01_2027-01-01.pdf",
        published=date(2026, 6, 24),
        valid_from=date(2026, 7, 1),
    ),
    "D04": Document(
        "pharmaSuisse_Erlaubte_Impfungen_Apotheke_Kantone_2026-11-11.pdf",
        published=date(2026, 11, 11),
        valid_from=date(2026, 11, 11),
        # The canton rows: their check marks are graphics, the text alone says the opposite.
        # Cantonal permissions come from the engine (T01); the legend and notes stay.
        layout=Layout(drop=(r"^[A-Z]{2}( \|)? \d{2}\b", r"^(Alter|Kanton|\[Jahre\])\b")),
    ),
    "D05": Document(
        "BAG_Bulletin_2026_RSV_Impfempfehlung.pdf",
        published=date(2026, 9, 29),
        valid_from=date(2026, 9, 29),
    ),
    # Official French and Italian editions of D01 (requested via the GSK mentor, chat 10:02):
    # same edition (February 2026), same 50 pages and page numbers, so a question in French or
    # Italian can be answered with a quote in its own language from the same page.
    # url: the BAG page that lists every language edition (L03).
    "D01-FR": Document(
        "BAG_Plan_de_vaccination_2026_FR.pdf",
        published=date(2026, 2, 1),
        valid_from=date(2026, 2, 1),
        layout=Layout(columns=2, margin=40),
        lang="fr",
        source=Source(
            "Plan de vaccination suisse 2026",
            "État : février 2026",
            "https://www.bag.admin.ch/de/schweizerischer-impfplan",
            publisher="OFSP / CFV",
        ),
    ),
    "D01-IT": Document(
        "BAG_Calendario_vaccinale_svizzero_2026_IT.pdf",
        published=date(2026, 2, 1),
        valid_from=date(2026, 2, 1),
        layout=Layout(columns=2, margin=40),
        lang="it",
        source=Source(
            "Calendario vaccinale svizzero 2026",
            "Stato: febbraio 2026",
            "https://www.bag.admin.ch/de/schweizerischer-impfplan",
            publisher="UFSP / CFV",
        ),
    ),
}


def register_source(conn, source_id: str, doc: Document) -> None:  # noqa: ANN001
    """Upsert the sources row of a document that the metadata sheet does not list."""
    s = doc.source
    if s is None:
        return
    conn.execute(
        "INSERT INTO sources (id, title, publisher, kind, authority_rank, url, lang, version_label,"
        " check_every) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, '1 day')"
        " ON CONFLICT (id) DO UPDATE SET title = EXCLUDED.title, publisher = EXCLUDED.publisher,"
        " kind = EXCLUDED.kind, authority_rank = EXCLUDED.authority_rank, url = EXCLUDED.url,"
        " lang = EXCLUDED.lang, version_label = EXCLUDED.version_label",
        [source_id, s.title, s.publisher, s.kind, s.authority_rank, s.url, doc.lang.upper(),
         s.version_label],
    )  # fmt: skip


def chunk_pdf(doc: Document) -> list[Chunk]:
    path = DOCS_DIR / doc.file
    return chunk_document(clean(read_pdf(path, doc.layout), doc.layout))


def _embed_with_retry(texts: list[str]) -> list[list[float]]:
    from llm import client

    for attempt in range(1, EMBED_TRIES + 1):
        try:
            return client.embed(texts, timeout=30)
        except client.LLMUnavailable:
            if attempt == EMBED_TRIES:
                raise
            time.sleep(2 * attempt)
    raise AssertionError("unreachable")


def fill_embeddings(conn, version_id: int) -> int:  # noqa: ANN001
    from kb import store

    todo = store.chunks_without_embedding(conn, version_id)
    for i in range(0, len(todo), EMBED_BATCH):
        batch = todo[i : i + EMBED_BATCH]
        vectors = _embed_with_retry([text for _, text in batch])
        rows = [(cid, vec) for (cid, _), vec in zip(batch, vectors, strict=True)]
        store.set_embeddings(conn, rows)
    return len(todo)


def ingest_document(conn, source_id: str, doc: Document, rebuild: bool = False) -> dict:  # noqa: ANN001
    """One PDF -> one published version with chunks and embeddings. Returns a report row."""
    from kb import store

    t0 = time.perf_counter()
    data = (DOCS_DIR / doc.file).read_bytes()
    content_hash = hashlib.sha256(data).hexdigest()
    register_source(conn, source_id, doc)
    label = conn.execute("SELECT version_label FROM sources WHERE id = %s", [source_id]).fetchone()
    if label is None:
        raise SystemExit(f"{source_id} is not in sources: run `make seed` first")
    vid = store.find_version(conn, source_id, content_hash)
    status = "unchanged"
    if vid is None:
        vid = store.insert_version(
            conn,
            store.NewVersion(
                source_id=source_id,
                version_label=label[0] or "",
                content_hash=content_hash,
                file_uri=f"data/01_Official_documents/{doc.file}",
                published_date=doc.published,
                valid_from=doc.valid_from,
            ),
        )
        status = "new version"
    has_chunks = conn.execute("SELECT count(*) FROM chunks WHERE version_id = %s", [vid]).fetchone()
    if status == "new version" or rebuild or not has_chunks[0]:
        chunks = chunk_pdf(doc)
        store.replace_chunks(
            conn,
            vid,
            [
                (
                    store.chunk_id(source_id, vid, c.page, c.n),
                    c.page,
                    c.section_path,
                    doc.lang,
                    c.vaccines,
                    c.text,
                )
                for c in chunks
            ],
        )
        status = status if status == "new version" else "re-chunked"
    embedded = fill_embeddings(conn, vid)
    n = conn.execute("SELECT count(*) FROM chunks WHERE version_id = %s", [vid]).fetchone()[0]
    return {
        "doc": source_id,
        "version_id": vid,
        "status": status,
        "chunks": n,
        "embedded_now": embedded,
        "seconds": round(time.perf_counter() - t0, 1),
    }


def dry_run(ids: list[str], out: Path | None) -> int:
    dump = {}
    for source_id in ids:
        chunks = chunk_pdf(DOCUMENTS[source_id])
        words = sorted(c.words for c in chunks)
        print(
            f"{source_id}: {len(chunks)} chunks, words median {words[len(words) // 2]},"
            f" max {words[-1]}, untagged {sum(not c.vaccines for c in chunks)}"
        )
        dump[source_id] = [c.__dict__ for c in chunks]
    if out:
        out.write_text(json.dumps(dump, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--doc", action="append", choices=sorted(DOCUMENTS))
    parser.add_argument("--rebuild", action="store_true", help="re-chunk unchanged PDFs")
    parser.add_argument("--dry-run", action="store_true", help="chunk only, no database")
    parser.add_argument("--dump", type=Path, help="with --dry-run: write the chunks as JSON")
    parser.add_argument(
        "--candidate", action="store_true", help="snapshot not activated: evaluate it first"
    )
    parser.add_argument("--activate", metavar="SNAP", help="only activate this snapshot")
    args = parser.parse_args(argv)
    ids = args.doc or sorted(DOCUMENTS)
    if args.dry_run:
        return dry_run(ids, args.dump)

    import psycopg

    from app.settings import get_settings
    from kb import store
    from llm import client

    url = get_settings().database_url
    if not url:
        print("DATABASE_URL is not set (root .env)", file=sys.stderr)
        return 1
    if not client.live():
        print("NEBIUS_API_KEY is not set (root .env): embeddings need it", file=sys.stderr)
        return 1
    with psycopg.connect(url, autocommit=True) as conn:
        if args.activate:
            store.activate_snapshot(conn, args.activate)
            print(f"snapshot {args.activate} active")
            return 0
        for source_id in ids:
            row = ingest_document(conn, source_id, DOCUMENTS[source_id], rebuild=args.rebuild)
            print(
                f"{row['doc']}: v{row['version_id']} {row['status']}, {row['chunks']} chunks,"
                f" {row['embedded_now']} embedded now, {row['seconds']} s"
            )
        missing = conn.execute("SELECT count(*) FROM chunks WHERE embedding IS NULL").fetchone()[0]
        if missing:
            print(f"{missing} chunks still lack an embedding: no snapshot", file=sys.stderr)
            return 1
        sid, created = store.publish_snapshot(conn, "make ingest", activate=not args.candidate)
        state = "candidate, not active" if args.candidate else "active"
        print(f"snapshot {sid} {'created' if created else 'unchanged'}, {state}")
        if args.candidate:
            print(f"evaluate it, then: python -m kb.ingest --activate {sid}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
