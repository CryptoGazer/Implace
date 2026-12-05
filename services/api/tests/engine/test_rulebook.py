"""Rule files load, ids are unique, and every quote is verbatim in its source document."""

import pytest

from engine.rulebook import RULES_DIR, RuleBook, normalize
from engine.sources import document_text

BOOK = RuleBook.load(RULES_DIR)


def test_rules_load_with_unique_ids() -> None:
    assert len(BOOK.rules) > 0
    assert len({r.id for r in BOOK.rules.values()}) == len(BOOK.rules)


def test_every_rule_has_a_source_from_known_documents() -> None:
    for rule in BOOK.rules.values():
        assert rule.sources, rule.id
        for src in rule.sources:
            assert src.doc in BOOK.documents, (rule.id, src.doc)


def test_citations_carry_document_metadata() -> None:
    rule = next(iter(BOOK.rules.values()))
    cites = BOOK.citations(rule.id)
    assert cites[0].id == f"{rule.id}:0"
    assert cites[0].version == BOOK.documents[rule.sources[0].doc].version


def test_normalize_joins_hyphenated_line_breaks() -> None:
    assert normalize("Auf-\nfrischimpfung  im\nAlter") == "Auffrischimpfung im Alter"


@pytest.mark.parametrize(
    "rule_id,index,quote",
    [(r.id, i, s.quote) for r in BOOK.rules.values() for i, s in enumerate(r.sources)],
)
def test_quote_is_verbatim_in_document(rule_id: str, index: int, quote: str) -> None:
    src = BOOK.rules[rule_id].sources[index]
    if BOOK.documents[src.doc].file is None:
        pytest.skip(f"{src.doc} has no PDF (structured source)")
    assert normalize(quote) in document_text(src.doc, BOOK.documents[src.doc].file), rule_id
