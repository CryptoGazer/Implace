"use client";

import { useTranslations } from "next-intl";
import { useRef, useState } from "react";

import {
  Answer,
  BookletDrop,
  Clarify,
  DateWheel,
  LangSwitch,
  QueryField,
  Splash,
  Texture,
  TEXTURE_STEPS,
  Thinking,
  type BirthDate,
  type Lang,
} from "@/components/implace/implace";
import { useLocaleSwitch } from "@/components/locale-provider";
import {
  ApiError,
  decide,
  demoBooklet,
  extractBooklet,
  parse,
  reference,
  today,
  type AskRequest,
  type AskResult,
  type ExtractResult,
  type ParseResult,
} from "@/lib/api";

import { CantonSwitch } from "./canton-switch";
import { useDictation } from "./dictation";
import { needsCheck, recordLabel, source, summary, swissDate, vaccineCard, warningText } from "./present";

/**
 * The counter, step by step (design system Implace, docs/design/implace/README.md):
 * 0 name · 1 question · 1.5 booklet · 2 birth date · 3 thinking · 4 follow-up questions ·
 * 5 thinking · 6 answer. Each request starts with its step, so the transitions cover the
 * waiting: the question is parsed while the pharmacist drops the booklet.
 * Nothing about the person is stored: no localStorage, cookies or URL; a reload forgets all.
 */
type Step = "0" | "1" | "1.5" | "2" | "3" | "4" | "5" | "6";
type Problem = {
  kind: "model" | "offline" | "readerOff" | "tooLarge" | "failed";
  status?: number;
  retry: () => void;
};
type Turn = { question: string; answer: string };

const DEFAULT_CANTON = process.env.NEXT_PUBLIC_PHARMACY_CANTON ?? "ZH";
// The design offers two textures; the product uses one (README: "Texture").
const TEXTURE = "fog" as const;
// The name is typed once per page load; kept in memory only (design: no storage).
let splashShown = false;

export function Counter() {
  const t = useTranslations();
  const { locale, setLocale } = useLocaleSwitch();
  const lang = locale as Lang;
  const asOf = today();

  const [step, setStep] = useState<Step>(splashShown ? "1" : "0");
  const [canton, setCanton] = useState(DEFAULT_CANTON);
  const [text, setText] = useState("");
  const [question, setQuestion] = useState("");
  const [parsed, setParsed] = useState<ParseResult | null>(null);
  const [booklet, setBooklet] = useState<ExtractResult | null>(null);
  const [reading, setReading] = useState(false);
  const [birth, setBirth] = useState<string | null>(null);
  const [target, setTarget] = useState<{ year: number; month: number; day: number } | null>(null);
  const [facts, setFacts] = useState<Record<string, boolean>>({});
  const [skipped, setSkipped] = useState<string[]>([]);
  const [history, setHistory] = useState<Turn[]>([]);
  const [decision, setDecision] = useState<AskResult | null>(null);
  const [docs, setDocs] = useState<AskResult | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [absorb, setAbsorb] = useState(0);
  const [showRecords, setShowRecords] = useState(false);

  // Late answers of an earlier person or question are dropped: every reset starts a new session.
  const session = useRef(0);
  const parsing = useRef<Promise<ParseResult> | null>(null);
  const documents = useRef<Promise<AskResult> | null>(null);

  const dictation = useDictation(lang, setText);
  const records = booklet?.entries ?? [];

  const fail = (e: unknown, retry: () => void) => {
    if (!(e instanceof ApiError)) return setProblem({ kind: "offline", retry });
    if (e.status === 503) {
      const model = e.message.includes("Language model");
      return setProblem({ kind: model ? "model" : "readerOff", retry });
    }
    if (e.status === 413) return setProblem({ kind: "tooLarge", retry });
    setProblem({ kind: "failed", status: e.status, retry });
  };

  const request = (
    p: ParseResult,
    q: string,
    born: string | null,
    given: Record<string, boolean>,
  ): AskRequest => ({
    question: q,
    lang,
    parsed: p.parsed,
    profile: born ? { birth_date: born, conditions: [] } : null,
    records,
    pharmacy_canton: canton,
    as_of: asOf,
    facts: given,
  });

  /** The parse needs only the question; the context comes with /api/decide. */
  const question0 = (q: string): AskRequest => ({ question: q, lang, records: [], facts: {} });

  const open = (result: AskResult | null, skip: string[]) =>
    (result?.assessment?.questions ?? []).filter((q) => !skip.includes(q.fact));

  /** Step 5 → 6: wait for the documents' answer if one was asked for, then let the fog in. */
  const finish = async (s: number) => {
    setStep("5");
    try {
      const found = documents.current ? await documents.current : null;
      if (s !== session.current) return;
      setDocs(found);
      setStep("6");
      setAbsorb((k) => k + 1);
    } catch (e) {
      if (s !== session.current) return;
      fail(e, () => {
        setProblem(null);
        documents.current = null;
        void finish(s);
      });
    }
  };

  /** Steps 3 → 4/5: the plan from the parse decides what runs; the engine answers at once. */
  const run = async (q: string, born: string | null, given: Record<string, boolean>, skip: string[]) => {
    const s = session.current;
    setStep("3");
    setProblem(null);
    try {
      const p = await parsing.current!;
      if (s !== session.current) return;
      setParsed(p);
      if (p.plan === "unknown") return void finish(s);
      const req = request(p, q, born, given);
      if (p.plan !== "rules" && !documents.current) {
        documents.current = reference(req).then((r) => r.data);
        documents.current.catch(() => undefined); // reported when awaited in finish()
      }
      if (p.plan === "rag") return void finish(s);
      const { data } = await decide(req);
      if (s !== session.current) return;
      if (data.missing.includes("age")) return setStep("2");
      setDecision(data);
      if (open(data, skip).length > 0) setStep("4");
      else void finish(s);
    } catch (e) {
      if (s !== session.current) return;
      fail(e, () => {
        parsing.current = parsing.current ?? parse(question0(q)).then((r) => r.data);
        void run(q, born, given, skip);
      });
    }
  };

  const reset = () => {
    session.current += 1;
    parsing.current = null;
    documents.current = null;
    setQuestion("");
    setText("");
    setParsed(null);
    setBooklet(null);
    setReading(false);
    setBirth(null);
    setTarget(null);
    setFacts({});
    setSkipped([]);
    setHistory([]);
    setDecision(null);
    setDocs(null);
    setProblem(null);
    setShowRecords(false);
    setStep("1");
  };

  /** Step 1: the parse starts now and runs while the pharmacist drops the booklet. */
  const submit = (q: string) => {
    dictation.stop();
    const s = session.current;
    setQuestion(q);
    setText("");
    setParsed(null);
    setDecision(null);
    setDocs(null);
    setHistory([]);
    setSkipped([]);
    setProblem(null);
    documents.current = null;
    parsing.current = parse(question0(q)).then((r) => r.data);
    parsing.current.catch(() => undefined); // reported when awaited in run()
    // The same person, a further question: booklet and birth date are already known.
    if (birth) return void run(q, birth, facts, []);
    if (s === session.current) setStep("1.5");
  };

  /** After the booklet (or its skip): the birth date from the booklet, the question or the wheel. */
  const afterBooklet = async (read: ExtractResult | null) => {
    const s = session.current;
    if (read?.birth_date) {
      const [year, month, day] = read.birth_date.split("-").map(Number);
      setTarget({ year, month, day });
      return setStep("2"); // the wheel spins to it by itself and calls onBirth
    }
    setStep("3");
    try {
      const p = await parsing.current!;
      if (s !== session.current) return;
      setParsed(p);
      // An age in the question ("Patientin 55") is enough; a reference question needs none.
      const needsAge = (p.plan === "rules" || p.plan === "rules+rag") && p.parsed.age == null;
      if (needsAge) setStep("2");
      else void run(question, null, facts, []);
    } catch (e) {
      if (s !== session.current) return;
      fail(e, () => {
        parsing.current = parse(question0(question)).then((r) => r.data);
        void afterBooklet(read);
      });
    }
  };

  const takeBooklet = (read: ExtractResult) => {
    setBooklet(read);
    if (read.entries.length === 0) return; // stay on the drop zone: another photo, or skip
    void afterBooklet(read);
  };

  const readPhotos = async (files: File[]) => {
    const s = session.current;
    setReading(true);
    setProblem(null);
    try {
      const { data } = await extractBooklet(files);
      if (s === session.current) takeBooklet(data);
    } catch (e) {
      if (s === session.current) fail(e, () => void readPhotos(files));
    } finally {
      if (s === session.current) setReading(false);
    }
  };

  const loadDemo = async () => {
    const s = session.current;
    setProblem(null);
    try {
      const { data } = await demoBooklet();
      if (s === session.current) takeBooklet(data);
    } catch (e) {
      if (s === session.current) fail(e, () => void loadDemo());
    }
  };

  const onBirth = (date: BirthDate) => {
    if (step !== "2") return;
    setBirth(date.iso);
    // Let the chosen day be seen before the next step.
    window.setTimeout(() => void run(question, date.iso, facts, skipped), target ? 700 : 350);
  };

  const current = step === "4" ? open(decision, skipped)[0] : undefined;

  const onAnswer = async (id: string) => {
    if (!current || !parsed) return;
    const s = session.current;
    const label = id === "yes" ? t("answer.yes") : id === "no" ? t("answer.no") : t("counter.dontKnow");
    const asked = t.has(`question.${current.fact}`) ? t(`question.${current.fact}`) : current.fact;
    const given = id === "skip" ? facts : { ...facts, [current.fact]: id === "yes" };
    const skip = id === "skip" ? [...skipped, current.fact] : skipped;
    setHistory((h) => [...h, { question: asked, answer: label }]);
    setFacts(given);
    setSkipped(skip);
    try {
      const { data } = await decide(request(parsed, question, birth, given));
      if (s !== session.current) return;
      setDecision(data);
      if (open(data, skip).length === 0) void finish(s);
    } catch (e) {
      if (s === session.current) fail(e, () => void onAnswer(id));
    }
  };

  const conditions = current?.conditions ?? [];
  const conditionSource =
    current?.citation && decision?.assessment ? decision.assessment.citations[current.citation] : undefined;

  const result = decision?.assessment ?? null;
  const p = parsed?.parsed;
  const others = p?.other_vaccines ?? [];
  const warnings = booklet?.warnings ?? [];
  const density = TEXTURE_STEPS[step];

  return (
    <div className="ct-root" lang={lang}>
      <Texture variant={TEXTURE} density={density} absorb={step === "6" ? absorb : undefined} />

      <header className="ct-top">
        <span>
          {step !== "0" && step !== "1" && (
            <button type="button" className="im-textbtn control" onClick={reset}>
              {t("counter.newPerson")}
            </button>
          )}
        </span>
        <span className="ct-top-right">
          <CantonSwitch value={canton} onChange={setCanton} />
          <LangSwitch value={lang} onChange={(l) => setLocale(l)} />
        </span>
      </header>

      {step === "0" && (
        <Splash
          lang={lang}
          onDone={() => {
            splashShown = true;
            setStep("1");
          }}
        />
      )}

      {step === "1" && (
        <main className="ct-stage" key="s1">
          <QueryField
            lang={lang}
            value={text}
            onChange={setText}
            onSubmit={submit}
            listening={dictation.listening}
            onMic={dictation.supported ? (on) => (on ? dictation.start() : dictation.stop()) : undefined}
            autoFocus
          />
        </main>
      )}

      {step === "1.5" && (
        <main className="ct-stage" key="s15">
          <p className="ct-asked body">{question}</p>
          <BookletDrop lang={lang} onFiles={(files) => void readPhotos(files)} onSkip={() => void afterBooklet(null)} reading={reading} />
          {booklet && booklet.entries.length === 0 && <Notes lines={warnings.map((w) => warningText(w, t))} />}
          {!reading && (
            <p className="ct-demo body-sm">
              <button type="button" className="im-textbtn" onClick={() => void loadDemo()}>
                {t("counter.demo")}
              </button>
            </p>
          )}
        </main>
      )}

      {step === "2" && (
        <main className="ct-stage" key="s2">
          <DateWheel lang={lang} today={asOf} target={target} onChange={onBirth} autoFocus />
        </main>
      )}

      {(step === "3" || step === "5") && (
        <main className="ct-stage" key={`s${step}`}>
          {!problem && <Thinking lang={lang} />}
        </main>
      )}

      {step === "4" && (
        <main className="ct-stage" key="s4">
          <Clarify
            lang={lang}
            history={history}
            question={current ? (t.has(`question.${current.fact}`) ? t(`question.${current.fact}`) : current.fact) : null}
            options={[
              { id: "yes", label: t("answer.yes") },
              { id: "no", label: t("answer.no") },
              { id: "skip", label: t("counter.dontKnow") },
            ]}
            extra={
              conditions.length > 0 ? (
                <div className="ct-conditions">
                  <p className="caption">{t("overview.conditions")}</p>
                  <ul lang="de" className="body-sm">
                    {conditions.map((c) => (
                      <li key={c}>{c}</li>
                    ))}
                  </ul>
                  {conditionSource && (
                    <p className="caption">
                      {source(conditionSource).document} · {t("details.page", { page: conditionSource.page ?? "" })}
                    </p>
                  )}
                </div>
              ) : undefined
            }
            onAnswer={(id) => void onAnswer(id)}
          />
        </main>
      )}

      {step === "6" && (
        <main className="ct-stage is-top" key="s6">
          {p?.intent === "out_of_scope" && <p className="lead">{t("assistant.outOfScope")}</p>}
          {others.length > 0 && <p className="lead">{t("assistant.notInSources", { list: others.join(", ") })}</p>}
          {((parsed?.plan === "unknown" && p?.intent !== "out_of_scope" && others.length === 0) ||
            (parsed?.plan === "rag" && !docs?.answer)) && <p className="lead">{t("assistant.dontKnow")}</p>}

          {result && (
            <Answer
              lang={lang}
              summary={summary(result, asOf, skipped.length, t)}
              vaccines={result.vaccines.map((v) => vaccineCard(v, result.citations, asOf, t))}
              afterScan={records.length > 0 && (p?.vaccines ?? []).length === 0}
              texture={TEXTURE}
              absorb
            />
          )}

          {docs?.answer && (
            <section className="ct-docs">
              <h2 className="ui-label">{t("counter.fromDocuments")}</h2>
              <p className="body ct-docs-text">{docs.answer}</p>
              {(docs.citations ?? []).map((c) => {
                const src = source(c);
                return (
                  <figure key={c.id} className="im-source">
                    <blockquote className="quote" lang="de">
                      „{src.quote}“
                    </blockquote>
                    <figcaption className="caption">
                      {[src.document, src.version, src.date, c.page != null && t("details.page", { page: c.page })]
                        .filter(Boolean)
                        .join(" · ")}
                      {src.url && (
                        <>
                          {" · "}
                          <a className="im-link" href={src.url} target="_blank" rel="noreferrer noopener">
                            {t("details.open")}
                          </a>
                        </>
                      )}
                    </figcaption>
                  </figure>
                );
              })}
            </section>
          )}

          {records.length > 0 && (
            <section className="ct-records">
              <button type="button" className="im-textbtn control" aria-expanded={showRecords} onClick={() => setShowRecords(!showRecords)}>
                {t("counter.records", { count: records.length })}
              </button>
              {showRecords && (
                <ul className="body-sm">
                  {records.map((r) => (
                    <li key={r.id}>
                      <span className="ct-rec-date">{r.date ? swissDate(r.date) : (r.date_raw ?? "—")}</span>
                      <span>{recordLabel(r, t)}</span>
                      {needsCheck(r) && <span className="ct-check">{t("assistant.check")}</span>}
                    </li>
                  ))}
                </ul>
              )}
              {warnings.length > 0 && <Notes lines={warnings.map((w) => warningText(w, t))} />}
            </section>
          )}

          <p className="caption ct-meta">
            {t("assistant.asOf", { date: swissDate(asOf) })}
            {(result?.snapshot_id ?? docs?.snapshot_id) && (
              <> · {t("app.snapshot", { id: result?.snapshot_id ?? docs?.snapshot_id ?? "" })}</>
            )}
          </p>

          <div className="ct-next">
            <QueryField
              lang={lang}
              value={text}
              onChange={setText}
              onSubmit={submit}
              listening={dictation.listening}
              onMic={dictation.supported ? (on) => (on ? dictation.start() : dictation.stop()) : undefined}
              placeholder={t("counter.nextQuestion")}
            />
          </div>
        </main>
      )}

      {problem && (
        <p className="ct-problem body" role="alert">
          {problem.kind === "failed"
            ? t("assistant.failed", { status: problem.status ?? 0 })
            : t(`counter.problem.${problem.kind}`)}{" "}
          <button type="button" className="im-textbtn control" onClick={problem.retry}>
            {t("form.retry")}
          </button>
          {problem.kind === "readerOff" && step === "1.5" && (
            <>
              {" · "}
              <button type="button" className="im-textbtn control" onClick={() => void loadDemo()}>
                {t("counter.demo")}
              </button>
            </>
          )}
        </p>
      )}
    </div>
  );
}

/** Reading notes, one line each (until the design's BookletNotice arrives). */
function Notes({ lines }: { lines: string[] }) {
  if (!lines.length) return null;
  return (
    <ul className="ct-notes body-sm" aria-live="polite">
      {lines.map((l) => (
        <li key={l}>{l}</li>
      ))}
    </ul>
  );
}
