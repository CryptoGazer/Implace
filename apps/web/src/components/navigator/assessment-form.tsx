"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const CANTONS = "AG AI AR BE BL BS FR GE GL GR JU LU NE NW OW SG SH SO SZ TG TI UR VD VS ZG ZH".split(
  " ",
);

export type FormValues = {
  birthDate: string;
  pharmacyCanton: string;
  asOf: string;
  images: Blob[];
};

// Defaults match booklet B2 so the demo works with one click.
const DEFAULTS = { birthDate: "1959-08-02", pharmacyCanton: "NE", asOf: "2026-12-05" };

export function AssessmentForm({
  onSubmit,
  busy,
}: {
  onSubmit: (values: FormValues) => void;
  busy: boolean;
}) {
  const t = useTranslations("form");
  const [values, setValues] = useState(DEFAULTS);
  const [images, setImages] = useState<Blob[]>([]);

  const submit = (e: FormEvent, demo = false) => {
    e.preventDefault();
    // Demo: the backend mock ignores image bytes and returns booklet B2.
    const demoImage = new Blob(["demo-b2"], { type: "image/jpeg" });
    onSubmit({ ...values, images: demo || images.length === 0 ? [demoImage] : images });
  };

  return (
    <form onSubmit={submit} className="grid gap-4 sm:grid-cols-3">
      <div className="grid gap-1.5">
        <Label htmlFor="birthDate">{t("birthDate")}</Label>
        <Input
          id="birthDate"
          type="date"
          required
          value={values.birthDate}
          onChange={(e) => setValues({ ...values, birthDate: e.target.value })}
        />
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor="canton">{t("pharmacyCanton")}</Label>
        <select
          id="canton"
          className="h-8 rounded-lg border border-input bg-transparent px-2 text-sm"
          value={values.pharmacyCanton}
          onChange={(e) => setValues({ ...values, pharmacyCanton: e.target.value })}
        >
          {CANTONS.map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor="asOf">{t("asOf")}</Label>
        <Input
          id="asOf"
          type="date"
          required
          value={values.asOf}
          onChange={(e) => setValues({ ...values, asOf: e.target.value })}
        />
      </div>
      <div className="grid gap-1.5 sm:col-span-3">
        <Label htmlFor="booklet">{t("booklet")}</Label>
        <Input
          id="booklet"
          type="file"
          accept="image/*"
          capture="environment"
          multiple
          onChange={(e) => setImages(Array.from(e.target.files ?? []))}
        />
      </div>
      <div className="flex flex-wrap gap-2 sm:col-span-3">
        <Button type="submit" disabled={busy}>
          {busy ? t("loading") : t("submit")}
        </Button>
        <Button type="button" variant="outline" disabled={busy} onClick={(e) => submit(e, true)}>
          {t("demo")}
        </Button>
      </div>
    </form>
  );
}
