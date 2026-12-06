"use client";

import { NextIntlClientProvider } from "next-intl";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

import de from "@/messages/de.json";
import en from "@/messages/en.json";
import fr from "@/messages/fr.json";
import it from "@/messages/it.json";

export const LOCALES = ["de", "fr", "it", "en"] as const;
export type Locale = (typeof LOCALES)[number];

const MESSAGES = { de, fr, it, en } satisfies Record<Locale, typeof de>;

// Swiss variants: hyphenation and quotation marks follow them (design README, "Шрифты").
const HTML_LANG: Record<Locale, string> = { de: "de-CH", fr: "fr-CH", it: "it-CH", en: "en" };

const LocaleContext = createContext<{ locale: Locale; setLocale: (l: Locale) => void } | null>(
  null,
);

/**
 * Locale lives in client state, not in the URL: switching language re-renders the same
 * result without a new request, and patient data never leaves the tab's memory.
 */
export function LocaleProvider({ children }: { children: ReactNode }) {
  const [locale, setLocale] = useState<Locale>("de");
  // Screen readers pick the voice from <html lang>: follow the chosen language.
  useEffect(() => {
    document.documentElement.lang = HTML_LANG[locale];
  }, [locale]);
  return (
    <LocaleContext value={{ locale, setLocale }}>
      <NextIntlClientProvider locale={locale} messages={MESSAGES[locale]} timeZone="Europe/Zurich">
        {children}
      </NextIntlClientProvider>
    </LocaleContext>
  );
}

export function useLocaleSwitch() {
  const ctx = useContext(LocaleContext);
  if (!ctx) throw new Error("useLocaleSwitch must be used inside LocaleProvider");
  return ctx;
}
