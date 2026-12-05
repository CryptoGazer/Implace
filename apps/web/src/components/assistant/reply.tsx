"use client";

import { useTranslations } from "next-intl";

import { Badge } from "@/components/ui/badge";
import { Details, SourceLine } from "@/components/navigator/details";
import { Overview } from "@/components/navigator/overview";
import type { AskResult, AssessResult } from "@/lib/api";

type Vaccine = AssessResult["vaccines"][number];

/** Due today: a booster or catch-up, or the next dose of a series whose date has come. */
function dueNow(v: Vaccine, asOf: string): boolean {
  if (v.status === "BOOSTER_DUE" || v.status === "CATCH_UP_NEEDED") return !v.due_date || v.due_date <= asOf;
  return v.status === "SERIES_IN_PROGRESS" && !!v.due_date && v.due_date <= asOf;
}

/** One assistant turn: what was understood, the engine's result, the RAG answer, the sources. */
export function Reply({
  assessment,
  answer,
  seconds,
  asOf,
  selected,
  onSelect,
  onAnswer,
  busy,
}: {
  assessment: AssessResult | null;
  answer: AskResult | null;
  seconds: number;
  asOf: string;
  selected: string | null;
  onSelect: (vaccine: string | null) => void;
  onAnswer: (fact: string, value: boolean) => void;
  busy: boolean;
}) {
  const t = useTranslations();
  const parsed = answer?.parsed;
  const missing = answer?.missing ?? [];
  const outOfScope = parsed?.intent === "out_of_scope";
  const others = parsed?.other_vaccines ?? [];
  const details = assessment?.vaccines.find((v) => v.vaccine === selected);

  return (
    <div className="grid gap-3 rounded-xl border bg-card p-4">
      {parsed && (
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <span className="text-muted-foreground">{t("assistant.understood")}</span>
          {parsed.vaccines.map((v) => (
            <Badge key={v} variant="secondary">
              {t(`vaccine.${v}`)}
            </Badge>
          ))}
          {others.map((v) => (
            <Badge key={v} variant="outline">
              {v}
            </Badge>
          ))}
          {parsed.age != null && <Badge variant="secondary">{t("assistant.age", { age: parsed.age })}</Badge>}
          {parsed.canton && <Badge variant="secondary">{parsed.canton}</Badge>}
          {(parsed.conds ?? []).map((c) => (
            <Badge key={c} variant="secondary">
              {t(`condition.${c}`)}
            </Badge>
          ))}
        </div>
      )}

      {outOfScope && <p>{t("assistant.outOfScope")}</p>}
      {others.length > 0 && <p>{t("assistant.notInSources", { list: others.join(", ") })}</p>}
      {missing.length > 0 && (
        <p>{missing.map((m) => t(`assistant.missing.${m}`)).join(" ")}</p>
      )}

      {assessment && <Summary assessment={assessment} asOf={asOf} />}

      {answer?.answer && (
        <div className="grid gap-2">
          <p className="whitespace-pre-line">{answer.answer}</p>
          {(answer.citations ?? []).map((c) => (
            <blockquote key={c.id} className="border-l-4 pl-3 text-sm">
              <p className="italic">“{c.quote}”</p>
              <SourceLine citation={c} />
            </blockquote>
          ))}
        </div>
      )}

      {answer && !assessment && !answer.answer && !outOfScope && missing.length === 0 && others.length === 0 && (
        <p>{t("assistant.dontKnow")}</p>
      )}

      {assessment && (
        <Overview
          result={assessment}
          selected={selected}
          onSelect={(v) => onSelect(v === selected ? null : v)}
          onAnswer={onAnswer}
          busy={busy}
        />
      )}
      {details && assessment && (
        <Details assessment={details} citations={assessment.citations} onClose={() => onSelect(null)} />
      )}

      <p className="text-xs text-muted-foreground">
        {t("assistant.asOf", { date: asOf })} · {t("app.answeredIn", { seconds: seconds.toFixed(1) })}
        {(assessment?.snapshot_id ?? answer?.snapshot_id) && (
          <> · {t("app.snapshot", { id: assessment?.snapshot_id ?? answer?.snapshot_id ?? "" })}</>
        )}
      </p>
    </div>
  );
}

const INCOMPLETE = new Set(["INFO_MISSING", "UNREADABLE_ENTRY"]);

/**
 * One line a pharmacist can read at a glance before looking at the cards. "Nothing due" is said
 * only when nothing is missing and no question is open: an incomplete answer never reassures.
 */
function Summary({ assessment, asOf }: { assessment: AssessResult; asOf: string }) {
  const t = useTranslations();
  const names = (vs: Vaccine[]) => vs.map((v) => t(`vaccine.${v.vaccine}`)).join(", ");
  const due = assessment.vaccines.filter((v) => dueNow(v, asOf));
  const incomplete = assessment.vaccines.filter((v) => INCOMPLETE.has(v.status));
  const doctor = assessment.vaccines.filter((v) => v.doctor_required);
  const open = assessment.questions.length;
  const parts = [
    due.length > 0 && t("assistant.summaryDue", { list: names(due) }),
    due.length === 0 && incomplete.length === 0 && open === 0 && t("assistant.summaryNothing"),
    incomplete.length > 0 && t("assistant.summaryIncomplete", { list: names(incomplete) }),
    doctor.length > 0 && t("assistant.summaryDoctor", { count: doctor.length }),
    open > 0 && t("assistant.summaryQuestions", { count: open }),
  ].filter(Boolean);
  return <p className="font-medium">{parts.join(" ")}</p>;
}
