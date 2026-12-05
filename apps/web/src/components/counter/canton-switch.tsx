"use client";

import { useTranslations } from "next-intl";

export const CANTONS =
  "AG AI AR BE BL BS FR GE GL GR JU LU NE NW OW SG SH SO SZ TG TI UR VD VS ZG ZH".split(" ");

/** The pharmacy's canton, next to the languages: whether "hier erlaubt" holds depends on it. */
export function CantonSwitch({ value, onChange }: { value: string; onChange: (canton: string) => void }) {
  const t = useTranslations();
  return (
    <label className="im-canton ui-label">
      <span className="im-canton-label">{t("counter.pharmacy")}</span>
      <select
        className="im-canton-select ui-label"
        value={value}
        aria-label={t("form.pharmacyCanton")}
        onChange={(e) => onChange(e.target.value)}
      >
        {CANTONS.map((c) => (
          <option key={c} value={c}>
            {c}
          </option>
        ))}
      </select>
    </label>
  );
}
