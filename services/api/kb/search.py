"""Hybrid search over the active snapshot, one SQL query (PLAN 5.2 step 5).

Rankings fused by weighted Reciprocal Rank Fusion (score = sum of weight / (60 + rank)):
- embedding of the question as asked (any of the 5 languages; the model is multilingual);
- embedding of its German translation q_de (from the question parser, no extra call);
- the q_de embedding ranking restricted to chunks tagged with a vaccine of the question:
  a soft boost, never a filter (general passages such as co-administration carry no tag);
- German full text on q_de (any of its words, ts_rank_cd).
Weights measured on 39 answerable questions in 5 languages (eval/latency/rag_results.md):
equal weights for all four put the gold page in the top 8 for 87%, the two embeddings alone 95%,
with the vaccine boost at 0.3 92% and the best first place (64%, MRR 0.75). Full text ranks
by common words ("Impfung" is everywhere) and only added noise, so it has weight 0 and is the
fallback when the query embedding fails (gold page in the top 8 for 67%: worse, never an error).
The Qwen3-Embedding query instruction did not help (first place 56% vs 62%): queries go plain.
D01 is also searched in its official French and Italian editions (D01-FR, D01-IT): a page found
in several editions keeps one, in the question's language when it was found (pick_editions).
Only published versions of the active snapshot that are already published on `as_of` and not
yet replaced. A version that takes effect later (D02, KLV from 01.01.2027) is found and its
citation shows the version, so the pharmacist sees from when it applies.

Three fixes for questions that the documents answer but search missed (Timur's runs, 05.12):
- Vaccine tags in every language. The `vaccines` column was tagged at ingest with German words, so
  the French and Italian copy of a passage could miss its tag (D01-FR p.43 had no "zoster": a
  French "Shingrix and flu together?" lost the co-administration page, the German one found it).
  The question glossary (llm/glossary.py, 5 languages) tags every chunk once per snapshot, in
  the background; the column tags count as well.
- A question about giving vaccines together (asks: coadministration) always ranks the section on
  intervals between vaccinations (D01 5 a, in all three editions): it names no vaccine, so the
  vaccine boost pushed it out of the top 8.
- A French or Italian question gets the page of the D01 edition in its language when search found
  the German page only: the passage of that page closest to the German one (own_editions).
"""

from __future__ import annotations

import logging
import os
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date

import psycopg

from contracts import SourceChunk
from kb.store import CHUNK_COLUMNS, CHUNK_JOINS, row_to_chunk, vector_literal

log = logging.getLogger("kb")


@dataclass(frozen=True)
class Weights:
    """RRF weight of each ranking (0 = off)."""

    question: float = 1.0
    german: float = 1.0
    vaccine: float = 0.3
    fulltext: float = 0.0  # 1.0 automatically when there are no query vectors
    # The section a question's topic needs (TOPICS): its 2 closest chunks, strongly. A German
    # question's two vectors are the same, so every Impfplan chunk scores twice; at weight 1
    # the KLV section of a coverage question ranked 14th (case c12).
    topic: float = 3.0


WEIGHTS = Weights()


def weights_for(lang: str | None) -> Weights:
    """A French or Italian question ranks by its German translation more than by its own words:
    its own vector pulls passages of its language (D01-FR/IT) and pushes out documents that exist
    in German only (D02 KLV, D03, D05), so FR answers cited the right document less often than
    DE ones (eval 05.12). KB_FOREIGN_QUESTION_WEIGHT sets the question's own weight (A/B)."""
    import os

    if lang not in ("fr", "it"):
        return WEIGHTS
    own = float(os.environ.get("KB_FOREIGN_QUESTION_WEIGHT", WEIGHTS.question))
    return Weights(own, WEIGHTS.german, WEIGHTS.vaccine, WEIGHTS.fulltext, WEIGHTS.topic)


EDITIONS = 3  # D01 in German, French and Italian
TOP_K = 8  # gold page in the top 8 for 92-95% of questions; the RAG model reads all 8
# Chunks of one page among the TOP_K: a transcribed table is one chunk per row, and 7 rows of
# D01 Tabelle 4 once filled 7 of 8 places for a German dT question of a 66-year-old, so the
# section for her age (1.5, page 15) was not read (Timur's P7, 05.12).
PER_PAGE = int(os.environ.get("KB_PER_PAGE", "2"))  # KB_PER_PAGE: A/B only
POOL = 40  # candidates per ranking
TOPIC_TOP = 2  # chunks of a topic's sections that get the topic boost
RRF_K = 60
# Qwen3-Embedding's query-side instruction: measured, not used by default (see above).
# Sections a topic of the question needs, in every edition of D01 (section_path, regex).
TOPICS = {
    "coadministration": (
        r"Zeitlicher Abstand zwischen den Impfungen|S.quence d.administration des vaccins"
        r"|Intervallo di tempo tra le vaccinazioni"
    ),
    # Who pays: the KLV per vaccine (D02 "4.x Impfung gegen ... (Art. 12a ... KLV)") and its
    # changes (D03). "Bezahlt die Grundversicherung dTpa?" found no D02 passage without it
    # (counter case c12, 05.12): the Impfplan pages on dT took all eight places.
    "coverage": r"Art\. 12a|Änderungen der KLV",
}
QUERY_INSTRUCT = (
    "Instruct: Given a pharmacist's question, retrieve passages of Swiss official vaccination "
    "documents that answer it\nQuery: "
)

SQL = f"""
WITH snap AS (
    SELECT id, version_ids FROM knowledge_snapshots
    WHERE (%(snapshot)s::text IS NULL AND active) OR id = %(snapshot)s::text
),
live AS (
    SELECT c.id, c.embedding, c.tsv, c.vaccines, c.section_path
    FROM chunks c
    JOIN document_versions v ON v.id = c.version_id
    JOIN snap ON v.id = ANY (snap.version_ids)
    WHERE v.status = 'published'
      AND (v.published_date IS NULL OR v.published_date <= %(as_of)s)
      AND (v.valid_to IS NULL OR %(as_of)s < v.valid_to)
),
dense_q AS (
    SELECT id, row_number() OVER (ORDER BY embedding <=> %(qv)s::vector) AS r,
           %(w_q)s::float8 AS w
    FROM live WHERE %(qv)s::text IS NOT NULL AND embedding IS NOT NULL
    ORDER BY embedding <=> %(qv)s::vector LIMIT {POOL}
),
dense_de AS (
    SELECT id, row_number() OVER (ORDER BY embedding <=> %(qv_de)s::vector) AS r,
           %(w_de)s::float8 AS w
    FROM live WHERE %(qv_de)s::text IS NOT NULL AND embedding IS NOT NULL
    ORDER BY embedding <=> %(qv_de)s::vector LIMIT {POOL}
),
tagged AS (
    SELECT id, row_number() OVER (ORDER BY embedding <=> %(qv_de)s::vector) AS r,
           %(w_tag)s::float8 AS w
    FROM live WHERE %(w_tag)s::float8 > 0
      AND %(qv_de)s::text IS NOT NULL AND embedding IS NOT NULL
      AND (vaccines && %(vaccines)s::text[] OR id = ANY (%(tagged)s::text[]))
    ORDER BY embedding <=> %(qv_de)s::vector LIMIT {POOL}
),
topic AS (
    SELECT id, row_number() OVER (ORDER BY embedding <=> %(qv_de)s::vector) AS r,
           %(w_topic)s::float8 AS w
    FROM live WHERE %(topic)s::text IS NOT NULL
      AND %(qv_de)s::text IS NOT NULL AND embedding IS NOT NULL
      AND section_path ~ %(topic)s::text
    ORDER BY embedding <=> %(qv_de)s::vector LIMIT {TOPIC_TOP}
),
lex AS (
    SELECT id, row_number() OVER (ORDER BY ts_rank_cd(tsv, q) DESC, id) AS r,
           %(w_lex)s::float8 AS w
    FROM live,
         (SELECT replace(plainto_tsquery('german', %(q_de)s)::text, ' & ', ' | ')::tsquery
                 AS q) AS query
    WHERE %(w_lex)s::float8 > 0 AND numnode(q) > 0 AND tsv @@ q
    ORDER BY r LIMIT {POOL}
),
fused AS (
    SELECT id, sum(w / ({RRF_K} + r)) AS score
    FROM (SELECT * FROM dense_q UNION ALL SELECT * FROM dense_de
          UNION ALL SELECT * FROM tagged UNION ALL SELECT * FROM topic
          UNION ALL SELECT * FROM lex) AS ranked
    GROUP BY id
)
SELECT {CHUNK_COLUMNS}, f.score
FROM fused f JOIN {CHUNK_JOINS} ON c.id = f.id
ORDER BY f.score DESC, c.id
LIMIT %(k)s
"""


TEXTS_SQL = """
SELECT c.id, c.text, c.lang FROM chunks c
JOIN knowledge_snapshots k ON c.version_id = ANY (k.version_ids)
WHERE (%(snapshot)s::text IS NULL AND k.active) OR k.id = %(snapshot)s::text
"""
TAGS_TTL_S = 600.0  # a newly activated snapshot is tagged within this time
_tags: dict[str | None, tuple[float, dict[str, frozenset[str]]]] = {}
_tagging: set[str | None] = set()
_tags_lock = threading.Lock()


def tag_chunks(rows: list[tuple[str, str, str | None]]) -> dict[str, frozenset[str]]:
    """vaccine code -> ids of the chunks whose text names it, in the chunk's own language."""
    from llm import glossary

    found: dict[str, set[str]] = {}
    for cid, text, lang in rows:
        for vaccine in glossary.find(text, lang).vaccines:
            found.setdefault(str(vaccine), set()).add(cid)
    return {v: frozenset(ids) for v, ids in found.items()}


def vaccine_tags(snapshot: str | None, wait: bool = False) -> dict[str, frozenset[str]]:
    """The glossary's tags of the snapshot's chunks (None = the active one). Tagging ~1000
    chunks takes ~6 s, so it runs once in the background; until it is done ({}), the column
    tags alone count. wait=True tags now (eval, warm-up)."""
    with _tags_lock:
        at, tags = _tags.get(snapshot, (0.0, {}))
        fresh = bool(tags) and time.monotonic() - at < TAGS_TTL_S
        if fresh or (snapshot in _tagging and not wait):
            return tags
        _tagging.add(snapshot)

    def work() -> None:
        from kb import store

        try:
            rows = store.run(
                lambda conn: conn.execute(TEXTS_SQL, {"snapshot": snapshot}).fetchall()
            )
            done = tag_chunks(rows)
            with _tags_lock:
                _tags[snapshot] = (time.monotonic(), done)
        except Exception as e:  # noqa: BLE001 - the column tags still work
            log.warning("chunk tagging failed: %s", e)
        finally:
            with _tags_lock:
                _tagging.discard(snapshot)

    if wait:
        work()
        return _tags.get(snapshot, (0.0, {}))[1]
    threading.Thread(target=work, name="kb-tags", daemon=True).start()
    return tags


EMBED_CACHE = 512  # recent texts: a repeated question skips the embedding call (0.3-8 s)
EMBED_WAIT_S = 3.0  # how long the search waits for an embedding prefetch already under way
_embedded: OrderedDict[str, list[float]] = OrderedDict()
_embedding: dict[str, threading.Event] = {}  # texts a prefetch is embedding right now
_embedded_lock = threading.Lock()


def _remember(texts: list[str], vectors: list[list[float]]) -> None:
    with _embedded_lock:
        for text, vector in zip(texts, vectors, strict=True):
            _embedded[text] = vector
            _embedded.move_to_end(text)
        while len(_embedded) > EMBED_CACHE:
            _embedded.popitem(last=False)


def prefetch(text: str) -> None:
    """Embed the question in the background while it is parsed (/api/parse): the parse takes
    about a second, the embedding 0.3 s alone and seconds when Nebius queues, so the search
    finds the question's vector ready. Failures are ignored: the search embeds it again."""
    from llm import client

    with _embedded_lock:
        if text in _embedded or text in _embedding:
            return
        done = _embedding[text] = threading.Event()

    def work() -> None:
        try:
            _remember([text], client.embed([text]))
        except client.LLMUnavailable:
            pass
        finally:
            with _embedded_lock:
                _embedding.pop(text, None)
            done.set()

    threading.Thread(target=work, name="kb-prefetch", daemon=True).start()


def embed_queries(query: str, query_de: str, instruct: bool = False) -> tuple[list, list] | None:
    """(question vector, German vector), one embedding call; None if embeddings fail.

    The embedding service is the slow tail of a question (median 0.3 s alone, up to 3-8 s when
    it queues: Nebius 05.12), so recent texts are kept in memory (nothing is stored) and the
    question is embedded during its parse (prefetch): only the German text is left, if any."""
    from llm import client

    prefix = QUERY_INSTRUCT if instruct else ""
    texts = list(dict.fromkeys([prefix + query, prefix + (query_de or query)]))
    with _embedded_lock:
        running = [_embedding[t] for t in texts if t in _embedding]
    for event in running:  # started earlier than we would start now
        event.wait(EMBED_WAIT_S)
    with _embedded_lock:
        have = {t: _embedded[t] for t in texts if t in _embedded}
    missing = [t for t in texts if t not in have]
    if missing:
        try:
            vectors = client.embed(missing)
        except client.LLMUnavailable:
            log.warning("query embedding failed: full-text search only")
            return None
        _remember(missing, vectors)
        have.update(zip(missing, vectors, strict=True))
    return have[texts[0]], have[texts[-1]]


def search(
    conn: psycopg.Connection,
    query_de: str,
    as_of: date,
    vaccines: list[str],
    vectors: tuple[list, list] | None,
    k: int = TOP_K,
    weights: Weights | None = None,
    snapshot: str | None = None,  # None = the active one; a candidate id to evaluate it
    lang: str | None = None,  # the question's language: its edition of a page is preferred
    editions: bool = True,  # False: every language copy, for pick_editions later (seams)
    asks: list[str] | tuple[str, ...] = (),  # the question's topics (ParsedQuestion.asks)
    per_page: int | None = PER_PAGE,  # at most this many chunks of one page (None = no cap)
    tags: dict[str, frozenset[str]] | None = None,  # vaccine_tags(); None = look them up
) -> list[SourceChunk]:
    w = weights or weights_for(lang)
    if tags is None:
        tags = vaccine_tags(snapshot)
    tagged = sorted({cid for v in vaccines for cid in tags.get(str(v), ())})
    topics = [TOPICS[str(a)] for a in asks if str(a) in TOPICS]
    params = {
        "as_of": as_of,
        "qv": vector_literal(vectors[0]) if vectors else None,
        "qv_de": vector_literal(vectors[1]) if vectors else None,
        "vaccines": list(vaccines),
        "tagged": tagged,
        "topic": "|".join(topics) or None,
        "w_topic": w.topic,
        "q_de": query_de or "",
        "w_q": w.question,
        "w_de": w.german,
        "w_tag": w.vaccine,
        "w_lex": w.fulltext if vectors else 1.0,  # without vectors full text is all there is
        "k": k * EDITIONS * 2,  # room for the language copies and the per-page cap
        "snapshot": snapshot,
    }
    rows = conn.execute(SQL, params).fetchall()
    hits = [row_to_chunk(row, score=float(row[-1])) for row in rows]
    if not editions:
        return hits[:k]
    picked = pick_editions(hits, lang, per_page)[:k]
    return own_editions(conn, picked, lang, snapshot)


EDITION_SUFFIX = {"fr": "-FR", "it": "-IT"}  # other languages read the German original


def edition_of(doc: str) -> str:
    """D01-FR and D01-IT are the French and Italian editions of D01 (same pages)."""
    return doc.split("-")[0]


def pick_editions(
    hits: list[SourceChunk], lang: str | None, per_page: int | None = PER_PAGE
) -> list[SourceChunk]:
    """One language edition per page, at the rank of the page's best hit, so the same passage
    does not take two or three of the TOP_K places (gold page in the top 8: 88% with the
    copies, 90% without). Only two editions may answer: the question's language (French or
    Italian) and the German original. A German or English question never gets a French or
    Italian quote, a French question never an Italian one: a quote cannot be translated."""
    suffix = EDITION_SUFFIX.get(lang or "", "")
    pages: dict[tuple[str, int | None], list[SourceChunk]] = {}
    for h in hits:
        base = edition_of(h.doc)
        if h.doc in (base, base + suffix):
            pages.setdefault((base, h.page), []).append(h)
    out: list[SourceChunk] = []
    for (base, _), group in pages.items():  # dicts keep insertion order: the page's best rank
        found = {h.doc for h in group}
        chosen = base + suffix if base + suffix in found else base
        out += [h for h in group if h.doc == chosen][:per_page]
    return out


EDITION_SQL = f"""
WITH want AS (
    SELECT g.n, d.embedding AS e, d.page_from AS page, g.doc
    FROM unnest(%(ids)s::text[], %(docs)s::text[]) WITH ORDINALITY AS g(id, doc, n)
    JOIN chunks d ON d.id = g.id
)
SELECT w.n, {CHUNK_COLUMNS}
FROM want w
JOIN LATERAL (
    SELECT c.id AS cid
    FROM chunks c
    JOIN document_versions v ON v.id = c.version_id
    JOIN knowledge_snapshots k ON v.id = ANY (k.version_ids)
    WHERE ((%(snapshot)s::text IS NULL AND k.active) OR k.id = %(snapshot)s::text)
      AND v.source_id = w.doc AND c.page_from = w.page AND c.embedding IS NOT NULL
    ORDER BY c.embedding <=> w.e
    LIMIT 1
) best ON true
JOIN {CHUNK_JOINS} ON c.id = best.cid
"""


def own_editions(
    conn: psycopg.Connection, hits: list[SourceChunk], lang: str | None, snapshot: str | None
) -> list[SourceChunk]:
    """A French or Italian question quotes the D01 edition in its language: a German D01 or D01T
    passage is replaced by the passage of the same page in that edition that is closest to it
    (the editions have the same pages). Kept as it is when the edition has no such page."""
    suffix = EDITION_SUFFIX.get(lang or "", "")
    swap = [(i, h) for i, h in enumerate(hits) if suffix and h.doc in ("D01", "D01T")]
    if not swap:
        return hits
    rows = conn.execute(
        EDITION_SQL,
        {"ids": [h.id for _, h in swap], "docs": [h.doc + suffix for _, h in swap],
         "snapshot": snapshot},
    ).fetchall()  # fmt: skip
    found = {row[0]: row_to_chunk(row[1:]) for row in rows}
    out, seen = list(hits), {h.id for h in hits}
    for n, (i, hit) in enumerate(swap, start=1):
        twin = found.get(n)
        if twin is None:
            continue
        out[i] = None if twin.id in seen else twin.model_copy(update={"score": hit.score})
        seen.add(twin.id)
    return [h for h in out if h is not None]
