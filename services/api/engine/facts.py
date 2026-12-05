"""Facts the engine may ask about. Ids are part of the contract with the frontend (question texts).

A fact is True, False or unknown (None). Profile conditions set facts to True; answers to
follow-up questions come in `AssessRequest.facts`.
"""

from contracts import Condition

PREGNANT = "pregnant"
IMMUNODEFICIENCY = "immunodeficiency"  # incl. immunosuppressive therapy (D03)
CHRONIC_DISEASE = "chronic_disease"  # risk group in the sense of D01 3.1 / D02 4.x
ANAPHYLAXIS = "anaphylaxis"
AUTOIMMUNE = "autoimmune"
DTP_BASIC_COMPLETE = "dtp_basic_complete"  # >= 3 dT doses ever, incl. ones not in the booklet
RSV_HIGH_RISK = "rsv_high_risk"  # 65-74 (D05 item 2)
RSV_VERY_HIGH_RISK = "rsv_very_high_risk"  # 18-64 (D05 item 3)
TBE_RISK_AREA = "tbe_risk_area"  # lives or stays in a TBE risk area (all CH except TI)
TBE_OTHER_DOSES = "tbe_other_doses"  # TBE doses not in this booklet
# No booklet at all: what the person remembers, per vaccine ("<vaccine>_other_doses",
# "<vaccine>_this_season"); built by engine.history, so the frontend knows them by pattern.
OTHER_DOSES = "{vaccine}_other_doses"  # doses of this vaccine, not documented here
THIS_SEASON = "{vaccine}_this_season"  # a dose in the current season, not documented here
INFANT_CONTACT = "infant_contact"  # regular contact with infants < 6 months
RISK_CONTACT = "risk_contact"  # regular contact with risk persons or infants < 6 months (flu)

CONDITION_FACTS: dict[Condition, str] = {
    Condition.PREGNANCY: PREGNANT,
    Condition.IMMUNODEFICIENCY: IMMUNODEFICIENCY,
    Condition.IMMUNOSUPPRESSIVE_THERAPY: IMMUNODEFICIENCY,
    Condition.CHRONIC_DISEASE: CHRONIC_DISEASE,
    Condition.ANAPHYLAXIS: ANAPHYLAXIS,
    Condition.AUTOIMMUNE: AUTOIMMUNE,
}
