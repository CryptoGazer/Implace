from engine.assess import evaluate_full
from tests.engine.helpers import AS_OF, dose, person


def maternal(vaccine, **answers):
    return evaluate_full(
        vaccine,
        person("1995-01-01", pregnant=True),
        [dose("dtp", "2020")],
        AS_OF,
        "ZH",
        {"dtp_basic_complete": True, **answers},
    )


def test_pertussis_in_each_pregnancy():
    assert maternal("dtp").status == "INFO_MISSING"
    assert maternal("dtp", dtpa_this_pregnancy=False).doctor_reasons
    assert maternal("dtp", dtpa_this_pregnancy=False).status == "BOOSTER_DUE"
    assert maternal("dtp", dtpa_this_pregnancy=True).status == "UP_TO_DATE"


def test_maternal_rsv_independent_of_adult_risk():
    assert maternal("rsv", rsv_very_high_risk=False).status == "INFO_MISSING"
    eligible = maternal("rsv", maternal_rsv_eligible=True)
    assert eligible.status == "CATCH_UP_NEEDED"
    assert eligible.doctor_reasons
    assert eligible.coverage == "COVERED_ONLY_WITH_MEDICAL_ORDER"
