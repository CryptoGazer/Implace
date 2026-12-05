"""Multi-dose series: is a set of booklet entries a complete series?"""

from contracts import VaccinationRecord, VaccinationStatus
from engine.dates import add, record_range
from engine.outcome import Outcome


def far_enough(earlier: VaccinationRecord, later: VaccinationRecord, months: int) -> bool:
    """Could `later` have been given at least `months` after `earlier`? Imprecise booklet
    dates get the benefit of the doubt: only a gap that is short for sure fails."""
    return record_range(later)[1] >= add(record_range(earlier)[0], months=months)


def has_valid_pair(doses: list[VaccinationRecord], months: int) -> bool:
    """Two doses at least `months` apart exist among `doses` (oldest first)."""
    return any(far_enough(a, b, months) for i, a in enumerate(doses) for b in doses[i + 1 :])


def too_short(out: Outcome, doses: list[VaccinationRecord], months: int, rule: str) -> None:
    """Enough entries, but closer together than the schedule allows: the pharmacist checks them."""
    out.step("dose_1", record_range(doses[0])[0].isoformat(), rule)
    out.step(f"dose_{len(doses)}", record_range(doses[-1])[1].isoformat(), rule)
    out.step("min_interval", f"+{months}m", rule)
    out.status = VaccinationStatus.INFO_MISSING
    out.reason("INTERVAL_TOO_SHORT")
