# ruff: noqa: E501  (tables of names and sentences in four languages read best one per line)
"""Answers that need no person: "May a pharmacy in GE give RSV?" comes from the cantonal table
(T01), with its source, without asking for a birth date.
"""

from contracts import AskResult, Citation, Lang, ParsedQuestion
from contracts.cantons import CantonPermission
from engine.canton import citation, find_rule
from engine.rulebook import RuleBook

# Names per language (DE, FR, EN, IT); French and Italian carry their preposition:
# "Canton des Grisons", "du Tessin"; "Cantone dei Grigioni", "del Ticino".
CANTONS = {
    "AG": ("Aargau", "d’Argovie", "Aargau", "d’Argovia"), "AI": ("Appenzell Innerrhoden", "d’Appenzell Rhodes-Intérieures", "Appenzell Innerrhoden", "di Appenzello Interno"),
    "AR": ("Appenzell Ausserrhoden", "d’Appenzell Rhodes-Extérieures", "Appenzell Ausserrhoden", "di Appenzello Esterno"),
    "BE": ("Bern", "de Berne", "Bern", "di Berna"), "BL": ("Basel-Landschaft", "de Bâle-Campagne", "Basel-Landschaft", "di Basilea Campagna"),
    "BS": ("Basel-Stadt", "de Bâle-Ville", "Basel-Stadt", "di Basilea Città"), "FR": ("Freiburg", "de Fribourg", "Fribourg", "di Friburgo"),
    "GE": ("Genf", "de Genève", "Geneva", "di Ginevra"), "GL": ("Glarus", "de Glaris", "Glarus", "di Glarona"),
    "GR": ("Graubünden", "des Grisons", "Graubünden", "dei Grigioni"), "JU": ("Jura", "du Jura", "Jura", "del Giura"),
    "LU": ("Luzern", "de Lucerne", "Lucerne", "di Lucerna"), "NE": ("Neuenburg", "de Neuchâtel", "Neuchâtel", "di Neuchâtel"),
    "NW": ("Nidwalden", "de Nidwald", "Nidwalden", "di Nidvaldo"), "OW": ("Obwalden", "d’Obwald", "Obwalden", "di Obvaldo"),
    "SG": ("St. Gallen", "de Saint-Gall", "St. Gallen", "di San Gallo"), "SH": ("Schaffhausen", "de Schaffhouse", "Schaffhausen", "di Sciaffusa"),
    "SO": ("Solothurn", "de Soleure", "Solothurn", "di Soletta"), "SZ": ("Schwyz", "de Schwytz", "Schwyz", "di Svitto"),
    "TG": ("Thurgau", "de Thurgovie", "Thurgau", "di Turgovia"), "TI": ("Tessin", "du Tessin", "Ticino", "del Ticino"),
    "UR": ("Uri", "d’Uri", "Uri", "di Uri"), "VD": ("Waadt", "de Vaud", "Vaud", "di Vaud"), "VS": ("Wallis", "du Valais", "Valais", "del Vallese"),
    "ZG": ("Zug", "de Zoug", "Zug", "di Zugo"), "ZH": ("Zürich", "de Zurich", "Zurich", "di Zurigo"),
}  # fmt: skip
VACCINES = {
    "influenza": ("Grippe", "la grippe", "flu", "l’influenza"), "covid19": ("COVID-19", "le COVID-19", "COVID-19", "il COVID-19"),
    "tbe": ("FSME", "l’encéphalite à tiques (FSME)", "tick-borne encephalitis (TBE)", "l’encefalite da zecche (FSME)"),
    "zoster": ("Gürtelrose (Herpes zoster)", "le zona", "shingles", "l’herpes zoster"),
    "dtp": ("Diphtherie-Tetanus(-Pertussis)", "la diphtérie-tétanos(-coqueluche)", "diphtheria-tetanus(-pertussis)", "la difterite-tetano(-pertosse)"),
    "pneumococcal": ("Pneumokokken", "les pneumocoques", "pneumococcus", "gli pneumococchi"),
    "men_acwy": ("Meningokokken ACWY", "les méningocoques ACWY", "meningococcus ACWY", "i meningococchi ACWY"),
    "men_b": ("Meningokokken B", "les méningocoques B", "meningococcus B", "i meningococchi B"),
    "rsv": ("RSV", "le VRS", "RSV", "l’RSV"),
}  # fmt: skip
TEXT = {
    CantonPermission.ALLOWED: (
        "Kanton {canton}: Apotheken dürfen gegen {vaccine} impfen, ab {age} Jahren.",
        "Canton {canton} : les pharmacies peuvent vacciner contre {vaccine}, dès {age} ans.",
        "Canton of {canton}: pharmacies may vaccinate against {vaccine}, from age {age}.",
        "Cantone {canton}: le farmacie possono vaccinare contro {vaccine}, dai {age} anni.",
    ),
    CantonPermission.FOLLOW_UP_ONLY: (
        "Kanton {canton}: Apotheken dürfen gegen {vaccine} nur Folgedosen geben, ab {age} Jahren.",
        "Canton {canton} : les pharmacies peuvent seulement administrer les doses suivantes contre {vaccine}, dès {age} ans.",
        "Canton of {canton}: pharmacies may give only follow-up doses against {vaccine}, from age {age}.",
        "Cantone {canton}: contro {vaccine} le farmacie possono somministrare solo le dosi successive, dai {age} anni.",
    ),
    CantonPermission.NOT_LISTED: (
        "Kanton {canton}: {vaccine} steht nicht auf der kantonalen Liste – in der Apotheke nicht ohne ärztliche Verordnung.",
        "Canton {canton} : la vaccination contre {vaccine} ne figure pas sur la liste cantonale – pas en pharmacie sans ordonnance médicale.",
        "Canton of {canton}: {vaccine} is not on the cantonal list – not in the pharmacy without a medical order.",
        "Cantone {canton}: la vaccinazione contro {vaccine} non figura nella lista cantonale – non in farmacia senza prescrizione medica.",
    ),
}  # fmt: skip


def _i(lang: Lang) -> int:
    return {Lang.DE: 0, Lang.FR: 1, Lang.IT: 3}.get(lang, 2)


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
        names = CANTONS.get(canton, (canton,) * 4)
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
