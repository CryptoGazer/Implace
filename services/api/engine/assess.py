"""Engine entry points."""

from datetime import date
from functools import cache

from contracts import Profile, VaccinationRecord
from engine.context import Ctx
from engine.outcome import Outcome
from engine.rulebook import RuleBook
from engine.vaccines import covid19, dtp, influenza

EVALUATORS = {
    "dtp": dtp.evaluate,
    "influenza": influenza.evaluate,
    "covid19": covid19.evaluate,
}


@cache
def rulebook() -> RuleBook:
    return RuleBook.load()


def evaluate_vaccine(
    vaccine: str,
    profile: Profile,
    records: list[VaccinationRecord],
    as_of: date,
    canton: str,
    answers: dict[str, bool | None],
) -> Outcome:
    """Indication and schedule of one vaccine; `asked` lists the unknown facts it consulted."""
    ctx = Ctx.build(profile, records, as_of, canton, rulebook(), answers)
    out = EVALUATORS[vaccine](ctx)
    out.asked = set(ctx.asked)
    return out
