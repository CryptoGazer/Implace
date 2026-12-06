"""Without any documentation, a missing entry is not a missing dose (D03: unknown status).

With a booklet, a vaccine missing from it counts as not given, as before. Without one (skipped,
unreadable), the pharmacist is asked what the person remembers: "never" makes the catch-up a
fact, a remembered dose needs its record, and an unknown history stays INFO_MISSING.
"""

from engine import facts as F
from engine.context import Ctx
from engine.outcome import Outcome


def no_doses_known(ctx: Ctx, out: Outcome) -> bool:
    """For a vaccine without doses: True if the person reports none (go on as "no doses");
    False if the history is unknown, and then `out` keeps INFO_MISSING with the reason."""
    if ctx.documented():
        return True
    other = ctx.fact(F.OTHER_DOSES.format(vaccine=out.vaccine))
    if other is False:
        return True
    out.reason("NO_RECORDS" if other is None else "DOSES_NOT_DOCUMENTED")
    return False


def season_dose_reported(ctx: Ctx, out: Outcome) -> bool | None:
    """No recorded dose this season: use the answer first, the booklet as a fallback."""
    fact = F.THIS_SEASON.format(vaccine=out.vaccine)
    if fact in ctx.known or fact in ctx.skipped:
        return ctx.fact(fact)
    if ctx.documented():
        return False
    return ctx.fact(fact)
