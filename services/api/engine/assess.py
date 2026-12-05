"""Engine entry points."""

from datetime import date
from functools import cache

from contracts import Profile, VaccinationRecord
from engine.context import Ctx
from engine.outcome import Outcome
from engine.rulebook import RuleBook
from engine.vaccines import covid19, dtp, influenza, meningococcal, pneumococcal, rsv, tbe, zoster

EVALUATORS = {
    "dtp": dtp.evaluate,
    "influenza": influenza.evaluate,
    "covid19": covid19.evaluate,
    "tbe": tbe.evaluate,
    "zoster": zoster.evaluate,
    "pneumococcal": pneumococcal.evaluate,
    "rsv": rsv.evaluate,
    "men_acwy": meningococcal.evaluate_acwy,
    "men_b": meningococcal.evaluate_b,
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
