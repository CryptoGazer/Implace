"""Postgres side of the knowledge base: versions, chunks, snapshots, and one chunk by id.

Chunk ids are `<doc>@v<version_id>:p<page>:<n>` (docs/agents/consensus.md), e.g. D01@v3:p43:2:
the version is part of the id, so a citation keeps pointing at the text it quoted after the
document is updated. Every answer carries the active snapshot: the set of published versions
it was computed from (PLAN 5A). Rollback = activate an older snapshot.

The API shares one autocommit connection (searches are single short queries) and reconnects
once if the server dropped it (Neon closes idle connections).
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date

import psycopg

from contracts import SourceChunk
from llm.client import LLMUnavailable

_lock = threading.Lock()
_conn: psycopg.Connection | None = None
_snapshot: tuple[float, str | None] = (0.0, None)
SNAPSHOT_TTL_S = 30.0


class KnowledgeBaseUnavailable(LLMUnavailable):
    """No database configured, or it cannot be reached. A kind of LLMUnavailable, so that
    /api/ask turns an outage of either into the same honest error."""


def chunk_id(source_id: str, version_id: int, page: int, n: int) -> str:
    return f"{source_id}@v{version_id}:p{page}:{n}"


def vector_literal(values: Iterable[float]) -> str:
    """pgvector text form; no client-side vector adapter needed."""
    return "[" + ",".join(f"{v:.7g}" for v in values) + "]"


def run[T](fn: Callable[[psycopg.Connection], T]) -> T:
    """Run `fn` on the shared connection; reconnect and retry once if the connection broke."""
    from app.settings import get_settings

    global _conn
    url = get_settings().database_url
    if not url:
        raise KnowledgeBaseUnavailable("DATABASE_URL is not set")
    with _lock:
        for attempt in (1, 2):
            try:
                if _conn is None or _conn.closed or _conn.broken:
                    _conn = psycopg.connect(url, autocommit=True, connect_timeout=5)
                return fn(_conn)
            except psycopg.OperationalError as e:
                if _conn is not None:
                    _conn.close()
                _conn = None
                if attempt == 2:
                    raise KnowledgeBaseUnavailable(str(e)) from e
    raise AssertionError("unreachable")


# ----------------------------------------------------------------------------- reading

# Columns of a chunk as the API shows it; `row_to_chunk` reads them in this order.
CHUNK_COLUMNS = """c.id, s.id, s.title, v.version_label, v.published_date, v.valid_from,
    c.page_from, c.section_path, c.lang, s.url, c.text"""
CHUNK_JOINS = """chunks c JOIN document_versions v ON v.id = c.version_id
    JOIN sources s ON s.id = v.source_id"""


def display_date(published: date | None, valid_from: date | None) -> str:
    day = published or valid_from
    return day.isoformat() if day else ""


def row_to_chunk(row: tuple, score: float | None = None) -> SourceChunk:
    cid, doc, title, version, published, valid_from, page, section, lang, url, text = row[:11]
    return SourceChunk(
        id=cid,
        doc=doc,
        title=title,
        version=version or "",
        date=display_date(published, valid_from),
        page=page,
        section=section,
        lang=lang,
        url=url,
        text=text,
        score=score,
    )


def get_chunk(conn: psycopg.Connection, cid: str) -> SourceChunk | None:
    sql = f"SELECT {CHUNK_COLUMNS} FROM {CHUNK_JOINS} WHERE c.id = %s"
    row = conn.execute(sql, [cid]).fetchone()
    return row_to_chunk(row) if row else None


def active_snapshot(conn: psycopg.Connection) -> str | None:
    row = conn.execute("SELECT id FROM knowledge_snapshots WHERE active").fetchone()
    return row[0] if row else None


def cached_active_snapshot() -> str | None:
    """Active snapshot id, re-read at most every SNAPSHOT_TTL_S; None if the KB is unreachable."""
    global _snapshot
    at, sid = _snapshot
    if time.monotonic() - at < SNAPSHOT_TTL_S and sid:
        return sid
    try:
        sid = run(active_snapshot)
    except KnowledgeBaseUnavailable:
        return None
    _snapshot = (time.monotonic(), sid)
    return sid


# ----------------------------------------------------------------------------- writing (ingest)


@dataclass(frozen=True)
class NewVersion:
    source_id: str
    version_label: str
    content_hash: str
    file_uri: str
    published_date: date | None
    valid_from: date | None
    status: str = "published"  # an update-center upload starts as 'draft'
    approved_by: str | None = "ingest"


def find_version(conn: psycopg.Connection, source_id: str, content_hash: str) -> int | None:
    row = conn.execute(
        "SELECT id FROM document_versions WHERE source_id = %s AND content_hash = %s",
        [source_id, content_hash],
    ).fetchone()
    return row[0] if row else None


def insert_version(conn: psycopg.Connection, v: NewVersion) -> int:
    """A new version; the source's older published versions end where this one starts."""
    row = conn.execute(
        "INSERT INTO document_versions (source_id, version_label, published_date, valid_from,"
        " content_hash, file_uri, status, approved_by, approved_at)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, CASE WHEN %s = 'published' THEN now() END)"
        " RETURNING id",
        [
            v.source_id,
            v.version_label,
            v.published_date,
            v.valid_from,
            v.content_hash,
            v.file_uri,
            v.status,
            v.approved_by,
            v.status,
        ],
    ).fetchone()
    vid = row[0]
    if v.status == "published":
        conn.execute(
            "UPDATE document_versions SET valid_to = %s WHERE source_id = %s AND id <> %s"
            " AND status = 'published' AND valid_to IS NULL",
            [v.valid_from or v.published_date or date.today(), v.source_id, vid],
        )
    return vid


def replace_chunks(conn: psycopg.Connection, version_id: int, rows: list[tuple]) -> None:
    """rows: (id, page, section_path, lang, vaccines, text). Embeddings are filled afterwards."""
    conn.execute("DELETE FROM chunks WHERE version_id = %s", [version_id])
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO chunks (id, version_id, page_from, page_to, section_path, lang, vaccines,"
            " text) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            [
                (cid, version_id, page, page, sec, lang, list(vac), text)
                for cid, page, sec, lang, vac, text in rows
            ],
        )


def chunks_without_embedding(conn: psycopg.Connection, version_id: int) -> list[tuple[str, str]]:
    """(id, text to embed): document title and section path first, then the passage."""
    return conn.execute(
        "SELECT c.id, concat_ws(E'\\n', s.title, c.section_path, c.text)"
        f" FROM {CHUNK_JOINS} WHERE c.version_id = %s AND c.embedding IS NULL ORDER BY c.id",
        [version_id],
    ).fetchall()


def set_embeddings(conn: psycopg.Connection, rows: list[tuple[str, list[float]]]) -> None:
    with conn.cursor() as cur:
        cur.executemany(
            "UPDATE chunks SET embedding = %s::vector WHERE id = %s",
            [(vector_literal(vec), cid) for cid, vec in rows],
        )


def publish_snapshot(
    conn: psycopg.Connection, note: str, activate: bool = True
) -> tuple[str, bool]:
    """Snapshot of all published versions. (id, created).

    Older versions stay in it with their valid_to: search picks by `as_of`, so "as on
    05.12.2026" and "as from 01.01.2027" both come from the same snapshot.
    activate=False makes a candidate: answers keep the active snapshot until it is activated
    (activate_snapshot), so a new document can be evaluated before anyone sees it (PLAN 5A).
    """
    versions = [
        r[0]
        for r in conn.execute(
            "SELECT id FROM document_versions WHERE status = 'published' ORDER BY id"
        )
    ]
    same = conn.execute(
        "SELECT id, active FROM knowledge_snapshots WHERE version_ids = %s::bigint[]"
        " ORDER BY active DESC, id DESC LIMIT 1",
        [versions],
    ).fetchone()
    if same and (same[1] or not activate):
        return same[0], False
    if same:  # an earlier candidate with exactly these versions: activate it
        activate_snapshot(conn, same[0])
        return same[0], False
    last = conn.execute(
        "SELECT max(substring(id from '[0-9]+$')::int) FROM knowledge_snapshots"
        " WHERE id ~ '^snap-[0-9]+$'"
    ).fetchone()[0]
    sid = f"snap-{(last or 0) + 1:04d}"
    with conn.transaction():
        conn.execute(
            "INSERT INTO knowledge_snapshots (id, version_ids, active, note)"
            " VALUES (%s, %s, false, %s)",
            [sid, versions, note],
        )
        if activate:
            activate_snapshot(conn, sid)
    return sid, True


def activate_snapshot(conn: psycopg.Connection, sid: str) -> None:
    """Exactly one active snapshot: this one. Also the rollback: activate an older one."""
    with conn.transaction():
        found = conn.execute("SELECT 1 FROM knowledge_snapshots WHERE id = %s", [sid]).fetchone()
        if not found:
            raise ValueError(f"unknown snapshot {sid}")
        conn.execute(
            "UPDATE knowledge_snapshots SET active = false WHERE active AND id <> %s", [sid]
        )
        conn.execute("UPDATE knowledge_snapshots SET active = true WHERE id = %s", [sid])
