"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { API_URL, assess, extractBooklet, type AssessResult } from "@/lib/api";

import { AssessmentForm, type FormValues } from "./assessment-form";
import { Details } from "./details";
import { LanguageSwitch } from "./language-switch";
import { Overview } from "./overview";

type State =
  | { kind: "idle" }
  | { kind: "busy" }
  | { kind: "error"; last: FormValues }
  | { kind: "done"; result: AssessResult; records: number; seconds: number };

/** Counter flow: form → booklet read → engine → overview → details. All state stays in memory. */
export function Navigator() {
  const t = useTranslations();
  const [state, setState] = useState<State>({ kind: "idle" });
  const [selected, setSelected] = useState<string | null>(null);

  const run = async (values: FormValues) => {
    setState({ kind: "busy" });
    setSelected(null);
    const started = performance.now();
    try {
      const booklet = await extractBooklet(values.images);
      const { data } = await assess({
        profile: { birth_date: values.birthDate, conditions: [] },
        records: booklet.data.entries,
        as_of: values.asOf,
        pharmacy_canton: values.pharmacyCanton,
      });
      const seconds = (performance.now() - started) / 1000;
      setState({ kind: "done", result: data, records: booklet.data.entries.length, seconds });
    } catch {
      setState({ kind: "error", last: values });
    }
  };

  const assessment =
    state.kind === "done" ? state.result.vaccines.find((v) => v.vaccine === selected) : undefined;

  return (
    <main className="mx-auto grid w-full max-w-5xl gap-6 p-6">
      <header className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">{t("app.title")}</h1>
          <p className="text-sm text-muted-foreground">{t("app.subtitle")}</p>
        </div>
        <div className="flex items-center gap-2">
          <LanguageSwitch />
          <Button variant="outline" size="sm" onClick={() => setState({ kind: "idle" })}>
            {t("form.clear")}
          </Button>
        </div>
      </header>

      <section className="grid gap-3 rounded-xl border p-4">
        <h2 className="text-lg font-semibold">{t("form.title")}</h2>
        <AssessmentForm onSubmit={run} busy={state.kind === "busy"} />
      </section>

      {state.kind === "error" && (
        <div className="flex items-center justify-between gap-4 rounded-lg border border-destructive p-3 text-sm text-destructive">
          <span>{t("form.error", { url: API_URL })}</span>
          <Button size="sm" variant="outline" onClick={() => run(state.last)}>
            {t("form.retry")}
          </Button>
        </div>
      )}

      {state.kind === "done" && (
        <>
          <p className="text-xs text-muted-foreground">
            {t("overview.records", { count: state.records })} ·{" "}
            {t("app.answeredIn", { seconds: state.seconds.toFixed(1) })} ·{" "}
            {t("app.snapshot", { id: state.result.snapshot_id })}
          </p>
          <Overview result={state.result} selected={selected} onSelect={setSelected} />
          {assessment && (
            <Details
              assessment={assessment}
              citations={state.result.citations}
              onClose={() => setSelected(null)}
            />
          )}
        </>
      )}
    </main>
  );
}
