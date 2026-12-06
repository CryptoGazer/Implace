"""Functions where the team's parts meet. Owners replace bodies only, never signatures.

`assess` runs the rules engine. With NEBIUS_API_KEY set, `extract_booklet` and `parse_question`
run the vision and parse models, `extract_booklet_text` reads entries typed by hand, `search_kb`
searches the knowledge base in DATABASE_URL (filled by `make ingest`) and `answer_rag` answers
from the passages with verified quotes. Without a key (CI, offline) they return the B2 mock,
and search_kb returns no passages.
"""

from datetime import date

from pydantic import BaseModel

from contracts.admin import SourceChunk
from contracts.assess import AssessResult
from contracts.booklet import ExtractResult
from contracts.enums import AskTopic, Lang, VaccineId
from contracts.fixtures import MOCK_SNAPSHOT_ID, load_b2
from contracts.questions import AskResult, ParsedQuestion
from contracts.records import Profile, VaccinationRecord


class Snapshot(BaseModel):
    """Published knowledge snapshot the engine runs on (rules, cantons, citations)."""

    id: str


# --- Timur: rules engine ---------------------------------------------------


def load_snapshot() -> Snapshot:
    from engine.assess import snapshot_id

    return Snapshot(id=snapshot_id())


def assess(
    profile: Profile,
    records: list[VaccinationRecord],
    as_of: date,
    pharmacy_canton: str,
    snapshot: Snapshot | None = None,
    facts: dict[str, bool | None] | None = None,
) -> AssessResult:
    """Rules engine. `facts` holds the answers to earlier follow-up questions."""
    from engine.assess import assess as run_engine  # the engine imports contracts

    return run_engine(profile, records, as_of, pharmacy_canton, facts)


# --- Pasha: AI and knowledge base ------------------------------------------


def extract_booklet(images: list[bytes]) -> ExtractResult:
    """Never raises for a bad photo or a model outage: those come back as warnings."""
    from llm import client  # the AI layer imports contracts

    if not client.live():
        return ExtractResult(
            entries=load_b2().request.records, warnings=[], snapshot_id=MOCK_SNAPSHOT_ID
        )
    from app.settings import as_of
    from booklet import reader

    return reader.extract(images, today=as_of(), snapshot_id=load_snapshot().id)


def extract_booklet_text(text: str, lang: Lang, as_of: date) -> ExtractResult:
    """Booklet entries the pharmacist typed because a photo could not be read (chat 12:10).

    The same ExtractResult as for photos, records with source "manual" and ids t1, t2, ...
    Without a key: the B2 mock with MOCK_SNAPSHOT_ID, which the route answers with 503 as for
    photos. Raises llm.client.LLMUnavailable if the text model and its fallback both fail.
    """
    from llm import client  # the AI layer imports contracts

    if not client.live():
        return ExtractResult(
            entries=load_b2().request.records, warnings=[], snapshot_id=MOCK_SNAPSHOT_ID
        )
    from booklet import text as typed

    return typed.extract(text, lang, as_of, snapshot_id=load_snapshot().id)


def parse_question(text: str, lang: Lang) -> ParsedQuestion:
    """Raises llm.client.LLMUnavailable if the parse model and its fallback both fail."""
    from llm import client, questions  # the AI layer imports contracts

    if not client.live():
        return load_b2().parsed
    return questions.parse_question(text, lang)


def search_kb(
    query: str,
    query_de: str,
    as_of: date,
    vaccines: list[VaccineId],
    lang: Lang | None = None,
    asks: list[AskTopic] | None = None,
) -> list[SourceChunk]:
    """Top passages of the active snapshot. [] without a key or without DATABASE_URL.

    With the question's language: one edition per page, the question's own where D01 has one
    (else every edition comes back and answer_rag picks). `asks` ranks the sections a topic
    needs (kb/search.py TOPICS: co-administration -> intervals between vaccinations).
    Raises kb.store.KnowledgeBaseUnavailable if the database is configured but unreachable:
    an outage must not pass for "the documents do not say".
    """
    from llm import client  # the AI layer imports contracts

    if not client.live():
        return []
    from app.settings import get_settings
    from kb import search, store

    if not get_settings().database_url:
        return []
    vectors = search.embed_queries(query, query_de)
    topics = [str(a) for a in asks or []]
    if lang is not None:
        return store.run(
            lambda conn: search.search(
                conn, query_de or query, as_of, [str(v) for v in vaccines], vectors,
                lang=str(lang), asks=topics,
            )
        )  # fmt: skip
    # Every language edition of a page: answer_rag knows the question's language and keeps one.
    return store.run(
        lambda conn: search.search(
            conn,
            query_de or query,
            as_of,
            [str(v) for v in vaccines],
            vectors,
            k=search.TOP_K * search.EDITIONS,
            editions=False,
            asks=topics,
        )
    )


def warm_search(question: str) -> None:
    """Start embedding the question while it is parsed (kb.search.prefetch), so that the
    documents' search after the parse does not wait for it. No-op without a key or database."""
    from llm import client  # the AI layer imports contracts

    if not client.live():
        return
    from app.settings import get_settings
    from kb import search

    if get_settings().database_url:
        search.prefetch(question)


def answer_rag(
    question: str, lang: Lang, chunks: list[SourceChunk], context: str | None = None
) -> AskResult:
    """`context`: who is at the counter, without a name (app/routes/ask.py person_context), so
    the documents' answer gives the rule for this person instead of a general one that reads
    like a contradiction of the engine. Raises llm.client.LLMUnavailable if the RAG model and
    its fallback both fail."""
    from llm import client  # the AI layer imports contracts

    if not client.live():
        return load_b2().ask
    from kb import search, store
    from llm import rag

    snapshot = store.cached_active_snapshot() or load_snapshot().id
    chunks = search.pick_editions(chunks, str(lang))[: search.TOP_K]
    return rag.answer(question, lang, chunks, snapshot, context)
