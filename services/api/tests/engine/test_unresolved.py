from contracts import VaccinationStatus
from engine.assess import assess
from tests.engine.helpers import AS_OF, dose, person


def test_unknown_risk_area_is_unresolved_only_for_affected_vaccine():
    args = person("1950-01-01"), [dose("tbe", "2010")], AS_OF, "ZH"
    unknown = assess(*args, facts={"tbe_risk_area": None})
    card = next(v for v in unknown.vaccines if v.vaccine == "tbe")
    assert card.status == VaccinationStatus.INFO_MISSING
    assert card.due_date is None
    assert not any(q.fact == "tbe_risk_area" for q in unknown.questions)
    negative = assess(*args, facts={"tbe_risk_area": False})
    assert next(v for v in negative.vaccines if v.vaccine == "tbe").status == "NOT_INDICATED"


def test_prebirth_dose_never_enters_booster_clock():
    result = assess(person("1960-03-12"), [dose("dtp", "1955")], AS_OF, "ZH")
    card = next(v for v in result.vaccines if v.vaccine == "dtp")
    assert not any(step.step == "age_at_last_dose" for step in card.calculation)


def test_zoster_below_50_asks_severity_before_excluding():
    args = person("1986-01-01"), [dose("dtp", "2020")], AS_OF, "ZH"
    facts = {"immunodeficiency": True}
    for severity, status in [
        (None, "INFO_MISSING"),
        (True, "CATCH_UP_NEEDED"),
        (False, "NOT_INDICATED"),
    ]:
        result = assess(
            *args,
            facts=facts if severity is None else {**facts, "severe_immunodeficiency": severity},
        )
        card = next(v for v in result.vaccines if v.vaccine == "zoster")
        assert card.status == status
        if severity is not False:
            assert card.doctor_required
