"""Everything one evaluation needs, plus a record of which unknown facts were consulted."""

from dataclasses import dataclass, field
from datetime import date

from contracts import Evidence, Profile, VaccinationRecord
from contracts.products import eligible_antigens
from engine import facts as F
from engine.dates import age_on, record_range
from engine.rulebook import RuleBook


def existing(
    records: list[VaccinationRecord], as_of: date, birth: date | None = None
) -> list[VaccinationRecord]:
    """Records that could exist on the assessment day: a later date did not happen yet."""
    result = []
    for record in records:
        if record.date:
            first, last = record_range(record)
            if first > as_of or (birth and last < birth):
                continue
        credited = eligible_antigens(record.product_raw, record.antigens)
        if credited != record.antigens:
            record = record.model_copy(update={"antigens": credited})
        result.append(record)
    return result


@dataclass
class Ctx:
    profile: Profile
    records: list[VaccinationRecord]
    as_of: date
    canton: str
    book: RuleBook
    known: dict[str, bool]
    asked: set[str] = field(default_factory=set)
    skipped: frozenset[str] = frozenset()

    @classmethod
    def build(cls, profile, records, as_of, canton, book, answers) -> "Ctx":
        # Answers to earlier follow-up questions first: what the profile states now wins.
        known: dict[str, bool] = {k: v for k, v in answers.items() if v is not None}
        known.update({F.CONDITION_FACTS[c]: True for c in profile.conditions})
        if profile.pregnant is not None:
            known[F.PREGNANT] = profile.pregnant
        if profile.sex == "m":
            known[F.PREGNANT] = False
        if F.PREGNANT not in known:
            p = book.params("safety.pregnancy")
            age = age_on(profile.birth_date, as_of)
            if age > p["ask_until_age"] or age < p.get("ask_from_age", 0):
                known[F.PREGNANT] = False  # not asked outside these ages
        return cls(
            profile,
            existing(records, as_of, profile.birth_date),
            as_of,
            canton.upper(),
            book,
            known,
            skipped=frozenset(fact for fact, value in answers.items() if value is None),
        )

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

    def documented(self) -> bool:
        """At least one dated entry from a document: undated ones need confirmation, and what
        the person reports ("lt. Pat.", a dose named in the question) documents nothing."""
        return any(
            r.date is not None and r.evidence != Evidence.SELF_REPORTED for r in self.records
        )

    def reported(self, vaccine: str) -> bool:
        """A dose of this vaccine only the person reports: it counts for the schedule, but the
        status stays undocumented (D03: unknown status -> doctor)."""
        return any(r.evidence == Evidence.SELF_REPORTED for r in self.doses(vaccine))

    def doses(self, vaccine: str) -> list[VaccinationRecord]:
        """Dated records containing the antigen, oldest first (by earliest possible day)."""
        dated = [r for r in self.records if vaccine in r.antigens and r.date is not None]
        return sorted(dated, key=lambda r: record_range(r)[0])
