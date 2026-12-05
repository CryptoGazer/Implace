"""Counter questions: parsing (AI) and answers (rules or RAG)."""

from typing import Literal

from pydantic import BaseModel

from contracts.citations import Citation
from contracts.enums import Lang, VaccineId
from contracts.records import Profile


class ParsedQuestion(BaseModel):
    """Facts extracted from a free-text question; field names agreed with Pasha."""

    intent: str
    vaccines: list[VaccineId] = []
    age: int | None = None
    canton: str | None = None
    conds: list[str] = []
    asks: list[str] = []
    q_de: str


class AskRequest(BaseModel):
    question: str
    lang: Lang
    profile: Profile | None = None


class AskResult(BaseModel):
    kind: Literal["rules", "rag", "unknown"]
    answer: str
    citations: list[Citation] = []
    snapshot_id: str
