"""Everything one evaluation needs, plus a record of which unknown facts were consulted."""

from dataclasses import dataclass, field
from datetime import date

from contracts import Profile, VaccinationRecord
from engine import facts as F
from engine.dates import age_on, record_range
from engine.rulebook import RuleBook


@dataclass
class Ctx:
    profile: Profile
    records: list[VaccinationRecord]
    as_of: date
    canton: str
    book: RuleBook
    known: dict[str, bool]
    asked: set[str] = field(default_factory=set)

    @classmethod
    def build(cls, profile, records, as_of, canton, book, answers) -> "Ctx":
        known: dict[str, bool] = {F.CONDITION_FACTS[c]: True for c in profile.conditions}
        if profile.pregnant is not None:
            known[F.PREGNANT] = profile.pregnant
        if profile.sex == "m":
            known[F.PREGNANT] = False
        known.update({k: v for k, v in answers.items() if v is not None})
        if F.PREGNANT not in known:
            limit = book.params("safety.pregnancy")["ask_until_age"]
            if age_on(profile.birth_date, as_of) > limit:
                known[F.PREGNANT] = False  # not asked beyond this age
        return cls(profile, records, as_of, canton.upper(), book, known)

    @property
    def age(self) -> int:
        return age_on(self.profile.birth_date, self.as_of)

    def age_at(self, on: date) -> int:
        return age_on(self.profile.birth_date, on)

    def fact(self, name: str) -> bool | None:
        """Known value or None; unknown facts are remembered so follow-up can ask about them."""
        if name in self.known:
            return self.known[name]
        self.asked.add(name)
        return None

    def doses(self, vaccine: str) -> list[VaccinationRecord]:
        """Dated records containing the antigen, oldest first (by earliest possible day)."""
        dated = [r for r in self.records if vaccine in r.antigens and r.date is not None]
        return sorted(dated, key=lambda r: record_range(r)[0])
