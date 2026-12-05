"""May this pharmacy give the vaccine: the pharmacy canton's rule (cantonal table T01).

The cantonal text is compared with the pharmaSuisse overview (D04); when they disagree the
canton decides (D04 header) and the vaccine is flagged as a source conflict.
"""

from functools import cache

from cantons.parser import load_cantons_json
from contracts import Citation, Conflict, DoctorReason, Permission
from contracts.cantons import CantonData, CantonPermission, CantonRule
from engine import facts as F
from engine.context import Ctx
from engine.outcome import Outcome
from engine.rulebook import RULES_DIR

PREVAILS = "canton.conflict.cantonal_prevails"
AUTOIMMUNE_MARK = "autoimmune"


@cache
def cantons() -> CantonData:
    return load_cantons_json(RULES_DIR / "cantons.json")


def canton_vaccine(vaccine: str) -> str:
    return "meningococcal" if vaccine.startswith("men_") else vaccine


def find_rule(canton: str, vaccine: str) -> CantonRule | None:
    cv = canton_vaccine(vaccine)
    return next((r for r in cantons().rules if r.canton == canton and r.vaccine.value == cv), None)


def general_conditions(canton: str) -> str | None:
    row = next((c for c in cantons().conditions if c.canton == canton), None)
    return row.general_conditions if row else None


def _citation(ctx: Ctx, rule: CantonRule, rule_id: str) -> Citation:
    doc = ctx.book.documents["T01"]
    return Citation(
        id=f"{rule_id}:0",
        doc="T01",
        title=rule.source.title,
        version=rule.status,
        date=rule.source.date_raw or doc.date,
        section=f"{rule.canton} / {rule.vaccine.value}",
        quote=rule.note or general_conditions(rule.canton) or rule.permission.value,
        url=rule.source.url,
    )


def apply(ctx: Ctx, out: Outcome, has_doses: bool) -> None:
    rule = find_rule(ctx.canton, out.vaccine)
    if rule is None:
        out.permission = Permission.UNKNOWN
        return
    rule_id = f"canton.{ctx.canton}.{rule.vaccine.value}"
    out.use(rule_id)
    out.extra_citations.append(_citation(ctx, rule, rule_id))

    if rule.permission != rule.pharmasuisse_permission:
        out.permission = Permission.CONFLICT
        out.use(PREVAILS)
        conflict_id = f"{ctx.canton}-{out.vaccine}"
        out.conflicts.append(conflict_id)
        out.conflict_details.append(
            Conflict(
                id=conflict_id,
                vaccine=out.vaccine,
                sources=[f"{rule_id}:0", f"{PREVAILS}:0"],
                resolution="CANTONAL_TEXT_PREVAILS",
            )
        )
        if out.actionable:
            out.doctor(DoctorReason.SOURCE_CONFLICT)
        return

    if rule.permission == CantonPermission.NOT_LISTED:
        out.permission = Permission.NOT_ALLOWED
    elif rule.permission == CantonPermission.FOLLOW_UP_ONLY:
        out.permission = Permission.FOLLOW_UP_ONLY
        if not has_doses and out.actionable:
            out.doctor(DoctorReason.CANTON_NOT_ALLOWED)  # the first dose is the doctor's
            out.reason("FIRST_DOSE_BY_DOCTOR")
        return
    elif rule.min_age is not None and ctx.age < rule.min_age:
        out.permission = Permission.NOT_ALLOWED
        out.reason("BELOW_CANTON_MIN_AGE")
    else:
        out.permission = Permission.ALLOWED

    if out.permission == Permission.NOT_ALLOWED:
        if out.actionable:
            out.doctor(DoctorReason.CANTON_NOT_ALLOWED)
        return

    conditions = (general_conditions(ctx.canton) or "").lower()
    if out.actionable and AUTOIMMUNE_MARK in conditions and ctx.fact(F.AUTOIMMUNE):
        out.permission = Permission.NOT_ALLOWED
        out.doctor(DoctorReason.CANTON_EXCLUSION_AUTOIMMUNE)
