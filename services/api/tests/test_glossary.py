"""Glossary (Pasha): vaccine words, out-of-list vaccines, towns, "turns 65 tomorrow". No model."""

from datetime import date

import pytest

from llm.glossary import age_from_birth, age_today, find, sex_named


@pytest.mark.parametrize(
    ("text", "lang", "codes"),
    [
        # Each vaccine in the words pharmacists use, in all five languages, plus brands.
        ("Sie möchte heute Grippe- und Gürtelroseimpfung.", "de", ["influenza", "zoster"]),
        ("Elle veut le vaccin contre la grippe et contre le zona.", "fr", ["influenza", "zoster"]),
        ("Vuole il vaccino antinfluenzale e l'herpes zoster.", "it", ["influenza", "zoster"]),
        (
            "Ella vul la vaccinaziun cunter la grippa e cunter il zoster.",
            "rm",
            ["influenza", "zoster"],
        ),
        ("She wants the flu shot and Shingrix.", "en", ["influenza", "zoster"]),
        ("Starrkrampf-Auffrischung", "de", ["dtp"]),
        ("un rappel contre le tétanos", "fr", ["dtp"]),
        ("un richiamo antitetanico", "it", ["dtp"]),
        ("in rinfrestg cunter il tetanus", "rm", ["dtp"]),
        ("möchte dTpa-IPV", "de", ["dtp"]),
        ("Boostrix in der Schwangerschaft?", "de", ["dtp"]),
        ("FSME-Impfung", "de", ["tbe"]),
        ("Zeckenimpfung für die Familie", "de", ["tbe"]),
        ("encéphalite à tiques", "fr", ["tbe"]),
        ("encefalite da zecche", "it", ["tbe"]),
        ("tick-borne encephalitis", "en", ["tbe"]),
        ("Pneumokokken-Impfung", "de", ["pneumococcal"]),
        ("le vaccin contre le pneumocoque", "fr", ["pneumococcal"]),
        ("cunter ils pneumococcs", "rm", ["pneumococcal"]),
        ("Prevenar 20 oder PCV21?", "de", ["pneumococcal"]),
        ("virus respiratorio sinciziale", "it", ["rsv"]),
        ("Respiratorisches Synzytial-Virus, Arexvy", "de", ["rsv"]),
        ("RSV", "en", ["rsv"]),
        ("COVID-19 Auffrischung", "de", ["covid19"]),
        ("Corona-Impfung mit Comirnaty", "de", ["covid19"]),
        ("Masern, Mumps, Röteln", "de", ["mmr"]),
        ("le ROR", "fr", ["mmr"]),
        ("Hepatitis B", "de", ["hepb"]),
        ("Hepatitis A und B", "de", ["hepa", "hepb"]),
        ("Twinrix", "en", ["hepa", "hepb"]),
        ("Gardasil 9", "de", ["hpv"]),
        ("Papillomaviren", "de", ["hpv"]),
        ("Guertelrose", "de", ["zoster"]),  # umlaut typed as ue
        # A named serogroup wins; no group named means both meningococcal vaccines.
        ("Meningokokken B", "de", ["men_b"]),
        ("Meningokokken ACWY", "de", ["men_acwy"]),
        ("Meningokokken B oder ACWY", "de", ["men_b", "men_acwy"]),
        ("Meningokokken-Impfung", "de", ["men_acwy", "men_b"]),
        ("cunter ils meningococcs ACWY", "rm", ["men_acwy"]),
        ("against meningococcus ACWY", "en", ["men_acwy"]),
        ("vaccin contre le méningocoque B", "fr", ["men_b"]),
    ],
)
def test_vaccine_words(text: str, lang: str, codes: list[str]) -> None:
    assert [v.value for v in find(text, lang).vaccines] == codes


@pytest.mark.parametrize(
    "text",
    [
        "Kunde, 40 Jahre, möchte eine Starrkrampf-Auffrischung.",
        "Client de 40 ans, il veut un rappel contre le tétanos.",
        "Cliente di 40 anni vuole un richiamo antitetanico.",
        "In client da 40 onns vul in rinfrestg cunter il tetanus.",
        "Customer, 40, wants a tetanus booster.",
    ],
)
def test_tetanus_is_never_tbe(text: str) -> None:
    # Eval: DeepSeek read tetanus as TBE in all five languages.
    assert [v.value for v in find(text).vaccines] == ["dtp"]


@pytest.mark.parametrize(
    ("text", "lang", "as_written"),
    [
        ("Kunde fliegt nach Brasilien und braucht Gelbfieber.", "de", "Gelbfieber"),
        ("il a besoin du vaccin contre la fièvre jaune.", "fr", "fièvre jaune"),
        ("ha bisogno del vaccino contro la febbre gialla.", "it", "febbre gialla"),
        ("dovra la vaccinaziun cunter la febra gelga.", "rm", "febra gelga"),
        ("needs yellow fever.", "en", "yellow fever"),
        ("Tollwutimpfung vor der Reise", "de", "Tollwut"),
        ("vaccin contre la rage", "fr", "rage"),
        ("Typhus und Cholera für Indien", "de", "Typhus"),
        ("Windpocken-Impfung", "de", "Windpocken"),
    ],
)
def test_vaccines_outside_our_list(text: str, lang: str, as_written: str) -> None:
    # Eval: Inkling mapped yellow fever to influenza in all five languages.
    found = find(text, lang)
    assert found.vaccines == []
    assert found.others[0] == as_written


def test_language_bound_words() -> None:
    assert find("Paziente nella zona di Lugano, vaccino antinfluenzale", "it").vaccines == [
        "influenza"
    ]
    assert find("la rabbia del paziente", "de").others == []
    assert find("vaccin contre le zona", "fr").vaccines == ["zoster"]


@pytest.mark.parametrize(
    ("text", "cantons"),
    [
        ("Kundin in Zürich", ["ZH"]),
        ("Cliente a Zurigo", ["ZH"]),
        ("Ina cliente a Turitg", ["ZH"]),
        ("Kunde in St. Gallen", ["SG"]),
        ("client à Saint-Gall", ["SG"]),
        ("a Son Gagl", ["SG"]),
        ("in Glarus", ["GL"]),
        ("a Glaruna", ["GL"]),
        ("in Lausanne", ["VD"]),
        ("aus Aarau", ["AG"]),
        ("wohnt im Tessin", ["TI"]),
        ("Walliser Kundin", ["VS"]),
        ("in Basel", ["BS"]),
        ("in Basel-Landschaft", ["BL"]),
        ("im Berner Jura", ["BE"]),
        ("à Delémont dans le Jura", ["JU"]),
        ("im Kanton ZH", ["ZH"]),
        ("in Zug", ["ZG"]),
        ("im Zug nach Bern", ["BE"]),  # "im Zug" is the train
        ("Apotheke in Zürich, Kundin aus Winterthur", ["ZH"]),
        ("Kundin aus Genf, Apotheke in Lausanne", ["GE", "VD"]),
        ("im Emmental", []),  # towns match whole words only
        ("le canton ne paie pas", []),  # a canton code only in upper case
    ],
)
def test_cantons_and_towns(text: str, cantons: list[str]) -> None:
    assert find(text).cantons == cantons


@pytest.mark.parametrize(
    ("text", "stated", "today"),
    [
        ("Kunde wird morgen 65, in St. Gallen: was gilt heute?", 65, 64),
        ("Le client aura 65 ans demain.", 65, 64),
        ("Cliente che domani compie 65 anni, a San Gallo.", 65, 64),
        ("In client che vegn damaun 65 onns, a Son Gagl.", 65, 64),
        ("Customer turns 65 tomorrow, in St. Gallen.", 65, 64),
        ("Kundin wird nächste Woche 75 Jahre alt.", 75, 74),
        ("Un ragazzo che oggi compie 16 anni.", 16, 16),  # today: already 16
        ("Ein Jugendlicher, heute genau 16 geworden.", 16, 16),
        ("Der Kunde wird morgen 3 Impfungen bekommen.", 3, 3),  # not an age
        ("Kunde wird morgen 65.", 64, 64),  # the model already counted
        ("Kunde wird morgen 65.", None, None),
    ],
)
def test_age_today(text: str, stated: int | None, today: int | None) -> None:
    assert age_today(text, stated) == today


TODAY = date(2026, 12, 6)


@pytest.mark.parametrize(
    ("text", "found", "age"),
    [
        # CL-2: the model does not know today's date and read every birth date one year short
        # ("geboren 01.06.1961" -> 64). A full birth date: the age is counted, as D02 counts it.
        ("Frau Keller, geboren 01.06.1961, Gürtelrose?", True, 65),
        ("Frau Keller, geboren 12.03.1960, braucht sie Pneumokokken?", True, 66),
        ("Herr Huber, geb. 7.12.1961, Shingrix?", True, 64),  # 65 tomorrow
        ("Kunde, geb. am 06.12.1961: Grippe?", True, 65),  # 65 today
        ("Geburtsdatum: 1961-12-05, Grippe?", True, 65),
        ("Patientin *12.3.1951, RSV?", True, 75),
        ("Kundin, geboren am 6. Dezember 1951, RSV?", True, 75),
        ("Madame Rochat, née le 12/03/1960, rappel ?", True, 66),
        ("Monsieur Favre, né le 6 décembre 1961, zona ?", True, 65),
        ("Paziente nata il 12.03.1960, influenza?", True, 66),
        ("Customer born 12.03.1960, flu shot?", True, 66),
        # Only the year: the age is 64 or 65, so it is not guessed; the wheel asks the date.
        ("Kunde, Jahrgang 1961, Grippe?", True, None),
        ("Jg. 1961, Shingrix?", True, None),
        ("Elle est née en 1961, zona ?", True, None),
        # Not a birth date: the model's age stays.
        ("Kunde, 70, letzte dT am 18.10.2021", False, None),
        ("Vaccin contre le zona le 12.03.2020, encore une dose ?", False, None),
        ("Frau, geboren 12.03.2030", True, None),  # after today: not an age
    ],
)
def test_age_from_a_birth_date_in_the_question(text: str, found: bool, age: int | None) -> None:
    assert age_from_birth(text, TODAY) == (found, age)


def test_the_counted_age_replaces_the_model_age(monkeypatch) -> None:
    from app import settings
    from contracts import ParsedQuestion
    from llm.glossary import apply

    monkeypatch.setattr(settings, "as_of", lambda *_: TODAY)

    q = "Frau Keller, geboren 01.06.1961, Gürtelrose?"
    parsed = ParsedQuestion(intent="decision", vaccines=["zoster"], age=64, q_de=q)
    assert apply(parsed, q, "de").age == 65
    year = "Kunde, Jahrgang 1961, Grippe?"
    parsed = ParsedQuestion(intent="decision", vaccines=["influenza"], age=64, q_de=year)
    assert apply(parsed, year, "de").age is None
    plain = "Kunde, 70, Grippe?"
    parsed = ParsedQuestion(intent="decision", vaccines=["influenza"], age=70, q_de=plain)
    assert apply(parsed, plain, "de").age == 70


@pytest.mark.parametrize(
    ("text", "lang", "sex"),
    [
        # Stated by a word: the person's sex (ParsedQuestion.sex, agreed with Timur 05.12).
        ("Frau, 67 Jahre, Grippe?", "de", "f"),
        ("Patientin 72, Shingrix?", "de", "f"),
        ("Ist sie schwanger? 30 Jahre, Keuchhusten", "de", "f"),
        ("Herr Keller, 40 Jahre, Grippe?", "de", "m"),
        ("Mann 55 unter Chemotherapie", "de", "m"),
        ("Femme de 66 ans, rappel diphtérie-tétanos ?", "fr", "f"),
        ("Madame Rochat, grippe ?", "fr", "f"),
        ("Un homme de 40 ans, grippe ?", "fr", "m"),
        ("Donna di 70 anni, influenza?", "it", "f"),
        ("A 40-year-old man wants a flu shot", "en", "m"),
        ("A pregnant woman, 32, pertussis?", "en", "f"),
        # Not stated: nothing is guessed.
        ("Patient 72, Grippe?", "de", None),  # generic masculine
        ("Kann man Grippe und Covid am selben Tag geben?", "de", None),  # "man" is a pronoun
        ("Impfungen in der Schwangerschaft?", "de", None),  # a topic, not a person
        ("Mannheim, 40 Jahre, Grippe?", "de", None),
        ("Mutter und Sohn möchten die Grippeimpfung", "de", None),  # two people
        ("Il a 70 ans, son vaccin contre la grippe ?", "fr", None),  # French "son" = his
        ("Anna, 45 Jahre, FSME?", "de", None),  # never from a first name
    ],
)
def test_sex_only_when_a_word_states_it(text: str, lang: str, sex: str | None) -> None:
    assert sex_named(text, lang) == sex


def test_polio_in_a_dt_combination_is_not_an_out_of_list_vaccine() -> None:
    from contracts import ParsedQuestion
    from llm.glossary import apply

    parsed = ParsedQuestion(intent="decision", other_vaccines=["IPV"], q_de="dTpa-IPV?")
    assert apply(parsed, "Kunde, 45, möchte dTpa-IPV.", "de").other_vaccines == []
    alone = ParsedQuestion(intent="reference", other_vaccines=["Polio"], q_de="Polio?")
    assert apply(alone, "Polio-Impfung für die Reise?", "de").other_vaccines == ["Polio"]
