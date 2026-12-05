"""Code lists shared by the engine, the AI layer and the frontend (PLAN section 4)."""

from enum import StrEnum


class VaccineId(StrEnum):
    INFLUENZA = "influenza"
    COVID19 = "covid19"
    TBE = "tbe"
    ZOSTER = "zoster"
    DTP = "dtp"
    PNEUMOCOCCAL = "pneumococcal"
    MEN_ACWY = "men_acwy"
    MEN_B = "men_b"
    RSV = "rsv"
    # Bonus vaccines: read from booklets, basic status only.
    MMR = "mmr"
    HEPB = "hepb"
    HEPA = "hepa"
    HPV = "hpv"


class VaccinationStatus(StrEnum):
    UP_TO_DATE = "UP_TO_DATE"
    BOOSTER_DUE = "BOOSTER_DUE"
    CATCH_UP_NEEDED = "CATCH_UP_NEEDED"
    SERIES_IN_PROGRESS = "SERIES_IN_PROGRESS"
    NOT_INDICATED = "NOT_INDICATED"
    INFO_MISSING = "INFO_MISSING"
    UNREADABLE_ENTRY = "UNREADABLE_ENTRY"


class Permission(StrEnum):
    """May this pharmacy give the vaccine (pharmacy canton decides)."""

    ALLOWED = "ALLOWED"
    ALLOWED_WITH_CONDITIONS = "ALLOWED_WITH_CONDITIONS"
    FOLLOW_UP_ONLY = "FOLLOW_UP_ONLY"
    NOT_ALLOWED = "NOT_ALLOWED"
    CONFLICT = "CONFLICT"
    UNKNOWN = "UNKNOWN"


class Coverage(StrEnum):
    """Basic health insurance (OKP) coverage."""

    COVERED = "COVERED"
    COVERED_ONLY_WITH_MEDICAL_ORDER = "COVERED_ONLY_WITH_MEDICAL_ORDER"
    NOT_COVERED = "NOT_COVERED"
    UNKNOWN = "UNKNOWN"


class DoctorReason(StrEnum):
    PREGNANCY = "PREGNANCY"
    IMMUNODEFICIENCY = "IMMUNODEFICIENCY"
    UNKNOWN_STATUS = "UNKNOWN_STATUS"
    CATCH_UP_BASIC_DTP = "CATCH_UP_BASIC_DTP"
    CANTON_EXCLUSION_AUTOIMMUNE = "CANTON_EXCLUSION_AUTOIMMUNE"
    ANAPHYLAXIS_HISTORY = "ANAPHYLAXIS_HISTORY"
    CANTON_NOT_ALLOWED = "CANTON_NOT_ALLOWED"
    SOURCE_CONFLICT = "SOURCE_CONFLICT"


class Lang(StrEnum):
    DE = "de"
    FR = "fr"
    IT = "it"
    RM = "rm"
    EN = "en"


class DatePrecision(StrEnum):
    DAY = "day"
    MONTH = "month"
    YEAR = "year"


class Evidence(StrEnum):
    DOCUMENTED = "documented"
    SELF_REPORTED = "self_reported"
    TRANSCRIBED = "transcribed"
