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
"""

from __future__ import annotations

import logging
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


WEIGHTS = Weights()
EDITIONS = 3  # D01 in German, French and Italian
TOP_K = 8  # gold page in the top 8 for 92-95% of questions; the RAG model reads all 8
POOL = 40  # candidates per ranking
RRF_K = 60
# Qwen3-Embedding's query-side instruction: measured, not used by default (see above).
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
    SELECT c.id, c.embedding, c.tsv, c.vaccines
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
      AND vaccines && %(vaccines)s::text[]
    ORDER BY embedding <=> %(qv_de)s::vector LIMIT {POOL}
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
          UNION ALL SELECT * FROM tagged UNION ALL SELECT * FROM lex) AS ranked
    GROUP BY id
)
SELECT {CHUNK_COLUMNS}, f.score
FROM fused f JOIN {CHUNK_JOINS} ON c.id = f.id
ORDER BY f.score DESC, c.id
LIMIT %(k)s
"""


def embed_queries(query: str, query_de: str, instruct: bool = False) -> tuple[list, list] | None:
    """(question vector, German vector), one embedding call; None if embeddings fail."""
    from llm import client

    prefix = QUERY_INSTRUCT if instruct else ""
    texts = list(dict.fromkeys([prefix + query, prefix + (query_de or query)]))
    try:
        vectors = client.embed(texts)
    except client.LLMUnavailable:
        log.warning("query embedding failed: full-text search only")
        return None
    return vectors[0], vectors[-1]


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
) -> list[SourceChunk]:
    w = weights or WEIGHTS
    params = {
        "as_of": as_of,
        "qv": vector_literal(vectors[0]) if vectors else None,
        "qv_de": vector_literal(vectors[1]) if vectors else None,
        "vaccines": list(vaccines),
        "q_de": query_de or "",
        "w_q": w.question,
        "w_de": w.german,
        "w_tag": w.vaccine,
        "w_lex": w.fulltext if vectors else 1.0,  # without vectors full text is all there is
        "k": k * EDITIONS,  # room for the language copies pick_editions drops
        "snapshot": snapshot,
    }
    rows = conn.execute(SQL, params).fetchall()
    hits = [row_to_chunk(row, score=float(row[-1])) for row in rows]
    return (pick_editions(hits, lang) if editions else hits)[:k]


EDITION_SUFFIX = {"fr": "-FR", "it": "-IT"}  # other languages read the German original


def edition_of(doc: str) -> str:
    """D01-FR and D01-IT are the French and Italian editions of D01 (same pages)."""
    return doc.split("-")[0]


def pick_editions(hits: list[SourceChunk], lang: str | None) -> list[SourceChunk]:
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
        out += [h for h in group if h.doc == chosen]
    return out
