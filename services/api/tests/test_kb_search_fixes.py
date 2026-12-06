"""Search fixes from Timur's live runs 05.12 (Pasha), without a database: multilingual vaccine
tags, the co-administration section, the question's own D01 edition, the person's context."""

import re
import threading
from datetime import date

from app.routes.ask import person_context
from contracts import AskRequest, ParsedQuestion, SourceChunk
from kb import search
from llm import rag

TODAY = date(2026, 12, 5)


def chunk(cid: str, doc: str, page: int, text: str = "x") -> SourceChunk:
    return SourceChunk(id=cid, doc=doc, version="v", date="", page=page, text=text, score=0.1)


class FakeConn:
    """Records the SQL parameters; answers with the given rows."""

    def __init__(self, rows: list | None = None) -> None:
        self.rows, self.params = rows or [], []

    def execute(self, sql: str, params: dict):  # noqa: ANN201
        self.params.append(params)
        return self

    def fetchall(self) -> list:
        return self.rows


def test_french_and_italian_chunks_get_their_vaccine_tags() -> None:
    # D01-FR p.43 had no "zoster" tag in the column: the French Shingrix question lost the page.
    tags = search.tag_chunks(
        [
            (
                "fr-43",
                "Le vaccin adjuvanté sous-unitaire contre le zona peut être administré",
                "fr",
            ),
            ("it-22", "La vaccinazione contro l'encefalite da zecche è raccomandata", "it"),
            ("de-15", "Gürtelrose: 2 Dosen ab 65 Jahren", "de"),
        ]
    )
    assert tags["zoster"] == {"fr-43", "de-15"} and tags["tbe"] == {"it-22"}


def test_the_coadministration_section_matches_in_all_three_editions() -> None:
    pattern = re.compile(search.TOPICS["coadministration"])
    for section in (
        "5. Allgemeine Hinweise › a) Zeitlicher Abstand zwischen den Impfungen",
        "5. Considérations générales › a) Séquence d’administration des vaccins",
        "5. Considerazioni generali › a) Intervallo di tempo tra le vaccinazioni",
    ):
        assert pattern.search(section), section
    assert not pattern.search("5. Allgemeine Hinweise › c) Kontraindikationen [57]")


def test_search_sends_the_glossary_tags_and_the_topic() -> None:
    conn = FakeConn()
    tags = {"zoster": frozenset({"fr-43"}), "influenza": frozenset({"fr-25"})}
    search.search(
        conn, "q", TODAY, ["zoster"], ([0.0], [0.0]), asks=["coadministration"], tags=tags
    )
    params = conn.params[0]
    assert params["tagged"] == ["fr-43"] and params["topic"] == search.TOPICS["coadministration"]
    search.search(conn, "q", TODAY, ["zoster"], ([0.0], [0.0]), asks=["indication"], tags=tags)
    assert conn.params[1]["topic"] is None  # no section to pin for this topic


def test_a_french_question_gets_the_french_edition_of_a_german_page() -> None:
    hits = [chunk("D01@v2:p43:2", "D01", 43), chunk("D02@v3:p14:1", "D02", 14)]
    twin = ("D01-FR@v7:p43:2", "D01-FR", "Plan", "v7", None, None, 43, "5. a)", "fr", None, "t")
    conn = FakeConn(rows=[(1, *twin)])
    out = search.own_editions(conn, hits, "fr", None)
    assert [h.id for h in out] == ["D01-FR@v7:p43:2", "D02@v3:p14:1"]
    assert conn.params[0]["docs"] == ["D01-FR"]  # D02 exists in German only
    assert search.own_editions(FakeConn(), hits, "de", None) == hits  # no call for German


def test_the_person_context_has_no_name_and_only_the_asked_vaccines() -> None:
    req = AskRequest.model_validate(
        {
            "question": "Femme de 66 ans, rappel dT ?",
            "lang": "fr",
            "pharmacy_canton": "NE",
            "profile": {"birth_date": "1960-03-01", "sex": "f", "residence_canton": "NE"},
            "records": [
                {"id": "p1-1", "antigens": ["dtp"], "date": "2021-03-12"},
                {"id": "p1-2", "antigens": ["influenza"], "date": "2025-10-01"},
                {"id": "p1-3", "antigens": ["dtp"], "date": "2001-01-01", "date_precision": "year"},
            ],
        }
    )
    parsed = ParsedQuestion(intent="decision", vaccines=["dtp"], q_de="Frau 66, dT?")
    context = person_context(req, parsed, TODAY)
    assert context is not None
    assert context.startswith("age 66; woman; lives in canton NE; pharmacy in canton NE; ")
    assert "dtp: 2 dated booklet entries (latest at ages 40, 61)" in context
    assert "influenza" not in context
    assert "2021-03-12" not in context
    assert "2021" not in context  # no dates: the model computed a wrong next dose from them (P7)
    general = ParsedQuestion(intent="reference", q_de="Grippe und Covid am selben Tag?")
    assert person_context(AskRequest(question="x", lang="de"), general, TODAY) is None


def test_the_context_reaches_the_rag_prompt() -> None:
    msgs = rag.messages("Rappel ?", "fr", [chunk("c1", "D01-FR", 15)], "age 66; woman")
    assert "About the person: age 66; woman\n\nQuestion: Rappel ?" in msgs[1]["content"]
    assert (
        "About the person"
        not in rag.messages("Rappel ?", "fr", [chunk("c1", "D01", 1)])[1]["content"]
    )


def test_a_repeated_question_is_embedded_once(monkeypatch) -> None:
    from llm import client

    calls = []
    monkeypatch.setattr(client, "embed", lambda texts: calls.append(texts) or [[1.0]] * len(texts))
    search._embedded.clear()
    first = search.embed_queries("Grippe und Covid?", "Grippe und Covid?")
    again = search.embed_queries("Grippe und Covid?", "Grippe und Covid?")
    assert first == again and calls == [["Grippe und Covid?"]]  # German: one text, one call


def test_the_question_embedded_during_its_parse_is_not_embedded_again(monkeypatch) -> None:
    from llm import client

    calls = []

    def embed(texts):  # noqa: ANN001, ANN202
        calls.append(list(texts))
        return [[2.0]] * len(texts)

    monkeypatch.setattr(client, "embed", embed)
    search._embedded.clear()
    search.prefetch("Peut-on vacciner grippe et zona ?")
    for _ in range(100):  # the prefetch thread
        if "Peut-on vacciner grippe et zona ?" in search._embedded:
            break
        threading.Event().wait(0.01)
    vectors = search.embed_queries("Peut-on vacciner grippe et zona ?", "Grippe und Zoster?")
    assert vectors == ([2.0], [2.0])
    assert calls == [["Peut-on vacciner grippe et zona ?"], ["Grippe und Zoster?"]]  # German only


def test_a_claim_with_a_date_its_passage_does_not_state_is_dropped() -> None:
    """Timur's P7: "nächste Auffrischung am 18.10.2031" was computed by the model (the engine says
    2041). A date in a claim must come from its passage; the next dose is the engine's."""
    text = "Ab 65 Jahren wird eine Auffrischimpfung alle 10 Jahre empfohlen. Seit 2025 gilt"
    passage = chunk("c1", "D01", 15, text)
    quote = "eine Auffrischimpfung alle 10 Jahre empfohlen"
    data = {
        "status": "ANSWERED",
        "claims": [
            {"text": "Nächste Auffrischung am 18.10.2031.", "chunk_id": "c1", "quote": quote},
            {"text": "Ab 65 Jahren alle 10 Jahre, seit 2025.", "chunk_id": "c1", "quote": quote},
        ],
    }
    kept = [text for text, _, _ in rag.verify(data, [passage])]
    assert kept == ["Ab 65 Jahren alle 10 Jahre, seit 2025."]
    assert rag.foreign_dates("Comme sa dernière dose date de 2021", "rappel tous les 10 ans") == [
        "2021"
    ]
    assert rag.foreign_dates("ab 65 Jahren alle 10 Jahre", "x") == []


def test_one_page_takes_at_most_per_page_places() -> None:
    """Timur's P7: seven rows of one transcribed table filled seven of eight places."""
    rows = [chunk(f"D01T@v9:p21:{i}", "D01T", 21) for i in range(7)]
    hits = [*rows, chunk("D01@v2:p15:1", "D01", 15), chunk("D01@v2:p7:1", "D01", 7)]
    picked = search.pick_editions(hits, "de", per_page=2)
    assert [h.id for h in picked] == [
        "D01T@v9:p21:0",
        "D01T@v9:p21:1",
        "D01@v2:p15:1",
        "D01@v2:p7:1",
    ]


def test_a_coverage_question_ranks_the_klv_sections() -> None:
    """Counter case c12 ("Bezahlt die Grundversicherung dTpa?"): no D02 passage in the top 8."""
    pattern = re.compile(search.TOPICS["coverage"])
    assert pattern.search("4.1. Impfung gegen Diphtherie und Tetanus (Art. 12a Abs. 1 Bst. a KLV)")
    assert pattern.search("2. Inhaltliche und redaktionelle Änderungen der KLV")
    assert not pattern.search("1.5 Alter ≥ 65 Jahre › a) Diphtherie und Tetanus")
    conn = FakeConn()
    search.search(conn, "q", TODAY, ["dtp"], ([0.0], [0.0]), asks=["coverage"], tags={})
    assert conn.params[0]["topic"] == search.TOPICS["coverage"] and conn.params[0]["w_topic"] == 3.0
