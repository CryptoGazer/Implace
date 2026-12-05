"use client";

import { useFormatter, useTranslations } from "next-intl";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { AssessResult, VaccineAssessment } from "@/lib/api";

import { SourceLine } from "./details";
import { STATUS_CLASS } from "./status-style";

export function Overview({
  result,
  selected,
  onSelect,
  onAnswer,
  busy,
}: {
  result: AssessResult;
  selected: string | null;
  onSelect: (vaccine: VaccineAssessment["vaccine"]) => void;
  onAnswer: (fact: string, value: boolean) => void;
  busy: boolean;
}) {
  const t = useTranslations();
  const format = useFormatter();
  return (
    <section className="grid gap-3">
      <h2 className="text-lg font-semibold">{t("overview.title")}</h2>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {result.vaccines.map((v) => (
          <button
            key={v.vaccine}
            type="button"
            onClick={() => onSelect(v.vaccine)}
            className="text-left"
            aria-pressed={selected === v.vaccine}
          >
            <Card className={selected === v.vaccine ? "ring-2 ring-primary" : ""}>
              <CardHeader>
                <CardTitle>{t(`vaccine.${v.vaccine}`)}</CardTitle>
              </CardHeader>
              <CardContent className="grid gap-2 text-sm">
                <span className={`w-fit rounded-md px-2 py-0.5 font-medium ${STATUS_CLASS[v.status]}`}>
                  {t(`status.${v.status}`)}
                </span>
                {v.due_date && (
                  <span>
                    {t("overview.due", {
                      date: format.dateTime(new Date(v.due_date), { dateStyle: "medium" }),
                    })}
                  </span>
                )}
                <span className="text-muted-foreground">{t(`permission.${v.permission}`)}</span>
                <span className="text-muted-foreground">
                  {t(`coverage.${v.coverage}`)}
                  {v.coverage_change && (
                    <>
                      {" · "}
                      {t("coverage.from", {
                        date: format.dateTime(new Date(v.coverage_change.valid_from), { dateStyle: "medium" }),
                        coverage: t(`coverage.${v.coverage_change.coverage}`),
                      })}
                    </>
                  )}
                </span>
                {(v.conflicts ?? []).length > 0 && (
                  <Badge variant="outline" className="w-fit">
                    {t("overview.conflict")}
                  </Badge>
                )}
                {v.doctor_required && (
                  <Badge variant="destructive" className="w-fit">
                    {t("overview.doctor")}
                  </Badge>
                )}
              </CardContent>
            </Card>
          </button>
        ))}
      </div>
      {result.questions.length > 0 && (
        <div className="grid gap-1 rounded-lg border p-3 text-sm">
          <strong>{t("overview.questions")}</strong>
          {/* Fixed yes/no answers: the engine re-runs with the answer, no model involved. */}
          <ul className="grid gap-2">
            {result.questions.map((q) => {
              const source = q.citation ? result.citations[q.citation] : undefined;
              return (
                <li key={q.id} className="grid gap-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span>{t.has(`question.${q.fact}`) ? t(`question.${q.fact}`) : q.fact}</span>
                    <span className="flex gap-2">
                      <Button size="sm" variant="outline" disabled={busy} onClick={() => onAnswer(q.fact, true)}>
                        {t("answer.yes")}
                      </Button>
                      <Button size="sm" variant="outline" disabled={busy} onClick={() => onAnswer(q.fact, false)}>
                        {t("answer.no")}
                      </Button>
                    </span>
                  </div>
                  {/* The concrete conditions, verbatim from the source (German): yes if any applies. */}
                  {q.conditions.length > 0 && (
                    <div className="grid gap-1 text-xs text-muted-foreground">
                      <span>{t("overview.conditions")}</span>
                      <ul lang="de" className="list-disc pl-5 sm:columns-2 sm:gap-8">
                        {q.conditions.map((c) => (
                          <li key={c} className="break-inside-avoid">
                            {c}
                          </li>
                        ))}
                      </ul>
                      {source && <SourceLine citation={source} section />}
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </section>
  );
}
