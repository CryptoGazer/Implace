"""Table transcription (kb/tables.py): what the vision model wrote is kept only if it is printed."""

import json

from kb import ingest, tables

PAGE = """Kardio-vaskuläre Erkrankungen Alter 18 bis 64 Jahre mit sehr Alter 65 bis 74 Jahre
- chronische Herz-Insuffizienz ab - Symptomatische chron. NYHA III ischämische Kardiopathie
- chronische Herz-Insuf- fizienz ab NYHA II Diabetes mellitus mit Endorganschäden"""


def test_cells_must_be_printed_on_the_page() -> None:
    model_said = [
        {
            "title": "Tabelle 3",
            "rows": [
                {
                    "label": "Kardio-vaskuläre Erkrankungen",
                    "cells": [
                        # words interleaved with the next column in the text layer: kept
                        {"column": "18-64", "value": "chronische Herz-Insuffizienz ab NYHA III"},
                        # broken by a line-end hyphen: kept verbatim
                        {"column": "65-74", "value": "chronische Herz-Insuffizienz ab NYHA II"},
                        # a number that is not on the page: dropped
                        {"column": "65-74", "value": "ab NYHA IV"},
                        {"column": "Rotavirus", "value": "✓"},  # a drawn check mark: kept
                    ],
                },
                {"label": "Erfundene Gruppe", "cells": [{"column": "x", "value": "Diabetes"}]},
            ],
        }
    ]
    kept, dropped, share = tables.check(model_said, PAGE)
    [table] = kept
    [row] = table["rows"]
    assert [c["value"] for c in row["cells"]] == [
        "chronische Herz-Insuffizienz ab NYHA III",
        "chronische Herz-Insuffizienz ab NYHA II",
        "✓",
    ]
    assert [c["check"] for c in row["cells"]] == ["words", "verbatim", "mark"]
    assert any("NYHA IV" in d for d in dropped)
    assert any("Erfundene Gruppe" in d for d in dropped)  # a row label that is not printed
    assert 0.7 < share < 0.9


def test_a_transcription_of_another_pdf_version_is_not_loaded(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(tables, "DIR", tmp_path)
    data = {
        "doc": "D05",
        "pdf_sha256": "abc",
        "pages": [
            {
                "page": 7,
                "tables": [
                    {
                        "title": "Tabelle 3",
                        "rows": [
                            {
                                "label": "Diabetes mellitus",
                                "cells": [{"column": "65-74", "value": "mit Endorganschäden"}],
                            }
                        ],
                    }
                ],
            }
        ],
    }
    (tmp_path / "D05.json").write_text(json.dumps(data), encoding="utf-8")
    assert tables.load("D05", "abc") == [
        (7, "Tabelle 3", "Diabetes mellitus — 65-74: mit Endorganschäden")
    ]
    assert tables.load("D05", "other-hash") == []
    assert tables.load("D99", "abc") == []

    chunks = ingest.table_chunks(ingest.DOCUMENTS["D05T"], "abc")
    [chunk] = chunks
    assert (chunk.page, chunk.n) == (7, 1)
    assert chunk.section_path == "Tabelle 3 (transkribiert)"
    assert chunk.text == "Diabetes mellitus — 65-74: mit Endorganschäden"


def test_table_sources_are_editions_of_their_own() -> None:
    from kb.search import edition_of

    assert edition_of("D01T-FR") == edition_of("D01T") == "D01T" != edition_of("D01")
    assert ingest.DOCUMENTS["D01T-FR"].lang == "fr" and ingest.DOCUMENTS["D01T"].tables_of == "D01"
