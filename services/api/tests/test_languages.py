"""Italian and English at the counter as well as German and French (06.12): the screen's texts,
typed booklet entries and the cantonal answer. No model; the model's side is measured by
eval/latency/eval_parse.py, eval_rag.py --langs and eval/context/run_context.py."""

import json
import re
from datetime import date
from pathlib import Path

import pytest

from app.canton_answer import CANTONS, TEXT, VACCINES, canton_answer
from booklet.entries import evidence_of, parse_date
from contracts import Lang, ParsedQuestion
from contracts.enums import DatePrecision, Evidence
from engine.assess import rulebook

ROOT = Path(__file__).resolve().parents[3]
MESSAGES = ROOT / "apps/web/src/messages"
TODAY = date(2026, 12, 6)


def flat(d: dict, prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for key, value in d.items():
        if isinstance(value, dict):
            out |= flat(value, prefix + key + ".")
        else:
            out[prefix + key] = json.dumps(value, ensure_ascii=False)
    return out


@pytest.mark.parametrize("lang", ["fr", "it", "en"])
def test_every_screen_text_exists_in_every_language(lang: str) -> None:
    de = flat(json.loads((MESSAGES / "de.json").read_text("utf-8")))
    other = flat(json.loads((MESSAGES / f"{lang}.json").read_text("utf-8")))
    assert set(other) == set(de)
    placeholders = lambda s: sorted(set(re.findall(r"\{(\w+)", s)))  # noqa: E731
    assert {k: placeholders(v) for k, v in other.items()} == {
        k: placeholders(v) for k, v in de.items()
    }


@pytest.mark.parametrize(
    ("raw", "month"),
    [
        ("ott. 2025", 10), ("gen. 2020", 1), ("mag. 2018", 5), ("giu 2019", 6), ("lug. 2021", 7),
        ("ago 2022", 8), ("sett. 2016", 9), ("dic 2019", 12),  # Italian abbreviations
        ("févr. 2021", 2), ("avr. 2022", 4), ("juil. 2017", 7),  # French ones
        ("Okt. 2025", 10), ("Oct 2025", 10), ("ottobre 2025", 10),
    ],
)  # fmt: skip
def test_month_names_in_every_language(raw: str, month: int) -> None:
    # "Antinfluenzale ott. 2025" was read as the year 2025 only (live run 06.12).
    p = parse_date(raw, None, TODAY)
    assert p is not None and p.precision == DatePrecision.MONTH and p.date.month == month


@pytest.mark.parametrize(
    "text",
    [
        "Shingrix 2024 according to patient", "Shingrix 2024 acc. to patient",
        "dT 2015 per patient", "patient says 2019", "dT 2015 riferito dal paziente",
        "Shingrix 2024 secondo il paziente", "dT 2015 lt. Pat.", "Grippe 2024 selon le patient",
    ],
)  # fmt: skip
def test_what_the_patient_remembers_in_every_language(text: str) -> None:
    assert evidence_of(text)[0] == Evidence.SELF_REPORTED


@pytest.mark.parametrize("text", ["Grippe 2024", "dT 2015 per dose", "Antinfluenzale ott. 2025"])
def test_a_plain_entry_is_documented(text: str) -> None:
    assert evidence_of(text)[0] == Evidence.DOCUMENTED


def test_canton_answer_tables_have_four_languages() -> None:
    assert all(len(v) == 4 for v in (*CANTONS.values(), *VACCINES.values(), *TEXT.values()))


def canton_question(vaccine: str) -> ParsedQuestion:
    return ParsedQuestion(
        intent="decision", vaccines=[vaccine], asks=["pharmacy_permission"], q_de="x"
    )


def test_canton_answer_in_italian() -> None:
    allowed = canton_answer(canton_question("influenza"), "TI", Lang.IT, rulebook(), "s")
    assert allowed is not None and allowed.answer.startswith(
        "Cantone del Ticino: le farmacie possono vaccinare contro l’influenza"
    )
    listed = canton_answer(canton_question("pneumococcal"), "NE", Lang.IT, rulebook(), "s")
    assert (
        listed is not None and "la vaccinazione contro gli pneumococchi non figura" in listed.answer
    )


def test_french_canton_answer_agrees_with_a_plural_vaccine() -> None:
    # CL-14: "les pneumocoques ne figure pas" (plural subject, singular verb).
    r = canton_answer(canton_question("pneumococcal"), "NE", Lang.FR, rulebook(), "s")
    assert r is not None and "la vaccination contre les pneumocoques ne figure pas" in r.answer
