"""RSV under 75: the pharmacy asks about the concrete diseases of D05 Table 3 (GSK mentor,
chat.md 2026-12-05 09:50) and the answer gives the verdict: vaccinate, not indicated, or doctor."""

import re
from datetime import date

import pytest

from contracts import DoctorReason, VaccinationStatus
from engine.assess import assess
from engine.rulebook import RULES_DIR, RuleBook, normalize
from engine.sources import document_text
from tests.engine.helpers import dose, person

AS_OF = date(2026, 12, 5)
DUE = VaccinationStatus.CATCH_UP_NEEDED
AGED_70 = person("1956-03-01", "m", residence_canton="ZH")
AGED_40 = person("1986-03-01", "f", residence_canton="ZH")
# A documented booklet: an empty one sends everyone to the doctor (unknown status).
BOOKLET = [dose("influenza", "2025-10-20")]
HIGH = "rsv.risk.high_65_74"
VERY_HIGH = "rsv.risk.very_high_18_64"


def rsv(profile, facts=None):
    res = assess(profile, BOOKLET, AS_OF, "ZH", facts)
    return next(v for v in res.vaccines if v.vaccine == "rsv"), res


def question(res, fact):
    return next(q for q in res.questions if q.fact == fact)


def test_65_to_74_question_lists_the_high_risk_conditions() -> None:
    _, res = rsv(AGED_70)
    q = question(res, "rsv_high_risk")
    assert "chronische Herz-Insuffizienz ab NYHA II" in q.conditions
    assert "Diabetes mellitus mit Endorganschäden" in q.conditions
    assert q.conditions[-1].startswith("Gebrechliche Personen")
    assert q.citation == f"{HIGH}:0" and q.citation in res.citations


def test_18_to_64_question_lists_only_the_very_high_risk_conditions() -> None:
    _, res = rsv(AGED_40)
    q = question(res, "rsv_very_high_risk")
    assert "chronische Herz-Insuffizienz ab NYHA III" in q.conditions
    assert "chronische Herz-Insuffizienz ab NYHA II" not in q.conditions
    assert not any(c.startswith("Diabetes") for c in q.conditions)
    assert not any(c.startswith("Gebrechliche") for c in q.conditions)
    assert q.citation == f"{VERY_HIGH}:0" and q.citation in res.citations


def test_questions_without_a_list_carry_no_conditions() -> None:
    _, res = rsv(AGED_70)
    others = [q for q in res.questions if not q.fact.startswith("rsv_")]
    assert others and all(q.conditions == [] and q.citation is None for q in others)


@pytest.mark.parametrize(
    "facts,status,doctor",
    [
        ({"rsv_high_risk": True, "immunodeficiency": False}, DUE, False),
        ({"rsv_high_risk": False}, VaccinationStatus.NOT_INDICATED, False),
        ({"rsv_high_risk": True, "immunodeficiency": True}, DUE, True),
    ],
    ids=["condition: vaccinate", "none: not indicated", "immunodeficiency: doctor"],
)
def test_the_answer_gives_the_verdict(facts, status, doctor) -> None:
    v, _ = rsv(AGED_70, facts)
    assert v.status == status
    assert v.doctor_required is doctor
    if doctor:
        assert DoctorReason.IMMUNODEFICIENCY in v.doctor_reasons
    if status == DUE:
        assert f"{HIGH}:0" in v.citations


def compact(text: str) -> str:
    """Layout-free text: the table's bullets and line breaks become commas and spaces in a list."""
    return re.sub(r"[\s,]", "", normalize(text))


BOOK = RuleBook.load(RULES_DIR)
LISTS = [r for r in BOOK.rules.values() if "conditions" in r.params]


def test_both_age_bands_have_a_list() -> None:
    assert {r.id for r in LISTS} == {HIGH, VERY_HIGH}
    assert {r.params["fact"] for r in LISTS} == {"rsv_high_risk", "rsv_very_high_risk"}


@pytest.mark.parametrize(
    "rule_id,condition", [(r.id, c) for r in LISTS for c in r.params["conditions"]]
)
def test_every_condition_is_verbatim_in_the_table(rule_id: str, condition: str) -> None:
    doc = BOOK.rules[rule_id].sources[0].doc
    text = compact(document_text(doc, BOOK.documents[doc].file))
    assert compact(condition) in text, condition
