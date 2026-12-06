"""Question parser (Pasha): model JSON -> ParsedQuestion, glossary on top, seam wiring. No network.

The model replies below are the real failure modes from the eval (docs/models.md).
"""

import pytest

from contracts import Lang, seams
from contracts.fixtures import load_b2
from llm import client, questions
from llm.client import LLMResult
from llm.glossary import apply
from llm.questions import PROMPT, SCHEMA, parse_with_trace, to_parsed


def model(**kw) -> dict:
    base = {
        "intent": "decision",
        "vaccines": [],
        "other_vaccines": [],
        "age": None,
        "canton": None,
        "conds": [],
        "asks": [],
        "q_de": "Frage",
    }
    return {**base, **kw}


def final(text: str, lang: str = "de", **kw):
    return apply(to_parsed(model(**kw), text), text, lang)


def test_yellow_fever_is_not_mapped_to_one_of_our_codes() -> None:
    # Inkling: "Gelbfieber" -> influenza, in all five languages.
    p = final("Kunde fliegt nach Brasilien und braucht Gelbfieber.", vaccines=["influenza"])
    assert p.vaccines == [] and p.other_vaccines == ["Gelbfieber"]


def test_tetanus_read_as_tbe_is_corrected() -> None:
    # DeepSeek: "Starrkrampf" / "tétanos" / "tetanus" -> tbe, in all five languages.
    p = final("Customer, 40, wants a tetanus booster.", "en", vaccines=["tbe", "tbe"], age=40)
    assert p.vaccines == ["dtp"] and p.age == 40


def test_without_known_vaccine_words_the_model_decides() -> None:
    p = final("Welche Impfungen braucht ein 70-jähriger Kunde?", age=70)
    assert p.vaccines == []
    p = final("Impfung gegen Lungenentzündung?", vaccines=["pneumococcal"])
    assert p.vaccines == ["pneumococcal"]


@pytest.mark.parametrize(
    ("text", "lang"),
    [
        ("History of COVID. Is the flu shot due?", "en"),
        ("Sie hatte COVID im Oktober. Ist die Grippeimpfung fällig?", "de"),
        ("Elle a déjà eu le COVID. Faut-il vacciner contre la grippe ?", "fr"),
        ("Ha avuto il COVID. È indicato il vaccino antinfluenzale?", "it"),
    ],
)
def test_infection_history_is_not_an_extra_vaccination_question(text, lang):
    assert final(text, lang, vaccines=["influenza"]).vaccines == ["influenza"]


@pytest.mark.parametrize(
    "text",
    [
        "History of COVID. Is it time for both the COVID and the flu shot?",
        "History of COVID. Is a COVID booster needed? What about the flu shot?",
        "History of COVID. She is asking about a COVID booster. Is the flu shot due?",
    ],
)
def test_a_covid_vaccination_question_remains_in_scope_after_covid_history(text):
    assert set(final(text, "en", vaccines=["influenza"]).vaccines) == {"influenza", "covid19"}


def test_relative_is_not_the_patient():
    assert final("She is 32 and cares for her father. Is a flu shot due?", "en", sex="f").sex == "f"


@pytest.mark.parametrize(
    ("text", "lang", "model_sex"),
    [
        # The live parse model read a bare initial as the "M" of a form (männlich / masculin),
        # 3 of 3 in FR and EN, 1 of 3 in DE: the person became a man and the pregnancy
        # question vanished (Pasha's run 06.12).
        ("M, 25 Jahre. Welche Impfungen braucht die Person heute?", "de", "m"),
        ("Kunde M, 25 Jahre, welche Impfungen?", "de", "m"),
        ("M., 25 Jahre. Welche Impfungen braucht die Person heute?", "de", "m"),
        ("M, 25 ans, quels vaccins ?", "fr", "m"),
        ("M, 25 years old. Which vaccines today?", "en", "m"),
        ("F, 30 ans, vaccin contre la grippe ?", "fr", "m"),
        ("W, 30 Jahre, möchte die Grippeimpfung.", "de", "f"),
    ],
)
def test_a_single_letter_does_not_state_the_sex(text: str, lang: str, model_sex: str) -> None:
    # Unknown is the safe side: the engine then asks about a pregnancy; a wrong "m" skips it.
    assert final(text, lang, sex=model_sex).sex is None


@pytest.mark.parametrize(
    ("text", "lang", "model_sex", "sex"),
    [
        ("Herr M., 25 Jahre, möchte die Grippeimpfung.", "de", "m", "m"),
        ("Frau M, 25 Jahre, möchte die Grippeimpfung.", "de", "m", "f"),
        ("Madame M., 25 ans, veut le vaccin contre la grippe.", "fr", None, "f"),
        ("Sie ist 70 und möchte die Grippeimpfung.", "de", "f", "f"),  # a pronoun, no letter
        ("Er ist 25 und möchte eine dT-Auffrischung.", "de", "m", "m"),
    ],
)
def test_a_word_still_states_the_sex_next_to_an_initial(
    text: str, lang: str, model_sex: str | None, sex: str
) -> None:
    assert final(text, lang, sex=model_sex).sex == sex


def test_negative_followup_is_a_fact_update():
    p = final("Et si elle n'est pas enceinte ?", "fr", absent_conditions=["pregnancy"])
    assert p.fact_updates == {"pregnant": False}


def test_model_only_other_vaccine_drops_its_codes() -> None:
    # A vaccine the glossary does not know: the model names it, so its codes are a guess.
    p = final("Braucht er die Q-Fieber-Impfung?", vaccines=["dtp"], other_vaccines=["Q-Fieber"])
    assert p.vaccines == [] and p.other_vaccines == ["Q-Fieber"]


def test_model_others_that_are_ours_or_duplicates_are_dropped() -> None:
    p = final(
        "Gelbfieber und Tetanus vor der Reise?",
        other_vaccines=["Tetanus", "gelbfieber", "Gelbfieber-Impfung"],
    )
    assert p.vaccines == ["dtp"] and p.other_vaccines == ["Gelbfieber"]


def test_canton_from_town_overrides_model_only_when_unambiguous() -> None:
    assert final("Kundin in Rapperswil-Jona", canton="ZH").canton == "SG"
    assert final("Kundin aus Genf, Apotheke in Lausanne", canton="VD").canton == "VD"
    assert final("Kundin in Näfels", canton="GL").canton == "GL"  # unknown town: model


def test_turns_65_tomorrow_is_64() -> None:
    assert final("Kunde wird morgen 65, in St. Gallen: Grippe?", age=65).age == 64


def test_invalid_model_values_are_dropped_not_guessed() -> None:
    p = to_parsed(
        model(
            intent="maybe",
            vaccines=["influenza", "yellow_fever", "influenza"],
            age=True,
            canton="XX",
            conds=["pregnancy", "tired"],
            asks=["coverage", "coverage"],
            q_de="",
            other_vaccines=[" ", "Gelbfieber", 3],
        ),
        "Frage im Original",
    )
    assert p.intent == "reference" and p.vaccines == ["influenza"] and p.age is None
    assert p.canton is None and p.conds == ["pregnancy"] and p.asks == ["coverage"]
    assert p.q_de == "Frage im Original" and p.other_vaccines == ["Gelbfieber"]


def test_prompt_stays_short_and_schema_requires_every_field() -> None:
    # A long prompt (glossary inside) made the fast model miss its timeout in 83 of 145 calls.
    assert len(PROMPT) < 1500
    assert set(SCHEMA["required"]) == set(SCHEMA["properties"])


def test_parse_with_trace_sends_question_and_applies_glossary(monkeypatch) -> None:
    sent: list = []

    def fake_chat(role, messages, schema, max_tokens):
        sent.append((role, messages[0]["content"]))
        return LLMResult(model(vaccines=["influenza"]), "m", 0.5, False)

    monkeypatch.setattr(questions, "chat_json", fake_chat)
    p, r = parse_with_trace("Braucht er Gelbfieber?", Lang.DE)
    assert sent == [("parse", PROMPT + "Braucht er Gelbfieber?")]
    assert p.vaccines == [] and p.other_vaccines == ["Gelbfieber"] and r.model == "m"


def test_seam_keeps_the_mock_without_a_key() -> None:
    assert seams.parse_question("x", Lang.DE) == load_b2().parsed


def test_seam_runs_the_parser_with_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEBIUS_API_KEY", "test-key")
    client.get_llm_settings.cache_clear()
    monkeypatch.setattr(
        questions, "chat_json", lambda *a, **k: LLMResult(model(age=70), "m", 0.1, False)
    )
    assert seams.parse_question("Kunde, 70, in Chur", Lang.DE).canton == "GR"


@pytest.mark.parametrize(
    ("text", "lang"),
    [
        ("She is 32 and cares for her father. Is a flu shot due?", "en"),
        ("Sie ist 32 und pflegt ihren Vater. Ist die Grippeimpfung fällig?", "de"),
        ("Elle a 32 ans et s'occupe de son père. Le vaccin contre la grippe ?", "fr"),
    ],
)
def test_a_male_relative_never_makes_a_woman_a_man(text: str, lang: str) -> None:
    # P5: a wrong "m" drops the pregnancy question and the pregnancy rules without a word.
    # The model's sex equal to the relative's, and no own word for the patient: unknown.
    assert final(text, lang, sex="m").sex is None
    assert final(text, lang, sex="f").sex == "f"


def test_a_patient_word_still_wins_over_a_relative() -> None:
    assert final("Herr Keller, 70, pflegt seinen Vater. Grippe?", "de", sex="m").sex == "m"
