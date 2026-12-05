"use client";

import { useTranslations } from "next-intl";
import { useRef, useState, type FormEvent } from "react";

import { useLocaleSwitch } from "@/components/locale-provider";
import { LanguageSwitch } from "@/components/navigator/language-switch";
import { Button } from "@/components/ui/button";
import {
  API_URL,
  ApiError,
  ask,
  assess,
  demoBooklet,
  extractBooklet,
  today,
  type AskResult,
  type AssessResult,
  type VaccinationRecord,
} from "@/lib/api";

import { ContextPanel, type Context } from "./context-panel";
import { Reply } from "./reply";

/** What produced a turn; replayed on retry, or with new answers when a follow-up is answered. */
type Action =
  | { type: "assess" }
  | { type: "ask"; question: string }
  | { type: "read"; images: Blob[] }
  | { type: "demo" };
type Reading = Extract<Action, { type: "read" | "demo" }>;

/** Everything a result was computed from, kept with it so an old card never mixes in new data. */
type Basis = {
  ctx: Context;
  asOf: string;
  records: VaccinationRecord[];
  facts: Record<string, boolean>;
};

type Problem = { kind: "offline" } | { kind: "readerOff" } | { kind: "tooLarge" } | { kind: "failed"; status: number };

type Answer = {
  action: Exclude<Action, Reading>;
  basis: Basis;
  assessment: AssessResult | null;
  answer: AskResult | null;
  seconds: number;
};

type Turn =
  | { id: number; role: "user"; text: string }
  | { id: number; role: "booklet"; count: number; warnings: string[]; demo: boolean; birthDate: string | null }
  | ({ id: number; role: "assistant" } & Answer)
  | { id: number; role: "error"; action: Action; basis: Basis; problem: Problem };

// The pharmacy canton is the pharmacy's, not the patient's: it survives a new patient.
const PATIENT = { birthDate: "", residence: "" };
const DEFAULTS: Context = { canton: "NE", ...PATIENT };

function profileOf(ctx: Context) {
  return {
    birth_date: ctx.birthDate,
    residence_canton: ctx.residence || ctx.canton,
    conditions: [],
  };
}

function problemOf(e: unknown): Problem {
  if (!(e instanceof ApiError)) return { kind: "offline" };
  if (e.status === 503) return { kind: "readerOff" };
  if (e.status === 413) return { kind: "tooLarge" };
  return { kind: "failed", status: e.status };
}

type Outcome = { ok: true; reply: Answer } | { ok: false; problem: Problem };

/** Runs one assess or ask against the API with exactly the given basis; never throws. */
async function perform(action: Answer["action"], basis: Basis, locale: string): Promise<Outcome> {
  const started = performance.now();
  const elapsed = () => (performance.now() - started) / 1000;
  const { ctx, asOf, records, facts } = basis;
  try {
    if (action.type === "assess") {
      const { data } = await assess({
        profile: profileOf(ctx),
        records,
        as_of: asOf,
        pharmacy_canton: ctx.canton,
        facts,
      });
      return { ok: true, reply: { action, basis, assessment: data, answer: null, seconds: elapsed() } };
    }
    const { data } = await ask({
      question: action.question,
      lang: locale as "de" | "fr",
      profile: ctx.birthDate ? profileOf(ctx) : null,
      records,
      pharmacy_canton: ctx.canton,
      as_of: asOf,
      facts,
    });
    const reply = { action, basis, assessment: data.assessment ?? null, answer: data, seconds: elapsed() };
    return { ok: true, reply };
  } catch (e) {
    return { ok: false, problem: problemOf(e) };
  }
}

/**
 * Counter assistant (GSK slides 9-10): the pharmacist photographs the booklet and asks in their
 * own words. The model reads; the rules engine decides; every answer carries its sources.
 * Nothing is stored: the session lives in this component's memory only.
 */
export function Assistant() {
  const t = useTranslations();
  const { locale } = useLocaleSwitch();
  const [context, setContext] = useState(DEFAULTS);
  const [entries, setEntries] = useState<VaccinationRecord[]>([]);
  const [excluded, setExcluded] = useState<Set<string>>(new Set());
  const [facts, setFacts] = useState<Record<string, boolean>>({});
  const [turns, setTurns] = useState<Turn[]>([]);
  const [selected, setSelected] = useState<{ turn: number; vaccine: string } | null>(null);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  // A new session (reset or another patient's booklet) gets a new number: late answers from
  // the previous one are dropped, and the panel remounts with no photo selected.
  const [session, setSession] = useState(0);
  const sessionRef = useRef(0);
  const busyRef = useRef(false);
  const nextId = useRef(0);
  const id = () => ++nextId.current;

  const records = entries.filter((r) => !excluded.has(r.id));
  const current = (): Basis => ({ ctx: context, asOf: today(), records, facts });

  const push = (...add: Turn[]) => setTurns((old) => [...old, ...add]);

  /** Marks the API as busy unless it already is; returns the session the work belongs to. */
  const begin = (): number | null => {
    if (busyRef.current) return null;
    busyRef.current = true;
    setBusy(true);
    return sessionRef.current;
  };
  const end = () => {
    busyRef.current = false;
    setBusy(false);
  };

  const newSession = () => {
    sessionRef.current += 1;
    setSession(sessionRef.current);
    busyRef.current = false;
    setBusy(false);
    setEntries([]);
    setExcluded(new Set());
    setFacts({});
    setTurns([]);
    setSelected(null);
  };

  const run = async (action: Answer["action"], basis = current()) => {
    const mine = begin();
    if (mine === null) return;
    const out = await perform(action, basis, locale);
    if (mine !== sessionRef.current) return;
    push(out.ok ? { id: id(), role: "assistant", ...out.reply } : { id: id(), role: "error", action, basis, problem: out.problem });
    end();
  };

  const readBooklet = async (action: Reading) => {
    if (busyRef.current) return;
    // A booklet already on screen belongs to someone else: the next one starts a new patient.
    const another = entries.length > 0;
    if (another) newSession();
    const ctx = another ? { ...context, ...PATIENT } : context;
    const answers = another ? {} : facts;
    if (another) setContext(ctx);
    const basis: Basis = { ctx, asOf: today(), records: [], facts: answers };
    const mine = begin();
    if (mine === null) return;
    try {
      const { data } = action.type === "demo" ? await demoBooklet() : await extractBooklet(action.images);
      if (mine !== sessionRef.current) return;
      setEntries(data.entries);
      setExcluded(new Set());
      const fromBooklet = data.birth_date ?? "";
      const next = { ...ctx, birthDate: ctx.birthDate || fromBooklet };
      setContext(next);
      // A typed birth date that differs from the booklet is kept, and the difference is shown.
      const differs = !!ctx.birthDate && !!fromBooklet && fromBooklet !== ctx.birthDate;
      push({
        id: id(),
        role: "booklet",
        count: data.entries.length,
        warnings: data.warnings ?? [],
        demo: action.type === "demo",
        birthDate: differs ? fromBooklet : null,
      });
      end();
      if (next.birthDate) await run({ type: "assess" }, { ...basis, ctx: next, records: data.entries });
    } catch (e) {
      if (mine !== sessionRef.current) return;
      push({ id: id(), role: "error", action, basis, problem: problemOf(e) });
      end();
    }
  };

  const adoptBirthDate = (birthDate: string) => {
    const next = { ...context, birthDate };
    setContext(next);
    void run({ type: "assess" }, { ...current(), ctx: next });
  };

  /** A follow-up answer replays that turn with its own basis plus the answer, in place. */
  const answer = async (turn: Extract<Turn, { role: "assistant" }>, fact: string, value: boolean) => {
    const mine = begin();
    if (mine === null) return;
    setFacts((old) => ({ ...old, [fact]: value }));
    const basis = { ...turn.basis, facts: { ...turn.basis.facts, [fact]: value } };
    const out = await perform(turn.action, basis, locale);
    if (mine !== sessionRef.current) return;
    if (out.ok) setTurns((old) => old.map((x) => (x.id === turn.id ? { id: turn.id, role: "assistant", ...out.reply } : x)));
    end();
  };

  const retry = (turn: Extract<Turn, { role: "error" }>) => {
    setTurns((old) => old.filter((x) => x.id !== turn.id));
    if (turn.action.type === "read" || turn.action.type === "demo") void readBooklet(turn.action);
    else void run(turn.action, turn.basis);
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const text = question.trim();
    if (!text || busyRef.current) return;
    push({ id: id(), role: "user", text });
    setQuestion("");
    void run({ type: "ask", question: text });
  };

  const reset = () => {
    newSession();
    setContext((old) => ({ ...old, ...PATIENT }));
    setQuestion("");
  };

  const problemText = (p: Problem) => {
    if (p.kind === "offline") return t("form.error", { url: API_URL });
    if (p.kind === "failed") return t("assistant.failed", { status: p.status });
    return t(`assistant.${p.kind}`);
  };

  const suggestions = t.raw("assistant.suggestions") as string[];

  return (
    <main className="mx-auto grid w-full max-w-6xl gap-6 p-6">
      <header className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">{t("app.title")}</h1>
          <p className="text-sm text-muted-foreground">{t("app.subtitle")}</p>
        </div>
        <div className="flex items-center gap-2">
          <LanguageSwitch />
          <Button variant="outline" size="sm" onClick={reset}>
            {t("form.clear")}
          </Button>
        </div>
      </header>

      <div className="grid gap-6 lg:grid-cols-[20rem_1fr]">
        <ContextPanel
          key={session}
          context={context}
          onChange={setContext}
          entries={entries}
          excluded={excluded}
          onToggle={(rid) =>
            setExcluded((old) => {
              const next = new Set(old);
              if (next.has(rid)) next.delete(rid);
              else next.add(rid);
              return next;
            })
          }
          onRead={(images) => void readBooklet({ type: "read", images })}
          onDemo={() => void readBooklet({ type: "demo" })}
          onReassess={() => void run({ type: "assess" })}
          busy={busy}
        />

        <section className="grid content-start gap-4">
          {turns.length === 0 && (
            <div className="rounded-xl border border-dashed p-6 text-sm text-muted-foreground">
              {t("assistant.empty")}
            </div>
          )}

          {turns.map((turn) => {
            if (turn.role === "user")
              return (
                <p key={turn.id} className="ml-auto max-w-[80%] rounded-xl bg-primary px-4 py-2 text-primary-foreground">
                  {turn.text}
                </p>
              );
            if (turn.role === "booklet")
              return (
                <div key={turn.id} className="grid gap-1 text-sm text-muted-foreground">
                  <p>
                    {turn.demo ? t("assistant.demoRecords", { count: turn.count }) : t("overview.records", { count: turn.count })}
                    {turn.warnings.length > 0 && <> · {t("assistant.warnings", { count: turn.warnings.length })}</>}
                  </p>
                  {turn.birthDate && (
                    <p className="flex items-center gap-2 text-amber-700 dark:text-amber-400">
                      {t("assistant.birthMismatch", { date: turn.birthDate })}
                      <Button size="xs" variant="outline" disabled={busy} onClick={() => adoptBirthDate(turn.birthDate!)}>
                        {t("assistant.useBirth")}
                      </Button>
                    </p>
                  )}
                </div>
              );
            if (turn.role === "error")
              return (
                <div
                  key={turn.id}
                  className="flex items-center justify-between gap-4 rounded-lg border border-destructive p-3 text-sm text-destructive"
                >
                  <span>{problemText(turn.problem)}</span>
                  {turn.problem.kind !== "readerOff" && turn.problem.kind !== "tooLarge" && (
                    <Button size="sm" variant="outline" disabled={busy} onClick={() => retry(turn)}>
                      {t("form.retry")}
                    </Button>
                  )}
                </div>
              );
            return (
              <Reply
                key={turn.id}
                assessment={turn.assessment}
                answer={turn.answer}
                seconds={turn.seconds}
                asOf={turn.basis.asOf}
                selected={selected?.turn === turn.id ? selected.vaccine : null}
                onSelect={(v) => setSelected(v ? { turn: turn.id, vaccine: v } : null)}
                onAnswer={(fact, value) => void answer(turn, fact, value)}
                busy={busy}
              />
            );
          })}

          {busy && <p className="text-sm text-muted-foreground">{t("form.loading")}</p>}

          <form onSubmit={submit} className="sticky bottom-4 grid gap-2 rounded-xl border bg-background p-3 shadow-sm">
            <textarea
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) submit(e);
              }}
              rows={2}
              placeholder={t("assistant.placeholder")}
              className="w-full resize-none bg-transparent text-sm outline-none"
            />
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-1">
                {suggestions.map((s) => (
                  <Button key={s} type="button" size="xs" variant="outline" onClick={() => setQuestion(s)}>
                    {s}
                  </Button>
                ))}
              </div>
              <Button type="submit" size="sm" disabled={busy || !question.trim()}>
                {t("assistant.send")}
              </Button>
            </div>
          </form>
        </section>
      </div>
    </main>
  );
}
