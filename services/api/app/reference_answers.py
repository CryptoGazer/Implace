"""Reference answers grounded in the rules and booklet where prose generation is unnecessary."""

# ruff: noqa: E501  (localized sentences are grouped by language)

import re
from datetime import date

from contracts import AskResult, Claim, Evidence, Lang, ParsedQuestion, Profile, VaccinationRecord
from contracts.enums import AskTopic, Intent, VaccineId
from engine.assess import evaluate_full, rulebook, snapshot_id
from engine.coverage import WITHOUT_ORDER
from engine.vaccines import tbe

_MMR_RULE = "mmr.reference.documentation"
_HISTORY_TOPICS = {AskTopic.INDICATION, AskTopic.SCHEDULE}
_HISTORY_VACCINES = {VaccineId.MMR, VaccineId.TBE}

# The claims describe records and applicable guidance, not a separate clinical decision.
_MMR = {
    Lang.DE: "Dokumentation zur MMR-Nachholimpfung: zwei Dosen je Impfstoffkomponente. Im Impfausweis sind {count} datierte MMR-Einträge vorhanden. Ob eine weitere Dosis nötig ist, muss anhand der Einträge beurteilt werden.",
    Lang.FR: "Pour le rattrapage ROR, deux doses doivent être documentées pour chaque composant. Le carnet contient {count} entrées ROR datées. La nécessité d’une autre dose doit être évaluée à partir de ces entrées.",
    Lang.IT: "Per il recupero MPR vanno documentate due dosi per ogni componente. Il libretto contiene {count} registrazioni MPR datate. La necessità di un’altra dose va valutata in base a queste registrazioni.",
    Lang.EN: "For MMR catch-up, two doses should be documented for each component. The booklet contains {count} dated MMR entries. Whether another dose is needed must be assessed from these entries.",
}
_TBE_SERIES = {
    Lang.DE: "FSME: Die Grundimmunisierung ist laut Berechnung noch nicht vollständig. Der Impfplan sieht für die Grundimmunisierung drei Dosen vor.",
    Lang.FR: "FSME : selon le calcul, la primovaccination est incomplète. Le plan de vaccination prévoit trois doses pour la primovaccination.",
    Lang.IT: "FSME: secondo il calcolo, la vaccinazione di base è incompleta. Il calendario vaccinale prevede tre dosi per il ciclo di base.",
    Lang.EN: "TBE: the assessment shows an incomplete primary series. The vaccination schedule specifies three doses for the primary series.",
}
_TBE_BOOSTER = {
    Lang.DE: "FSME: Nach abgeschlossener Grundimmunisierung empfiehlt der Impfplan eine Auffrischung alle 10 Jahre.",
    Lang.FR: "FSME : après la primovaccination complète, le plan recommande un rappel tous les 10 ans.",
    Lang.IT: "FSME: dopo il ciclo di base completo, il calendario raccomanda un richiamo ogni 10 anni.",
    Lang.EN: "TBE: after completion of the primary series, the schedule recommends a booster every 10 years.",
}
_TBE_VERIFY = {
    Lang.DE: "FSME: Bitte Einträge und Impfintervalle prüfen. Aus diesen Daten lässt sich der nächste Termin nicht sicher ableiten.",
    Lang.FR: "FSME : vérifier les entrées et les intervalles. Ces données ne permettent pas de déterminer avec certitude la date de la prochaine dose.",
    Lang.IT: "FSME: verificare le registrazioni e gli intervalli. Questi dati non permettono di determinare con certezza la data della prossima dose.",
    Lang.EN: "TBE: check the entries and intervals. These records do not establish when the next dose is due.",
}
_PHARMACY = re.compile(r"\b(?:apotheke\w*|pharmac(?:y|ie|ies)|farmaci[ae])\b", re.I)
_FLU_COVERAGE = {
    Lang.DE: (
        "Erst ab",
        "Seit",
        "kann die Grundversicherung eine nach Art. 12a KLV gedeckte Grippeimpfung in der Apotheke ohne ärztliche Anordnung übernehmen. Die Regel gilt ab 16 Jahren unter den geltenden Voraussetzungen; in bestimmten Fällen ist weiterhin eine ärztliche Anordnung nötig.",
    ),
    Lang.FR: (
        "Seulement à partir du",
        "Depuis",
        "l’assurance de base peut prendre en charge la vaccination contre la grippe en pharmacie sans prescription si les conditions de l’art. 12a OPAS sont remplies. La règle s’applique dès 16 ans et une prescription reste nécessaire dans certains cas.",
    ),
    Lang.IT: (
        "Solo dal",
        "Dal",
        "l’assicurazione di base può coprire la vaccinazione antinfluenzale in farmacia senza prescrizione se sono soddisfatte le condizioni dell’art. 12a OPre. La regola vale dai 16 anni e in alcuni casi serve ancora una prescrizione.",
    ),
    Lang.EN: (
        "Only from",
        "Since",
        "basic insurance can cover a flu vaccination in a pharmacy without a medical order if the requirements of Article 12a KLV are met. This applies from age 16, and some situations still require a medical order.",
    ),
}


def sourced_answer(lines: list[tuple[str, str]]) -> AskResult:
    book = rulebook()
    citations = []
    claims = []
    for text, rule_id in lines:
        sources = book.citations(rule_id)
        citations.extend(sources)
        claims.append(Claim(text=text, citation_id=sources[0].id))
    return AskResult(
        kind="rag",
        answer=" ".join(c.text for c in claims),
        citations=citations,
        claims=claims,
        snapshot_id=snapshot_id(),
    )


def booklet_reference(
    parsed: ParsedQuestion,
    lang: Lang,
    profile: Profile | None,
    records: list[VaccinationRecord],
    today: date,
    canton: str | None,
    facts: dict[str, bool | None],
) -> AskResult | None:
    """The cards own the individual verdict. Supplement them with the matching source guidance."""
    asked = set(parsed.vaccines)
    if (
        lang not in _MMR
        or parsed.intent != Intent.DECISION
        or parsed.other_vaccines
        or not asked <= _HISTORY_VACCINES
        or not set(parsed.asks) <= _HISTORY_TOPICS
        or not records
    ):
        return None

    lines: list[tuple[str, str]] = []
    relevant = asked or _HISTORY_VACCINES
    if VaccineId.MMR in relevant:
        count = sum(
            VaccineId.MMR in record.antigens
            and record.date is not None
            and record.evidence != Evidence.SELF_REPORTED
            for record in records
        )
        if count or VaccineId.MMR in asked:
            lines.append((_MMR[lang].format(count=count), _MMR_RULE))

    if VaccineId.TBE in relevant and profile and any(VaccineId.TBE in r.antigens for r in records):
        outcome = evaluate_full("tbe", profile, records, today, canton or "", facts)
        if "SERIES_INCOMPLETE" in outcome.reasons:
            lines.append((_TBE_SERIES[lang], tbe.SERIES))
        elif tbe.INTERVALS in outcome.rule_ids:
            lines.append((_TBE_VERIFY[lang], tbe.INTERVALS))
        elif tbe.BOOSTER in outcome.rule_ids:
            lines.append((_TBE_BOOSTER[lang], tbe.BOOSTER))
    return sourced_answer(lines) if lines else None


def flu_pharmacy_coverage(
    question: str, parsed: ParsedQuestion, lang: Lang, today: date
) -> AskResult | None:
    """Answer the pharmacy-specific flu question from the dated rule, including its limits."""
    if (
        lang not in _FLU_COVERAGE
        or set(parsed.vaccines) != {VaccineId.INFLUENZA}
        or parsed.other_vaccines
        or set(parsed.asks) != {AskTopic.COVERAGE}
        or not _PHARMACY.search(f"{question} {parsed.q_de}")
    ):
        return None
    start = rulebook().params(WITHOUT_ORDER)["valid_from"]
    future, current, text = _FLU_COVERAGE[lang]
    prefix = future if today < start else current
    comma = "," if lang in {Lang.EN, Lang.FR, Lang.IT} else ""
    return sourced_answer([(f"{prefix} {start:%d.%m.%Y}{comma} {text}", WITHOUT_ORDER)])
