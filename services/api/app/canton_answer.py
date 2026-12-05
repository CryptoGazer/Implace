# ruff: noqa: E501  (tables of names and sentences in three languages read best one per line)
"""Answers that need no person: "May a pharmacy in GE give RSV?" comes from the cantonal table
(T01), with its source, without asking for a birth date. And a man named as such in the question
is not asked about a pregnancy.
"""

import re

from contracts import AskResult, Citation, Lang, ParsedQuestion
from contracts.cantons import CantonPermission
from engine.canton import citation, find_rule
from engine.rulebook import RuleBook

# French names carry their preposition: "Canton des Grisons", "du Tessin", "de Vaud".
CANTONS = {
    "AG": ("Aargau", "d’Argovie", "Aargau"), "AI": ("Appenzell Innerrhoden", "d’Appenzell Rhodes-Intérieures", "Appenzell Innerrhoden"),
    "AR": ("Appenzell Ausserrhoden", "d’Appenzell Rhodes-Extérieures", "Appenzell Ausserrhoden"),
    "BE": ("Bern", "de Berne", "Bern"), "BL": ("Basel-Landschaft", "de Bâle-Campagne", "Basel-Landschaft"),
    "BS": ("Basel-Stadt", "de Bâle-Ville", "Basel-Stadt"), "FR": ("Freiburg", "de Fribourg", "Fribourg"),
    "GE": ("Genf", "de Genève", "Geneva"), "GL": ("Glarus", "de Glaris", "Glarus"),
    "GR": ("Graubünden", "des Grisons", "Graubünden"), "JU": ("Jura", "du Jura", "Jura"),
    "LU": ("Luzern", "de Lucerne", "Lucerne"), "NE": ("Neuenburg", "de Neuchâtel", "Neuchâtel"),
    "NW": ("Nidwalden", "de Nidwald", "Nidwalden"), "OW": ("Obwalden", "d’Obwald", "Obwalden"),
    "SG": ("St. Gallen", "de Saint-Gall", "St. Gallen"), "SH": ("Schaffhausen", "de Schaffhouse", "Schaffhausen"),
    "SO": ("Solothurn", "de Soleure", "Solothurn"), "SZ": ("Schwyz", "de Schwytz", "Schwyz"),
    "TG": ("Thurgau", "de Thurgovie", "Thurgau"), "TI": ("Tessin", "du Tessin", "Ticino"),
    "UR": ("Uri", "d’Uri", "Uri"), "VD": ("Waadt", "de Vaud", "Vaud"), "VS": ("Wallis", "du Valais", "Valais"),
    "ZG": ("Zug", "de Zoug", "Zug"), "ZH": ("Zürich", "de Zurich", "Zurich"),
}  # fmt: skip
VACCINES = {
    "influenza": ("Grippe", "la grippe", "flu"), "covid19": ("COVID-19", "le COVID-19", "COVID-19"),
    "tbe": ("FSME", "l’encéphalite à tiques (FSME)", "tick-borne encephalitis (TBE)"),
    "zoster": ("Gürtelrose (Herpes zoster)", "le zona", "shingles"),
    "dtp": ("Diphtherie-Tetanus(-Pertussis)", "la diphtérie-tétanos(-coqueluche)", "diphtheria-tetanus(-pertussis)"),
    "pneumococcal": ("Pneumokokken", "les pneumocoques", "pneumococcus"),
    "men_acwy": ("Meningokokken ACWY", "les méningocoques ACWY", "meningococcus ACWY"),
    "men_b": ("Meningokokken B", "les méningocoques B", "meningococcus B"),
    "rsv": ("RSV", "le VRS", "RSV"),
}  # fmt: skip
TEXT = {
    CantonPermission.ALLOWED: (
        "Kanton {canton}: Apotheken dürfen gegen {vaccine} impfen, ab {age} Jahren.",
        "Canton {canton} : les pharmacies peuvent vacciner contre {vaccine}, dès {age} ans.",
        "Canton of {canton}: pharmacies may vaccinate against {vaccine}, from age {age}.",
    ),
    CantonPermission.FOLLOW_UP_ONLY: (
        "Kanton {canton}: Apotheken dürfen gegen {vaccine} nur Folgedosen geben, ab {age} Jahren.",
        "Canton {canton} : les pharmacies peuvent seulement administrer les doses suivantes contre {vaccine}, dès {age} ans.",
        "Canton of {canton}: pharmacies may give only follow-up doses against {vaccine}, from age {age}.",
    ),
    CantonPermission.NOT_LISTED: (
        "Kanton {canton}: {vaccine} steht nicht auf der kantonalen Liste – in der Apotheke nicht ohne ärztliche Verordnung.",
        "Canton {canton} : {vaccine} ne figure pas sur la liste cantonale – pas en pharmacie sans ordonnance médicale.",
        "Canton of {canton}: {vaccine} is not on the cantonal list – not in the pharmacy without a medical order.",
    ),
}  # fmt: skip


def _i(lang: Lang) -> int:
    return {Lang.DE: 0, Lang.FR: 1}.get(lang, 2)


def canton_question(parsed: ParsedQuestion) -> bool:
    """Only "may the pharmacy do it": a question about the canton, not about a person."""
    return bool(parsed.vaccines) and set(parsed.asks) == {"pharmacy_permission"}


def canton_answer(
    parsed: ParsedQuestion, canton: str, lang: Lang, book: RuleBook, snapshot_id: str
) -> AskResult | None:
    i = _i(lang)
    lines: list[str] = []
    cites: list[Citation] = []
    for vaccine in parsed.vaccines:
        rule = find_rule(canton, vaccine)
        if rule is None:
            return None  # not in the table: the engine and the documents answer as usual
        names = CANTONS.get(canton, (canton,) * 3)
        lines.append(
            TEXT[rule.permission][i].format(
                canton=names[i], vaccine=VACCINES[vaccine][i], age=rule.min_age or 16
            )
        )
        cites.append(citation(book, rule))
    # The table's conditions are its own (English) text: they stay in the citation's quote.
    return AskResult(
        kind="rules", answer="\n".join(lines), parsed=parsed, citations=cites,
        snapshot_id=snapshot_id,
    )  # fmt: skip


# Words that name a man, per language; capitalised German nouns only ("man" is a German pronoun).
MALE = {
    Lang.DE: re.compile(r"\b(Mann|Herr|Herrn|Vater|Sohn|Patienten?\s+Herr)\b"),
    Lang.FR: re.compile(r"\b(homme|Monsieur|M\.|père|fils)\b", re.IGNORECASE),
    Lang.IT: re.compile(r"\b(uomo|signor|signore|padre|figlio)\b", re.IGNORECASE),
    Lang.EN: re.compile(r"\b(man|male|Mr\.?|father|son|gentleman)\b", re.IGNORECASE),
}


def named_male(question: str, lang: Lang) -> bool:
    return any(p.search(question) for p in (MALE.get(lang), MALE[Lang.DE]) if p)
