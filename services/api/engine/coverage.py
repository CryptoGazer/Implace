"""Does basic insurance (OKP) pay: Art. 12a KLV (D02), the medical-order cases and the start
of pharmacy vaccination without medical order on 1 Jan 2027 (D03)."""

from contracts import Coverage, CoverageChange, DoctorReason
from engine.context import Ctx
from engine.outcome import Outcome

ONLY_12A = "coverage.art12a_only"
ORDER = "coverage.medical_order"
WITHOUT_ORDER = "coverage.pharmacy_without_order"
RSV = "coverage.rsv_not_covered"
PRODUCT_LIMITS = {
    "pneumococcal": "coverage.pneumococcal_pcv_only",
    "zoster": "coverage.zoster_subunit",
}
MIN_AGE = "safety.min_age_16"

# Doctor reasons that are Art. 4a 1bis KLV cases: paid, but only on medical order.
NEEDS_ORDER = {
    DoctorReason.PREGNANCY,
    DoctorReason.IMMUNODEFICIENCY,
    DoctorReason.UNKNOWN_STATUS,
    DoctorReason.CATCH_UP_BASIC_DTP,
}


def apply(ctx: Ctx, out: Outcome) -> None:
    if out.vaccine == "rsv" and "RSV_MATERNAL" in out.reasons and not out.indicated:
        out.coverage = Coverage.UNKNOWN
        return
    if out.vaccine == "rsv" and "RSV_MATERNAL" not in out.reasons:
        out.coverage = Coverage.NOT_COVERED
        out.use(RSV)
    elif not out.indicated:
        out.coverage = Coverage.NOT_COVERED
        out.use(ONLY_12A)
    elif ctx.age < 16:
        out.coverage = Coverage.COVERED_ONLY_WITH_MEDICAL_ORDER
        out.use(MIN_AGE)
    elif NEEDS_ORDER & set(out.doctor_reasons):
        out.coverage = Coverage.COVERED_ONLY_WITH_MEDICAL_ORDER
        out.use(ORDER)
    else:
        _without_order(ctx, out)
    if out.indicated and out.vaccine in PRODUCT_LIMITS:
        out.use(PRODUCT_LIMITS[out.vaccine])


def _without_order(ctx: Ctx, out: Outcome) -> None:
    """Paid without medical order only from the day the KLV change takes effect; before that
    the same pharmacy vaccination is paid on medical order, and the change is announced."""
    out.use(WITHOUT_ORDER)
    start = ctx.book.params(WITHOUT_ORDER)["valid_from"]
    if ctx.as_of >= start:
        out.coverage = Coverage.COVERED
        return
    out.coverage = Coverage.COVERED_ONLY_WITH_MEDICAL_ORDER
    out.coverage_change = CoverageChange(coverage=Coverage.COVERED, valid_from=start)
