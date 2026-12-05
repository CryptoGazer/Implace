"""Functions where the team's parts meet. Owners replace bodies only, never signatures.

`assess` runs the rules engine. `extract_booklet` and `parse_question` run the vision and parse
models when NEBIUS_API_KEY is set (else the B2 mock, as for CI); search_kb and answer_rag
still return the B2 mock.
"""

from datetime import date

from pydantic import BaseModel

from contracts.admin import SourceChunk
from contracts.assess import AssessResult
from contracts.booklet import ExtractResult
from contracts.enums import Lang, VaccineId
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
    facts: dict[str, bool] | None = None,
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
    """Vaccinations typed from the booklet, one per line (design: BookletText), for when the
    photos were not read. Same result as extract_booklet; the records have source 'manual'.
    The B2 mock until the text reader is connected (proposed in chat 2026-12-05 12:10)."""
    return ExtractResult(
        entries=load_b2().request.records, warnings=[], snapshot_id=MOCK_SNAPSHOT_ID
    )


def parse_question(text: str, lang: Lang) -> ParsedQuestion:
    """Raises llm.client.LLMUnavailable if the parse model and its fallback both fail."""
    from llm import client, questions  # the AI layer imports contracts

    if not client.live():
        return load_b2().parsed
    return questions.parse_question(text, lang)


def search_kb(
    query: str, query_de: str, as_of: date, vaccines: list[VaccineId]
) -> list[SourceChunk]:
    return []


def answer_rag(question: str, lang: Lang, chunks: list[SourceChunk]) -> AskResult:
    return load_b2().ask
