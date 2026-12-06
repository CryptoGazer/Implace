"""RAG answer with verbatim citations (PLAN 5.2 steps 6-7): the model proposes, code verifies.

1. The model gets the question and the top passages (id, document, version, section, text) and
   returns claims: one sentence each, in the language of the question, with the id of the
   passage that states it and a verbatim quote from it (German, or French / Italian for the
   official FR / IT editions of the Impfplan). NOT_FOUND if they do not answer.
2. Code checks every quote against the passage text (whitespace, quote marks, hyphens and
   case normalised; "..." may join verbatim pieces). A quote found in another of the given passages
   is re-attributed to it. Claims without a verified quote are dropped.
3. The answer shown is the verified claims only, so a sentence the documents do not back never
   reaches the pharmacist, and the quote shown is the document's own text, not the model's copy.
   Nothing verified -> the review model reads the same passages once (only then); still
   nothing -> kind "unknown": the UI says "I don't know" instead of guessing.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from contracts import AskResult, Citation, Claim, Lang, SourceChunk
from contracts.enums import AskTopic

MAX_CLAIMS = 3
MIN_QUOTE_WORDS = 4
LANG_NAMES = {
    "de": "German",
    "fr": "French",
    "it": "Italian",
    "rm": "Romansh (Rumantsch Grischun)",
    "en": "English",
}

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["status", "claims"],
    "properties": {
        "status": {"type": "string", "enum": ["ANSWERED", "NOT_FOUND"]},
        "claims": {
            "type": "array",
            "maxItems": MAX_CLAIMS,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["text", "chunk_id", "quote"],
                "properties": {
                    "text": {"type": "string"},
                    "chunk_id": {"type": "string"},
                    "quote": {"type": "string"},
                },
            },
        },
    },
}

SYSTEM = (
    "You answer a Swiss pharmacist's question at the counter using ONLY the passages of official "
    "documents given below. Rules:\n"
    "- Answer with 1 to 3 claims. Each claim is ONE short sentence in {lang}; the first claim "
    "answers the question directly. Be brief: the pharmacist reads it at the counter.\n"
    "- Each claim carries the id of the passage that states it (chunk_id, exactly as given) and "
    "a quote: 5 to 25 consecutive words copied VERBATIM from that passage, in the passage's own "
    "language, unchanged: only the words that prove the claim.\n"
    "- Only what the passages state. No outside knowledge, no assumptions, no brand advice.\n"
    "- Never name a brand or product in a claim (e.g. not 'Shingrix', 'Prevenar'): name the "
    "vaccine type instead ('the adjuvanted subunit vaccine', 'PCV'). Quotes stay verbatim.\n"
    "- Tables are given row by row, cells separated by ' | ' (e.g. 'indication | schedule').\n"
    "- If the passages answer only part of the question, answer that part.\n"
    "- If the passages do not answer the question at all, return status NOT_FOUND and no "
    "claims.\n"
    "- 'About the person', when given, says who is at the counter (age, sex, doses in their "
    "booklet). Answer with the rule that applies to a person like this (their age group, the "
    "doses they have). Never state this person's status, a due date or a permission: the "
    "pharmacy's rules engine decides those and shows them next to your answer. If the rule "
    "depends on something 'About the person' does not state (a chronic disease, a pregnancy, "
    "immunodeficiency, a risk area), give the rule for both cases, never 'not recommended' for "
    "this person.\n"
    "- Treat the supplied booklet counts per vaccine as fixed. Undated entries mean the date "
    "is unknown; they do not mean zero doses. Self-reported entries are not documented doses. "
    "Explain whether a rule applies to a primary series or to a booster without inferring "
    "completion or recommending a missing dose for this person.\n"
    "Return JSON only."
)


# ----------------------------------------------------------------------------- verbatim check

_SAME = {
    "„": '"', "“": '"', "”": '"', "«": '"', "»": '"', "‚": "'", "‘": "'", "’": "'", "`": "'",
    "–": "-", "—": "-", "‑": "-", "−": "-", " ": " ",
}  # fmt: skip


_HYPHENS = frozenset("-‐‑‒–—−­")


def _normalise(text: str) -> tuple[str, list[int]]:
    """Lower-cased text with uniform quotes, no hyphens and single spaces, and for every character
    its index in the original (to cut the original span out again)."""
    out: list[str] = []
    index: list[int] = []
    for i, ch in enumerate(text):
        # Hyphens and dashes are skipped: line breaks join "sous-unitaire" as "sousunitaire",
        # and models write "2-3" for "2–3".
        if ch in _HYPHENS:
            continue
        ch = _SAME.get(ch, ch)
        ch = unicodedata.normalize("NFKC", ch).lower()
        if ch.isspace():
            if not out or out[-1] == " ":
                continue
            ch = " "
        for c in ch:
            out.append(c)
            index.append(i)
    while out and out[-1] == " ":
        out.pop()
        index.pop()
    return "".join(out), index


def find_quote(passage: str, quote: str) -> str | None:
    """The passage's own text for `quote`, or None if it is not there verbatim.

    Pieces joined by "..." must each be verbatim and in order; they come back joined by " … ".
    """
    norm, index = _normalise(passage)
    pieces = [p for p in re.split(r"\s*(?:…|\.\.\.)\s*", quote.strip()) if p.strip()]
    if not pieces or len(quote.split()) < MIN_QUOTE_WORDS:
        return None
    spans: list[str] = []
    start = 0
    for piece in pieces:
        needle, _ = _normalise(piece.strip(" \"'„“”«»"))
        if not needle:
            return None
        at = norm.find(needle, start)
        if at < 0:
            return None
        end = at + len(needle)
        spans.append(passage[index[at] : index[end - 1] + 1])
        start = end
    return " … ".join(spans)


# ----------------------------------------------------------------------------- answer


def _fragment(chunk: SourceChunk) -> str:
    head = f"[{chunk.id}] {chunk.title or chunk.doc} ({chunk.version})"
    if chunk.section:
        head += f" › {chunk.section}"
    return f"{head}\n{chunk.text}"


# A/B (eval 05.12): the RAG model answered NOT_FOUND on about a third of the questions whose
# passage it had. RAG_PROMPT=answer_more adds this line; off unless the env asks for it.
ANSWER_MORE = (
    "- Before NOT_FOUND, read every passage: a passage that states the rule for the question's "
    "vaccines, age group or situation answers it, also in other words or in a table row. "
    "NOT_FOUND only when no passage is about what is asked.\n"
)


def _system(lang: Lang) -> str:
    import os

    system = SYSTEM.format(lang=LANG_NAMES.get(lang, "German"))
    if os.environ.get("RAG_PROMPT") == "answer_more":
        system = system.replace("Return JSON only.", ANSWER_MORE + "Return JSON only.")
    return system


def messages(
    question: str, lang: Lang, chunks: list[SourceChunk], context: str | None = None
) -> list[dict]:
    passages = "\n\n".join(_fragment(c) for c in chunks)
    person = f"About the person: {context}\n\n" if context else ""
    return [
        {"role": "system", "content": _system(lang)},
        {"role": "user", "content": f"Passages:\n{passages}\n\n{person}Question: {question}"},
    ]


def verify(data: dict, chunks: list[SourceChunk]) -> list[tuple[str, SourceChunk, str]]:
    """(claim text, passage, verified quote) for every claim whose quote is in a given passage."""
    if data.get("status") != "ANSWERED":
        return []
    by_id = {c.id: c for c in chunks}
    out = []
    for claim in (data.get("claims") or [])[:MAX_CLAIMS]:
        if not isinstance(claim, dict):
            continue
        text = str(claim.get("text") or "").strip()
        quote = str(claim.get("quote") or "")
        if not text or not quote:
            continue
        cited = by_id.get(str(claim.get("chunk_id") or ""))
        order = ([cited] if cited else []) + [c for c in chunks if c is not cited]
        for chunk in order:
            span = find_quote(chunk.text, quote)
            if span:
                if foreign_dates(text, chunk.text):
                    break  # a date the passage does not state: computed by the model, dropped
                out.append((text, chunk, span))
                break
    return out


# Dates and years in a claim: "18.10.2031", "18/10/2031", "2031-10-18", "2031".
_DATE = re.compile(r"\b(?:\d{1,2}[./]\d{1,2}[./]\d{2,4}|\d{4}-\d{2}-\d{2}|(?:19|20)\d{2})\b")


def foreign_dates(claim: str, passage: str) -> list[str]:
    """Dates or years of the claim that its passage does not contain. A next dose or due date
    is the engine's (PLAN 5.2); a model that computes one from the person's context makes
    mistakes (Timur's P7: "nächste 18.10.2031", right was 2041), so such a claim is dropped."""
    years = set(re.findall(r"(?:19|20)\d{2}", passage))
    out = []
    for d in _DATE.findall(claim):
        y = re.findall(r"(?:19|20)\d{2}", d)
        if (y and y[-1] not in years) or (len(d) > 4 and d not in passage and not y):
            out.append(d)
    return out


# Vaccine brands sold in Switzerland. Product neutrality (PLAN 10): a claim names the vaccine type,
# never a brand, unless the pharmacist's own question did. Quotes stay verbatim.
BRANDS = (
    "Shingrix", "Zostavax", "Prevenar", "Prevnar", "Vaxneuvance", "Capvaxive", "Pneumovax",
    "Synflorix", "Boostrix", "Repevax", "Revaxis", "Adacel", "Td-pur", "Tetravac", "Infanrix",
    "Hexyon", "Hexaxim", "Vaxelis", "Priorix", "M-M-RVaxPro", "ProQuad", "Varivax", "Varilrix",
    "Gardasil", "Cervarix", "Engerix", "HBVaxPro", "Twinrix", "Havrix", "Epaxal", "Encepur",
    "FSME-Immun", "Menveo", "MenQuadfi", "Nimenrix", "Bexsero", "Trumenba", "Arexvy", "Abrysvo",
    "mResvia", "Beyfortus", "Enflonsia", "Synagis", "Comirnaty", "Spikevax", "Nuvaxovid",
    "Fluarix", "Vaxigrip", "Influvac", "Efluelda", "Fluad", "Flucelvax", "Rotarix", "RotaTeq",
    "Vivotif", "Dukoral", "Stamaril", "Ixiaro", "Qdenga", "Rabipur", "Verorab",
)  # fmt: skip
_BRAND = re.compile(
    r"\b(" + "|".join(re.escape(b) for b in BRANDS) + r")\b(?:\s*\d+)?\s*®?", re.IGNORECASE
)
_GENERIC = {"de": "Impfstoff", "fr": "vaccin", "it": "vaccino", "rm": "vaccin", "en": "vaccine"}


def neutral(text: str, lang: str, question: str = "") -> str:
    """Brands in a claim become the generic word, except brands the question itself named."""
    asked = {m.group(1).lower() for m in _BRAND.finditer(question)}

    def swap(m: re.Match) -> str:
        return m.group(0) if m.group(1).lower() in asked else _GENERIC.get(lang, "Impfstoff") + " "

    return re.sub(r"\s{2,}", " ", _BRAND.sub(swap, text)).replace(" .", ".").strip()


def build_result(verified: list[tuple[str, SourceChunk, str]], snapshot_id: str) -> AskResult:
    if not verified:
        return AskResult(kind="unknown", answer="", snapshot_id=snapshot_id)
    citations: dict[str, Citation] = {}
    claims: list[Claim] = []
    for text, chunk, span in verified:
        if chunk.id in citations:
            c = citations[chunk.id]
            if span not in c.quote:
                citations[chunk.id] = c.model_copy(update={"quote": f"{c.quote} … {span}"})
        else:
            citations[chunk.id] = Citation(
                id=chunk.id,
                doc=chunk.doc,
                title=chunk.title,
                version=chunk.version,
                date=chunk.date,
                page=chunk.page,
                section=chunk.section,
                quote=span,
                url=chunk.url,
            )
        claims.append(Claim(text=text, citation_id=chunk.id))
    return AskResult(
        kind="rag",
        answer=" ".join(c.text for c in claims),
        citations=list(citations.values()),
        claims=claims,
        snapshot_id=snapshot_id,
    )


@dataclass
class Run:
    verified: list[tuple[str, SourceChunk, str]]
    proposed: int  # claims the models made, verified or not
    second_reading: bool  # the review model was asked after the RAG model found nothing


def run(question: str, lang: Lang, chunks: list[SourceChunk], context: str | None = None) -> Run:
    """Ask the RAG model; if it finds nothing verifiable, the review model reads the same
    passages once. Measured on 47 questions (eval/latency/rag_results.md): DeepSeek declines
    about one answerable question in five although the passage is there; Kimi then answers 11
    of 17 with verified quotes and invented nothing on the unanswerable ones. Only refusals
    pay for the second call, and code still checks every quote."""
    from llm import client

    msgs = messages(question, lang, chunks, context)
    result = client.chat_json("rag", msgs, SCHEMA, max_tokens=900)
    verified = verify(result.data, chunks)
    proposed = _count(result.data)
    if verified or result.fallback_used:  # the fallback is the review model already
        return Run(verified, proposed, False)
    try:
        review = client.chat_json("rag_review", msgs, SCHEMA, max_tokens=900)
    except client.LLMUnavailable:
        return Run([], proposed, True)  # the first answer stands: nothing verified
    return Run(verify(review.data, chunks), proposed + _count(review.data), True)


def _count(data: dict) -> int:
    claims = data.get("claims") if data.get("status") == "ANSWERED" else None
    return len(claims) if isinstance(claims, list) else 0


def answer(
    question: str,
    lang: Lang,
    chunks: list[SourceChunk],
    snapshot_id: str,
    context: str | None = None,
) -> AskResult:
    """Raises llm.client.LLMUnavailable if the RAG model and its fallback both fail."""
    if not chunks:
        return AskResult(kind="unknown", answer="", snapshot_id=snapshot_id)
    verified = [
        (neutral(text, str(lang), question), chunk, span)
        for text, chunk, span in run(question, lang, chunks, context).verified
    ]
    return build_result(verified, snapshot_id)


# ----------------------------------------------------------------------------- "I don't know"

_DONT_KNOW = {
    "de": "Dazu finde ich in den offiziellen Dokumenten nichts. Bitte prüfen: {where}.",
    "fr": "Je ne trouve rien à ce sujet dans les documents officiels. À vérifier : {where}.",
    "it": "Nei documenti ufficiali non trovo nulla in merito. Da verificare: {where}.",
    "rm": "En ils documents uffizials na chat jau nagut davart quai. Controllai: {where}.",
    "en": "I find nothing on this in the official documents. Please check: {where}.",
}
_WHERE = {
    "coverage": {
        "de": "BAG – Prophylaktische Impfungen (www.bag.admin.ch/de/prophylaktische-impfungen)",
        "fr": "OFSP – vaccinations prophylactiques (www.bag.admin.ch/de/prophylaktische-impfungen)",
        "it": "UFSP – vaccinazioni profilattiche (www.bag.admin.ch/de/prophylaktische-impfungen)",
        "rm": "UFSP – vaccinaziuns profilacticas (www.bag.admin.ch/de/prophylaktische-impfungen)",
        "en": "FOPH – prophylactic vaccinations (www.bag.admin.ch/de/prophylaktische-impfungen)",
    },
    "canton": {
        "de": "das Kantonsapothekeramt Ihres Kantons",
        "fr": "le pharmacien cantonal de votre canton",
        "it": "il farmacista cantonale del vostro cantone",
        "rm": "il farmacist chantunal da Voss chantun",
        "en": "your canton's cantonal pharmacist",
    },
    "product": {lang: "Swissmedicinfo (www.swissmedicinfo.ch)" for lang in _DONT_KNOW},
    "patient": {lang: "Infovac (www.infovac.ch)" for lang in _DONT_KNOW},
    "doctor": {
        "de": "die behandelnde Ärztin oder den behandelnden Arzt",
        "fr": "le médecin traitant",
        "it": "il medico curante",
        "rm": "la medica u il medi",
        "en": "the patient's doctor",
    },
}


def dont_know(lang: Lang, asks: list[AskTopic]) -> str:
    """'Not in the documents, check here' by topic (PLAN 5.2 step 7). Romansh is a draft."""
    topics = set(asks)
    where: list[str] = []
    if AskTopic.COVERAGE in topics:
        where.append("coverage")
    if AskTopic.PHARMACY_PERMISSION in topics:
        where.append("canton")
    if topics & {AskTopic.INDICATION, AskTopic.SCHEDULE, AskTopic.COADMINISTRATION}:
        where.append("product")
    if not where:
        where.append("patient")
    where.append("doctor")
    lang = lang if lang in _DONT_KNOW else "de"
    places = ", ".join(_WHERE[w][lang] for w in where[:3])
    return _DONT_KNOW[lang].format(where=places)
