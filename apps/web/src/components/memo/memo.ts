/**
 * The patient explainer (brief, Part A) travels in its own link: the QR on the answer screen holds
 * https://<host>/merkblatt#<data>. The part after "#" never leaves the phone (browsers do not send
 * it to the server), so nothing about the person is stored or logged anywhere: the page builds the
 * explainer from fixed, reviewed texts and these few codes.
 *
 * Format (version 1), fields joined by ".":
 *   1 . lang . YYYYMMDD . age . now . doctor . later . ok
 * now/doctor/ok: one letter per vaccine; later: YYYYMMDD + letter + dose number, joined by "_".
 */

export type MemoLang = "de" | "fr" | "it" | "en";
export type MemoVaccine =
  | "dtp"
  | "influenza"
  | "covid19"
  | "pneumococcal"
  | "zoster"
  | "tbe"
  | "rsv"
  | "men_acwy"
  | "men_b";

export interface MemoData {
  lang: MemoLang;
  today: string; // YYYY-MM-DD
  age?: number;
  now: MemoVaccine[];
  doctor: MemoVaccine[];
  later: { date: string; vaccine: MemoVaccine; dose?: number }[];
  ok: MemoVaccine[];
}

const CODE: Record<MemoVaccine, string> = {
  dtp: "d",
  influenza: "i",
  covid19: "c",
  pneumococcal: "p",
  zoster: "z",
  tbe: "t",
  rsv: "r",
  men_acwy: "a",
  men_b: "b",
};
const BY_CODE = Object.fromEntries(Object.entries(CODE).map(([v, c]) => [c, v])) as Record<string, MemoVaccine>;
const LANGS: MemoLang[] = ["de", "fr", "it", "en"];

const compact = (iso: string) => iso.replace(/-/g, "");
const iso = (d: string) => `${d.slice(0, 4)}-${d.slice(4, 6)}-${d.slice(6, 8)}`;
const codes = (vs: MemoVaccine[]) => vs.map((v) => CODE[v]).join("");
const vaccines = (s: string) => [...s].map((c) => BY_CODE[c]).filter(Boolean);

export function isMemoVaccine(v: string): v is MemoVaccine {
  return v in CODE;
}

export function encodeMemo(d: MemoData): string {
  const later = d.later.map((e) => compact(e.date) + CODE[e.vaccine] + (e.dose ?? "")).join("_");
  return ["1", d.lang, compact(d.today), d.age ?? "", codes(d.now), codes(d.doctor), later, codes(d.ok)].join(".");
}

/** The explainer's data from the link's "#…" part, or null for anything malformed. */
export function decodeMemo(hash: string): MemoData | null {
  const parts = hash.replace(/^#/, "").split(".");
  if (parts.length !== 8 || parts[0] !== "1") return null;
  const [, lang, today, age, now, doctor, later, ok] = parts;
  if (!LANGS.includes(lang as MemoLang) || !/^\d{8}$/.test(today)) return null;
  const laterList: MemoData["later"] = [];
  for (const item of later ? later.split("_") : []) {
    const m = /^(\d{8})([a-z])(\d?)$/.exec(item);
    if (!m || !BY_CODE[m[2]]) return null;
    laterList.push({ date: iso(m[1]), vaccine: BY_CODE[m[2]], dose: m[3] ? Number(m[3]) : undefined });
  }
  return {
    lang: lang as MemoLang,
    today: iso(today),
    age: /^\d{1,3}$/.test(age) ? Number(age) : undefined,
    now: vaccines(now),
    doctor: vaccines(doctor),
    later: laterList,
    ok: vaccines(ok),
  };
}
