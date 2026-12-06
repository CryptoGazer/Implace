/**
 * A further question about the same person ("Und die Grippe?") states less than the first one.
 * What an earlier question said about the person, and the new one leaves open, is carried into
 * it (bugs.md CTX-1): the sex ("Herr Keller" is not asked about a pregnancy again) and the canton
 * of residence (TBE risk area). The age is carried the same way by the counter (knownAge). What
 * the new question says always wins. Kept in memory only, until "Neue Person" or the timeout.
 */
import type { ParsedQuestion, VaccinationRecord } from "@/lib/api";

export type Known = { sex: ParsedQuestion["sex"] | null; canton: string | null };

export const NOBODY: Known = { sex: null, canton: null };

/** "Darf eine Apotheke in Genf RSV impfen?": the canton of a rule, not where someone lives. */
const aboutACantonRule = (p: ParsedQuestion) => p.asks.length === 1 && p.asks[0] === "pharmacy_permission";

/** What is known about the person after this question. */
export function remember(known: Known, p: ParsedQuestion): Known {
  return {
    sex: p.sex ?? known.sex,
    canton: aboutACantonRule(p) ? known.canton : (p.canton ?? known.canton),
  };
}

/** The question as the engine gets it: its own words first, the earlier ones for the gaps. */
export function carry(p: ParsedQuestion, known: Known): ParsedQuestion {
  return {
    ...p,
    sex: p.sex ?? known.sex,
    canton: p.canton ?? (aboutACantonRule(p) ? null : known.canton),
  };
}

/**
 * The canton of the booklet's address (ExtractResult.residence_canton, bug 18) counts like one an
 * earlier question named: below what the questions say, since the address may be old, and never
 * for a question about a canton's rule (carry leaves that out). It saves the TBE risk-area question.
 */
export const withBooklet = (known: Known, canton: string | null | undefined): Known => ({
  ...known,
  canton: known.canton ?? canton ?? null,
});

/**
 * Doses a question named ("letzte dT am 18.10.2021"), as the answer read them (AskResult.told),
 * kept for the next questions about the same person (CTX-2); the server reads only the question
 * in hand and leaves out a dose the records already hold. Each answer numbers its doses q1, q2,
 * so kept ones get ids of their own.
 */
export function keepTold(stored: VaccinationRecord[], told: VaccinationRecord[]): VaccinationRecord[] {
  return [...stored, ...told.map((r, i) => ({ ...r, id: `told-${stored.length + i + 1}` }))];
}

export type Sex = "f" | "m";
export const asSex = (v: unknown): Sex | null => (v === "f" || v === "m" ? v : null);

/**
 * A further question names an age, the person's birth date came from the booklet (task 2).
 * ±1 year, as on the wheel: a birthday between the booklet's date and the question, or an age
 * rounded either way, is no conflict and the booklet's date stays. More than a year apart is,
 * and the pharmacist chooses instead of the booklet winning silently.
 */
export const agesDiffer = (fromBooklet: number, asked: number | null | undefined): boolean =>
  asked != null && Math.abs(fromBooklet - asked) > 1;

/**
 * The sex the engine gets (bug 18). The booklet and the question agree, or only one of them
 * states it: that one. They disagree: the pharmacist's choice, or `ask` until there is one.
 * A wrong "m" would drop the pregnancy question and rules, so nothing is taken silently.
 */
export function sexNow(booklet: Sex | null, asked: Sex | null, chosen: Sex | null): { sex: Sex | null; ask: boolean } {
  if (!booklet || !asked || booklet === asked) return { sex: asked ?? booklet, ask: false };
  return chosen ? { sex: chosen, ask: false } : { sex: null, ask: true };
}

/** A dose the question named against the record it differs from (task 4). */
export type DoseConflict = { told: VaccinationRecord; record: VaccinationRecord };

/**
 * Doses the answer read from the question that the server marked as differing from the records
 * ("letzte dT 2021", the booklet says 2015), each with the latest record of the same vaccine:
 * the screen shows both and asks which is right, or both. Never counted silently from the later.
 */
export function doseConflicts(told: VaccinationRecord[], records: VaccinationRecord[]): DoseConflict[] {
  const out: DoseConflict[] = [];
  for (const d of told) {
    if (!(d.flags ?? []).includes("differs_from_records")) continue;
    const same = records.filter((r) => r.date && r.id !== d.id && r.antigens.some((a) => d.antigens.includes(a)));
    const latest = same.reduce<VaccinationRecord | null>((a, r) => (!a || (r.date ?? "") > (a.date ?? "") ? r : a), null);
    if (latest) out.push({ told: d, record: latest });
  }
  return out;
}
