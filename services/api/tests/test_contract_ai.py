"""AI-side contract (Pasha): what the booklet reader, the question parser and RAG may return."""

import pytest
from pydantic import ValidationError

from contracts import (
    AskResult,
    BookletEntryDraft,
    BookletPageDraft,
    Condition,
    ExtractResult,
    ParsedQuestion,
    Profile,
    SourceChunk,
)
from contracts.fixtures import load_b2


@pytest.mark.parametrize("d", ["1977", "2013-06", "2016-01-19", None])
def test_draft_keeps_partial_dates(d: str | None) -> None:
    # Real booklets have year-only rows ('1977 rappel Tétanos') and illegible days ('?.06.2013').
    assert BookletEntryDraft(d_raw="x", d=d, conf=0.5).d == d


def test_draft_rejects_unknown_fields_and_bad_confidence() -> None:
    with pytest.raises(ValidationError):
        BookletEntryDraft(d="1977", conf=0.5, status="UP_TO_DATE")
    with pytest.raises(ValidationError):
        BookletEntryDraft(d="1977", conf=1.5)
    with pytest.raises(ValidationError):
        BookletEntryDraft(d="1977", conf=0.5, src="stamp")


def test_page_draft_from_model_json() -> None:
    raw = {
        "birth": "02.08.1959",
        "entries": [
            {
                "sec": "Grippe",
                "d_raw": "03.11.2025",
                "d": "2025-11-03",
                "prod": "Spikevax LP.8.1",
                "lot": None,
                "src": "hand",
                "note": None,
                "conf": 0.9,
            },
        ],
    }
    page = BookletPageDraft.model_validate(raw)
    assert page.entries[0].sec == "Grippe"


def test_extract_result_carries_birth_date_proposal() -> None:
    records = load_b2().request.records
    res = ExtractResult(
        entries=records, birth_date="1959-08-02", birth_date_raw="02.08.1959", snapshot_id="mock-b2"
    )
    assert res.birth_date.year == 1959


def test_parsed_question_uses_codes() -> None:
    q = ParsedQuestion(
        intent="decision",
        vaccines=["pneumococcal"],
        age=70,
        canton="NE",
        conds=["immunosuppressive_therapy"],
        asks=["coverage"],
        q_de="...",
    )
    assert q.conds == [Condition.IMMUNOSUPPRESSIVE_THERAPY]


@pytest.mark.parametrize(
    "field,value",
    [
        ("intent", "can_vaccinate_here"),
        ("conds", ["methotrexate"]),
        ("asks", ["price"]),
        ("vaccines", ["flu"]),
        ("canton", "Zurich"),
        ("age", 200),
    ],
)
def test_parsed_question_rejects_free_text(field: str, value: object) -> None:
    data = {"intent": "decision", "q_de": "..."}
    data[field] = value
    with pytest.raises(ValidationError):
        ParsedQuestion(**data)


def test_profile_conditions_are_codes() -> None:
    assert Profile(birth_date="1959-08-02", conditions=["pregnancy"]).conditions == ["pregnancy"]
    with pytest.raises(ValidationError):
        Profile(birth_date="1959-08-02", conditions=["schwanger"])


def test_ask_result_links_claims_to_citations() -> None:
    res = AskResult(
        kind="rag",
        answer="Ja, am selben Tag möglich.",
        citations=[
            {
                "id": "D01:p43:L",
                "doc": "D01",
                "version": "2026",
                "date": "2026-02",
                "page": 43,
                "quote": "können gleichzeitig verabreicht werden",
            }
        ],
        claims=[{"text": "Ja, am selben Tag möglich.", "citation_id": "D01:p43:L"}],
        parsed=load_b2().parsed,
        snapshot_id="mock-b2",
    )
    cited = {c.id for c in res.citations}
    assert all(claim.citation_id in cited for claim in res.claims)


def test_unknown_answer_needs_no_citations() -> None:
    res = AskResult(kind="unknown", answer="Dazu steht nichts in den Quellen.", snapshot_id="s1")
    assert res.citations == [] and res.claims == []


def test_source_chunk_search_hit() -> None:
    hit = SourceChunk(
        id="D02:p21",
        doc="D02",
        title="KLV Art. 12a",
        version="2027-01-01",
        date="2027-01-01",
        page=21,
        lang="de",
        text="Keine Kostenübernahme ...",
        score=0.83,
    )
    assert hit.score == 0.83
