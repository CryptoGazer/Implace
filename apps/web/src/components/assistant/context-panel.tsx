"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { VaccinationRecord } from "@/lib/api";

export const CANTONS =
  "AG AI AR BE BL BS FR GE GL GR JU LU NE NW OW SG SH SO SZ TG TI UR VD VS ZG ZH".split(" ");

/** Entries below this date confidence are marked for the pharmacist to check. */
const CHECK_BELOW = 0.85;

export type Context = {
  canton: string;
  asOf: string;
  birthDate: string;
  residence: string; // "" = same canton as the pharmacy
};

/** Left column: who is at the counter, and what the booklet says (read, then checked by a human). */
export function ContextPanel({
  context,
  onChange,
  entries,
  excluded,
  onToggle,
  onRead,
  onDemo,
  onReassess,
  busy,
}: {
  context: Context;
  onChange: (c: Context) => void;
  entries: VaccinationRecord[];
  excluded: Set<string>;
  onToggle: (id: string) => void;
  onRead: (images: Blob[]) => void;
  onDemo: () => void;
  onReassess: () => void;
  busy: boolean;
}) {
  const t = useTranslations();
  const [images, setImages] = useState<Blob[]>([]);

  return (
    <aside className="grid content-start gap-4">
      <section className="grid gap-3 rounded-xl border p-4">
        <h2 className="font-semibold">{t("assistant.context")}</h2>
        <div className="grid grid-cols-2 gap-3">
          <div className="grid gap-1.5">
            <Label htmlFor="canton">{t("form.pharmacyCanton")}</Label>
            <select
              id="canton"
              className="h-8 rounded-lg border border-input bg-transparent px-2 text-sm"
              value={context.canton}
              onChange={(e) => onChange({ ...context, canton: e.target.value })}
            >
              {CANTONS.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="asOf">{t("form.asOf")}</Label>
            <Input
              id="asOf"
              type="date"
              value={context.asOf}
              onChange={(e) => onChange({ ...context, asOf: e.target.value })}
            />
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="residence">{t("assistant.residence")}</Label>
            <select
              id="residence"
              className="h-8 rounded-lg border border-input bg-transparent px-2 text-sm"
              value={context.residence}
              onChange={(e) => onChange({ ...context, residence: e.target.value })}
            >
              <option value="">{t("assistant.samePharmacy", { canton: context.canton })}</option>
              {CANTONS.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </div>
          <div className="grid gap-1.5">
            <Label htmlFor="birthDate">{t("form.birthDate")}</Label>
            <Input
              id="birthDate"
              type="date"
              value={context.birthDate}
              onChange={(e) => onChange({ ...context, birthDate: e.target.value })}
            />
          </div>
        </div>
      </section>

      <section className="grid gap-3 rounded-xl border p-4">
        <h2 className="font-semibold">{t("form.booklet")}</h2>
        <Input
          type="file"
          accept="image/*"
          capture="environment"
          multiple
          onChange={(e) => setImages(Array.from(e.target.files ?? []))}
        />
        <div className="flex flex-wrap gap-2">
          <Button size="sm" disabled={busy || images.length === 0} onClick={() => onRead(images)}>
            {t("assistant.read")}
          </Button>
          <Button size="sm" variant="outline" disabled={busy} onClick={onDemo}>
            {t("form.demo")}
          </Button>
        </div>

        {entries.length > 0 && (
          <div className="grid gap-2">
            <p className="text-xs text-muted-foreground">{t("assistant.reviewHint")}</p>
            <ul className="grid gap-1 text-sm">
              {entries.map((r) => {
                const off = excluded.has(r.id);
                const unsure = (r.confidence ?? 1) < CHECK_BELOW || (r.flags ?? []).length > 0;
                return (
                  <li
                    key={r.id}
                    className={`flex items-center justify-between gap-2 rounded-md px-2 py-1 ${
                      unsure && !off ? "bg-amber-50 dark:bg-amber-950" : ""
                    } ${off ? "opacity-50 line-through" : ""}`}
                  >
                    <span>
                      {r.antigens.map((a) => t(`vaccine.${a}`)).join(", ")}
                      <span className="ml-2 font-mono text-xs text-muted-foreground">
                        {r.date_raw ?? r.date ?? "?"}
                      </span>
                      {unsure && !off && (
                        <span className="ml-2 text-xs text-amber-700 dark:text-amber-400">
                          {t("assistant.check")}
                        </span>
                      )}
                    </span>
                    <Button size="xs" variant="ghost" onClick={() => onToggle(r.id)}>
                      {off ? t("assistant.include") : t("assistant.exclude")}
                    </Button>
                  </li>
                );
              })}
            </ul>
            <Button size="sm" variant="outline" disabled={busy} onClick={onReassess}>
              {t("assistant.reassess")}
            </Button>
          </div>
        )}
      </section>
    </aside>
  );
}
