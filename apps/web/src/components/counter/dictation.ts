"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import type { Lang } from "@/components/implace/implace";

type Recognition = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onend: (() => void) | null;
  onerror: (() => void) | null;
  start: () => void;
  stop: () => void;
};

const VOICE: Record<Lang, string> = { de: "de-CH", fr: "fr-CH", en: "en-GB" };

function engine(): (new () => Recognition) | undefined {
  if (typeof window === "undefined") return undefined;
  const w = window as unknown as {
    SpeechRecognition?: new () => Recognition;
    webkitSpeechRecognition?: new () => Recognition;
  };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
}

/**
 * Dictation with the browser's speech recognition (the microphone next to the send syringe).
 * The browser may send the audio to its vendor's speech service; nothing is stored here.
 * `onText` gets the whole dictated text so far.
 */
export function useDictation(lang: Lang, onText: (text: string) => void) {
  const [listening, setListening] = useState(false);
  const rec = useRef<Recognition | null>(null);
  const supported = !!engine();

  const stop = useCallback(() => rec.current?.stop(), []);

  const start = useCallback(() => {
    const Engine = engine();
    if (!Engine) return;
    const r = new Engine();
    r.lang = VOICE[lang];
    r.interimResults = true;
    r.continuous = true;
    r.onresult = (e) => {
      const text = Array.from(e.results, (res) => res[0]?.transcript ?? "").join(" ");
      onText(text.trim());
    };
    r.onend = () => setListening(false);
    r.onerror = () => setListening(false);
    rec.current = r;
    r.start();
    setListening(true);
  }, [lang, onText]);

  useEffect(() => () => rec.current?.stop(), []);

  return { supported, listening, start, stop };
}
