"use client";

import { useFormatter, useTranslations } from "next-intl";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { AssessResult, VaccineAssessment } from "@/lib/api";

import { STATUS_CLASS } from "./status-style";

export function Overview({
  result,
  selected,
  onSelect,
}: {
  result: AssessResult;
  selected: string | null;
  onSelect: (vaccine: VaccineAssessment["vaccine"]) => void;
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
                <span className="text-muted-foreground">{t(`coverage.${v.coverage}`)}</span>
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
          <ul className="list-disc pl-5">
            {result.questions.map((q) => (
              <li key={q.id}>{t.has(`question.${q.id}`) ? t(`question.${q.id}`) : q.id}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
