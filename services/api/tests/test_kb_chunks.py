"""Knowledge base text: PDF line cleaning and chunking (no PDF, no database)."""

from kb.chunks import MAX_WORDS, TARGET_WORDS, chunk_document, vaccines_in
from kb.pdf import Layout, Line, boilerplate, clean, join_lines

BODY = 9.0


def body(page: int, text: str) -> Line:
    return Line(page, text, BODY, 0.0)


def head(page: int, text: str, size: float = 12.0, bold: float = 1.0) -> Line:
    return Line(page, text, size, bold)


def sentence(n: int, word: str = "Wort") -> str:
    return " ".join([word] * (n - 1)) + " Ende."


# ----------------------------------------------------------------------------- pdf.py


def test_join_lines_joins_hyphenation_and_keeps_real_hyphens() -> None:
    assert join_lines(["ohne Erhöhung mög-", "lich."]) == "ohne Erhöhung möglich."
    assert join_lines(["Basis-", "und ergänzende"]) == "Basis- und ergänzende"
    assert join_lines(["die Hepatitis-B-", "Impfung"]) == "die Hepatitis-B-Impfung"
    assert join_lines(["la vaccina-", "tion"]) == "la vaccination"
    assert (
        join_lines(["prophylaxie pré-", "et post-exposition"])
        == "prophylaxie pré- et post-exposition"
    )
    assert (
        join_lines(["profilassi pre-", "e post-esposizione"])
        == "profilassi pre- e post-esposizione"
    )
    assert join_lines(["Text:", "• Punkt eins", "• Punkt zwei"]) == (
        "Text:\n• Punkt eins\n• Punkt zwei"
    )


def test_running_headers_and_footers_are_dropped_but_repeated_structure_stays() -> None:
    pages = [
        [
            body(n, "Bundesamt für Gesundheit"),
            body(n, f"Text der Seite {n} beginnt hier."),
            body(n, "Impfung bei Personen mit erhöhtem Risiko"),  # structure inside the page
            body(n, "mehr Text"),
            body(n, "noch mehr Text"),
            body(n, "und noch mehr"),
            body(n, "letzte Zeile"),
            body(n, f"Seite {n} von 5"),
        ]
        for n in range(1, 6)
    ]
    assert boilerplate(pages) >= {"bundesamt für gesundheit", "seite # von #"}
    cleaned = clean(pages)
    texts = [line.text for line in cleaned[2]]
    assert "Bundesamt für Gesundheit" not in texts and "Seite 3 von 5" not in texts
    assert "Impfung bei Personen mit erhöhtem Risiko" in texts


def test_page_numbers_and_layout_patterns_are_dropped() -> None:
    layout = Layout(drop=(r"^[A-Z]{2}( \|)? \d{2}\b",))
    cleaned = clean([[body(1, "43"), body(1, "3/21"), body(1, "GR | 16 | *"), body(1, "Legende")]],
                    layout)  # fmt: skip
    assert [line.text for line in cleaned[0]] == ["Legende"]


# ----------------------------------------------------------------------------- chunks.py


def test_sections_by_font_and_numbering() -> None:
    pages = [
        [
            head(1, "5. Allgemeine Hinweise"),
            head(1, "a) Zeitlicher Abstand zwischen den Impfungen", size=BODY),
            body(1, sentence(30)),
            head(1, "c) Kontraindikationen [57]", size=BODY, bold=0.8),  # "[57]" is not bold
            body(1, sentence(30)),
        ]
    ]
    chunks = chunk_document(pages)
    assert [c.section_path for c in chunks] == [
        "5. Allgemeine Hinweise › a) Zeitlicher Abstand zwischen den Impfungen",
        "5. Allgemeine Hinweise › c) Kontraindikationen [57]",
    ]
    # A parent heading with no text of its own is no chunk: it lives on in the path.
    assert chunks[0].text.startswith("a) Zeitlicher Abstand zwischen den Impfungen Wort")
    assert [c.n for c in chunks] == [1, 2]


def test_multi_line_heading_is_one_heading_and_the_title_is_not_in_the_path() -> None:
    pages = [
        [head(1, "Empfehlungen zur Impfung gegen RSV", 16.0), body(1, sentence(20))],
        [
            head(2, "Empfehlungen zur Impfung gegen RSV für alle", 13.0),
            head(2, "Erwachsenen ab 75 Jahren", 13.0),
            body(2, sentence(20)),
        ],
    ]
    chunks = chunk_document(pages)
    assert chunks[0].section_path is None  # only the document title above it
    assert (
        chunks[1].section_path
        == "Empfehlungen zur Impfung gegen RSV für alle Erwachsenen ab 75 Jahren"
    )


def test_long_sections_split_at_sentence_ends_and_short_tails_merge_back() -> None:
    lines = [head(1, "1. Abschnitt")] + [body(1, sentence(25)) for _ in range(10)]
    lines.append(body(1, "kurzer Rest."))
    chunks = chunk_document([lines])
    assert len(chunks) >= 2
    assert all(c.section_path == "1. Abschnitt" for c in chunks)
    assert all(c.words <= MAX_WORDS + 40 for c in chunks)
    assert chunks[0].words >= TARGET_WORDS
    assert chunks[-1].text.endswith("kurzer Rest.")  # merged, not a chunk of its own


def test_a_chunk_never_spans_pages_and_tiny_fragments_are_dropped() -> None:
    pages = [[head(1, "2. Thema"), body(1, sentence(20))], [body(2, "Nur so."), head(2, "3. Neu")]]
    chunks = chunk_document(pages)
    assert [(c.page, c.n) for c in chunks] == [(1, 1)]


def test_table_rows_stay_on_their_own_line() -> None:
    pages = [
        [
            head(1, "4.17. Impfung gegen Herpes Zoster"),
            Line(1, "Impfindikationen | Impfschemata", BODY, 0.0, table=True),
            Line(1, "Personen ab 65 Jahren | 2 Dosen im Abstand von 2 Monaten", BODY, 0.0, True),
        ]
    ]
    [chunk] = chunk_document(pages)
    assert chunk.text.splitlines()[-1] == "Personen ab 65 Jahren | 2 Dosen im Abstand von 2 Monaten"
    assert chunk.vaccines == ("zoster",)


def test_vaccine_tags() -> None:
    assert vaccines_in("Grippe und Herpes Zoster am selben Tag") == ("influenza", "zoster")
    assert vaccines_in("dTpa-Auffrischimpfung") == ("dtp",)
    assert vaccines_in("PCV20 oder PCV21") == ("pneumococcal",)
    assert vaccines_in("Allgemeine Hinweise zur Verabreichung") == ()
    assert vaccines_in("la coqueluche et le tétanos") == ("dtp",)  # fr
    assert vaccines_in("vaccin contre les pneumocoques et le VRS") == ("pneumococcal", "rsv")
    assert vaccines_in("encefalite da zecche e morbillo") == ("tbe", "mmr")  # it
    assert vaccines_in("epatite B") == ("hepb",)
