"""Cantonal table (02_Cantonal_table.xlsx) as typed data; format proposed to Oleg."""

from enum import StrEnum

from pydantic import BaseModel


class CantonVaccine(StrEnum):
    """Vaccine ids as the cantonal table groups them ("Meningococcal" covers ACWY and B)."""

    INFLUENZA = "influenza"
    COVID19 = "covid19"
    TBE = "tbe"
    ZOSTER = "zoster"
    DTP = "dtp"
    PNEUMOCOCCAL = "pneumococcal"
    MENINGOCOCCAL = "meningococcal"
    RSV = "rsv"


class CantonPermission(StrEnum):
    ALLOWED = "allowed"
    NOT_LISTED = "not_listed"
    FOLLOW_UP_ONLY = "follow_up_only"


class Prescription(StrEnum):
    NONE_IF_GENERAL_CONDITIONS = "none_if_general_conditions"
    DOCTOR_ONLY = "doctor_only"
    FIRST_DOSE_DOCTOR = "first_dose_doctor"


class SourceRef(BaseModel):
    title: str
    url: str | None = None
    date_raw: str | None = None


class CantonRule(BaseModel):
    """One row of the Rules sheet. Free text is kept verbatim."""

    canton: str
    vaccine: CantonVaccine
    permission: CantonPermission
    min_age: int | None
    prescription: Prescription
    note: str | None
    pharmasuisse_permission: CantonPermission
    status: str
    source: SourceRef


class CantonConditions(BaseModel):
    """One row of the Cantons sheet."""

    canton: str
    name: str
    general_conditions: str
    source: SourceRef
    second_check: str | None = None
    status: str


class NationalRule(BaseModel):
    """One row of the National_2027 sheet."""

    topic: str
    rule: str
    source: str


class CantonData(BaseModel):
    rules: list[CantonRule]
    conditions: list[CantonConditions]
    national: list[NationalRule]
