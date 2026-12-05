"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { AssessResult, Citation, VaccineAssessment } from "@/lib/api";

export function Details({
  assessment,
  citations,
  onClose,
}: {
  assessment: VaccineAssessment;
  citations: AssessResult["citations"];
  onClose: () => void;
}) {
  const t = useTranslations();
  const [showCalc, setShowCalc] = useState(false);
  const calculation = assessment.calculation ?? [];
  const sources = (assessment.citations ?? []).map((id) => citations[id]).filter(Boolean);

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between">
        <CardTitle>
          {t("details.title")}: {t(`vaccine.${assessment.vaccine}`)}
        </CardTitle>
        <Button variant="ghost" size="sm" onClick={onClose}>
          {t("details.close")}
        </Button>
      </CardHeader>
      <CardContent className="grid gap-4 text-sm">
        <div>
          <strong>{t("details.why")}</strong>
          <ul className="list-disc pl-5">
            {(assessment.reasons ?? []).map((r) => (
              <li key={r}>{t.has(`reason.${r}`) ? t(`reason.${r}`) : r}</li>
            ))}
          </ul>
        </div>

        {(assessment.doctor_reasons ?? []).length > 0 && (
          <div>
            <strong>{t("overview.doctor")}</strong>
            <ul className="list-disc pl-5 text-destructive">
              {(assessment.doctor_reasons ?? []).map((r) => (
                <li key={r}>{t(`doctor.${r}`)}</li>
              ))}
            </ul>
          </div>
        )}

        {calculation.length > 0 && (
          <div className="grid gap-2">
            <Button variant="outline" size="sm" className="w-fit" onClick={() => setShowCalc(!showCalc)}>
              {showCalc ? t("details.hideCalc") : t("details.calc")}
            </Button>
            {showCalc && (
              <ol className="grid gap-1 rounded-lg bg-muted p-3">
                {calculation.map((s, i) => (
                  <li key={i} className="flex justify-between gap-4">
                    <span>{t.has(`step.${s.step}`) ? t(`step.${s.step}`) : s.step}</span>
                    <span className="font-mono">{s.value}</span>
                  </li>
                ))}
              </ol>
            )}
          </div>
        )}

        {sources.length > 0 && (
          <div className="grid gap-2">
            <strong>{t("details.sources")}</strong>
            {sources.map((c) => (
              <blockquote key={c!.id} className="border-l-4 pl-3">
                {/* Quotes are verbatim in the source language; they are never translated. */}
                <p className="italic">“{c!.quote}”</p>
                <SourceLine citation={c!} section />
              </blockquote>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

/** Document, version, date, page and a link: what the brief asks every source to show. */
export function SourceLine({ citation: c, section = false }: { citation: Citation; section?: boolean }) {
  const t = useTranslations();
  return (
    <footer className="mt-1 text-xs text-muted-foreground">
      {c.doc} · {c.title} · {c.version}
      {c.date && <> · {c.date}</>}
      {c.page != null && <> · {t("details.page", { page: c.page })}</>}
      {section && c.section && <> · {c.section}</>}
      {c.url && (
        <>
          {" · "}
          <a href={c.url} target="_blank" rel="noreferrer" className="underline">
            {t("details.open")}
          </a>
        </>
      )}
    </footer>
  );
}
