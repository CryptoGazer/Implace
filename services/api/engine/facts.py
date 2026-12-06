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
SEVERE_IMMUNODEFICIENCY = "severe_immunodeficiency"  # zoster from 18 (D01 p. 24)
MATERNAL_RSV_ELIGIBLE = "maternal_rsv_eligible"  # all D05 criteria for the maternal dose
DTPA_THIS_PREGNANCY = "dtpa_this_pregnancy"  # dTpa already given in this pregnancy (D01 p. 36)

# Every fact the engine may ask, with the question the pharmacist reads at the counter (word for
# word apps/web/src/messages/de.json, question.*; a test keeps them equal). The parse maps what the
# pharmacist says later onto these questions only: it never makes up a question of its own.
QUESTIONS_DE: dict[str, str] = {
    PREGNANT: "Ist die Person schwanger?",
    IMMUNODEFICIENCY: "Besteht eine Immunschwäche oder eine immunsuppressive Therapie?",
    SEVERE_IMMUNODEFICIENCY: "Besteht eine schwere Immundefizienz, etwa nach Organtransplantation,"
    " oder eine aktuelle/geplante starke Immunsuppression?",
    AUTOIMMUNE: "Besteht eine Autoimmunerkrankung?",
    ANAPHYLAXIS: "Gab es früher eine schwere allergische Reaktion (Anaphylaxie)?",
    CHRONIC_DISEASE: "Besteht eine chronische Krankheit (z. B. Herz, Lunge, Diabetes)?",
    RISK_CONTACT: "Regelmässiger Kontakt mit Risikopersonen oder Säuglingen unter 6 Monaten?",
    INFANT_CONTACT: "Regelmässiger Kontakt mit Säuglingen unter 6 Monaten?",
    RSV_HIGH_RISK: "Trifft einer der folgenden Punkte zu (hohes Risiko für eine schwere"
    " RSV-Erkrankung)?",
    RSV_VERY_HIGH_RISK: "Trifft einer der folgenden Punkte zu (sehr hohes Risiko für eine schwere"
    " RSV-Erkrankung)?",
    MATERNAL_RSV_ELIGIBLE: "Sind alle Kriterien erfüllt: SSW 32+0 bis 36+0, Geburtstermin"
    " Oktober–März und mindestens 14 Tage entfernt, keine frühere maternale RSV-Impfung und keine"
    " geplante Antikörpergabe beim Neugeborenen?",
    DTPA_THIS_PREGNANCY: "Wurde in dieser Schwangerschaft bereits dTpa gegeben?",
    TBE_RISK_AREA: "Hält sich die Person zeitweise in einem FSME-Risikogebiet auf (ganze Schweiz"
    " ausser Tessin)?",
    TBE_OTHER_DOSES: "Gibt es FSME-Impfungen, die nicht in diesem Ausweis stehen?",
    DTP_BASIC_COMPLETE: "Wurden insgesamt mindestens 3 Impfungen gegen Diphtherie/Tetanus"
    " erhalten?",
    "zoster_other_doses": "Hat die Person schon eine Impfung gegen Gürtelrose erhalten?",
    "pneumococcal_other_doses": "Hat die Person schon eine Impfung gegen Pneumokokken erhalten?",
    "men_acwy_other_doses": "Hat die Person schon eine Impfung gegen Meningokokken ACWY erhalten?",
    "men_b_other_doses": "Hat die Person schon eine Impfung gegen Meningokokken B erhalten?",
    "influenza_this_season": "Wurde die Person in dieser Saison schon gegen Grippe geimpft?",
    "covid19_this_season": "Wurde die Person in dieser Saison schon gegen COVID-19 geimpft?",
}

CONDITION_FACTS: dict[Condition, str] = {
    Condition.PREGNANCY: PREGNANT,
    Condition.IMMUNODEFICIENCY: IMMUNODEFICIENCY,
    Condition.IMMUNOSUPPRESSIVE_THERAPY: IMMUNODEFICIENCY,
    Condition.CHRONIC_DISEASE: CHRONIC_DISEASE,
    Condition.ANAPHYLAXIS: ANAPHYLAXIS,
    Condition.AUTOIMMUNE: AUTOIMMUNE,
}
