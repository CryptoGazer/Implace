"""Counter questions: parsing (AI) and answers (rules or RAG)."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from contracts.assess import AssessResult
from contracts.citations import Citation
from contracts.enums import AskTopic, Condition, Intent, Lang, VaccineId
from contracts.records import Profile, VaccinationRecord


class ParsedQuestion(BaseModel):
    """Facts extracted from a free-text question in any of the 5 languages. Codes only.

    conds holds only conditions the question states explicitly: the parser must never guess one,
    because a condition can turn "pharmacy may vaccinate" into "doctor required".
    """

    intent: Intent
    vaccines: list[VaccineId] = []
    # Vaccines the question names that are not in VaccineId (e.g. "Gelbfieber"), as written.
    # Never map them to a VaccineId: the assistant answers "not in our sources" for these.
    other_vaccines: list[str] = []
    age: int | None = Field(default=None, ge=0, le=120)
    canton: str | None = Field(default=None, min_length=2, max_length=2)
    conds: list[Condition] = []
    fact_updates: dict[str, bool] = {}  # explicit statements in this question
    asks: list[AskTopic] = []
    q_de: str  # the question in German, for full-text search over the German documents
    # Sex only when a word states it ("Frau", "Patientin", "Monsieur", "pregnant"): never from a
    # first name or a generic masculine ("Patient"). Same type as Profile.sex (agreed 05.12).
    sex: Literal["f", "m", "x"] | None = None


class AskRequest(BaseModel):
    """A counter question plus the session context the assistant already has."""

    question: str
    lang: Lang
    profile: Profile | None = None  # from the form or the booklet; else built from the question
    records: list[VaccinationRecord] = []  # confirmed booklet entries
    pharmacy_canton: str | None = Field(default=None, min_length=2, max_length=2)
    as_of: date | None = None  # defaults to the server's AS_OF_DATE / today
    facts: dict[str, bool | None] = {}  # None: explicitly unknown
    # From an earlier /api/parse: given, the question is not parsed again (and no model is called).
    parsed: ParsedQuestion | None = None
    # The screen already holds this question's doses (AskResult.told, after the pharmacist chose
    # between them and the booklet): the question is not read for doses again.
    question_doses_given: bool = False


# What the assistant does with a question: "unknown" (out of scope, or only vaccines outside our
# sources), "rules" (engine), "rag" (documents), "rules+rag" (engine plus the documents' answer).
Plan = Literal["unknown", "rules", "rag", "rules+rag"]


class ParseResult(BaseModel):
    """Step one of the assistant: what the question says and which steps follow."""

    parsed: ParsedQuestion
    plan: Plan
    snapshot_id: str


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
    # Decision questions: the engine's result for the vaccines asked about (all if none named).
    assessment: AssessResult | None = None
    # Facts the engine needs before it can answer; the UI asks for them.
    missing: list[Literal["age", "canton"]] = []
    # Doses this question named that the records did not hold (self-reported), for the screen
    # to send with the next question about the same person (bugs.md CTX-2).
    told: list[VaccinationRecord] = []
    snapshot_id: str
