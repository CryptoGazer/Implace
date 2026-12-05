"""Booklet rows -> records (Pasha): dates, vaccines, evidence, sanity checks, merging. No model."""

from datetime import date

import pytest

from booklet.entries import (
    antigens_of,
    birth_of,
    dedupe,
    evidence_of,
    parse_date,
    resolve_date,
    to_record,
)
from contracts.booklet import BookletEntryDraft
from contracts.enums import DatePrecision, Evidence

TODAY = date(2026, 12, 5)
UNKNOWN = "unknown_product"
DAY, MONTH, YEAR = DatePrecision.DAY, DatePrecision.MONTH, DatePrecision.YEAR


def row(**kw) -> BookletEntryDraft:
    return BookletEntryDraft(**{"conf": 0.95, **kw})


@pytest.mark.parametrize(
    ("raw", "birth", "expected", "precision"),
    [
        ("14.5.84", date(1959, 8, 2), date(1984, 5, 14), DAY),
        ("07.09.2004", None, date(2004, 9, 7), DAY),
        ("19/1.16", date(1992, 3, 14), date(2016, 1, 19), DAY),  # mixed separators
        ("22.6.05", None, date(2005, 6, 22), DAY),
        ("15.3.21", date(2007, 9, 30), date(2021, 3, 15), DAY),
        ("12.4.68", date(1948, 6, 11), date(1968, 4, 12), DAY),  # 68 -> 1968, not 2068
        ("2015-05-08", None, date(2015, 5, 8), DAY),
        ("3. Mai 2015", None, date(2015, 5, 3), DAY),
        ("1977", None, date(1977, 1, 1), YEAR),
        ("?.06.2013", None, date(2013, 6, 1), MONTH),  # illegible day: never guessed
        ("06.2013", None, date(2013, 6, 1), MONTH),
        ("juin 2013", None, date(2013, 6, 1), MONTH),
        ("??.??.2013", None, date(2013, 1, 1), YEAR),
    ],
)
def test_parse_date(raw: str, birth, expected: date, precision) -> None:
    p = parse_date(raw, birth, TODAY)
    assert (p.date, p.precision) == (expected, precision)


@pytest.mark.parametrize("raw", ["", "rappel", "31.02.2015", "13.13.13", None])
def test_parse_date_refuses_what_is_not_a_date(raw) -> None:
    assert parse_date(raw, None, TODAY) is None


def test_day_the_model_invented_for_an_illegible_date_is_dropped() -> None:
    # Eval trap: '?.06.2013' must not become a confident 2013-06-15.
    when = resolve_date(row(d_raw="?.06.2013", d="2013-06-15", conf=0.9), None, TODAY)
    assert (when.date, when.precision) == (date(2013, 6, 1), MONTH)
    assert "illegible_date" in when.flags and when.confidence <= 0.6


def test_model_and_raw_text_disagree() -> None:
    when = resolve_date(row(d_raw="14.5.84", d="1984-04-14"), None, TODAY)
    assert when.date == date(1984, 5, 14) and "low_confidence_date" in when.flags


def test_raw_text_without_a_day_keeps_only_what_is_written() -> None:
    when = resolve_date(row(d_raw="Frühling 2015", d="2015-04-10"), None, TODAY)
    assert (when.date, when.precision) == (date(2015, 1, 1), YEAR)


def test_unparseable_raw_text_falls_back_to_the_model() -> None:
    when = resolve_date(row(d_raw="Mitte Mai", d="2015-05-15"), None, TODAY)
    assert when.date == date(2015, 5, 15) and "low_confidence_date" in when.flags


def test_no_date_at_all() -> None:
    when = resolve_date(row(d_raw="??", d=None), None, TODAY)
    assert when.date is None and "illegible_date" in when.flags and when.confidence <= 0.3


@pytest.mark.parametrize(
    ("entry", "flag"),
    [
        (row(d_raw="04.2028", d="2028-04"), "future_date"),  # an EXP read as the date
        (row(d_raw="10.10.1950", d="1950-10-10"), "before_birth"),
        (row(d_raw="06.2006", d="2006-06", note="Lot 4402312C EXP: 06.2006"), "exp_as_date"),
    ],
)
def test_implausible_dates_are_flagged(entry, flag: str) -> None:
    when = resolve_date(entry, date(1959, 8, 2), TODAY)
    assert flag in when.flags and when.confidence <= 0.3


@pytest.mark.parametrize(
    ("product", "section", "codes", "flags"),
    [
        ("Td-pur® Diphtérie-Tétanos", "Diphtérie · Tétanos · Coqueluche", ["dtp"], []),
        ("rappel Tétanos", "Diphtérie · Tétanos", ["dtp"], ["tetanus_only"]),
        ("Di Te Anatoxal", "Diphtherie / Tetanus", ["dtp"], []),  # old Swiss handwriting
        ("Twinrix 720/20", "Andere Impfungen", ["hepa", "hepb"], []),
        ("Encepur N FSME / TBE", "Frühsommer-Meningoenzephalitis (FSME)", ["tbe"], []),
        ("Mencevax ACWY (Reise)", "Andere Impfungen", ["men_acwy"], []),
        ("Priorix", "Masern · Mumps · Röteln", ["mmr"], []),
        # Eval trap: COVID written on the flu page keeps COVID and is flagged.
        ("Spikevax", "Grippe saisonnière (influenza)", ["covid19"], ["section_mismatch"]),
        ("Spikenvax L8.1", "Grippe", ["covid19"], ["fuzzy_product", "section_mismatch"]),
        ("Boostrlx", "Diphtherie / Tetanus", ["dtp"], ["fuzzy_product"]),
        ("Dukor.. 2x", "Andere Impfungen", [], ["not_tracked"]),  # cholera: outside our list
        ("Stamaril", "Autres vaccinations", [], ["not_tracked"]),
        ("unleserlich", "Frühsommer-Meningoenzephalitis (FSME)", ["tbe"], ["unknown_product"]),
        ("unleserlich", "Andere Impfungen", [], ["unknown_product"]),
        ("vaccin contre le zona", "Autres vaccinations", ["zoster"], []),  # any language
        ("Infanrix hexa® DTPa-IPV-Hib-HBV", "Diphtherie · Tetanus · Polio", ["dtp", "hepb"], []),
        ("Infanrix hexa®", "Diphtérie · Tétanos", ["dtp", "hepb"], []),  # hexavalent: + hep B
        ("Infanrix DTPa-IPV", "Diphtérie · Tétanos", ["dtp"], []),
        # Polio is outside our list. Next to unread words on the page that names it with
        # diphtheria-tetanus, it is a combination of the page ('DiTePer Polio' misread)...
        ("QuTe Pen Polio", "Diphtherie · Tetanus · Pertussis · Polio", ["dtp"], [UNKNOWN]),
        ("Booster® Polio", "Diphtérie · Tétanos · Coqueluche · Polio", ["dtp"], [UNKNOWN]),
        # ... alone, or on another page, it stays a polio dose.
        ("Polio Sabin oral", "Diphtherie · Tetanus · Pertussis · Polio", [], ["not_tracked"]),
        ("IPV", "Diphtherie · Tetanus · Pertussis · Polio", [], ["not_tracked"]),
        ("Polio Salk", "Andere Impfungen", [], ["not_tracked"]),
    ],
)
def test_antigens_of(product: str, section: str, codes: list[str], flags: list[str]) -> None:
    antigens, got = antigens_of(product, section)
    assert [a.value for a in antigens] == codes and got == flags


@pytest.mark.parametrize(
    ("text", "evidence"),
    [
        ("lt. Pat.", Evidence.SELF_REPORTED),
        ("Tetanus, laut Patient", Evidence.SELF_REPORTED),
        ("selon le patient", Evidence.SELF_REPORTED),
        ("(recopié)", Evidence.TRANSCRIBED),
        ("übertragen aus altem Ausweis", Evidence.TRANSCRIBED),
        ("1re dose", Evidence.DOCUMENTED),
        ("", Evidence.DOCUMENTED),
    ],
)
def test_evidence_of(text: str, evidence: Evidence) -> None:
    assert evidence_of(text)[0] == evidence


def test_b2_year_only_row_matches_the_contract_example() -> None:
    # contracts/mocks/b2/request.json r1, as Timur wrote it.
    r = to_record(
        row(
            sec="Diphtérie · Tétanos",
            d_raw="1977",
            d="1977",
            prod="rappel Tétanos",
            src="hand",
            note="recopié",
            conf=0.8,
        ),  # fmt: skip
        page=1,
        n=1,
        birth=date(1959, 8, 2),
        today=TODAY,
    )
    assert r.id == "p1-1" and r.antigens == ["dtp"] and r.page == 1
    assert (r.date, r.date_precision) == (date(1977, 1, 1), YEAR)
    assert r.evidence == Evidence.TRANSCRIBED and r.source == "handwritten"
    assert {"year_only", "tetanus_only", "transcribed"} <= set(r.flags)


def test_label_row_keeps_lot_and_section() -> None:
    r = to_record(
        row(
            sec="Grippe",
            d_raw="21.10.2024",
            d="2024-10-21",
            prod="Vaxigrip Tetra®",
            lot="X3K521V",
            src="label",
            note="null",
        ),  # fmt: skip
        page=2,
        n=1,
        birth=None,
        today=TODAY,
    )
    assert r.source == "label" and r.lot == "X3K521V" and r.section_raw == "Grippe"
    assert r.note_raw is None and r.flags == [] and r.antigens == ["influenza"]


def test_same_dose_read_twice_counts_once() -> None:
    a = to_record(row(d_raw="21.10.2024", prod="Vaxigrip", conf=0.8), 1, 1, None, TODAY)
    b = to_record(row(d_raw="21.10.2024", prod="Vaxigrip Tetra", conf=0.95), 3, 1, None, TODAY)
    c = to_record(row(d_raw="21.10.2024", prod="Spikevax"), 3, 2, None, TODAY)  # same day
    kept, merged = dedupe([a, b, c])
    assert merged == 1 and [r.id for r in kept] == ["p3-1", "p3-2"]


def test_partial_date_distinct_rows_survive_duplicate_page():
    rows = [
        to_record(row(d_raw="2024", prod="Shingrix"), p, n, None, TODAY)
        for p in (1, 2)
        for n in (1, 2)
    ]
    assert len(dedupe(rows)[0]) == 2


def test_undated_rows_are_never_merged() -> None:
    a = to_record(row(d_raw="??", prod="Vaxigrip"), 1, 1, None, TODAY)
    b = to_record(row(d_raw="??", prod="Vaxigrip"), 1, 2, None, TODAY)
    assert dedupe([a, b])[1] == 0


def test_birth_date() -> None:
    assert birth_of(["02.08.1959", None], TODAY) == (date(1959, 8, 2), "02.08.1959", [])
    assert birth_of(["2.8.59"], TODAY)[0] == date(1959, 8, 2)
    assert birth_of([], TODAY) == (None, None, [])
    assert birth_of(["?.08.1959"], TODAY) == (None, "?.08.1959", ["birth_date_unclear"])
    conflict = birth_of(["02.08.1959", "03.08.1959"], TODAY)
    assert conflict[0] is None and conflict[2] == ["birth_date_conflict"]


def test_todays_date_is_not_a_birth_date() -> None:
    # Eval, booklet B3: the model copied the prompt's date as the birth of a page without one.
    assert birth_of(["11.06.1948", "2026-12-05"], TODAY) == (date(1948, 6, 11), "11.06.1948", [])
    assert birth_of(["05.12.2026"], TODAY) == (None, None, [])
