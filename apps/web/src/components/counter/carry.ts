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
 * Doses a question named ("letzte dT am 18.10.2021"), as the answer read them (AskResult.told),
 * kept for the next questions about the same person (CTX-2); the server reads only the question
 * in hand and leaves out a dose the records already hold. Each answer numbers its doses q1, q2,
 * so kept ones get ids of their own.
 */
export function keepTold(stored: VaccinationRecord[], told: VaccinationRecord[]): VaccinationRecord[] {
  return [...stored, ...told.map((r, i) => ({ ...r, id: `told-${stored.length + i + 1}` }))];
}
