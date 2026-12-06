"""Words pharmacists use for vaccines and places, mapped to contract codes without a model.

Why code and not the prompt: the parse model must stay fast (short prompt), and a long word list
in the prompt made Inkling miss its timeout in 83 of 145 calls. The eval also showed that the
models' systematic vaccine errors are exactly what a word list fixes (docs/models.md):
  - a vaccine outside our list is pushed into one of our codes (yellow fever -> influenza);
  - tetanus ("Starrkrampf", "tetanos") is read as TBE.
So when the question names a vaccine this glossary knows, the glossary decides the vaccines unless
the model and the actual question agree that a separate mention is history. A Swiss town fixes the
canton the same way, and "turns 65 tomorrow" means 64 today (every model read 65).
Conditions stay with the model: a word list cannot see "not pregnant".

Terms are matched on whole words, case and accents ignored. A trailing * also matches longer
words (German compounds: "Grippe*" matches "Grippeimpfung"). "fr:zona" matches only when the
question language is French ("zona" is "area" in Italian); lang="*" (booklet rows, where
the language is unknown and "zona" can only be the vaccine) matches them all.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from functools import cache

from contracts.enums import AskTopic, Intent, VaccineId
from contracts.questions import ParsedQuestion

# Vaccines in our list. Key: the code(s) a term stands for ("hepa+hepb" for combinations).
VACCINE_TERMS = {
    "influenza": "grippe*, grippa*, influenza*, flu, antigrippal*, antinfluenzal*, fluarix*, "
    "vaxigrip*, influvac*, efluelda*, fluad*, flucelvax*, fluenz*, agrippal*, inflexal*, "
    "mutagrip*, begrivac*, fluvirin*, influsplit*",
    "covid19": "covid*, corona*, sars cov*, comirnaty*, spikevax*, nuvaxovid*, kostaive",
    "tbe": "fsme*, tbe, zeckenimpf*, zeckenschutzimpf*, zeckenenzephalitis, "
    "zeckenencephalitis, frühsommer meningo*, gegen zecken, encéphalite à tiques, "
    "encéphalite à tique, méningo encéphalite verno estivale, contre les tiques, "
    "encefalite da zecche, encefalite da zecca, meningoencefalite da zecche, contro le zecche, "
    "tick borne encephalitis, tick borne, encepur*, ticovac*",
    "zoster": "gürtelrose*, zoster*, herpes zoster, fr:zona, fuoco di sant antonio, "
    "fuoco di santantonio, shingles, shingrix*, zostavax*",
    "dtp": "tetanus*, tétanos, tetano, antitetan*, starrkrampf*, wundstarrkrampf*, diphtherie*, "
    "diphtérie*, difterite, diphtheria, keuchhusten*, pertussis*, coqueluche, pertosse, "
    "whooping cough, dt, dtp, dtpa*, dtap, tdap, td, tdpa, boostrix*, adacel*, revaxis, "
    "repevax, tetravac, infanrix*, ditanrix*, anatoxal*, tetanol*, pentavac*, pediacel*",
    # Hexavalent (DTPa-IPV-Hib-HBV): the infant series counts for hepatitis B too.
    "dtp+hepb": "infanrix hexa*, hexyon*, hexaxim*, vaxelis*",
    "pneumococcal": "pneumokokk*, pneumococ*, pneumocoq*, antipneumococ*, prevenar*, "
    "vaxneuvance, capvaxive, pneumovax*, synflorix*, pcv, pcv13, pcv15, pcv20, pcv21, ppv23, "
    "ppsv23",
    "men_acwy": "acwy, meningokokken acwy, meningokokken c, menacwy, men acwy, menc, "
    "méningocoque acwy, méningocoques acwy, méningocoque c, meningococco acwy, "
    "meningococchi acwy, meningococco c, meningococcal acwy, menveo*, nimenrix*, menquadfi*, "
    "mencevax*, menactra*, menjugate*, neisvac*, meningitec*",
    "men_b": "meningokokken b, menb, men b, méningocoque b, méningocoques b, meningococco b, "
    "meningococchi b, meningococcal b, meningococcus b, bexsero*, trumenba*",
    # No serogroup named: both meningococcal vaccines (a named group above wins, see _outermost).
    "men_acwy+men_b": "meningokokk*, méningocoq*, meningococ*",
    "rsv": "rsv*, rs virus, vrs, synzyt*, syncyt*, sincizi*, arexvy*, abrysvo*, mresvia*, "
    "beyfortus*, nirsevimab",
    "mmr": "mmr*, ror, mpr, masern*, mumps*, röteln*, rougeole, oreillons, rubéole, morbillo, "
    "parotite, rosolia, measles, rubella, priorix*, m m rvaxpro, mmrvaxpro, m m r, triviraten*, "
    "moru viraten*, proquad*, rouvax*, attenuvax*",
    "hepb": "hepatitis b, hépatite b, epatite b, hep b, hbv, engerix*, hbvaxpro*, heplisav*, "
    "hb vax*, gen h b vax*, heprecomb*",
    "hepa": "hepatitis a, hépatite a, epatite a, hep a, hav, havrix*, epaxal*, avaxim*, vaqta*",
    "hepa+hepb": "twinrix*, hepatitis a und b, hepatitis a u b, hepatitis a b, "
    "hepatitis a and b, hépatite a et b, hépatite a b, epatite a e b, epatite a b",
    "hpv": "hpv*, papillom*, gardasil*, cervarix*",
}

# Vaccines outside our list: never mapped to a code; the assistant says "not in our sources".
OTHER_TERMS = {
    "yellow_fever": "gelbfieber*, fièvre jaune, febbre gialla, febra gelga, yellow fever, "
    "stamaril*",
    "rabies": "tollwut*, fr:rage, it:rabbia, rabies, antirabique*, antirabbic*, rabipur*, verorab*",
    "typhoid": "typhus*, typhoid*, typhoïde, tifo, tifoide*, tifoidea, typhim*, vivotif*",
    "cholera": "cholera*, colera, choléra, dukor*",
    "japanese_encephalitis": "japanische enzephalitis, japanische encephalitis, "
    "encéphalite japonaise, encefalite giapponese, japanese encephalitis, ixiaro*",
    "dengue": "dengue*, qdenga*, dengvaxia*",
    "chikungunya": "chikungunya*, ixchiq*, vimkunya*",
    "varicella": "windpocken*, varizellen*, varicelle*, varicella*, chickenpox, chicken pox, "
    "varilrix*, varivax*",
    "polio": "polio*, kinderlähmung*, ipv, opv",
    "tuberculosis": "bcg, tuberkulose*, tuberculose, tubercolosi, tuberculosis",
    "mpox": "mpox, affenpocken*, variole du singe, vaiolo delle scimmie, monkeypox, jynneos*, "
    "imvanex*",
    "rotavirus": "rotavirus*, rotarix*, rotateq*",
    "hib": "hib, haemophilus*, hiberix*, act hib",
}

# Canton names in German, French, Italian, Romansh and English; * also matches adjectives
# ("Tessiner", "Walliser"). Longer names win: "Basel-Landschaft" is BL, not BS.
CANTON_TERMS = {
    "ZH": "zürich*, zurigo, turitg, zürcher*",
    "BE": "bern, berne, berna, berner*, jura bernois, berner jura",
    "LU": "luzern*, lucerne, lucerna",
    "UR": "uri",
    "SZ": "schwyz*, svitto, schwytz",
    "OW": "obwalden, obwald, obvaldo",
    "NW": "nidwalden, nidwald, nidvaldo",
    "GL": "glarus, glaris, glarona, glaruna, glarner*",
    "ZG": "zoug, zugo, zuger*",
    "FR": "freiburg, fribourg*, friburgo, friburg",
    "SO": "solothurn*, soleure, soletta",
    "BS": "basel, basel stadt, bâle, bâle ville, basilea, basilea città, basler*",
    "BL": "basel landschaft, baselland*, basel land, baselbiet*, bâle campagne, basilea campagna",
    "SH": "schaffhausen*, schaffhouse, sciaffusa",
    "AR": "appenzell ausserrhoden, ausserrhoden*, appenzell rhodes extérieures, appenzello esterno",
    "AI": "appenzell, appenzell innerrhoden, innerrhoden*, appenzell rhodes intérieures, "
    "appenzello interno",
    "SG": "st gallen, sankt gallen, st gall, saint gall, san gallo, son gagl",
    "GR": "graubünden*, grisons, grigioni, grischun*, bündner*, coire",
    "AG": "aargau*, argovie, argovia",
    "TG": "thurgau*, thurgovie, turgovia",
    "TI": "tessin*, ticino*, ticinese",
    "VD": "waadt*, vaud*",
    "VS": "wallis*, valais*, vallese, vallais",
    "NE": "neuenburg*, neuchâtel*",
    "GE": "genf, genfer*, genève*, ginevra, genevra, geneva",
    "JU": "jura, jurassien*",
}

# Canton capitals and towns above ~10 000 inhabitants (exact words only: "Emmen" is not
# "Emmental"). Left out on purpose: names that are also common words (Baden, Bulle, Gland) and
# names shared by two cantons (Reinach, Gossau, Muri). "Zug" is matched only after
# "in/aus/von/Kanton", because "im Zug" is "on the train".
TOWNS = {
    "ZH": "winterthur, uster, dübendorf, dietikon, wetzikon, wädenswil, kloten, bülach, horgen, "
    "thalwil, adliswil, opfikon, schlieren, regensdorf, volketswil, meilen, illnau effretikon, "
    "stäfa",
    "BE": "biel, bienne, thun, köniz, burgdorf, langenthal, steffisburg, spiez, interlaken, "
    "ostermundigen, lyss, münsingen",
    "LU": "emmen, kriens, horw, ebikon, sursee",
    "UR": "altdorf",
    "SZ": "einsiedeln, freienbach, küssnacht",
    "OW": "sarnen",
    "NW": "stans",
    "ZG": "cham, baar, steinhausen",
    "FR": "murten, morat, villars sur glâne",
    "SO": "olten, grenchen",
    "BS": "riehen",
    "BL": "liestal, allschwil, muttenz, pratteln, binningen",
    "SH": "neuhausen am rheinfall",
    "AR": "herisau",
    "SG": "rapperswil jona, rapperswil, wil, altstätten, uzwil",
    "GR": "chur, coira, cuira, davos, st moritz",
    "AG": "aarau, wettingen, wohlen, brugg, zofingen, lenzburg, rheinfelden, oftringen",
    "TG": "frauenfeld, kreuzlingen, arbon, amriswil, weinfelden",
    "TI": "lugano, bellinzona, locarno, mendrisio, chiasso, biasca",
    "VD": "lausanne, losanna, yverdon, montreux, nyon, renens, vevey, morges, pully",
    "VS": "sion, sitten, martigny, monthey, sierre, siders, brig, visp, zermatt, naters",
    "NE": "la chaux de fonds, le locle",
    "GE": "carouge, vernier, lancy, meyrin, onex, thônex",
    "JU": "delémont, delsberg",
}

CANTON_CODES = frozenset(CANTON_TERMS)
_ZUG = re.compile(r"\b(?:in|aus|von|kanton|canton|cantone|chantun|a)\s+zug\b")
# "Kanton ZH", "canton VD": an upper-case code right after the word for canton.
_CODE = re.compile(r"\b(?:[Kk]anton|[Kk]t|[Cc]anton[e]?|[Cc]hantun)\.?\s+([A-Z]{2})\b")


def _fold(text: str) -> str:
    """Lower case without accents, one character per input character (spans map back)."""
    out = []
    for ch in text:
        base = "".join(c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c))
        out.append((base or ch).lower()[0])
    return "".join(out)


def fold(text: str) -> str:
    """Lower case without accents (public form of _fold, for other readers of free text)."""
    return _fold(text)


def _words(text: str) -> str:
    """_fold with every non-alphanumeric character as a space, same length as the input."""
    return "".join(c if c.isalnum() else " " for c in _fold(text))


@dataclass(frozen=True)
class _Term:
    value: str
    pattern: re.Pattern[str]
    lang: str | None


def _compile(table: dict[str, str], prefix_ok: bool = True) -> list[_Term]:
    terms = []
    for value, spec in table.items():
        for raw in (t.strip() for t in spec.split(",")):
            lang, _, term = raw.rpartition(":")
            prefix = raw.endswith("*") and prefix_ok
            spellings = {term.rstrip("*")}
            # German umlauts are also typed as ae/oe/ue ("Guertelrose").
            spellings.add(
                term.rstrip("*").translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue"}))
            )
            for spelling in spellings:
                body = r"\s+".join(re.escape(w) for w in _words(spelling).split())
                pattern = re.compile(rf"\b{body}" + ("" if prefix else r"\b"))
                terms.append(_Term(value, pattern, lang or None))
    return terms


@cache
def _tables() -> dict[str, list[_Term]]:
    return {
        "vaccine": _compile(VACCINE_TERMS),
        "other": _compile(OTHER_TERMS),
        "canton": _compile(CANTON_TERMS) + _compile(TOWNS, prefix_ok=False),
    }


def _matches(kind: str, words: str, lang: str | None) -> list[tuple[int, int, str]]:
    found = []
    for term in _tables()[kind]:
        if term.lang and lang != "*" and term.lang != lang:  # "*": booklets, any language
            continue
        found += [(m.start(), m.end(), term.value) for m in term.pattern.finditer(words)]
    return _outermost(found)


def _outermost(spans: list[tuple[int, int, str]]) -> list[tuple[int, int, str]]:
    """Drop matches inside a longer one ("Meningokokken" inside "Meningokokken B")."""
    keep = [
        s
        for s in spans
        if not any(o[0] <= s[0] and s[1] <= o[1] and o[1] - o[0] > s[1] - s[0] for o in spans)
    ]
    return sorted(set(keep))


@dataclass(frozen=True)
class Found:
    vaccines: list[VaccineId]  # our codes, in the order the question names them
    others: list[str]  # vaccines outside our list, as written in the question
    other_keys: list[str]  # their glossary keys ("yellow_fever"), same order
    cantons: list[str]  # distinct canton codes named (towns included), in order


def find(text: str, lang: str | None = None) -> Found:
    words = _words(text)
    hits = [value for _, _, value in _matches("vaccine", words, lang)]
    if {"men_acwy", "men_b"} & set(hits):  # "meningococcs ACWY": the named group only
        hits = [v for v in hits if v != "men_acwy+men_b"]
    vaccines: list[VaccineId] = []
    for value in hits:
        vaccines += [VaccineId(v) for v in value.split("+") if VaccineId(v) not in vaccines]
    others: dict[str, str] = {}
    for start, end, value in _matches("other", words, lang):
        others.setdefault(value, text[start:end])
    cantons = [value for _, _, value in _matches("canton", words, lang)]
    if _ZUG.search(words):
        cantons.append("ZG")
    cantons += [m.group(1) for m in _CODE.finditer(text) if m.group(1) in CANTON_CODES]
    return Found(vaccines, list(others.values()), list(others), list(dict.fromkeys(cantons)))


# "Kunde wird morgen 65", "aura 65 ans demain", "domani compie 65 anni", "vegn damaun 65 onns",
# "turns 65 tomorrow": the age today is one less. "Oggi compie 16" (today) stays 16.
_TURN_AGE = re.compile(
    r"\b(?:wird|werden|aura|auront|compie|compira|fara|vegn|turns|turning|will\s+(?:be|turn))\b"
    r"(?:\s+[^\s\d.?!;]+){0,3}?\s+(\d{1,3})"
    r"(?=\s*(?:jahren?\b|j\b|ans?\b|anni\b|onns\b|years?\b|[,.;:!?)]|$"
    r"|(?:tomorrow|next|soon|demain|bientot|domani|presto|damaun|morgen|bald)\b))"
)
_FUTURE = re.compile(
    r"\b(?:morgen|ubermorgen|uebermorgen|nachste\w*|naechste\w*|bald|demain|prochaine?s?|bientot"
    r"|domani|dopodomani|prossim\w*|presto|damaun|proxim\w*|tomorrow|next|soon"
    r"|in\s+\d+\s+(?:tagen|wochen|monaten|jours|semaines|mois|giorni|settimane|mesi|days|weeks"
    r"|months|dis|emnas|mais))\b"
)


def age_today(text: str, stated: int | None) -> int | None:
    """The model's age, minus one when the question says the patient turns that age soon."""
    if stated is None:
        return None
    folded = _fold(text)
    if _BIRTH_DATE.search(folded):
        return stated  # counted from the birth date (age_from_birth): nothing to adjust
    for m in _TURN_AGE.finditer(folded):
        if int(m.group(1)) != stated:
            continue
        start = max(folded.rfind(c, 0, m.start()) for c in ".?!;") + 1
        ends = [i for i in (folded.find(c, m.end()) for c in ".?!;") if i >= 0]
        if _FUTURE.search(folded, start, min(ends, default=len(folded))):
            return stated - 1
    return stated


_MONTHS = {
    name: i + 1
    for names in (
        "januar februar marz april mai juni juli august september oktober november dezember",
        "janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre",
        "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre "
        "dicembre",
        "january february march april may june july august september october november december",
    )
    for i, name in enumerate(names.split())
}
_MONTH = "|".join(sorted(_MONTHS, key=len, reverse=True))
_YEAR = r"((?:19|20)\d{2})"
# A word that says a birth date follows (on folded text: "né" is "ne", "März" is "marz").
_BORN = (
    r"(?:(?<![a-z])(?:geboren|geb\.?|geburtsdatum|nee?|nata|nato|data\s+di\s+nascita"
    r"|date\s+de\s+naissance|born|dob|date\s+of\s+birth)|\*)"
    r"\s*[:,]?\s*(?:(?:am|le|il|on|the|den)\s+)?"
)
_BIRTH_DATE = re.compile(
    _BORN
    + r"(?:(\d{1,2})\s*[./]\s*(\d{1,2})\s*[./]\s*"
    + _YEAR
    + r"|(\d{1,2})\.?\s*("
    + _MONTH
    + r")\s+"
    + _YEAR
    + r"|"
    + _YEAR
    + r"-(\d{2})-(\d{2}))(?!\d)"
)
_BIRTH_YEAR = re.compile(
    r"(?<![a-z])(?:jahrgang|jg\.?|geburtsjahr|geboren|geb\.?|nee?\s+en|nata\s+nel|nato\s+nel"
    r"|born\s+in|classe|annee\s+de\s+naissance)\s*:?\s*" + _YEAR + r"(?![\d./-])"
)


def age_from_birth(text: str, today: date) -> tuple[bool, int | None]:
    """(a birth date or year is named, the age it gives on `today`).

    The parse model does not know today's date and counted ages from birth dates one year short
    (CL-2: "geboren 01.06.1961" -> 64 on 06.12.2026). A full birth date gives the age in
    completed years, as D02 section 3 counts it. A birth year alone gives 64 or 65: no age, so
    the screen asks the birth date. A date after today is not a birth date the engine can use.
    """
    folded = _fold(text)
    m = _BIRTH_DATE.search(folded)
    if m:
        g = m.groups()
        if g[0]:
            day, month, year = int(g[0]), int(g[1]), int(g[2])
        elif g[3]:
            day, month, year = int(g[3]), _MONTHS[g[4]], int(g[5])
        else:
            year, month, day = int(g[6]), int(g[7]), int(g[8])
        try:
            born = date(year, month, day)
        except ValueError:
            return True, None
        if born > today:
            return True, None
        years = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
        return True, years if years <= 120 else None
    if _BIRTH_YEAR.search(folded):
        return True, None
    return False, None


# Words that state the person's sex, per language. The parse model reads the sex from the
# whole question (a pronoun, the context); a word found here wins over it, as the vaccine
# words do, because it cannot be misread. Not generic masculines ("Patient", "le patient",
# "il paziente"), not "Schwangerschaft" (a topic, not a person). German nouns are capitalised:
# "man" is a German pronoun, so the English words are matched only in English questions; French
# "son" (his) likewise.
_SEX_WORDS = {
    "f": {
        "de": r"\b(?:Frau|Patientin|Kundin|Seniorin|Rentnerin|Mutter|Tochter|Gro(?:ß|ss)mutter"
        r"|Oma|Dame|Ehefrau|Schwangere|schwanger)\b",
        "fr": r"\b(?:femme|madame|mme|patiente|cliente|m[eè]re|fille|grand-m[eè]re|dame"
        r"|enceinte)\b",
        "it": r"\b(?:donna|signora|paziente\s+donna|madre|figlia|nonna|incinta|gravida)\b",
        "en": r"\b(?:woman|female|mrs|ms|lady|mother|daughter|grandmother|pregnant)\b",
    },
    "m": {
        "de": r"\b(?:Mann|Herr|Herrn|Vater|Sohn|Gro(?:ß|ss)vater|Opa|Ehemann)\b",
        "fr": r"\b(?:homme|monsieur|p[eè]re|fils|grand-p[eè]re)\b",
        "it": r"\b(?:uomo|signor|signore|padre|figlio|nonno)\b",
        "en": r"\b(?:man|male|mr|gentleman|father|son|grandfather)\b",
    },
}
_SEX = {
    sex: {
        lang: re.compile(p) if lang == "de" else re.compile(p, re.IGNORECASE)
        for lang, p in table.items()
    }
    for sex, table in _SEX_WORDS.items()
}


# A relative mentioned as the object of care ("cares for her father") is not the patient.
_RELATIVE = re.compile(
    r"\b(?:her|his|their|son|sa|ihre[nmrs]?|seine[nmrs]?|suo|sua)\s+"
    r"(father|mother|son|daughter|père|mère|fils|fille|Vater|Mutter|Sohn|Tochter|padre|madre)\b",
    re.IGNORECASE,
)
_RELATIVE_SEX = {
    **dict.fromkeys(["father", "son", "père", "fils", "vater", "sohn", "padre"], "m"),
    **dict.fromkeys(["mother", "daughter", "mère", "fille", "mutter", "tochter", "madre"], "f"),
}


def relatives_sex(text: str) -> set[str]:
    """The sexes of the relatives the question names ("her father" -> {"m"})."""
    return {_RELATIVE_SEX[m.group(1).casefold()] for m in _RELATIVE.finditer(text)}


def sex_named(text: str, lang: str | None) -> str | None:
    """'f' or 'm' when the question's words state it (its language and German), else None;
    words for both ("Mutter und Sohn") say nothing about the one person."""
    text = _RELATIVE.sub("", text)
    langs = list(dict.fromkeys([lang or "de", "de"]))
    named = {
        sex
        for sex, by_lang in _SEX.items()
        for la in langs
        if la in by_lang and by_lang[la].search(text)
    }
    return named.pop() if len(named) == 1 else None


def patient_sex(model_sex: str | None, text: str, lang: str | None) -> str | None:
    """The patient's sex: a word in the question first, else the model's reading. P5: the model
    read "She ... cares for her father" as "m", and a wrong "m" silently drops the pregnancy
    question and rules. A model sex equal to a named relative's, with no own word for the
    patient, is taken as unknown: the pregnancy question is asked, which is harmless for a man."""
    named = sex_named(text, lang)
    if named:
        return named
    if model_sex in relatives_sex(text):
        return None
    return model_sex


# Parts of the combinations with dT/dTpa ("dTpa-IPV", "DTPa-IPV-Hib"): not a vaccine of their own
# when the combination is named (the model listed "IPV" as out of our list, eval 05.12).
_COMBO_PARTS = re.compile(r"^(?:ipv|polio\w*|hib)$")


# A lone capital letter ("M, 25 Jahre", "Kunde M", "F, 30 ans") is an initial or a form's sex
# code (M/F, W, H): the parse model read it as "male" (3 of 3 in FR and EN, Pasha 06.12). A wrong
# "m" silently drops the pregnancy question and rules; unknown only asks it. So next to such a
# letter the model's sex is not taken; a word ("Herr M.", "Frau M") still decides.
_LONE_LETTER = re.compile(r"(?<![\w.'’-])[MFWH](?![\w'’-])")


def sex_of(parsed_sex: str | None, text: str, lang: str | None) -> str | None:
    """The person's sex: a word in the question decides; else the model, unless a lone letter
    could be what it read."""
    named = sex_named(text, lang)
    if named:
        return named
    return None if _LONE_LETTER.search(text) else parsed_sex


_HISTORY_MARKER = re.compile(
    r"\b(?:history of|had|recovered from|hatte|durchgemacht|"
    r"antecedents? de|a (?:deja )?eu|ha (?:gia )?avuto|pregress[oa])\b"
)
_CLAUSE_END = re.compile(r"(?<=[.;])\s+|\n+")


def _question_vaccines(
    parsed: ParsedQuestion, text: str, lang: str | None, found: Found
) -> list[VaccineId]:
    """Keep a separate COVID history out of a question whose topic the model got right."""
    if (
        parsed.intent != Intent.DECISION
        or not parsed.vaccines
        or found.others
        or AskTopic.COADMINISTRATION in parsed.asks
        or set(found.vaccines) - set(parsed.vaccines) != {VaccineId.COVID19}
        or text.count("?") != 1
        or not text.rstrip().endswith("?")
    ):
        return found.vaccines

    *background, question = _CLAUSE_END.split(text.strip())
    if not background or set(find(question, lang).vaccines) != set(parsed.vaccines):
        return found.vaccines
    covid_mentions = [
        clause for clause in background if VaccineId.COVID19 in find(clause, lang).vaccines
    ]
    if covid_mentions and all(_HISTORY_MARKER.search(_words(clause)) for clause in covid_mentions):
        return parsed.vaccines
    return found.vaccines


def apply(parsed: ParsedQuestion, text: str, lang: str | None = None) -> ParsedQuestion:
    """The model's parse corrected by the glossary (see the module docstring for the rules)."""
    found = find(text, lang)
    from app.settings import as_of  # the date answers are computed for (Zurich)

    born, counted = age_from_birth(text, as_of())
    # The model's own readings corrected first: an age counted from a birth date (CL-2), no sex
    # taken from a relative the question names (P5). The words below then apply as to any parse.
    parsed = parsed.model_copy(
        update={
            "age": counted if born else parsed.age,
            "sex": patient_sex(parsed.sex, text, lang),
        }
    )
    combo = VaccineId.DTP in found.vaccines
    others = [
        o for o, k in zip(found.others, found.other_keys, strict=True) if not combo or k != "polio"
    ]
    for name in parsed.other_vaccines:  # the model's own out-of-list names
        if combo and _COMBO_PARTS.match(fold(name).strip()):
            continue  # "dTpa-IPV": polio is part of the combination asked about
        own = find(name, lang)
        known = set(own.other_keys) & set(found.other_keys)
        if not own.vaccines and not known and name.casefold() not in map(str.casefold, others):
            others.append(name)
    if found.vaccines or found.others:
        vaccines = _question_vaccines(parsed, text, lang, found)
    elif others:
        vaccines = []  # only vaccines outside our list: never map them to one of our codes
    else:
        vaccines = parsed.vaccines  # no vaccine word we know (e.g. a typo): trust the model
    canton = found.cantons[0] if len(found.cantons) == 1 else parsed.canton
    return parsed.model_copy(
        update={
            "vaccines": vaccines,
            "other_vaccines": others[:5],
            "canton": canton,
            "age": age_today(text, parsed.age),
            "sex": sex_of(parsed.sex, text, lang),
        }
    )
