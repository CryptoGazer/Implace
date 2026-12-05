"""Builders for engine tests: profiles and booklet records in a few characters."""

from datetime import date

from contracts import DatePrecision, Evidence, Profile, VaccinationRecord

AS_OF = date(2026, 12, 5)


def dose(vaccine: str, when: str, evidence: str = "documented") -> VaccinationRecord:
    """`when` is 'YYYY-MM-DD', 'YYYY-MM' or 'YYYY' like booklet dates."""
    parts = [int(p) for p in when.split("-")]
    precision = {3: DatePrecision.DAY, 2: DatePrecision.MONTH, 1: DatePrecision.YEAR}[len(parts)]
    d = date(parts[0], parts[1] if len(parts) > 1 else 1, parts[2] if len(parts) > 2 else 1)
    return VaccinationRecord(
        id=f"{vaccine}-{when}",
        antigens=[vaccine],
        date=d,
        date_precision=precision,
        evidence=Evidence(evidence),
    )


def person(birth: str, sex: str = "f", **kw) -> Profile:
    return Profile(birth_date=date.fromisoformat(birth), sex=sex, **kw)
