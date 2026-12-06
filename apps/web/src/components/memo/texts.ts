/**
 * The patient explainer's fixed texts (brief, Part A: short, neutral, plain language). Written in
 * advance from the Swiss vaccination plan (BAG, Schweizerischer Impfplan 2026) and nothing is
 * generated at the counter, so German, French, Italian and English say the same. No product or brand names.
 * TO REVIEW by a person before use with patients.
 */

import type { MemoLang, MemoVaccine } from "./memo";

export interface MemoTexts {
  title: string;
  asOf: (date: string) => string;
  age: (n: number) => string;
  now: string;
  doctor: string;
  later: string;
  laterItem: (date: string) => string;
  dose: (n: number) => string;
  ok: string;
  nothing: string;
  after: string;
  afterText: string;
  whenDoctor: string;
  decide: string;
  source: string;
  privacy: string;
  print: string;
  share: string;
  invalid: string;
  names: Record<MemoVaccine, string>;
  protects: Record<MemoVaccine, string>;
}

export const MEMO_TEXTS: Record<MemoLang, MemoTexts> = {
  de: {
    title: "Ihr Impf-Merkblatt",
    asOf: (d) => `Stand ${d}`,
    age: (n) => `${n} Jahre`,
    now: "Heute in der Apotheke",
    doctor: "Mit Ihrer Ärztin oder Ihrem Arzt besprechen",
    later: "Nächste Termine",
    laterItem: (d) => `ab ${d}`,
    dose: (n) => `${n}. Dosis`,
    ok: "Gut geschützt",
    nothing: "Zurzeit ist keine Impfung fällig.",
    after: "Nach der Impfung",
    afterText:
      "Häufig sind Rötung, Schwellung oder Schmerzen an der Einstichstelle, Müdigkeit oder leichtes Fieber für ein bis zwei Tage. Das geht von selbst vorbei.",
    whenDoctor: "Bei hohem Fieber, Atemnot oder starken Beschwerden: sofort ärztliche Hilfe holen.",
    decide: "Dieses Merkblatt ersetzt keine Beratung. Den Entscheid treffen Sie mit Ihrer Apotheke oder Ihrer Ärztin, Ihrem Arzt.",
    source: "Quelle: Schweizerischer Impfplan 2026, Bundesamt für Gesundheit (BAG)",
    privacy: "Diese Seite speichert nichts. Ihre Angaben stehen nur in diesem Link auf Ihrem Gerät.",
    print: "Drucken oder als PDF speichern",
    share: "Auf dem Handy speichern",
    invalid: "Dieser Link enthält kein gültiges Merkblatt. Bitte in der Apotheke neu scannen.",
    names: {
      dtp: "Diphtherie, Starrkrampf (Tetanus), Keuchhusten",
      influenza: "Grippe",
      covid19: "COVID-19",
      pneumococcal: "Pneumokokken",
      zoster: "Gürtelrose (Herpes zoster)",
      tbe: "Zeckenenzephalitis (FSME)",
      rsv: "RSV",
      men_acwy: "Meningokokken ACWY",
      men_b: "Meningokokken B",
    },
    protects: {
      dtp: "Schützt vor drei schweren bakteriellen Krankheiten. Der Schutz muss regelmässig aufgefrischt werden.",
      influenza: "Schützt vor der saisonalen Grippe. Die Viren ändern sich, darum jedes Jahr im Herbst.",
      covid19: "Schützt vor schweren Verläufen von COVID-19, vor allem im Herbst und Winter.",
      pneumococcal: "Schützt vor Bakterien, die Lungenentzündung, Hirnhautentzündung und Blutvergiftung auslösen können.",
      zoster: "Schützt vor Gürtelrose und den lang anhaltenden Nervenschmerzen danach. Zwei Dosen im Abstand von einigen Monaten.",
      tbe: "Schützt vor einer Hirnentzündung, die Zecken übertragen. Wichtig, wenn Sie sich im Freien aufhalten.",
      rsv: "Schützt vor einem Atemwegsvirus, das bei älteren Menschen schwere Infekte auslösen kann.",
      men_acwy: "Schützt vor Bakterien, die Hirnhautentzündung und Blutvergiftung auslösen können.",
      men_b: "Schützt vor Bakterien, die Hirnhautentzündung und Blutvergiftung auslösen können.",
    },
  },
  fr: {
    title: "Votre aide-mémoire vaccinal",
    asOf: (d) => `État au ${d}`,
    age: (n) => `${n} ans`,
    now: "Aujourd’hui en pharmacie",
    doctor: "À discuter avec votre médecin",
    later: "Prochains rendez-vous",
    laterItem: (d) => `dès le ${d}`,
    dose: (n) => (n === 1 ? "1re dose" : `${n}e dose`),
    ok: "Bien protégé·e",
    nothing: "Aucune vaccination n’est à faire pour le moment.",
    after: "Après la vaccination",
    afterText:
      "Il est fréquent d’avoir une rougeur, un gonflement ou une douleur au point d’injection, de la fatigue ou un peu de fièvre pendant un à deux jours. Cela passe tout seul.",
    whenDoctor: "En cas de forte fièvre, de difficultés à respirer ou de troubles importants : consultez immédiatement un médecin.",
    decide: "Cet aide-mémoire ne remplace pas un conseil. Vous décidez avec votre pharmacie ou votre médecin.",
    source: "Source : Plan de vaccination suisse 2026, Office fédéral de la santé publique (OFSP)",
    privacy: "Cette page n’enregistre rien. Vos données figurent uniquement dans ce lien, sur votre appareil.",
    print: "Imprimer ou enregistrer en PDF",
    share: "Enregistrer sur le téléphone",
    invalid: "Ce lien ne contient pas d’aide-mémoire valable. Veuillez le scanner à nouveau en pharmacie.",
    names: {
      dtp: "Diphtérie, tétanos, coqueluche",
      influenza: "Grippe",
      covid19: "COVID-19",
      pneumococcal: "Pneumocoques",
      zoster: "Zona (herpès zoster)",
      tbe: "Encéphalite à tiques (FSME)",
      rsv: "VRS",
      men_acwy: "Méningocoques ACWY",
      men_b: "Méningocoques B",
    },
    protects: {
      dtp: "Protège contre trois maladies bactériennes graves. La protection doit être rappelée régulièrement.",
      influenza: "Protège contre la grippe saisonnière. Les virus changent, d’où un vaccin chaque automne.",
      covid19: "Protège contre les formes graves du COVID-19, surtout en automne et en hiver.",
      pneumococcal: "Protège contre des bactéries pouvant causer pneumonie, méningite et septicémie.",
      zoster: "Protège contre le zona et les douleurs nerveuses durables qui peuvent suivre. Deux doses à quelques mois d’intervalle.",
      tbe: "Protège contre une inflammation du cerveau transmise par les tiques. Important si vous passez du temps dehors.",
      rsv: "Protège contre un virus respiratoire pouvant causer des infections graves chez les personnes âgées.",
      men_acwy: "Protège contre des bactéries pouvant causer méningite et septicémie.",
      men_b: "Protège contre des bactéries pouvant causer méningite et septicémie.",
    },
  },
  en: {
    title: "Your vaccination note",
    asOf: (d) => `As of ${d}`,
    age: (n) => `${n} years`,
    now: "Today at the pharmacy",
    doctor: "To discuss with your doctor",
    later: "Next appointments",
    laterItem: (d) => `from ${d}`,
    dose: (n) => `dose ${n}`,
    ok: "Well protected",
    nothing: "No vaccination is due at the moment.",
    after: "After the vaccination",
    afterText:
      "Redness, swelling or pain where the needle went in, tiredness or a slight fever for one or two days are common. They pass on their own.",
    whenDoctor: "With a high fever, trouble breathing or severe symptoms: get medical help right away.",
    decide: "This note does not replace advice. You decide with your pharmacy or your doctor.",
    source: "Source: Swiss vaccination plan 2026, Federal Office of Public Health (FOPH)",
    privacy: "This page stores nothing. Your details are only in this link, on your device.",
    print: "Print or save as PDF",
    share: "Save on your phone",
    invalid: "This link holds no valid note. Please scan again at the pharmacy.",
    names: {
      dtp: "Diphtheria, tetanus, whooping cough",
      influenza: "Flu",
      covid19: "COVID-19",
      pneumococcal: "Pneumococcus",
      zoster: "Shingles (herpes zoster)",
      tbe: "Tick-borne encephalitis (TBE)",
      rsv: "RSV",
      men_acwy: "Meningococcus ACWY",
      men_b: "Meningococcus B",
    },
    protects: {
      dtp: "Protects against three serious bacterial diseases. The protection needs regular boosters.",
      influenza: "Protects against seasonal flu. The viruses change, so it is given every autumn.",
      covid19: "Protects against severe COVID-19, above all in autumn and winter.",
      pneumococcal: "Protects against bacteria that can cause pneumonia, meningitis and blood poisoning.",
      zoster: "Protects against shingles and the long-lasting nerve pain that can follow. Two doses a few months apart.",
      tbe: "Protects against a brain inflammation passed on by ticks. Important if you spend time outdoors.",
      rsv: "Protects against a respiratory virus that can cause serious infections in older people.",
      men_acwy: "Protects against bacteria that can cause meningitis and blood poisoning.",
      men_b: "Protects against bacteria that can cause meningitis and blood poisoning.",
    },
  },
  it: {
    title: "Il suo promemoria vaccinale",
    asOf: (d) => `Stato ${d}`,
    age: (n) => `${n} anni`,
    now: "Oggi in farmacia",
    doctor: "Da discutere con il suo medico",
    later: "Prossimi appuntamenti",
    laterItem: (d) => `dal ${d}`,
    dose: (n) => `${n}a dose`,
    ok: "Ben protetto",
    nothing: "Al momento nessuna vaccinazione è da fare.",
    after: "Dopo la vaccinazione",
    afterText:
      "Sono frequenti arrossamento, gonfiore o dolore nel punto dell’iniezione, stanchezza o leggera febbre per uno o due giorni. Passano da sé.",
    whenDoctor: "In caso di febbre alta, difficoltà a respirare o disturbi forti: chiedere subito aiuto medico.",
    decide: "Questo promemoria non sostituisce una consulenza. La decisione la prende con la sua farmacia o con il suo medico.",
    source: "Fonte: Calendario vaccinale svizzero 2026, Ufficio federale della sanità pubblica (UFSP)",
    privacy: "Questa pagina non salva nulla. I suoi dati sono solo in questo link, sul suo dispositivo.",
    print: "Stampare o salvare come PDF",
    share: "Salvare sul telefono",
    invalid: "Questo link non contiene un promemoria valido. Lo scansioni di nuovo in farmacia.",
    names: {
      dtp: "Difterite, tetano, pertosse",
      influenza: "Influenza",
      covid19: "COVID-19",
      pneumococcal: "Pneumococchi",
      zoster: "Herpes zoster (fuoco di Sant’Antonio)",
      tbe: "Encefalite da zecche (FSME)",
      rsv: "RSV",
      men_acwy: "Meningococchi ACWY",
      men_b: "Meningococchi B",
    },
    protects: {
      dtp: "Protegge da tre gravi malattie batteriche. La protezione va richiamata regolarmente.",
      influenza: "Protegge dall’influenza stagionale. I virus cambiano, per questo ogni anno in autunno.",
      covid19: "Protegge dalle forme gravi di COVID-19, soprattutto in autunno e in inverno.",
      pneumococcal: "Protegge da batteri che possono causare polmonite, meningite e setticemia.",
      zoster: "Protegge dall’herpes zoster e dai dolori ai nervi che possono durare a lungo dopo. Due dosi a distanza di alcuni mesi.",
      tbe: "Protegge da un’infiammazione del cervello trasmessa dalle zecche. Importante se passa del tempo all’aperto.",
      rsv: "Protegge da un virus delle vie respiratorie che nelle persone anziane può causare infezioni gravi.",
      men_acwy: "Protegge da batteri che possono causare meningite e setticemia.",
      men_b: "Protegge da batteri che possono causare meningite e setticemia.",
    },
  },
};
