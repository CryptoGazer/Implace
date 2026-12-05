"""Engine input and output. The engine returns codes only, never free text."""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from contracts.citations import Citation
from contracts.enums import Coverage, DoctorReason, Permission, VaccinationStatus, VaccineId
from contracts.records import Profile, VaccinationRecord


class CalcStep(BaseModel):
    """One line of the "Show calculation" trace."""

    step: str
    value: str
    rule_id: str | None = None


class CoverageChange(BaseModel):
    """Coverage that applies from a known future date (e.g. new KLV rules on 1 Jan 2027)."""

    model_config = ConfigDict(extra="forbid")

    coverage: Coverage
    valid_from: date


class VaccineAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vaccine: VaccineId
    status: VaccinationStatus
    due_date: date | None = None
    permission: Permission
    coverage: Coverage
    coverage_change: CoverageChange | None = None
    doctor_required: bool
    doctor_reasons: list[DoctorReason] = []
    reasons: list[str] = []
    rule_ids: list[str] = []
    calculation: list[CalcStep] = []
    citations: list[str] = []
    conflicts: list[str] = []


class FollowUpQuestion(BaseModel):
    """A question asked only if its answer changes the result."""

    id: str
    fact: str
    priority: int
    vaccines: list[VaccineId] = []
    # The concrete conditions the question is about, verbatim from `citation`: yes if any applies.
    conditions: list[str] = []
    citation: str | None = None


class Conflict(BaseModel):
    id: str
    vaccine: VaccineId
    sources: list[str]
    resolution: str


class AssessRequest(BaseModel):
    profile: Profile
    records: list[VaccinationRecord] = []
    as_of: date
    pharmacy_canton: str = Field(min_length=2, max_length=2)
    # Answers to follow-up questions: fact id -> yes/no (ids from AssessResult.questions).
    facts: dict[str, bool | None] = {}


class AssessResult(BaseModel):
    vaccines: list[VaccineAssessment]
    questions: list[FollowUpQuestion]
    conflicts: list[Conflict]
    citations: dict[str, Citation]
    snapshot_id: str
