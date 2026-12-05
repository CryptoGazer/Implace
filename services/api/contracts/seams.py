"""Functions where the team's parts meet. Owners replace bodies only, never signatures.

`assess` runs the rules engine. `parse_question` runs the parse model when NEBIUS_API_KEY is
set (else the B2 mock, as for CI); the other AI seams still return the B2 mock.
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
    return ExtractResult(
        entries=load_b2().request.records, warnings=[], snapshot_id=MOCK_SNAPSHOT_ID
    )


def parse_question(text: str, lang: Lang) -> ParsedQuestion:
    """Raises llm.client.LLMUnavailable if the parse model and its fallback both fail."""
    from llm import questions  # the AI layer imports contracts

    if not questions.live():
        return load_b2().parsed
    return questions.parse_question(text, lang)


def search_kb(
    query: str, query_de: str, as_of: date, vaccines: list[VaccineId]
) -> list[SourceChunk]:
    return []


def answer_rag(question: str, lang: Lang, chunks: list[SourceChunk]) -> AskResult:
    return load_b2().ask
