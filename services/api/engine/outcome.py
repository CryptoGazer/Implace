"""Result of one vaccine before canton, coverage and safety are applied."""

from dataclasses import dataclass, field
from datetime import date

from contracts import CalcStep, DoctorReason, VaccinationStatus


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
