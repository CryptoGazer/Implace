"use client";

import { useTranslations } from "next-intl";
import { useRef, useState, type FormEvent } from "react";

import { useLocaleSwitch } from "@/components/locale-provider";
import { LanguageSwitch } from "@/components/navigator/language-switch";
import { Button } from "@/components/ui/button";
import {
  API_URL,
  ask,
  assess,
  extractBooklet,
  type AskResult,
  type AssessResult,
  type VaccinationRecord,
} from "@/lib/api";

import { ContextPanel, type Context } from "./context-panel";
import { Reply } from "./reply";

/** What produced a reply; replayed with the new answers when a follow-up question is answered. */
type Action = { type: "assess" } | { type: "ask"; question: string };

type Turn =
  | { id: number; role: "user"; text: string }
  | { id: number; role: "booklet"; count: number; warnings: string[] }
  | {
      id: number;
      role: "assistant";
      action: Action;
      assessment: AssessResult | null;
      answer: AskResult | null;
      seconds: number;
    }
  | { id: number; role: "error"; action: Action };

// Defaults match booklet B2 (NE, 5 Dec 2026) so the demo works with one click.
const DEFAULTS: Context = { canton: "NE", asOf: "2026-12-05", birthDate: "", residence: "" };

function profileOf(ctx: Context) {
  return {
    birth_date: ctx.birthDate,
    residence_canton: ctx.residence || ctx.canton,
    conditions: [],
  };
}
const B2_BIRTH_DATE = "1959-08-02";

type Reply = Omit<Extract<Turn, { role: "assistant" }>, "id">;

/** Runs one action against the API with the given context; never throws. */
async function perform(
  action: Action,
  ctx: Context,
  recs: VaccinationRecord[],
  answers: Record<string, boolean>,
  locale: string,
): Promise<Reply | null> {
  const started = performance.now();
  const elapsed = () => (performance.now() - started) / 1000;
  try {
    if (action.type === "assess") {
      const { data } = await assess({
        profile: profileOf(ctx),
        records: recs,
        as_of: ctx.asOf,
        pharmacy_canton: ctx.canton,
        facts: answers,
      });
      return { role: "assistant", action, assessment: data, answer: null, seconds: elapsed() };
    }
    const { data } = await ask({
      question: action.question,
      lang: locale as "de" | "fr",
      profile: ctx.birthDate ? profileOf(ctx) : null,
      records: recs,
      pharmacy_canton: ctx.canton,
      as_of: ctx.asOf,
      facts: answers,
    });
    return {
      role: "assistant",
      action,
      assessment: data.assessment ?? null,
      answer: data,
      seconds: elapsed(),
    };
  } catch {
    return null;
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
  const nextId = useRef(0);
  const id = () => ++nextId.current;

  const records = entries.filter((r) => !excluded.has(r.id));

  const push = (...add: Turn[]) => setTurns((old) => [...old, ...add]);

  const run = async (action: Action, ctx = context, recs = records) => {
    setBusy(true);
    const reply = await perform(action, ctx, recs, facts, locale);
    push(reply ? { id: id(), ...reply } : { id: id(), role: "error", action });
    setBusy(false);
  };

  const readBooklet = async (images: Blob[], ctx = context) => {
    setBusy(true);
    try {
      const { data } = await extractBooklet(images);
      setEntries(data.entries);
      setExcluded(new Set());
      const next = { ...ctx, birthDate: ctx.birthDate || data.birth_date || "" };
      setContext(next);
      push({ id: id(), role: "booklet", count: data.entries.length, warnings: data.warnings ?? [] });
      setBusy(false);
      if (next.birthDate) await run({ type: "assess" }, next, data.entries);
    } catch {
      push({ id: id(), role: "error", action: { type: "assess" } });
      setBusy(false);
    }
  };

  const demo = () => {
    // The backend mock ignores image bytes and returns booklet B2.
    const ctx = { ...DEFAULTS, birthDate: B2_BIRTH_DATE };
    setContext(ctx);
    void readBooklet([new Blob(["demo-b2"], { type: "image/jpeg" })], ctx);
  };

  /** A follow-up answer replays that turn's action with the new facts, in place. */
  const answer = async (turnId: number, action: Action, fact: string, value: boolean) => {
    const answers = { ...facts, [fact]: value };
    setFacts(answers);
    setBusy(true);
    const reply = await perform(action, context, records, answers, locale);
    if (reply) setTurns((old) => old.map((x) => (x.id === turnId ? { id: turnId, ...reply } : x)));
    setBusy(false);
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const text = question.trim();
    if (!text) return;
    push({ id: id(), role: "user", text });
    setQuestion("");
    void run({ type: "ask", question: text });
  };

  const reset = () => {
    setContext(DEFAULTS);
    setEntries([]);
    setExcluded(new Set());
    setFacts({});
    setTurns([]);
    setSelected(null);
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
          onRead={(images) => void readBooklet(images)}
          onDemo={demo}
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
                <p key={turn.id} className="text-sm text-muted-foreground">
                  {t("overview.records", { count: turn.count })}
                  {turn.warnings.length > 0 && <> · {t("assistant.warnings", { count: turn.warnings.length })}</>}
                </p>
              );
            if (turn.role === "error")
              return (
                <div
                  key={turn.id}
                  className="flex items-center justify-between gap-4 rounded-lg border border-destructive p-3 text-sm text-destructive"
                >
                  <span>{t("form.error", { url: API_URL })}</span>
                  <Button size="sm" variant="outline" disabled={busy} onClick={() => void run(turn.action)}>
                    {t("form.retry")}
                  </Button>
                </div>
              );
            return (
              <Reply
                key={turn.id}
                assessment={turn.assessment}
                answer={turn.answer}
                seconds={turn.seconds}
                asOf={context.asOf}
                selected={selected?.turn === turn.id ? selected.vaccine : null}
                onSelect={(v) => setSelected(v ? { turn: turn.id, vaccine: v } : null)}
                onAnswer={(fact, value) => void answer(turn.id, turn.action, fact, value)}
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
