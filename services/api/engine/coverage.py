"""Does basic insurance (OKP) pay: Art. 12a KLV (D02) and the medical-order cases (D03)."""

from contracts import Coverage, DoctorReason
from engine import facts as F
from engine.context import Ctx
from engine.outcome import Outcome

ONLY_12A = "coverage.art12a_only"
ORDER = "coverage.medical_order"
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
    if out.vaccine == "rsv" and ctx.known.get(F.PREGNANT) is not True:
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
        out.coverage = Coverage.COVERED
    if out.indicated and out.vaccine in PRODUCT_LIMITS:
        out.use(PRODUCT_LIMITS[out.vaccine])
