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


@pytest.mark.parametrize(
    ("raws", "canton"),
    [
        (["8003 Zürich"], "ZH"), (["8003 Zurich"], "ZH"), (["3900 Brig"], "VS"),
        (["3011 Bern"], "BE"), (["1003 Lausanne"], "VD"), (["CH-7000 Chur"], "GR"),
        (["6900 Lugano"], "TI"),  # Ticino: the engine still asks about stays elsewhere
        (["6300 Zug"], "ZG"),  # "im Zug" is the train in a question; after a postcode, the town
        (["Zürich"], "ZH"),  # no postcode written
        ([None, "8003 Zürich"], "ZH"),  # the dose pages show no address
        (["8003 Zürich", "8003 Zurich"], "ZH"),  # the personal-data page photographed twice
        # A village the glossary does not know, two towns, illegible: nothing is guessed, and
        # the engine asks about a TBE risk area as before.
        (["8805 Richterswil"], None), (["8003 Zürich", "3011 Bern"], None), (["80?? Zür?ch"], None),
        ([None], None), ([], None), ([""], None),
    ],
)  # fmt: skip
def test_canton_only_from_a_town_the_glossary_knows(raws: list, canton: str | None) -> None:
    # Bug 18: the address says Zürich, the engine asked about stays in a TBE risk area.
    assert holder.canton_of(raws) == canton
