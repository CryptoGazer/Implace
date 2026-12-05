"""Meningococcal ACWY (1 dose) and B (2 doses) for adolescents, catch-up until the 20th
birthday (D01 1.3 d). Risk-group indications (D01 3.1) are left to the doctor."""

from contracts import VaccinationStatus
from engine.context import Ctx
from engine.dates import add, record_range
from engine.history import no_doses_known
from engine.outcome import Outcome
from engine.series import has_valid_pair, too_short

INDICATION = "meningococcal.indication.adolescents"
SERIES = {"men_acwy": "men_acwy.single_dose", "men_b": "men_b.series"}


def _evaluate(ctx: Ctx, vaccine: str) -> Outcome:
    out = Outcome(vaccine)
    p = ctx.book.params(INDICATION)
    if not p["from_age"] <= ctx.age < p["catch_up_until_age"]:
        out.status = VaccinationStatus.NOT_INDICATED
        return out
    out.use(INDICATION)
    out.reason("ADOLESCENT_CATCH_UP" if ctx.age > 15 else "ADOLESCENT")
    out.indicated = True

    rule = SERIES[vaccine]
    s = ctx.book.params(rule)
    doses = ctx.doses(vaccine)
    out.use(rule)
    if not doses:
        if not no_doses_known(ctx, out):
            return out
        out.status = VaccinationStatus.CATCH_UP_NEEDED
        out.reason("NO_DOSES")
    elif len(doses) < s["doses"]:
        last = record_range(doses[-1])[1]
        due = add(last, months=s["interval_months"])
        out.step(f"dose_{len(doses)}", last.isoformat(), rule)
        out.step("add_interval", f"+{s['interval_months']}m", rule)
        out.step("due", due.isoformat())
        out.due_date = due
        out.status = VaccinationStatus.SERIES_IN_PROGRESS
        out.reason("NEXT_DOSE_DUE")
    elif s["doses"] > 1 and not has_valid_pair(doses, s["interval_months"]):
        too_short(out, doses, s["interval_months"], rule)
    else:
        out.status = VaccinationStatus.UP_TO_DATE
        out.reason("SERIES_COMPLETE")
    return out


def evaluate_acwy(ctx: Ctx) -> Outcome:
    return _evaluate(ctx, "men_acwy")


def evaluate_b(ctx: Ctx) -> Outcome:
    return _evaluate(ctx, "men_b")
