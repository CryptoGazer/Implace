"""Counter questions: parsing (AI) and answers (rules or RAG)."""

from typing import Literal

from pydantic import BaseModel, Field

from contracts.citations import Citation
from contracts.enums import AskTopic, Condition, Intent, Lang, VaccineId
from contracts.records import Profile


class ParsedQuestion(BaseModel):
    """Facts extracted from a free-text question in any of the 5 languages. Codes only.

    conds holds only conditions the question states explicitly: the parser must never guess one,
    because a condition can turn "pharmacy may vaccinate" into "doctor required".
    """

    intent: Intent
    vaccines: list[VaccineId] = []
    age: int | None = Field(default=None, ge=0, le=120)
    canton: str | None = Field(default=None, min_length=2, max_length=2)
    conds: list[Condition] = []
    asks: list[AskTopic] = []
    q_de: str  # the question in German, for full-text search over the German documents


class AskRequest(BaseModel):
    question: str
    lang: Lang
    profile: Profile | None = None


class Claim(BaseModel):
    """One sentence of a RAG answer and the citation that backs it."""

    text: str
    citation_id: str


class AskResult(BaseModel):
    """kind 'unknown' = the documents do not answer it; the UI says so instead of guessing."""

    kind: Literal["rules", "rag", "unknown"]
    answer: str
    citations: list[Citation] = []
    claims: list[Claim] = []
    parsed: ParsedQuestion | None = None  # what we understood, shown to the pharmacist as chips
    snapshot_id: str
