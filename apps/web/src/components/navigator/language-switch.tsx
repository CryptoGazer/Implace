"use client";

import { Button } from "@/components/ui/button";
import { LOCALES, useLocaleSwitch } from "@/components/locale-provider";

export function LanguageSwitch() {
  const { locale, setLocale } = useLocaleSwitch();
  return (
    <div className="flex gap-1" role="group" aria-label="Language">
      {LOCALES.map((l) => (
        <Button
          key={l}
          size="sm"
          variant={l === locale ? "default" : "outline"}
          onClick={() => setLocale(l)}
          aria-pressed={l === locale}
        >
          {l.toUpperCase()}
        </Button>
      ))}
    </div>
  );
}
