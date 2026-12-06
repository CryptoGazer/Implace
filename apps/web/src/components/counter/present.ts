/**
 * Engine results in the design's terms. Everything decided here is wording: statuses, dates,
 * permission and coverage come from the server, the screen never computes them.
 */
import type { useTranslations } from "next-intl";

import type { Source, Status, VaccineCardProps, Visit } from "@/components/implace/implace";
import { isMemoVaccine, type MemoData, type MemoVaccine } from "@/components/memo/memo";
import type { AssessResult, Citation, ExtractResult, VaccinationRecord } from "@/lib/api";

type T = ReturnType<typeof useTranslations>;
type Vaccine = AssessResult["vaccines"][number];

const STATUS: Record<Vaccine["status"], Status> = {
  UP_TO_DATE: "current",
  SERIES_IN_PROGRESS: "series",
  BOOSTER_DUE: "booster",
  CATCH_UP_NEEDED: "catchup",
  INFO_MISSING: "missing",
  UNREADABLE_ENTRY: "illegible",
  NOT_INDICATED: "notRecommended",
};

/** 14.06.1958 in every language (design: one date format for DE, FR and EN). */
export function swissDate(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split("-");
  if (d && m && y) return `${d}.${m}.${y}`;
  return m && y ? `${m}.${y}` : iso; // a month-only date ("2026-02")
}

/** Full years on a day, both as YYYY-MM-DD. */
export function ageOn(birthIso: string, onIso: string): number {
  const [by, bm, bd] = birthIso.split("-").map(Number);
  const [y, m, d] = onIso.split("-").map(Number);
  return y - by - (m < bm || (m === bm && d < bd) ? 1 : 0);
}

/** A booklet entry's date as precisely as it was read: 1977, 06.2013 or 14.05.2019. */
export function recordDate(r: VaccinationRecord): string {
  if (!r.date) return r.date_raw ?? "—";
  if (r.date_precision === "year") return r.date.slice(0, 4);
  if (r.date_precision === "month") return swissDate(r.date.slice(0, 7));
  return swissDate(r.date);
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

function value(v: string | number | null | undefined): string | undefined {
  if (v == null) return undefined;
  const s = String(v);
  return ISO_DATE.test(s) ? swissDate(s) : s;
}

/**
 * The calculation on the card (the brief: show how the next date was found), without its "due"
 * step: the card's due line says the result ("fällig seit ..."). Every other step stays, also a
 * lone "season from 15.10.2026": it is where the date comes from. Intervals and ages read as words
 * ("+20y" -> "+20 Jahre", "45" -> "45 Jahre"), a date with a note as a Swiss date
 * ("2019-05-15 (PPV23)" -> "15.05.2019 (PPV23)").
 */
function steps(v: Vaccine, t: T): VaccineCardProps["calculation"] {
  return calcSteps(v).map((s) => ({
    label: t.has(`step.${s.step}`) ? t(`step.${s.step}`) : s.step,
    value:
      s.step === "age_at_last_dose"
        ? t("step.years", { n: Number(s.value) })
        : stepValue(String(s.value ?? ""), t),
  }));
}

function calcSteps(v: Vaccine) {
  return (v.calculation ?? []).filter((s) => s.step !== "due");
}

/** The due line goes when the calculation's last step already names that date ("season from"). */
function dueLine(v: Vaccine, today: string, t: T): VaccineCardProps["due"] {
  const last = calcSteps(v).at(-1);
  return last && v.due_date && last.value === v.due_date ? undefined : due(v, today, t);
}

function stepValue(raw: string, t: T): string | undefined {
  const interval = /^\+(\d+)([ym])$/.exec(raw);
  if (interval) return t(interval[2] === "y" ? "step.plusYears" : "step.plusMonths", { n: Number(interval[1]) });
  const dated = /^(\d{4}-\d{2}-\d{2}) (.+)$/.exec(raw);
  if (dated) return `${swissDate(dated[1])} ${dated[2]}`;
  return value(raw || null);
}

/** "hier erlaubt" / "Arzt nötig" are the design's own words; the other permissions get ours. */
function place(v: Vaccine, t: T): VaccineCardProps["place"] {
  if (v.status === "NOT_INDICATED") return null;
  if (v.doctor_required || v.permission === "NOT_ALLOWED") return "doctor";
  if (v.permission === "ALLOWED") return "here";
  return t(`counter.place.${v.permission}`);
}

function payment(v: Vaccine, t: T): VaccineCardProps["payment"] {
  if (v.status === "NOT_INDICATED") return null;
  const now =
    v.coverage === "COVERED" ? "insurance" : v.coverage === "NOT_COVERED" ? "self" : t(`counter.pay.${v.coverage}`);
  if (!v.coverage_change) return now;
  // The coverage changes on a date (D03: pharmacy without medical order from 1 Jan 2027).
  const head = now === "insurance" ? t("counter.pay.COVERED") : now === "self" ? t("counter.pay.NOT_COVERED") : now;
  return `${head} · ${t("counter.pay.from", { date: swissDate(v.coverage_change.valid_from) })}`;
}

function due(v: Vaccine, today: string, t: T): string | undefined {
  if (!v.due_date) return undefined;
  const date = swissDate(v.due_date);
  return v.due_date <= today ? t("counter.dueSince", { date }) : t("counter.dueFrom", { date });
}

function why(v: Vaccine, t: T): string | undefined {
  const reasons = (v.reasons ?? []).map((r) => (t.has(`reason.${r}`) ? t(`reason.${r}`) : r));
  const doctor = (v.doctor_reasons ?? []).map((r) => t(`doctor.${r}`));
  const all = [...reasons, ...doctor];
  return all.length ? `${all.join(". ")}.` : undefined;
}

/** A title that ends in its own date ("… (Stand 11.11.2026)") loses it: the version shows it. */
function withoutOwnDate(title: string, date: string | null | undefined): string {
  const tail = date ? ` (Stand ${swissDate(date)})` : null;
  return tail && title.endsWith(tail) ? title.slice(0, -tail.length) : title;
}

export function source(c: Citation): Source {
  return {
    // Verbatim, in the language of the document; never translated or shortened.
    quote: c.quote,
    document: c.title ? `${c.doc} · ${withoutOwnDate(c.title, c.date)}` : c.doc,
    // Version and date once, as "Version 02.2026" (the brief asks for both): every document's
    // version label only restates its date ("Stand Februar 2026", "Published 29.09.2026"), D03's
    // amendment date is in its title, and the cantonal rows carry a status ("Confirmed") there.
    version: c.date ? swissDate(c.date) : undefined,
    date: undefined,
    page: c.page ?? undefined,
    url: c.url ?? undefined,
    lang: quoteLang(c.doc),
  };
}

/** The language a quote is in: D01-FR / D01-IT are the official French and Italian editions. */
export function quoteLang(doc: string): Source["lang"] {
  const suffix = /-(FR|IT)$/i.exec(doc)?.[1]?.toLowerCase();
  return (suffix ?? "de") as Source["lang"];
}

export function vaccineCard(
  v: Vaccine,
  citations: AssessResult["citations"],
  today: string,
  t: T,
): VaccineCardProps & { id: string } {
  return {
    id: v.vaccine,
    urgent: dueNow(v, today),
    syringe: syringeLook(v, today),
    name: t(`vaccine.${v.vaccine}`),
    status: STATUS[v.status],
    due: dueLine(v, today, t),
    place: place(v, t),
    payment: payment(v, t),
    why: why(v, t),
    calculation: steps(v, t),
    sources: (v.citations ?? []).flatMap((id) => (citations[id] ? [source(citations[id])] : [])),
  };
}

/** Due today: a booster or catch-up, or the next dose of a series whose date has come. */
function dueNow(v: Vaccine, today: string): boolean {
  if (v.status === "BOOSTER_DUE" || v.status === "CATCH_UP_NEEDED") return !v.due_date || v.due_date <= today;
  return v.status === "SERIES_IN_PROGRESS" && !!v.due_date && v.due_date <= today;
}

const INCOMPLETE = new Set(["INFO_MISSING", "UNREADABLE_ENTRY"]);

/**
 * The one-line summary above the syringes. "Nothing due" only when nothing is missing and no
 * question was skipped: an incomplete answer never reassures.
 */
export function summary(result: AssessResult, today: string, open: number, t: T, withPlan = false): string {
  const names = (vs: Vaccine[]) => vs.map((v) => t(`vaccine.${v.vaccine}`)).join(", ");
  const dueList = result.vaccines.filter((v) => dueNow(v, today));
  const incomplete = result.vaccines.filter((v) => INCOMPLETE.has(v.status));
  const doctor = result.vaccines.filter((v) => v.doctor_required);
  return [
    // With the visit plan above the cards, what is due and who goes to the doctor is the plan's.
    !withPlan && dueList.length > 0 && t("assistant.summaryDue", { list: names(dueList) }),
    !withPlan && dueList.length === 0 && incomplete.length === 0 && open === 0 && t("assistant.summaryNothing"),
    incomplete.length > 0 && t("assistant.summaryIncomplete", { list: names(incomplete) }),
    !withPlan && doctor.length > 0 && t("assistant.summaryDoctor", { count: doctor.length }),
    open > 0 && t("assistant.summaryQuestions", { count: open }),
  ]
    .filter(Boolean)
    .join(" ");
}

const PLANNED = new Set(["BOOSTER_DUE", "CATCH_UP_NEEDED", "SERIES_IN_PROGRESS"]);

/**
 * The visit plan above the cards (design: VisitPlan), built only from what the engine decided per
 * vaccine: due now and the pharmacy may give it (no doctor, the canton allows) -> "Heute hier"; due
 * now but a doctor is needed or the canton does not allow it -> "Beim Arzt"; a later dose ->
 * "Ab <date>", one visit per date, a series dose named by its number. Under two vaccines: none.
 */
export function visitPlan(result: AssessResult, today: string, t: T): Visit[] | null {
  const name = (v: Vaccine) => t(`vaccine.${v.vaccine}`).replace(/-/g, "\u2011");
  const here: Visit["items"] = [];
  const doctor: Visit["items"] = [];
  const later = new Map<string, Visit["items"]>();
  for (const v of result.vaccines) {
    const visit = visitOf(v, today);
    if (visit === "now" || visit === "doctor") {
      (visit === "now" ? here : doctor).push({ vaccine: v.vaccine, label: name(v) });
    } else if (visit === "later" && v.due_date) {
      const n = nextDose(v);
      const label = n ? `${name(v)}, ${t("plan.dose", { n })}` : name(v);
      later.set(v.due_date, [...(later.get(v.due_date) ?? []), { vaccine: v.vaccine, label }]);
    }
  }
  const visits: Visit[] = [];
  if (here.length) visits.push({ id: "now", label: t("plan.now"), now: true, items: here });
  if (doctor.length) visits.push({ id: "doctor", label: t("plan.doctor"), now: false, items: doctor });
  for (const [date, items] of [...later].sort(([a], [b]) => a.localeCompare(b))) {
    visits.push({ id: date, label: t("plan.from", { date: swissDate(date) }), now: false, items });
  }
  return visits.reduce((n, v) => n + v.items.length, 0) >= 2 ? visits : null;
}

/** The patient explainer's data (Part A): the same visits as the plan, and what is up to date. */
export function memoData(result: AssessResult, today: string, lang: string, age?: number): MemoData {
  const data: MemoData = {
    lang: lang === "fr" || lang === "it" || lang === "en" ? lang : "de",
    today,
    age,
    now: [],
    doctor: [],
    later: [],
    ok: [],
  };
  for (const v of result.vaccines) {
    if (!isMemoVaccine(v.vaccine)) continue;
    const id: MemoVaccine = v.vaccine;
    const visit = visitOf(v, today);
    if (visit === "now") data.now.push(id);
    else if (visit === "doctor") data.doctor.push(id);
    else if (visit === "later" && v.due_date) data.later.push({ date: v.due_date, vaccine: id, dose: nextDose(v) ?? undefined });
    else if (v.status === "UP_TO_DATE") data.ok.push(id);
  }
  return data;
}

/** Which visit a vaccine belongs to: now here, now at the doctor, a later date, or none. */
function visitOf(v: Vaccine, today: string): "now" | "doctor" | "later" | null {
  if (!PLANNED.has(v.status)) return null;
  if (dueNow(v, today)) {
    const allowed = !v.doctor_required && (v.permission === "ALLOWED" || v.permission === "FOLLOW_UP_ONLY");
    return allowed ? "now" : "doctor";
  }
  return v.due_date && v.due_date > today ? "later" : null;
}

/**
 * The syringe shows the shot, not the protection (Timur, 06.12), in three looks only, so they tell
 * apart at a glance:
 * - green: almost full, fast, 2.5x the particles = give it here now ("Heute hier");
 * - grey: almost full, slower, about 135 particles (green has about 340) = a shot is needed, but not
 *   here or not now (the doctor, a later dose, or missing information to clear first);
 * - empty = nothing to give (up to date, not recommended).
 */
const GREEN = 2.5;
function syringeLook(v: Vaccine, today: string): VaccineCardProps["syringe"] {
  const visit = INCOMPLETE.has(v.status) ? "doctor" : visitOf(v, today);
  if (visit === "now") return { level: 0.9, storm: 1, murky: false, density: GREEN };
  if (visit) return { level: 0.9, storm: 0.1, murky: false, grey: true, density: 1 };
  return { level: 0, storm: 0, murky: false };
}

/** The number of a series' next dose: one after the last dose its calculation names ("dose_1" -> 2). */
function nextDose(v: Vaccine): number | null {
  if (v.status !== "SERIES_IN_PROGRESS") return null;
  const last = Math.max(0, ...(v.calculation ?? []).map((s) => Number(/^dose_(\d+)$/.exec(s.step)?.[1] ?? 0)));
  return last ? last + 1 : null;
}

/** A booklet entry as the pharmacist reads it: vaccines outside our list show what was printed. */
export function recordLabel(r: VaccinationRecord, t: T): string {
  if (r.antigens.length) return r.antigens.map((a) => t(`vaccine.${a}`)).join(" + ");
  return r.product_raw ?? r.section_raw ?? "?";
}

const CHECK_BELOW = 0.85;
/** Flags that describe an entry but cast no doubt on it ('lt. Pat.', 'recopié', not our vaccine). */
export const INFORMATIVE = new Set(["self_reported", "transcribed", "not_tracked"]);

const DATE_FLAGS = new Set([
  "illegible_date",
  "low_confidence_date",
  "future_date",
  "before_birth",
  "exp_as_date",
  "year_only",
  "month_only",
]);
const PRODUCT_FLAGS = new Set(["unknown_product", "fuzzy_product"]);

/** What made the reader unsure of an entry, in the design's words (EntryCheck `doubt`). */
export function doubt(r: VaccinationRecord): "date" | "product" | "other" {
  const flags = r.flags ?? [];
  if (flags.some((f) => PRODUCT_FLAGS.has(f))) return "product";
  if (flags.some((f) => DATE_FLAGS.has(f)) || r.confidence < CHECK_BELOW) return "date";
  return "other";
}

/** Flagged or uncertain entries are marked "prüfen" (Pasha's reader: any flag or confidence < 0.85). */
export function needsCheck(r: VaccinationRecord): boolean {
  return r.confidence < CHECK_BELOW || (r.flags ?? []).some((f) => !INFORMATIVE.has(f));
}

const WHOLE = new Set(["no_entries", "too_many_photos", "service_unavailable"]);

/**
 * The reader's warnings for the design's BookletNotice; merged duplicate pages are no problem. An empty reading with no
 * reason of its own says so (no_entries), unless every photo was unreadable.
 */
export function noticeCodes(read: ExtractResult, photos: number): string[] {
  // duplicates_merged:N counts merged entries: a note, not a problem. timeout_page keeps its own
  // wording ("nicht rechtzeitig gelesen") and counts as not read.
  const codes = read.warnings.filter((w) => !w.startsWith("duplicates_merged"));
  const hard = new Set(
    codes.filter((c) => /^(page_unreadable|timeout_page|not_an_image):/.test(c)).map((c) => c.split(":")[1]),
  );
  const allUnreadable = photos > 0 && hard.size >= photos;
  if (read.entries.length === 0 && !allUnreadable && !codes.some((c) => WHOLE.has(c))) codes.push("no_entries");
  return codes;
}

/** An entry to confirm before the engine sees it. What the pharmacist typed in is not asked back:
 * they just wrote it (a month or a year alone is still noted under the records). */
export function needsConfirm(r: VaccinationRecord): boolean {
  return (r.flags ?? []).some((flag) => flag === "future_date" || flag === "before_birth") || (r.source !== "manual" && needsCheck(r));
}

/** Booklet warning codes ("photo_blurry:2") as sentences; unknown codes are shown as they are. */
export function warningText(code: string, t: T): string {
  const [kind, n] = code.split(":");
  const key = `counter.warning.${kind}`;
  return t.has(key) ? t(key, { n: n ?? "" }) : code;
}
