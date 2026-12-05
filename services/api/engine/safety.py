"""Situations where the pharmacy may vaccinate only on medical order (D03, Art. 4a 1bis KLV)."""

from contracts import DoctorReason
from engine import facts as F
from engine.context import Ctx
from engine.outcome import Outcome

IMMUNO = "safety.immunodeficiency"
UNKNOWN = "safety.unknown_status"
PREGNANCY = "safety.pregnancy"


def apply(ctx: Ctx, out: Outcome) -> None:
    reported = ctx.reported(out.vaccine)
    if reported:
        out.reason("SELF_REPORTED_DOSE")
    if not out.actionable:
        return
    if not ctx.documented() or reported:
        out.doctor(DoctorReason.UNKNOWN_STATUS, UNKNOWN)
    if ctx.fact(F.PREGNANT):
        out.doctor(DoctorReason.PREGNANCY, PREGNANCY)
    if ctx.fact(F.IMMUNODEFICIENCY):
        out.doctor(DoctorReason.IMMUNODEFICIENCY, IMMUNO)
