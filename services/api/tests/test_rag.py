"""RAG answer: verbatim quote check, answer from verified claims only, "I don't know"."""

import pytest

from contracts import Lang, SourceChunk
from contracts.enums import AskTopic
from llm import client, rag
from llm.client import LLMResult

P43 = SourceChunk(
    id="D01@v2:p43:2",
    doc="D01",
    title="Schweizerischer Impfplan 2026",
    version="Stand Februar 2026",
    date="2026-02-01",
    page=43,
    section="5. Allgemeine Hinweise › a) Zeitlicher Abstand zwischen den Impfungen",
    text=(
        "a) Zeitlicher Abstand zwischen den Impfungen Die gleichzeitige Verabreichung "
        "verschiedener Impfstoffe in einem bestimmten Alter ist aus immunologischer Sicht ohne "
        "signifikante Erhöhung der Nebenwirkungsrate möglich. Die Impfstoffe müssen an "
        "verschiedenen Stellen appliziert werden («nicht mischen»)."
    ),
)
P19 = SourceChunk(
    id="D02@v3:p19:1",
    doc="D02",
    version="Version of 01.01.2027",
    date="2027-01-01",
    page=19,
    text=(
        "Impfindikationen | Impfschemata\nPersonen ab 65 Jahren | 2 Dosen im Abstand von 2 Monaten"
    ),
)


# ----------------------------------------------------------------------------- find_quote


def test_quote_found_verbatim_returns_the_documents_own_text() -> None:
    quote = "ohne signifikante erhöhung der Nebenwirkungsrate   möglich"
    assert rag.find_quote(P43.text, quote) == (
        "ohne signifikante Erhöhung der Nebenwirkungsrate möglich"
    )


def test_quote_marks_and_line_breaks_do_not_matter() -> None:
    assert rag.find_quote(P43.text, 'an verschiedenen Stellen appliziert werden ("nicht mischen")')
    assert rag.find_quote(P19.text, "Impfschemata Personen ab 65 Jahren")


def test_hyphens_from_line_breaks_and_dashes_do_not_matter() -> None:
    fr = "Le vaccin sousunitaire adjuvanté peut être administré en même temps (2–3 doses)."
    assert (
        rag.find_quote(fr, "Le vaccin sous-unitaire adjuvanté peut")
        == "Le vaccin sousunitaire adjuvanté peut"
    )
    assert rag.find_quote(fr, "en même temps (2-3 doses)") == "en même temps (2–3 doses)"


def test_pieces_joined_by_ellipsis_must_each_be_verbatim_and_in_order() -> None:
    found = rag.find_quote(
        P43.text, "Die gleichzeitige Verabreichung ... ist aus immunologischer Sicht"
    )
    assert found == "Die gleichzeitige Verabreichung … ist aus immunologischer Sicht"
    assert (
        rag.find_quote(P43.text, "ist aus immunologischer Sicht … Die gleichzeitige Verabreichung")
        is None
    )


@pytest.mark.parametrize(
    "quote",
    [
        "Die gleichzeitige Gabe ist immer möglich",  # paraphrase
        "möglich.",  # too short to prove anything
        "",
    ],
)
def test_paraphrased_short_or_empty_quotes_are_rejected(quote: str) -> None:
    assert rag.find_quote(P43.text, quote) is None


# ----------------------------------------------------------------------------- verify / build


def test_unverified_claims_are_dropped_and_misattributed_quotes_reassigned() -> None:
    data = {
        "status": "ANSWERED",
        "claims": [
            {"text": "Ja, am selben Tag.", "chunk_id": P43.id,
             "quote": "Die gleichzeitige Verabreichung verschiedener Impfstoffe"},
            {"text": "Erfunden.", "chunk_id": P43.id, "quote": "Grippe und Zoster sind ideal"},
            {"text": "Zwei Dosen.", "chunk_id": P43.id,  # the quote is in P19
             "quote": "2 Dosen im Abstand von 2 Monaten"},
        ],
    }  # fmt: skip
    verified = rag.verify(data, [P43, P19])
    assert [(t, c.id) for t, c, _ in verified] == [
        ("Ja, am selben Tag.", P43.id),
        ("Zwei Dosen.", P19.id),
    ]
    result = rag.build_result(verified, "snap-0001")
    assert result.kind == "rag" and result.answer == "Ja, am selben Tag. Zwei Dosen."
    assert "Erfunden" not in result.answer
    assert [c.citation_id for c in result.claims] == [P43.id, P19.id]
    assert {c.id for c in result.citations} == {P43.id, P19.id}
    assert result.citations[0].version == "Stand Februar 2026" and result.citations[0].page == 43


def test_two_quotes_from_one_passage_make_one_citation() -> None:
    verified = [
        ("A.", P43, "Die gleichzeitige Verabreichung"),
        ("B.", P43, "an verschiedenen Stellen appliziert"),
    ]
    result = rag.build_result(verified, "s")
    [citation] = result.citations
    assert citation.quote == "Die gleichzeitige Verabreichung … an verschiedenen Stellen appliziert"


@pytest.mark.parametrize(
    "data",
    [
        {"status": "NOT_FOUND", "claims": []},
        {
            "status": "ANSWERED",
            "claims": [{"text": "x", "chunk_id": P43.id, "quote": "nicht da drin"}],
        },
        {"status": "ANSWERED", "claims": "kaputt"},
    ],
)
def test_nothing_verified_is_unknown(data: dict) -> None:
    result = rag.build_result(rag.verify(data, [P43]), "snap-0001")
    assert result.kind == "unknown" and result.answer == "" and result.citations == []
    assert result.snapshot_id == "snap-0001"


def test_answer_asks_the_rag_model_in_the_question_language(monkeypatch) -> None:
    seen = {}

    def fake(role, messages, schema, max_tokens):
        seen.update(role=role, system=messages[0]["content"], user=messages[1]["content"])
        return LLMResult(
            {"status": "ANSWERED", "claims": [{"text": "Oui.", "chunk_id": P43.id,
              "quote": "Die gleichzeitige Verabreichung verschiedener Impfstoffe"}]},
            "m", 0.1, False,
        )  # fmt: skip

    monkeypatch.setattr(client, "chat_json", fake)
    result = rag.answer("Grippe et zona le même jour ?", Lang.FR, [P43], "snap-0001")
    assert seen["role"] == "rag" and "French" in seen["system"]
    assert f"[{P43.id}] Schweizerischer Impfplan 2026 (Stand Februar 2026)" in seen["user"]
    assert result.kind == "rag" and result.answer == "Oui."


def test_no_passages_means_no_model_call(monkeypatch) -> None:
    monkeypatch.setattr(client, "chat_json", lambda *a, **k: pytest.fail("no call expected"))
    assert rag.answer("?", Lang.DE, [], "s").kind == "unknown"


# ----------------------------------------------------------------------------- dont_know


def test_dont_know_points_to_the_right_place_in_the_users_language() -> None:
    coverage = rag.dont_know(Lang.FR, [AskTopic.COVERAGE])
    assert coverage.startswith("Je ne trouve rien") and "prophylaktische-impfungen" in coverage
    canton = rag.dont_know(Lang.DE, [AskTopic.PHARMACY_PERMISSION])
    assert "Kantonsapothekeramt" in canton and "Ärztin" in canton
    general = rag.dont_know(Lang.IT, [])
    assert "infovac.ch" in general and "medico curante" in general
    for lang in Lang:
        assert rag.dont_know(lang, [AskTopic.SCHEDULE])


# ----------------------------------------------------------------------------- second reading

ANSWER = {"status": "ANSWERED", "claims": [{"text": "Ja.", "chunk_id": P43.id,
          "quote": "Die gleichzeitige Verabreichung verschiedener Impfstoffe"}]}  # fmt: skip
NOTHING = {"status": "NOT_FOUND", "claims": []}


def script(monkeypatch, replies: dict, fallback_used: bool = False) -> list[str]:
    roles: list[str] = []

    def fake(role, messages, schema, max_tokens):
        roles.append(role)
        reply = replies[role]
        if isinstance(reply, BaseException):
            raise reply
        return LLMResult(reply, "m", 0.1, fallback_used)

    monkeypatch.setattr(client, "chat_json", fake)
    return roles


def test_review_model_reads_again_when_the_rag_model_finds_nothing(monkeypatch) -> None:
    roles = script(monkeypatch, {"rag": NOTHING, "rag_review": ANSWER})
    run = rag.run("Grippe und Zoster zusammen?", Lang.DE, [P43])
    assert roles == ["rag", "rag_review"] and run.second_reading
    assert [c.id for _, c, _ in run.verified] == [P43.id]


def test_no_second_reading_after_an_answer_or_when_the_fallback_already_read(monkeypatch) -> None:
    roles = script(monkeypatch, {"rag": ANSWER})
    assert rag.run("?", Lang.DE, [P43]).verified and roles == ["rag"]
    roles = script(monkeypatch, {"rag": NOTHING}, fallback_used=True)
    assert rag.answer("?", Lang.DE, [P43], "s").kind == "unknown" and roles == ["rag"]


def test_review_model_down_leaves_an_honest_unknown(monkeypatch) -> None:
    script(monkeypatch, {"rag": NOTHING, "rag_review": client.LLMUnavailable("down")})
    assert rag.answer("?", Lang.DE, [P43], "s").kind == "unknown"


def test_claims_name_the_vaccine_type_never_a_brand() -> None:
    claim = "Für Personen ab 65 Jahren werden 2 Dosen Shingrix® empfohlen."
    assert (
        rag.neutral(claim, "de") == "Für Personen ab 65 Jahren werden 2 Dosen Impfstoff empfohlen."
    )
    assert "Prevenar" not in rag.neutral("On utilise Prevenar 20 dès 65 ans.", "fr")
    # The pharmacist named the brand: answering about it is no advertising.
    assert "Shingrix" in rag.neutral(claim, "de", question="Wie viele Dosen Shingrix?")
    assert (
        rag.neutral("Grippe und Zoster am selben Tag.", "de") == "Grippe und Zoster am selben Tag."
    )


def test_answer_strips_brands_from_claims_but_not_from_quotes(monkeypatch) -> None:
    passage = P43.model_copy(update={"text": P43.text + " Shingrix wird in 2 Dosen verabreicht."})
    script(monkeypatch, {"rag": {"status": "ANSWERED", "claims": [{
        "text": "Shingrix wird zweimal gegeben.", "chunk_id": P43.id,
        "quote": "Shingrix wird in 2 Dosen verabreicht"}]}})  # fmt: skip
    result = rag.answer("Wie viele Dosen gegen Zoster?", Lang.DE, [passage], "s")
    assert result.answer == "Impfstoff wird zweimal gegeben."
    assert result.citations[0].quote == "Shingrix wird in 2 Dosen verabreicht"
