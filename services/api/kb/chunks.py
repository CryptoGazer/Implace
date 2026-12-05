"""Clean lines -> chunks: one section of one page, about TARGET_WORDS long, with its section path.

Headings are found by font, which works for numbered (D01-D03) and unnumbered (D05) documents:
- bold and clearly larger than the body text: a heading, its level given by its size;
- mostly bold at body size and numbered ("a) ...", "4.17 ..."): the lowest heading level
  (a trailing reference like "[57]" is set in regular weight, hence "mostly");
- the next bold line of the same size continues a heading that has not ended yet, unless it is
  numbered (D05 sets multi-line headings large: each line alone looks like a heading).
A chunk starts at every heading and at a page break (ids carry the page: D01@v3:p43:2), and a
long section is split at a sentence end after TARGET_WORDS (at a line end after MAX_WORDS).
The heading line stays in the chunk text: it is the document's own words, good for search and
for quotes. The section path ("5. Allgemeine Hinweise › a) Zeitlicher Abstand ...") is kept
apart and goes into the embedding text and the source card. An unnumbered top-level heading
that occurs only on page 1 is the document title: the source card shows it already, so the path
skips it.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from kb.pdf import Line, join_lines

TARGET_WORDS = 200
MAX_WORDS = 350
MIN_WORDS = 12  # a heading alone at the bottom of a page is not a chunk; its section carries on
TAIL_WORDS = 40  # a short remainder of a split section goes back into the previous chunk
HEADING_STEP = 1.5  # points above the body size
NUMBERED = re.compile(r"^([a-z]\)|\d+(\.\d+)*\.?)\s+\S")
SENTENCE_END = re.compile(r"[.:;!?][)\]»“\"]?$")

# Vaccine tags of a chunk (VaccineId values), matched on lower-cased German, French and Italian
# text. A soft search boost, never a filter.
VACCINE_PATTERNS: dict[str, str] = {
    "influenza": r"grippe|influenza",
    "covid19": r"covid|sars-cov-2",
    "tbe": r"fsme|zeckenenzephalitis|frühsommer-meningo|encéphalite à tiques|tiques|"
    r"encefalite da zecche|zecche|\bmeve\b|\btbe\b",
    "zoster": r"zoster|gürtelrose|shingrix",
    "dtp": r"diphtherie|tetanus|pertussis|keuchhusten|starrkrampf|\bdtpa?\b|\bdt\b|"
    r"diphtérie|tétanos|coqueluche|difterite|tetano|pertosse",
    "pneumococcal": r"pneumokokk|pneumocoq|pneumococc|\bpcv\d*\b|\bppv\d*\b|\bppsv\d*\b",
    "men_acwy": r"meningokokk|méningocoq|meningococc|acwy",
    "men_b": r"meningokokk|méningocoq|meningococc|\bmenb\b|4cmenb|bexsero|gruppe b\b",
    "rsv": r"\brsv\b|\bvrs\b|synzytial|syncytial|sinciziale",
    "mmr": r"\bmmrv?\b|masern|mumps|röteln|rougeole|oreillons|rubéole|morbillo|parotite|"
    r"rosolia|\brorv?\b|\bmprv?\b",
    "hepb": r"(hepatitis|hépatite|epatite)[ -]?b\b|\bhbv\b|\bhep\.? ?b\b",
    "hepa": r"(hepatitis|hépatite|epatite)[ -]?a\b|\bhav\b|\bhep\.? ?a\b",
    "hpv": r"\bhpv\b|papillom",
}
_VACCINE_RE = {v: re.compile(p) for v, p in VACCINE_PATTERNS.items()}


@dataclass(frozen=True)
class Chunk:
    page: int
    n: int  # 1-based position on the page
    section_path: str | None
    text: str
    vaccines: tuple[str, ...]

    @property
    def words(self) -> int:
        return len(self.text.split())


def vaccines_in(text: str) -> tuple[str, ...]:
    low = text.lower()
    return tuple(v for v, rx in _VACCINE_RE.items() if rx.search(low))


def body_size(pages: list[list[Line]]) -> float:
    """The font size most of the document's words are set in."""
    sizes: Counter[float] = Counter()
    for lines in pages:
        for line in lines:
            sizes[line.size] += len(line.text.split())
    return sizes.most_common(1)[0][0] if sizes else 10.0


def heading_sizes(pages: list[list[Line]], body: float) -> list[int]:
    """Sizes of bold headings, largest first: their index is the heading level."""
    found = {
        round(line.size)
        for lines in pages
        for line in lines
        if not line.table and line.bold >= 0.9 and line.size >= body + HEADING_STEP
    }
    return sorted(found, reverse=True)


def heading_level(line: Line, body: float, sizes: list[int]) -> int | None:
    if line.table or len(line.text) > 160:
        return None
    if line.bold >= 0.9 and line.size >= body + HEADING_STEP and round(line.size) in sizes:
        return sizes.index(round(line.size))
    if line.bold >= 0.7 and abs(line.size - body) < 1.0 and NUMBERED.match(line.text):
        return len(sizes)
    return None


def chunk_text(lines: list[Line]) -> str:
    """Text lines joined with hyphenation; every table row on its own line."""
    parts: list[str] = []
    run: list[str] = []
    for line in lines:
        if line.table:
            if run:
                parts.append(join_lines(run))
                run = []
            parts.append(line.text)
        else:
            run.append(line.text)
    if run:
        parts.append(join_lines(run))
    return "\n".join(parts)


@dataclass
class _Heading:
    level: int
    text: str
    size: float
    title: bool  # the document title: kept out of the section path


def chunk_document(pages: list[list[Line]]) -> list[Chunk]:
    body = body_size(pages)
    sizes = heading_sizes(pages, body)
    tops = [line for lines in pages for line in lines if heading_level(line, body, sizes) == 0]
    # Titles are not numbered: "5. Allgemeine Hinweise" alone on page 1 is still a section.
    title_is_top = {t.page for t in tops} == {1} and not any(NUMBERED.match(t.text) for t in tops)
    stack: list[_Heading] = []
    chunks: list[Chunk] = []

    def path() -> str | None:
        return " › ".join(h.text[:90] for h in stack if not h.title) or None

    for number, lines in enumerate(pages, 1):
        page_chunks: list[tuple[str | None, list[Line], bool]] = []  # (section, lines, split)
        current: list[Line] = []
        section = path()
        split = False
        open_heading: _Heading | None = None  # a heading whose next line may continue it

        for line in lines:
            level = heading_level(line, body, sizes)
            if (
                open_heading is not None
                and not line.table
                and line.bold >= 0.7
                and abs(line.size - open_heading.size) < 0.5
                and not SENTENCE_END.search(open_heading.text)
                and not NUMBERED.match(line.text)
            ):
                open_heading.text = join_lines([open_heading.text, line.text])
                current.append(line)
                section = path()
                continue
            if level is not None:
                if current:
                    page_chunks.append((section, current, split))
                while stack and stack[-1].level >= level:
                    stack.pop()
                open_heading = _Heading(level, line.text, line.size, title_is_top and level == 0)
                stack.append(open_heading)
                section, split = path(), False
                current = [line]
                continue
            open_heading = None
            words = sum(len(x.text.split()) for x in current)
            if current and (
                (words >= TARGET_WORDS and SENTENCE_END.search(current[-1].text))
                or words >= MAX_WORDS
            ):
                page_chunks.append((section, current, split))
                current, split = [], True
            current.append(line)
        if current:
            page_chunks.append((section, current, split))

        merged: list[tuple[str | None, list[Line]]] = []
        for sec, part, was_split in page_chunks:
            words = sum(len(x.text.split()) for x in part)
            if was_split and merged and words < TAIL_WORDS and merged[-1][0] == sec:
                merged[-1] = (sec, merged[-1][1] + part)
            elif words >= MIN_WORDS:
                merged.append((sec, part))
        for n, (sec, part) in enumerate(merged, 1):
            text = chunk_text(part)
            chunks.append(Chunk(number, n, sec, text, vaccines_in(text)))
    return chunks
