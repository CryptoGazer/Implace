"use client";

/**
 * Lab (dev only, /lab): every counter step on one scrolling page, with fixed made-up data, to look at
 * the texture, the syringes and the visit plan without going through the flow. The fog behind
 * follows the step in view. The answer uses the real present.ts on a varied engine result
 * (fixture.json): due here, at the doctor, two later dates, a series, unreadable, missing, up to
 * date, not recommended.
 */

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import {
  Answer,
  BookletDrop,
  Clarify,
  DateWheel,
  LangSwitch,
  QueryField,
  SignIn,
  Splash,
  Syringe,
  Texture,
  TEXTURE_BIG,
  TEXTURE_DUST,
  TEXTURE_REACH,
  TEXTURE_STEPS,
  Thinking,
  VisitPlan,
  goToCard,
  type CaretRect,
  type Lang,
} from "@/components/implace/implace";
import { memoData, summary, vaccineCard, visitPlan } from "@/components/counter/present";
import { useLocaleSwitch } from "@/components/locale-provider";
import { encodeMemo } from "@/components/memo/memo";
import { QrCode } from "@/components/memo/qr-code";
import type { AssessResult } from "@/lib/api";

type SyringeLook = NonNullable<ReturnType<typeof vaccineCard>["syringe"]>;

import fixture from "./fixture.json";
import "./lab.css";

const TODAY = "2026-12-06";
const QUESTION = "Welche Impfungen braucht Frau Elisabeth Rochat, 70 Jahre alt, heute?";
const result = fixture as unknown as AssessResult;

type Key = "0" | "1" | "1.5" | "2" | "3" | "4" | "5" | "absorb" | "6" | "looks";
const STEPS: { key: Key; label: string }[] = [
  { key: "0", label: "0 · Intro" },
  { key: "1", label: "1 · Frage" },
  { key: "1.5", label: "1.5 · Ausweis" },
  { key: "2", label: "2 · Datum" },
  { key: "3", label: "3 · Denkt" },
  { key: "4", label: "4 · Rückfragen" },
  { key: "5", label: "5 · Denkt" },
  { key: "absorb", label: "Aufsaugen" },
  { key: "6", label: "6 · Antwort" },
  { key: "looks", label: "Spritzen" },
];

export function Lab() {
  const t = useTranslations();
  const { locale, setLocale } = useLocaleSwitch();
  const lang = locale as Lang;
  const [step, setStep] = useState<Key>("0");
  // Step 1's hover hints, played on their own like after sign-in; the key replays them.
  const [hints, setHints] = useState(0);
  // Palette trial: greyish tones a little greyer, the clear greens towards conifer (lab.css).
  // "deep": the conifer shift twice as strong (greens only; the greys stay as in "pine").
  // "bottle": from the original towards bottle green, the grey-greens to grey (lab.css).
  // Texture trial, independent of the palette: the fog as it is, as sparkling water (rising
  // bubbles) or as dense uneven vapour with grain.
  const [mode, setMode] = useState<"fog" | "sparkle" | "vapor">("fog");
  const [pine, setPine] = useState<"" | "old" | "pine" | "deep" | "bottle" | "cobalt" | "healed">("");
  // Paper trial, independent: the cool paper as now, or a warm off-white against the cool texture.
  const [paper, setPaper] = useState<"" | "cool" | "half" | "warm">("");
  // Blocks trial, independent: the mist blocks matte as now, or a touch of frosted glass.
  const [glass, setGlass] = useState<"" | "1" | "1.5" | "2">("");
  const sections = useRef<Partial<Record<Key, HTMLElement | null>>>({});

  // The fog follows the section that fills most of the screen.
  useEffect(() => {
    const seen = new Map<Key, number>();
    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((e) => seen.set((e.target as HTMLElement).dataset.step as Key, e.intersectionRatio));
        let best: Key = "0";
        let most = -1;
        seen.forEach((r, k) => {
          if (r > most) [best, most] = [k, r];
        });
        setStep(best);
      },
      { threshold: [0, 0.2, 0.4, 0.6, 0.8, 1] },
    );
    Object.values(sections.current).forEach((el) => el && io.observe(el));
    return () => io.disconnect();
  }, []);

  const tex = step === "looks" || step === "absorb" ? "6" : step;
  const plan = visitPlan(result, TODAY, t);
  const cards = result.vaccines.map((v) => vaccineCard(v, result.citations, TODAY, t));
  const memoUrl =
    typeof window !== "undefined" ? `${window.location.origin}/merkblatt#${encodeMemo(memoData(result, TODAY, lang, 70))}` : "";
  const keep = (k: Key) => (el: HTMLElement | null) => {
    sections.current[k] = el;
  };
  const go = (k: Key) => sections.current[k]?.scrollIntoView({ behavior: "smooth" });

  return (
    <div className={`ct-root lab-root${pine ? ` lab-${pine}` : ""}${paper ? ` lab-paper-${paper}` : ""}${glass ? ` lab-glass lab-glass-${glass.replace(".", "-")}` : ""}`} lang={lang}>
      <div className="lab-bg">
        <Texture
          variant="fog"
          density={TEXTURE_STEPS[tex]}
          bigMix={TEXTURE_BIG[tex] ?? 0}
          dust={TEXTURE_DUST[tex] ?? 1}
          reach={TEXTURE_REACH[tex] ?? 0}
          sparkle={mode === "sparkle"}
          vapor={mode === "vapor"}
        />
      </div>

      <header className="ct-top lab-top">
        <span className="caption lab-now">Lab · {STEPS.find((s) => s.key === step)?.label}</span>
        <span className="ct-top-right">
          <span className="lab-switch caption" role="group" aria-label="Textur">
            {(
              [
                ["fog", "Nebel"],
                ["sparkle", "Sprudel"],
                ["vapor", "Dampf"],
              ] as const
            ).map(([v, label]) => (
              <button key={v} type="button" className={mode === v ? "is-on" : undefined} onClick={() => setMode(v)}>
                {label}
              </button>
            ))}
          </span>
          <span className="lab-switch caption" role="group" aria-label="Blöcke">
            {(
              [
                ["", "matt"],
                ["1", "Glas"],
                ["1.5", "1.5×"],
                ["2", "2×"],
              ] as const
            ).map(([v, label]) => (
              <button key={v} type="button" className={glass === v ? "is-on" : undefined} onClick={() => setGlass(v)}>
                {label}
              </button>
            ))}
          </span>
          <span className="lab-switch caption" role="group" aria-label="Papier">
            {(
              [
                ["", "Papier wie App (0.8 warm)"],
                ["cool", "kühl (alt)"],
                ["half", "½ warm"],
                ["warm", "warm"],
              ] as const
            ).map(([v, label]) => (
              <button key={v} type="button" className={paper === v ? "is-on" : undefined} onClick={() => setPaper(v)}>
                {label}
              </button>
            ))}
          </span>
          <span className="lab-switch caption" role="group" aria-label="Grün">
            {(
              [
                ["", "Grün wie App (geheilt II)"],
                ["old", "altes Grün"],
                ["pine", "Nadelwald"],
                ["deep", "Nadelwald ×2"],
                ["bottle", "Flaschengrün"],
                ["cobalt", "Kobalt"],
                ["healed", "Nadelwald geheilt"],
              ] as const
            ).map(([v, label]) => (
              <button key={v} type="button" className={pine === v ? "is-on" : undefined} onClick={() => setPine(v)}>
                {label}
              </button>
            ))}
          </span>
          <LangSwitch value={lang} onChange={(l) => setLocale(l)} />
        </span>
      </header>

      <nav className="lab-nav caption" aria-label="Schritte">
        {STEPS.map((s) => (
          <button key={s.key} type="button" className={s.key === step ? "is-on" : undefined} onClick={() => go(s.key)}>
            {s.label}
          </button>
        ))}
      </nav>

      <section ref={keep("0")} data-step="0" className="lab-sec lab-intro">
        <Intro lang={lang} />
      </section>

      <section ref={keep("1")} data-step="1" className="ct-stage lab-sec">
        <QueryField key={hints} lang={lang} hintFor={hints ? 2500 : 0} />
        <button type="button" className="im-textbtn control lab-replay" onClick={() => setHints((n) => n + 1)}>
          Hinweise abspielen
        </button>
      </section>

      <section ref={keep("1.5")} data-step="1.5" className="ct-stage lab-sec">
        <p className="ct-asked body">{QUESTION}</p>
        <BookletDrop lang={lang} />
      </section>

      <section ref={keep("2")} data-step="2" className="ct-stage lab-sec">
        <DateWheel lang={lang} today={TODAY} minYear={1920} maxYear={2026} initialYear={1958} />
      </section>

      <section ref={keep("3")} data-step="3" className="ct-stage lab-sec">
        <Thinking lang={lang} />
      </section>

      <section ref={keep("4")} data-step="4" className="ct-stage lab-sec">
        <Clarify
          lang={lang}
          history={[
            { question: t("question.autoimmune"), answer: t("answer.no") },
            { question: t("question.immunodeficiency"), answer: t("answer.no") },
          ]}
          question={t("question.dtp_basic_complete")}
          options={[
            { id: "yes", label: t("answer.yes") },
            { id: "no", label: t("answer.no") },
            { id: "skip", label: t("counter.dontKnow") },
          ]}
        />
      </section>

      <section ref={keep("5")} data-step="5" className="ct-stage lab-sec">
        <Thinking lang={lang} />
      </section>

      <section ref={keep("absorb")} data-step="absorb" className="lab-sec lab-absorb">
        <Absorb looks={["dtp", "influenza", "covid19", "pneumococcal", "zoster"].map((id) => cards.find((c) => c.id === id)?.syringe ?? {})} />
      </section>

      <section ref={keep("6")} data-step="6" className="lab-sec lab-answer">
        <div className="ct-col lab-col">
          {plan && <VisitPlan visits={plan} onGo={(v) => goToCard(document.querySelector(".lab-col"), v)} />}
          <Answer key={pine + mode} lang={lang} summary={summary(result, TODAY, 0, t, !!plan)} vaccines={cards} texture={mode === "vapor" ? "vapor" : "fog"} />
          <section className="ct-docs">
            <h2 className="ui-label">{t("counter.fromDocuments")}</h2>
            <p className="body ct-docs-text">
              Für eine 70-jährige Person ohne bisherige PCV-Impfdosis ist eine einmalige Dosis empfohlen. Die
              Covid-19-Impfung wird ab 65 Jahren jährlich im Herbst/Winter empfohlen. (Musterantwort im Lab.)
            </p>
          </section>
        </div>
        <aside className="ct-side lab-side">
          <section className="ct-memo" aria-label={t("counter.memo.title")}>
            <h2 className="vaccine-name ct-memo-h">{t("counter.memo.title")}</h2>
            {memoUrl && (
              <a className="ct-memo-qr" href={memoUrl} target="_blank" rel="noreferrer noopener">
                <QrCode text={memoUrl} size={168} label={t("counter.memo.qr")} />
              </a>
            )}
            <p className="caption ct-memo-note">{t("counter.memo.scan")}</p>
            <a className="im-tile control ct-memo-open" href={memoUrl} target="_blank" rel="noreferrer noopener">
              {t("counter.memo.open")}
            </a>
          </section>
          <button type="button" className="im-tile vaccine-name ct-ask">
            <span>{t("counter.ask")}</span>
            <svg className="ct-ask-arrow" width="22" height="10" viewBox="0 0 22 10" aria-hidden="true">
              <path d="M0 5h20M16 1l4 4-4 4" fill="none" stroke="currentColor" strokeWidth="1.2" />
            </svg>
          </button>
          <button type="button" className="im-tile vaccine-name ct-new">
            {t("counter.newPerson")}
          </button>
        </aside>
      </section>

      <section ref={keep("looks")} data-step="looks" className="ct-stage lab-sec lab-looks">
        {/* the three looks, taken from the cards above, so they follow present.ts */}
        {[
          { label: "Heute hier", id: "dtp" },
          { label: "Beim Arzt · später · Angaben fehlen", id: "pneumococcal" },
          { label: "Nichts zu geben", id: "rsv" },
        ].map((s) => ({ ...s, look: cards.find((c) => c.id === s.id)?.syringe ?? {} })).map((s) => (
          <figure key={s.label} className="lab-look">
            <Syringe key={pine + mode} texture={mode === "vapor" ? "vapor" : "fog"} {...s.look} height={260} width={68} seed={s.label.length} />
            <figcaption className="caption">{s.label}</figcaption>
          </figure>
        ))}
      </section>
    </div>
  );
}

/**
 * The intro as in the app: the splash, the padlock growing out of its caret, the padlock opening
 * into the syringe (any login: nothing is sent, the lab answers yes), then the field with both
 * hints played on their own for 2.5 s. "Intro noch einmal" starts over.
 */
function Intro({ lang }: { lang: Lang }) {
  const [run, setRun] = useState(0);
  const [phase, setPhase] = useState<"splash" | "in" | "field">("splash");
  const [caret, setCaret] = useState<CaretRect | null>(null);
  const [busy, setBusy] = useState(false);
  const replay = () => {
    setPhase("splash");
    setCaret(null);
    setBusy(false);
    setRun((n) => n + 1);
  };
  return (
    <>
      <div key={run} className="lab-intro-in">
        {phase === "splash" && (
          <Splash
            lang={lang}
            contained
            onDone={(c) => {
              setCaret(c);
              setPhase("in");
            }}
          />
        )}
        {phase === "in" && (
          <div className="ct-stage lab-intro-stage">
            <SignIn
              lang={lang}
              from={caret}
              busy={busy}
              autoFocus={false}
              onSubmit={() => {
                setBusy(true);
                window.setTimeout(() => setBusy(false), 700);
              }}
              onUnlocked={() => {
                setCaret(null);
                setPhase("field");
              }}
            />
            <p className="caption lab-note">Lab: beliebige Angaben, es wird nichts gesendet.</p>
          </div>
        )}
        {phase === "field" && (
          <div className="ct-stage lab-intro-stage">
            <QueryField lang={lang} from={caret} hintFor={2500} />
          </div>
        )}
      </div>
      <button type="button" className="im-textbtn control lab-replay lab-intro-replay" onClick={replay}>
        Intro noch einmal
      </button>
    </>
  );
}

/**
 * The vapour drawn into the syringes: 5 s of the densest vapour, then every grain point leaves on its
 * own, swirls and comes down into a needle, fading before the tip (Texture absorb with vapor). Starts
 * when the slide is in view; "Noch einmal" replays it.
 */
function Absorb({ looks }: { looks: SyringeLook[] }) {
  const box = useRef<HTMLDivElement | null>(null);
  const [run, setRun] = useState(0);
  useEffect(() => {
    const el = box.current;
    if (!el) return undefined;
    const io = new IntersectionObserver(
      ([e]) => {
        if (e.intersectionRatio > 0.6) setRun((n) => (n === 0 ? 1 : n));
      },
      { threshold: [0.6] },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return (
    <div ref={box} className="lab-absorb-in">
      {run > 0 && <AbsorbRun key={run} looks={looks} />}
      <button type="button" className="im-textbtn control lab-replay lab-intro-replay" onClick={() => setRun((n) => n + 1)}>
        Noch einmal
      </button>
    </div>
  );
}

/** One run: the densest vapour for 5 s, then the drawing in. A new key starts a new run. */
function AbsorbRun({ looks }: { looks: SyringeLook[] }) {
  const [drawing, setDrawing] = useState(false);
  useEffect(() => {
    const tm = window.setTimeout(() => setDrawing(true), 5000);
    return () => window.clearTimeout(tm);
  }, []);
  return (
    <div className="lab-absorb-in">
      <Texture variant="fog" density={0.92} reach={0.45} dust={1} vapor absorb={drawing} />
      <div className="lab-absorb-row">
        {looks.map((look, i) => (
          <Syringe key={`${i}-${drawing}`} {...look} texture="vapor" absorb={drawing} play={drawing} height={220} width={56} seed={i + 3} />
        ))}
      </div>
    </div>
  );
}
