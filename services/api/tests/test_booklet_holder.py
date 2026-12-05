"""One booklet per upload: the holder's name compared across photos (booklet/holder.py)."""

import pytest

from booklet import holder


def test_words_normalise_case_accents_umlauts_and_labels() -> None:
    assert holder.words("Name: MÜLLER, Vorname: René") == ["mueller", "rene"]
    assert holder.words("Rochat Jean-Pierre") == ["rochat", "jean", "pierre"]
    assert holder.words("L. Meier") == ["meier"]  # initials say too little
    assert holder.words("Mei?r Laura") == ["laura"]  # illegible words are left out
    assert holder.words(None) == [] and holder.words("  ") == []


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Meier Laura", "Laura Meier"),  # order
        ("Laura Meier", "Laura Meyer"),  # handwriting noise
        ("Meier", "Laura Meier"),  # surname only on one photo
        ("Rochat Jean-Pierre", "Jean Pierre Rochat"),
        ("Müller Anna", "Mueller Anna"),
        ("Laura Meier", None),  # no name on the other photo: nothing to compare
    ],
)
def test_same_person(a: str, b: str | None) -> None:
    assert holder.same_person(holder.words(a), holder.words(b))


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Laura Meier", "Peter Meier"),  # spouses: same surname, other first name
        ("Meier Laura", "Rochat Jean"),
        ("Furrer Hans", "Morand Sophie"),
    ],
)
def test_other_person(a: str, b: str) -> None:
    assert not holder.same_person(holder.words(a), holder.words(b))


def test_warnings_name_each_photo_that_differs_from_the_first_name() -> None:
    names = [(1, None), (2, "Meier Laura"), (3, None), (4, "Peter Meier"), (5, "Laura Meyer")]
    assert holder.warnings(names) == ["name_differs:4"]
    assert holder.warnings([(1, "Meier Laura"), (2, None), (3, None)]) == []
    assert holder.warnings([]) == []


@pytest.mark.parametrize(
    ("raws", "sex"),
    [
        (["w"], "f"), (["W"], "f"), (["weiblich"], "f"), (["f"], "f"), (["féminin"], "f"),
        (["Femminile"], "f"), (["female"], "f"),
        (["m"], "m"), (["M"], "m"), (["männlich"], "m"), (["masculin"], "m"),
        (["maschile"], "m"), (["Geschlecht: m"], "m"),
        ([None, "m"], "m"),  # the dose pages show no sex
        (["m", "m"], "m"),  # the personal-data page photographed twice
        # Not stated, illegible or two different answers: nothing is guessed.
        ([None], None), ([], None), (["?"], None), (["m?"], None), (["x"], None),
        (["divers"], None), (["m", "w"], None),
    ],
)  # fmt: skip
def test_sex_only_when_the_page_states_it(raws: list, sex: str | None) -> None:
    assert holder.sex_of(raws) == sex
