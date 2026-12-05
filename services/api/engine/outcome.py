"""Result of one vaccine before canton, coverage and safety are applied."""

from dataclasses import dataclass, field
from datetime import date

from contracts import (
    CalcStep,
    Citation,
    Conflict,
    Coverage,
    CoverageChange,
    DoctorReason,
    Permission,
    VaccinationStatus,
)

ACTIONABLE = {
    VaccinationStatus.BOOSTER_DUE,
    VaccinationStatus.CATCH_UP_NEEDED,
    VaccinationStatus.SERIES_IN_PROGRESS,
    VaccinationStatus.INFO_MISSING,
    VaccinationStatus.UNREADABLE_ENTRY,
}


@dataclass
class Outcome:
    vaccine: str
    status: VaccinationStatus = VaccinationStatus.INFO_MISSING
    due_date: date | None = None
    indicated: bool = False  # recommended for this person (drives coverage and permission)
    reasons: list[str] = field(default_factory=list)
    rule_ids: list[str] = field(default_factory=list)
    calculation: list[CalcStep] = field(default_factory=list)
    doctor_reasons: list[DoctorReason] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    asked: set[str] = field(default_factory=set)
    permission: Permission = Permission.UNKNOWN
    coverage: Coverage = Coverage.UNKNOWN
    coverage_change: CoverageChange | None = None
    extra_citations: list[Citation] = field(default_factory=list)  # not from the rulebook
    conflict_details: list[Conflict] = field(default_factory=list)

    @property
    def actionable(self) -> bool:
        """Something may be given now or soon: only then do referral reasons matter."""
        return self.status in ACTIONABLE

    def use(self, rule_id: str) -> None:
        if rule_id not in self.rule_ids:
            self.rule_ids.append(rule_id)

    def step(self, step: str, value: object, rule_id: str | None = None) -> None:
        self.calculation.append(CalcStep(step=step, value=str(value), rule_id=rule_id))
        if rule_id:
            self.use(rule_id)

    def reason(self, code: str) -> None:
        if code not in self.reasons:
            self.reasons.append(code)

    def doctor(self, why: DoctorReason, rule_id: str | None = None) -> None:
        if why not in self.doctor_reasons:
            self.doctor_reasons.append(why)
        if rule_id:
            self.use(rule_id)
