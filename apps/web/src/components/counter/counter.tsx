"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import {
  Answer,
  VisitPlan,
  goToCard,
  BookletDrop,
  BookletNotice,
  BookletText,
  Clarify,
  DateWheel,
  EntryCheck,
  LangSwitch,
  QueryField,
  readWarnings,
  SignIn,
  Splash,
  Texture,
  TEXTURE_BIG,
  TEXTURE_DUST,
  TEXTURE_REACH,
  TEXTURE_STEPS,
  Thinking,
  type BirthDate,
  type CaretRect,
  type Lang,
} from "@/components/implace/implace";
import { useLocaleSwitch } from "@/components/locale-provider";
import {
  ApiError,
  authLogin,
  authLogout,
  authMe,
  bookletText,
  decide,
  extractBooklet,
  parse,
  reference,
  today,
  type AskRequest,
  type AskResult,
  type ExtractResult,
  type ParseResult,
  type VaccinationRecord,
} from "@/lib/api";

import { CantonSwitch } from "./canton-switch";
import {
  type Known,
  NOBODY,
  type Sex,
  agesDiffer,
  asSex,
  carry,
  doseConflicts,
  keepTold,
  remember,
  sexNow,
  type DoseConflict,
  withBooklet,
} from "./carry";
import { useDictation } from "./dictation";
import { latestAnswer } from "./docs-latest";
import { IDLE_MS, useIdleReset } from "./idle";
import {
  INFORMATIVE,
  ageOn,
  doubt,
  needsCheck,
  needsConfirm,
  noticeCodes,
  recordDate,
  recordLabel,
  source,
  summary,
  memoData,
  visitPlan,
  swissDate,
  vaccineCard,
  warningText,
} from "./present";
import { encodeMemo } from "@/components/memo/memo";
import { QrCode } from "@/components/memo/qr-code";

/**
 * The counter, step by step (design system Implace, docs/design/implace/README.md):
 * 0 name · 1 question · 1.5 booklet · 2 birth date · 3 thinking · 4 follow-up questions ·
 * 5 thinking · 6 answer. Each request starts with its step, so the transitions cover the
 * waiting: the question is parsed while the pharmacist drops the booklet.
 * Nothing about the person is stored: no localStorage, cookies or URL; a reload forgets all.
 */
// "in": sign-in (only when the server has it on: AUTH_USERS), between the splash and step 1.
// "c": the booklet and the question disagree (age, sex, a dose); the pharmacist chooses.
type Step = "0" | "in" | "1" | "1.5" | "2" | "3" | "c" | "4" | "5" | "6";
type SignInError = "failed" | "tooMany" | "expired";
type Problem = {
  kind: "model" | "offline" | "readerOff" | "tooLarge" | "failed";
  status?: number;
  retry: () => void;
};
type Turn = { question: string; answer: string };
type Choice = { text: string; options: { label: string; pick: () => void }[] };

const DEFAULT_CANTON = process.env.NEXT_PUBLIC_PHARMACY_CANTON ?? "ZH";
// The design offers two textures; the product uses one (README: "Texture").
const TEXTURE = "fog" as const;
/** The send syringe's press pulse (design Implace_05 "Нажатие"), before the booklet zone enters. */
const PULSE_MS = 950;
// The name is typed once per page load; kept in memory only (design: no storage).
let splashShown = false;

export function Counter() {
  const t = useTranslations();
  const { locale, setLocale } = useLocaleSwitch();
  const lang = locale as Lang;
  const asOf = today();

  const [step, setStep] = useState<Step>(splashShown ? "1" : "0");
  // Step 6: the further question opens in its own window over the answer (Timur, 06.12).
  const [askOpen, setAskOpen] = useState(false);
  const [canton, setCanton] = useState(DEFAULT_CANTON);
  const [text, setText] = useState("");
  // The send syringe's press pulse plays out before the field turns into the booklet zone, which
  // then enters from it (design Implace_05 "Нажатие" / "Переход").
  const [dropEnter, setDropEnter] = useState(false);
  const leaving = useRef(false);
  const [question, setQuestion] = useState("");
  const [parsed, setParsed] = useState<ParseResult | null>(null);
  const [booklet, setBooklet] = useState<ExtractResult | null>(null);
  const [reading, setReading] = useState(false);
  const [birth, setBirth] = useState<string | null>(null);
  const [target, setTarget] = useState<{ year: number; month: number; day: number } | null>(null);
  const [facts, setFacts] = useState<Record<string, boolean | null>>({});
  const [skipped, setSkipped] = useState<string[]>([]);
  const [history, setHistory] = useState<Turn[]>([]);
  const [decision, setDecision] = useState<AskResult | null>(null);
  const [docs, setDocs] = useState<AskResult | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [absorb, setAbsorb] = useState(0);
  const [showRecords, setShowRecords] = useState(false);
  // Step 1.5 when the booklet was not (fully) read: the design's BookletNotice, then BookletText.
  const [notice, setNotice] = useState<string[] | null>(null);
  const [typingOpen, setTypingOpen] = useState(false);
  // Uncertain booklet entries are confirmed one by one before they reach the engine (GSK:
  // "confirms one unclear entry"); a correction is typed into BookletText.
  const [confirming, setConfirming] = useState(false);
  const [checkHistory, setCheckHistory] = useState<Turn[]>([]);
  const [checkTotal, setCheckTotal] = useState(0);
  // Sign-in; the splash's caret grows into the first field.
  const [signBusy, setSignBusy] = useState(false);
  const [signError, setSignError] = useState<SignInError | null>(null);
  const [retryAfter, setRetryAfter] = useState<number | undefined>(undefined);
  const [caret, setCaret] = useState<CaretRect | null>(null);
  // Signed in on a server with sign-in on: only then is there an "Abmelden".
  // Right after sign-in or the splash, the syringe and the microphone show their hints for 2.5 s.
  const [introHint, setIntroHint] = useState(false);
  const [signedIn, setSignedIn] = useState(false);
  // The step a lapsed session interrupted: after signing in again the pharmacist is back there.
  const resume = useRef<Step>("1");
  const [typing, setTyping] = useState(false);
  const [typeError, setTypeError] = useState<string | null>(null);
  // A birth date read from the booklet waits for the pharmacist's confirmation.
  const [pendingBirth, setPendingBirth] = useState<BirthDate | null>(null);
  // The wheel's step, for the visible "Jahr ändern / Monat ändern" buttons under it.
  const [wheelPhase, setWheelPhase] = useState<"year" | "month" | "day">("year");
  const [wheelBack, setWheelBack] = useState<{ to: "year" | "month"; key: number } | null>(null);
  const [photoCount, setPhotoCount] = useState(0);
  // The person was cleared after IDLE_MS without input: step 1 says so, until the next question.
  const [idleCleared, setIdleCleared] = useState(false);

  // The same person: once the booklet step is done (read, typed or skipped), a further question
  // goes straight to the answer, with the age the first question gave if no birth date was set.
  const bookletDone = useRef(false);
  const knownAge = useRef<number | null>(null);
  // The sex and the canton of residence earlier questions stated (CTX-1), for the same gaps.
  const known = useRef<Known>(NOBODY);
  // Doses earlier questions named ("letzte dT am 18.10.2021"), as the answers read them (CTX-2).
  const told = useRef<VaccinationRecord[]>([]);
  // Disagreements between the booklet and the questions the pharmacist already decided, so a
  // re-run or a further question with the same one does not ask again: "age:<born>:<asked>".
  const settled = useRef<Set<string>>(new Set());
  const sexChosen = useRef<Sex | null>(null);
  // Booklet entries set aside because the pharmacist took the question's date instead (task 4).
  const setAside = useRef<Set<string>>(new Set());
  // Questions whose doses the screen already holds in `told`: not read again by the server.
  const dosesRead = useRef<Set<string>>(new Set());
  const [choice, setChoice] = useState<Choice | null>(null);

  // Late answers of an earlier person or question are dropped: every reset starts a new session,
  // and every request and timer carries the session it was started in.
  const session = useRef(0);
  const parsing = useRef<Promise<ParseResult> | null>(null);
  const documents = useRef<Promise<AskResult> | null>(null);
  // The documents' request, so that a retry after a failure asks again instead of skipping it.
  const documentsRequest = useRef<AskRequest | null>(null);
  const birthTimer = useRef<number | undefined>(undefined);
  // The photos of this booklet, in upload order, so one of them can be retaken (in memory only).
  const photos = useRef<File[]>([]);
  const retakeAt = useRef(0);
  const retakeInput = useRef<HTMLInputElement>(null);

  const dictation = useDictation(lang, setText);
  const records = booklet?.entries ?? [];
  // What the requests send: set together with the state, so a request made in the same handler
  // (right after the booklet, after "Unleserlich") sends these entries, not the screen's last render.
  const bookletNow = useRef<ExtractResult | null>(null);
  const keepBooklet = (b: ExtractResult | null) => {
    bookletNow.current = b;
    setBooklet(b);
  };

  const fail = (e: unknown, retry: () => void) => {
    if (e instanceof ApiError && e.status === 401) {
      // The session lapsed (12 h) or was revoked: sign in again, then retry from here.
      resume.current = step === "in" ? "1" : step;
      setSignError("expired");
      setStep("in");
      return setProblem({ kind: "failed", status: 401, retry });
    }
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
    given: Record<string, boolean | null>,
  ): AskRequest => {
    // The canton of residence: the question's, an earlier question's, else the booklet address's.
    const context = withBooklet(known.current, bookletNow.current?.residence_canton);
    const carried = carry({ ...p.parsed, age: p.parsed.age ?? knownAge.current }, context);
    // The booklet's sex and the questions': agreed, or as the pharmacist chose (bug 18).
    const sex = sexNow(asSex(bookletNow.current?.sex), asSex(carried.sex), sexChosen.current).sex;
    const entries = (bookletNow.current?.entries ?? []).filter((r) => !setAside.current.has(r.id));
    return {
      question: q,
      lang,
      parsed: { ...carried, sex },
      profile: born ? { birth_date: born, conditions: [], sex } : null,
      records: [...entries, ...told.current],
      pharmacy_canton: canton,
      as_of: asOf,
      facts: given,
      question_doses_given: dosesRead.current.has(q),
    };
  };

  /**
   * The documents' answer reads the question's text. When the pharmacist chose the booklet's birth
   * date over an age in the question, the text says so, else the answer is built on the wrong age.
   */
  const withConfirmedAge = (req: AskRequest, p: ParseResult, born: string | null): AskRequest => {
    const asked = p.parsed.age;
    if (!born || asked == null) return req;
    const age = ageOn(born, asOf);
    if (Math.abs(age - asked) <= 1) return req;
    const note = ` (${t("counter.ageContext", { age })})`;
    return {
      ...req,
      question: req.question + note,
      // From req.parsed: the sex and canton carried from earlier questions stay (CTX-1, bug 18).
      parsed: { ...p.parsed, ...req.parsed, age, q_de: `${p.parsed.q_de} (Alter laut Impfausweis: ${age} Jahre)` },
    };
  };

  /** The parse needs only the question; the context comes with /api/decide. */
  const question0 = (q: string): AskRequest => ({
    question: q,
    lang,
    records: [],
    facts: {},
    question_doses_given: false,
  });

  const open = (result: AskResult | null, skip: string[]) =>
    (result?.assessment?.questions ?? []).filter((q) => !skip.includes(q.fact));

  /** Asks the documents; the request is kept, so a retry ("Erneut versuchen") repeats the latest. */
  const askDocuments = (req: AskRequest) => {
    documentsRequest.current = req;
    documents.current = reference(req).then((r) => r.data);
    documents.current.catch(() => undefined); // reported when awaited in finish()
  };

  /** Step 5 → 6: wait for the documents' answer if one was asked for, then let the fog in. */
  const finish = async (s: number) => {
    setStep("5");
    try {
      // The latest request's answer: one asked again after the follow-up answers replaces the
      // first, whose answer (or failure) is dropped even if it arrives later.
      const found = await latestAnswer(() => documents.current);
      if (s !== session.current) return;
      setDocs(found);
      setStep("6");
      setAbsorb((k) => k + 1);
    } catch (e) {
      if (s !== session.current) return;
      fail(e, () => {
        setProblem(null);
        // Ask the documents again, with the latest request (after the follow-up answers, the one
        // with them): a null here would show the answer without them.
        const again = documentsRequest.current;
        if (again) askDocuments(again);
        else documents.current = null;
        void finish(s);
      });
    }
  };

  /**
   * The booklet and this question disagree on something the pharmacist has not decided yet:
   * the choice to show, else null. Task 2: a further question's age more than a year off the
   * booklet's birth date (the first question's is decided on the wheel). Bug 18: the booklet's
   * sex against the question's. Each pick is remembered and the question runs again.
   */
  const disagreement = (
    p: ParseResult,
    q: string,
    born: string | null,
    given: Record<string, boolean | null>,
    skip: string[],
    s: number,
  ): Choice | null => {
    const asked = p.parsed.age;
    if (born && target && asked != null) {
      const age = ageOn(born, asOf);
      const key = `age:${born}:${asked}`;
      if (agesDiffer(age, asked) && !settled.current.has(key)) {
        return {
          text: t("counter.ageConflict", { date: swissDate(born), age, asked }),
          options: [
            {
              label: t("counter.useBooklet", { date: swissDate(born) }),
              pick: () => {
                settled.current.add(key);
                void run(q, born, given, skip, s);
              },
            },
            {
              label: t("counter.useQuestion", { asked }),
              pick: () => {
                // As on the wheel: no birth date, the engine uses the question's age from now on.
                settled.current.add(key);
                knownAge.current = asked;
                setBirth(null);
                void run(q, null, given, skip, s);
              },
            },
          ],
        };
      }
    }
    const fromBooklet = asSex(bookletNow.current?.sex);
    const fromQuestion = asSex(carry(p.parsed, known.current).sex);
    if (fromBooklet && fromQuestion && sexNow(fromBooklet, fromQuestion, sexChosen.current).ask) {
      const word = (x: Sex) => t(`counter.sex.${x}`);
      const pick = (x: Sex) => () => {
        sexChosen.current = x;
        void run(q, born, given, skip, s);
      };
      return {
        text: t("counter.sexConflict", { booklet: word(fromBooklet), asked: word(fromQuestion) }),
        options: [
          { label: t("counter.useBookletSex", { sex: word(fromBooklet) }), pick: pick(fromBooklet) },
          { label: t("counter.useQuestionSex", { sex: word(fromQuestion) }), pick: pick(fromQuestion) },
        ],
      };
    }
    return null;
  };

  /**
   * Task 4: a dose the question named against the booklet's (or an earlier question's) dose of
   * the same vaccine on another date. One choice per dose; then the question runs again with the
   * doses as chosen and is not read for doses again.
   */
  const doseChoice = (list: DoseConflict[], i: number, done: () => void): Choice => {
    const { told: dose, record } = list[i];
    const next = () => (i + 1 < list.length ? setChoice(doseChoice(list, i + 1, done)) : done());
    const earlier = record.id.startsWith("told-");
    const values = { vaccine: recordLabel(dose, t), booklet: recordDate(record), asked: recordDate(dose) };
    return {
      text: t(earlier ? "counter.doseConflictEarlier" : "counter.doseConflict", values),
      options: [
        {
          label: t(earlier ? "counter.useEarlierDose" : "counter.useBookletDose", { date: recordDate(record) }),
          pick: () => {
            told.current = told.current.filter((r) => r.id !== dose.id);
            next();
          },
        },
        {
          label: t("counter.useQuestionDose", { date: recordDate(dose) }),
          pick: () => {
            if (earlier) told.current = told.current.filter((r) => r.id !== record.id);
            else setAside.current.add(record.id);
            next();
          },
        },
        { label: t("counter.useBothDoses"), pick: next },
      ],
    };
  };

  /** Steps 3 → 4/5: the plan from the parse decides what runs; the engine answers at once. */
  const run = async (
    q: string,
    born: string | null,
    given: Record<string, boolean | null>,
    skip: string[],
    s: number = session.current,
  ) => {
    if (s !== session.current) return; // started for a person who has been reset since
    setStep("3");
    setProblem(null);
    try {
      const p = await parsing.current!.catch((e: unknown) => {
        parsing.current = null; // the retry parses again instead of awaiting the same failure
        throw e;
      });
      if (s !== session.current) return;
      setParsed(p);
      if (p.parsed.age != null) knownAge.current = p.parsed.age;
      known.current = remember(known.current, p.parsed);
      if (p.plan === "unknown") return void finish(s);
      const read = bookletNow.current;
      if (read && born) {
        const entries = read.entries.map((entry) => {
          if (!entry.date) return entry;
          const length = entry.date_precision === "year" ? 4 : entry.date_precision === "month" ? 7 : 10;
          if (entry.date.slice(0, length) >= born.slice(0, length)) return entry;
          return { ...entry, flags: [...new Set([...(entry.flags ?? []), "before_birth"])] };
        });
        if (entries.some(needsConfirm)) {
          setStep("1.5");
          setConfirming(true);
          setCheckTotal(entries.filter(needsConfirm).length);
          keepBooklet({ ...read, entries });
          return;
        }
      }
      if (p.plan !== "rag") {
        const ask = disagreement(p, q, born, given, skip, s);
        if (ask) {
          setChoice(ask);
          return setStep("c");
        }
      }
      const currentFacts = { ...given, ...p.parsed.fact_updates };
      setFacts(currentFacts);
      const req = request(p, q, born, currentFacts);
      if (p.plan !== "rules" && !documents.current) askDocuments(withConfirmedAge(req, p, born));
      if (p.plan === "rag") return void finish(s);
      const { data } = await decide(req);
      if (s !== session.current) return;
      const before = told.current.length;
      told.current = keepTold(told.current, data.told ?? []);
      dosesRead.current.add(q);
      // A dose the question named on another date than the booklet's: shown with it, asked.
      const differing = doseConflicts(told.current.slice(before), req.records ?? []);
      if (differing.length > 0) {
        setChoice(doseChoice(differing, 0, () => void run(q, born, given, skip, s)));
        return setStep("c");
      }
      if (!data.assessment && data.answer) {
        // The cantonal table answered on its own: no documents' answer to wait for.
        documents.current = null;
        setDecision(data);
        return void finish(s);
      }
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
    setAskOpen(false);
    setIdleCleared(false);
    session.current += 1;
    setIntroHint(false); // "Neue Person": the hints were shown once already
    bookletDone.current = false;
    knownAge.current = null;
    known.current = NOBODY;
    told.current = [];
    settled.current = new Set();
    sexChosen.current = null;
    setAside.current = new Set();
    dosesRead.current = new Set();
    setChoice(null);
    window.clearTimeout(birthTimer.current);
    parsing.current = null;
    documents.current = null;
    documentsRequest.current = null;
    photos.current = [];
    setPhotoCount(0);
    setNotice(null);
    setTypingOpen(false);
    setTyping(false);
    setTypeError(null);
    setConfirming(false);
    setCheckHistory([]);
    setCheckTotal(0);
    setCaret(null);
    setPendingBirth(null);
    setQuestion("");
    setText("");
    setParsed(null);
    keepBooklet(null);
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

  // No input for 10 minutes while a person is on screen (a question typed, a booklet, an answer):
  // as "Neue Person". Not on the splash or the sign-in, and not on an empty question field.
  const personOnScreen = step !== "0" && step !== "in" && (step !== "1" || text.trim() !== "");
  useIdleReset(personOnScreen, () => {
    dictation.stop();
    reset();
    setIdleCleared(true);
  });

  /** Step 1: the parse starts now and runs while the pharmacist drops the booklet. */
  const submit = (q: string) => {
    if (leaving.current) return;
    dictation.stop();
    setIdleCleared(false);
    setIntroHint(false);
    // Answers still in flight for the previous question (a follow-up, a decide) are dropped.
    session.current += 1;
    window.clearTimeout(birthTimer.current);
    const s = session.current;
    setCaret(null);
    setQuestion(q);
    setParsed(null);
    setDecision(null);
    setDocs(null);
    setHistory([]);
    setSkipped([]);
    setProblem(null);
    documents.current = null;
    documentsRequest.current = null;
    parsing.current = parse(question0(q)).then((r) => r.data);
    parsing.current.catch(() => undefined); // reported when awaited in run()
    // The same person, a further question: booklet (or its skip) and age are already known.
    if (birth || bookletDone.current) {
      setNotice(null);
      setTypingOpen(false);
      setText("");
      return void run(q, birth, facts, []);
    }
    leaving.current = true;
    setDropEnter(true);
    window.setTimeout(() => {
      leaving.current = false;
      if (s !== session.current) return;
      setText("");
      setStep("1.5");
      window.setTimeout(() => setDropEnter(false), 2000);
    }, PULSE_MS);
  };

  /** After the booklet (or its skip): the birth date from the booklet, the question or the wheel. */
  const afterBooklet = async (read: ExtractResult | null) => {
    const s = session.current;
    bookletDone.current = true;
    setProblem(null); // a retry that succeeds must not leave the failure shown
    if (read?.birth_date) {
      const [year, month, day] = read.birth_date.split("-").map(Number);
      setTarget({ year, month, day });
      // The parse runs alongside; its age is compared with the booklet's date at the wheel.
      parsing.current?.then((p) => s === session.current && setParsed(p)).catch(() => undefined);
      return setStep("2"); // the wheel spins to it by itself and calls onBirth
    }
    setStep("3");
    try {
      const p = await parsing.current!;
      if (s !== session.current) return;
      setParsed(p);
      // An age in the question ("Patientin 55") is enough; a reference question needs none.
      // A question only about the canton ("may a pharmacy in GE give RSV?") needs no age either.
      const cantonOnly =
        p.parsed.vaccines.length > 0 && p.parsed.asks.length === 1 && p.parsed.asks[0] === "pharmacy_permission";
      const needsAge =
        (p.plan === "rules" || p.plan === "rules+rag") && p.parsed.age == null && knownAge.current == null && !cantonOnly;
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

  /** A birth date the reader was unsure of is not taken: the pharmacist enters it (design). */
  const dateUnclear = (read: ExtractResult) => read.warnings.some((w) => w.startsWith("birth_date_"));
  const withoutUnclearDate = (read: ExtractResult): ExtractResult =>
    dateUnclear(read) ? { ...read, birth_date: null } : read;

  /** Anything the reader could not do stops at BookletNotice; a clean reading goes straight on. */
  const takeBooklet = (read: ExtractResult, count: number) => {
    keepBooklet(read);
    const codes = noticeCodes(read, count);
    const r = readWarnings(codes, count);
    if (r.failed || r.lines.length > 0 || r.date) return setNotice(codes);
    confirmThen(read);
  };

  /** Uncertain entries first (one Clarify question each), then on as after any booklet. */
  const confirmThen = (read: ExtractResult) => {
    keepBooklet(read);
    if (read.entries.some(needsConfirm)) {
      if (!confirming) {
        setCheckHistory([]);
        setCheckTotal(read.entries.filter(needsConfirm).length);
      }
      return setConfirming(true);
    }
    setConfirming(false);
    void afterBooklet(read);
  };

  /** A checked entry no longer needs a check: confirmed, or without its date (unreadable). */
  const settle = (r: VaccinationRecord, date: "keep" | "drop"): VaccinationRecord => ({
    ...r,
    confidence: 1,
    flags: (r.flags ?? []).filter((f) => INFORMATIVE.has(f)),
    ...(date === "drop" ? { date: null, date_precision: "day" as const } : {}),
  });

  const replaceEntry = (old: VaccinationRecord, by: VaccinationRecord[]) => {
    if (!booklet) return;
    const entries = booklet.entries.flatMap((e) => (e === old ? by : [e]));
    confirmThen({ ...booklet, entries });
  };

  /** EntryCheck "Stimmt" / "Unleserlich": the entry is confirmed, or goes on without its date. */
  const checkEntry = (keep: boolean) => {
    const r = currentCheck;
    if (!r) return;
    if (keep && r.flags?.some((f) => f === "before_birth" || f === "future_date")) {
      return setTypeError(t("counter.invalidDoseDate"));
    }
    setTypeError(null);
    const answer = keep ? t("counter.check.ok") : t("counter.check.illegible");
    setCheckHistory((h) => [...h, { question: checkQuestion(r), answer }]);
    replaceEntry(r, [settle(r, keep ? "keep" : "drop")]);
  };

  /** EntryCheck "Korrigieren": the typed line is read like BookletText and replaces the entry. */
  const correctEntry = async (typed: string) => {
    const r = currentCheck;
    if (!r) return;
    const s = session.current;
    setTyping(true);
    setTypeError(null);
    try {
      const { data } = await bookletText(typed, lang);
      if (s !== session.current) return;
      if (data.entries.length === 0) return setTypeError(t("counter.text.nothing"));
      // The pharmacist typed the entry anew: that is its confirmation.
      setCheckHistory((h) => [...h, { question: checkQuestion(r), answer: typed }]);
      replaceEntry(r, data.entries.map((e) => needsConfirm(e) ? e : settle(e, "keep")));
    } catch (e) {
      if (s !== session.current) return;
      setTypeError(typedError(e));
    } finally {
      if (s === session.current) setTyping(false);
    }
  };

  const typedError = (e: unknown) => {
    if (!(e instanceof ApiError)) return t("counter.problem.offline");
    if (e.status === 503) return t("counter.text.off");
    if (e.status === 422) return t("counter.text.tooLong");
    return t("counter.text.failed", { status: e.status });
  };

  const readPhotos = async (files: File[]) => {
    const s = session.current;
    photos.current = files;
    setPhotoCount(files.length);
    setNotice(null);
    setReading(true);
    setProblem(null);
    try {
      const { data } = await extractBooklet(files);
      if (s === session.current) takeBooklet(data, files.length);
    } catch (e) {
      if (s !== session.current) return;
      // The reader is off: the notice offers typing the vaccinations instead.
      if (e instanceof ApiError && e.status === 503) setNotice(["service_unavailable"]);
      else fail(e, () => void readPhotos(files));
    } finally {
      if (s === session.current) setReading(false);
    }
  };

  /** "Neu aufnehmen": photo n (1-based) is replaced, the others stay, all are read again. */
  const retake = (file: File | undefined) => {
    if (!file) return;
    const list = [...photos.current];
    list[retakeAt.current - 1] = file;
    void readPhotos(list);
  };

  /** Go on with what was read ("Mit dem Gelesenen weiter", "Weiter zum Geburtsdatum"). */
  const continueRead = () => {
    setNotice(null);
    setTypingOpen(false);
    if (booklet && booklet.entries.length > 0) confirmThen(withoutUnclearDate(booklet));
    else void afterBooklet(null);
  };

  const skipBooklet = () => {
    setNotice(null);
    setTypingOpen(false);
    keepBooklet(null);
    void afterBooklet(null);
  };

  /** BookletText: the typed entries join what the photos gave, then the flow goes on as after a scan. */
  const submitTyped = async (typed: string) => {
    const s = session.current;
    setTyping(true);
    setTypeError(null);
    try {
      const { data } = await bookletText(typed, lang);
      if (s !== session.current) return;
      if (data.entries.length === 0) return setTypeError(t("counter.text.nothing"));
      const before = booklet ? withoutUnclearDate(booklet) : null;
      const merged: ExtractResult = {
        entries: [...(before?.entries ?? []), ...data.entries],
        birth_date: before?.birth_date ?? data.birth_date ?? null,
        birth_date_raw: before?.birth_date_raw ?? data.birth_date_raw ?? null,
        warnings: [...(before?.warnings ?? []), ...data.warnings],
        snapshot_id: data.snapshot_id,
      };
      setTypingOpen(false);
      confirmThen(merged);
    } catch (e) {
      if (s !== session.current) return;
      setTypeError(typedError(e));
    } finally {
      if (s === session.current) setTyping(false);
    }
  };

  /** The birth date is set: on to the engine, in the session it was chosen in. */
  const confirmBirth = async (date: BirthDate, delay: number, decided = false) => {
    const s = session.current;
    if (target && !decided) {
      // "Bestätigen" may come before the question is parsed: compare with its age once it is.
      const p = await parsing.current?.catch(() => null);
      if (s !== session.current) return;
      if (p) setParsed(p);
      const asked = p?.parsed.age;
      if (asked != null && Math.abs(ageOn(date.iso, asOf) - asked) > 1) return setPendingBirth(date);
    }
    // Decided on the wheel: the same disagreement is not asked again for this question.
    if (decided && askedAge != null) settled.current.add(`age:${date.iso}:${askedAge}`);
    setPendingBirth(null);
    setBirth(date.iso);
    window.clearTimeout(birthTimer.current);
    birthTimer.current = window.setTimeout(() => void run(question, date.iso, facts, skipped, s), delay);
  };

  const onBirth = (date: BirthDate) => {
    if (step !== "2") return;
    // Read from the booklet or picked by hand: nothing moves on until "Bestätigen", so a wrong
    // year or month can still be changed with the buttons under the wheel.
    setPendingBirth(date);
  };

  const stepBack = (to: "year" | "month") => {
    setPendingBirth(null);
    setWheelBack((b) => ({ to, key: (b?.key ?? 0) + 1 }));
  };

  // The age the question gave ("Patientin 55"), checked against the booklet's birth date.
  const askedAge = parsed?.parsed.age ?? null;

  /** The question's age wins over the booklet's date: no birth date, the engine uses the age. */
  const chooseAskedAge = () => {
    const s = session.current;
    setPendingBirth(null);
    setBirth(null);
    window.clearTimeout(birthTimer.current);
    birthTimer.current = window.setTimeout(() => void run(question, null, facts, skipped, s), 0);
  };

  // The wheel ends 16 years ago by default; a booklet date outside that must not be moved silently.
  const thisYear = Number(asOf.slice(0, 4));
  const wheelMax = Math.min(thisYear, Math.max(thisYear - 16, target?.year ?? 0));
  const wheelMin = Math.min(thisYear - 110, target?.year ?? thisYear);

  const current = step === "4" ? open(decision, skipped)[0] : undefined;

  const onAnswer = async (id: string, again = false) => {
    if (!current || !parsed) return;
    const s = session.current;
    const label = id === "yes" ? t("answer.yes") : id === "no" ? t("answer.no") : t("counter.dontKnow");
    const asked = t.has(`question.${current.fact}`) ? t(`question.${current.fact}`) : current.fact;
    const given = { ...facts, [current.fact]: id === "skip" ? null : id === "yes" };
    const skip = id === "skip" ? [...skipped, current.fact] : skipped;
    setProblem(null);
    if (!again) setHistory((h) => [...h, { question: asked, answer: label }]);
    setFacts(given);
    setSkipped(skip);
    try {
      const { data } = await decide(request(parsed, question, birth, given));
      if (s !== session.current) return;
      told.current = keepTold(told.current, data.told ?? []);
      setDecision(data);
      if (open(data, skip).length > 0) return;
      // The last follow-up answer: the documents were asked before the follow-up questions, so
      // they are asked again with the answers (chronic disease, pregnancy, "Weiss nicht" = null),
      // else the text under the cards contradicts them. Not when nothing was asked: no second call.
      if (documents.current) askDocuments(withConfirmedAge(request(parsed, question, birth, given), parsed, birth));
      void finish(s);
    } catch (e) {
      if (s === session.current) fail(e, () => void onAnswer(id, true));
    }
  };

  const currentCheck = confirming ? booklet?.entries.find(needsConfirm) : undefined;
  const openChecks = booklet?.entries.filter(needsConfirm).length ?? 0;
  // The answered line in EntryCheck's history, as the design writes it: "Diphtherie / Tetanus · 1977".
  const checkQuestion = (r: VaccinationRecord) => `${recordLabel(r, t)} · ${recordDate(r)}`;
  const asWritten = (r: VaccinationRecord) =>
    [r.product_raw, r.date_raw].filter(Boolean).join(" · ");

  // Is sign-in on? Asked once; without an answer (API down) the counter opens as before. A ref,
  // because the splash calls back with the handler it was first given.
  const needSignIn = useRef<boolean | null>(null);
  useEffect(() => {
    authMe()
      .then(({ data }) => {
        needSignIn.current = data.enabled && !data.login;
        setSignedIn(data.enabled && !!data.login);
        // The answer came after the splash: nothing asked yet, so sign in now.
        if (needSignIn.current) setStep((now) => (now === "1" ? "in" : now));
      })
      .catch(() => {
        needSignIn.current = false;
      });
  }, []);

  /** After the splash: sign in first when the server asks for it, else straight to the question. */
  const afterSplash = (from: CaretRect | null) => {
    splashShown = true;
    setCaret(from);
    resume.current = "1";
    if (!needSignIn.current) setIntroHint(true);
    setStep(needSignIn.current ? "in" : "1");
  };

  /** "Abmelden": the session ends and the person's data goes, as with "Neue Person"; back to sign-in. */
  const signOut = async () => {
    reset();
    setSignedIn(false);
    setSignError(null);
    needSignIn.current = true;
    resume.current = "1";
    setStep("in");
    await authLogout().catch(() => undefined); // the cookie expires anyway; the screen is already clean
  };

  const signIn = async (login: string, password: string) => {
    setSignBusy(true);
    try {
      await authLogin(login, password);
      needSignIn.current = false;
      setSignedIn(true);
      setSignError(null); // busy ends with no error: the padlock opens and becomes the syringe
    } catch (e) {
      const tooMany = e instanceof ApiError && e.status === 429;
      setRetryAfter(tooMany ? (e as ApiError).retryAfter : undefined);
      setSignError(tooMany ? "tooMany" : "failed");
    } finally {
      setSignBusy(false);
    }
  };

  const conditions = current?.conditions ?? [];
  const conditionSource =
    current?.citation && decision?.assessment ? decision.assessment.citations[current.citation] : undefined;

  const result = decision?.assessment ?? null;
  // The patient explainer's link for the QR (Part A): the data after "#", never sent to a server.
  const memoAge = birth ? ageOn(birth, asOf) : (parsed?.parsed.age ?? undefined);
  const memoUrl =
    result && result.vaccines.length > 0 && typeof window !== "undefined"
      ? `${window.location.origin}/merkblatt#${encodeMemo(memoData(result, asOf, lang, memoAge))}`
      : null;
  // The visit plan above the cards (design: VisitPlan); none under two vaccines due.
  const plan = result ? visitPlan(result, asOf, t) : null;
  // An answer from the cantonal table alone (no person, no cards): see services/api/app/canton_answer.py.
  const cantonAnswer = !result && decision?.answer ? decision : null;
  const nothingToShow =
    !result &&
    !cantonAnswer &&
    !docs?.answer &&
    parsed?.parsed.intent !== "out_of_scope" &&
    (parsed?.parsed.other_vaccines ?? []).length === 0 &&
    parsed?.plan !== "unknown" &&
    parsed?.plan !== "rag";
  const p = parsed?.parsed;
  const others = p?.other_vaccines ?? [];
  const warnings = booklet?.warnings ?? [];
  // A choice ("c") sits where the wheel's age choice sits: the same texture.
  const density = TEXTURE_STEPS[step === "in" ? "1" : step === "c" ? "2" : step];

  return (
    <div className="ct-root" lang={lang}>
      <Texture
        variant={TEXTURE}
        density={density}
        bigMix={(TEXTURE_BIG as Partial<Record<string, number>>)[step] ?? 0}
        dust={TEXTURE_DUST[step === "in" ? "1" : step] ?? 1}
        reach={TEXTURE_REACH[step === "in" ? "1" : step] ?? 0}
        vapor
        absorb={step === "6" ? absorb : undefined}
      />

      <header className="ct-top">
        <span>
          {step !== "0" && step !== "in" && step !== "1" && step !== "6" && (
            <button type="button" className="im-textbtn control" onClick={reset}>
              {t("counter.newPerson")}
            </button>
          )}
        </span>
        <span className="ct-top-right">
          {signedIn && step !== "0" && step !== "in" && (
            <button type="button" className="im-textbtn control ct-signout" onClick={() => void signOut()}>
              {t("counter.signOut")}
            </button>
          )}
          <CantonSwitch value={canton} onChange={setCanton} />
          <LangSwitch value={lang} onChange={(l) => setLocale(l)} />
        </span>
      </header>

      {step === "0" && (
        <Splash
          lang={lang}
          onDone={afterSplash}
        />
      )}

      {step === "in" && (
        <main className="ct-stage" key="sin">
          <SignIn
            lang={lang}
            from={caret}
            busy={signBusy}
            error={signError}
            retryAfter={retryAfter}
            onSubmit={(login, password) => void signIn(login, password)}
            onUnlocked={() => {
              setCaret(null);
              setIntroHint(true);
              setStep(resume.current);
            }}
            autoFocus
          />
        </main>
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
            from={caret}
            hintFor={introHint ? 2300 : 0}
            autoFocus
          />
          {idleCleared && <p className="caption ct-idle">{t("counter.idleCleared", { minutes: IDLE_MS / 60_000 })}</p>}
        </main>
      )}

      {step === "1.5" && (
        <main className="ct-stage" key="s15">
          <p className="ct-asked body">{question}</p>
          {confirming && currentCheck ? (
            <EntryCheck
              lang={lang}
              entry={{
                label: recordLabel(currentCheck, t),
                date: recordDate(currentCheck),
                asWritten: asWritten(currentCheck) || undefined,
                doubt: doubt(currentCheck),
              }}
              index={Math.max(1, checkTotal - openChecks + 1)}
              total={Math.max(checkTotal, openChecks)}
              history={checkHistory}
              onConfirm={() => checkEntry(true)}
              onIllegible={() => checkEntry(false)}
              onCorrect={(typed) => void correctEntry(typed)}
              reading={typing}
              error={typeError}
            />
          ) : typingOpen ? (
            <div className="ct-typed">
              <BookletText lang={lang} onSubmit={(typed) => void submitTyped(typed)} reading={typing} error={typeError} autoFocus />
              <p className="caption">{t("counter.text.patientHint")}</p>
              <p className="body-sm">
                <button type="button" className="im-textbtn control" onClick={continueRead}>
                  {t("counter.text.skip")}
                </button>
              </p>
            </div>
          ) : notice ? (
            <BookletNotice
              lang={lang}
              warnings={notice}
              photos={photoCount || undefined}
              onRetake={(n) => {
                retakeAt.current = n;
                retakeInput.current?.click();
              }}
              onType={() => {
                setTypeError(null);
                setTypingOpen(true);
              }}
              onOtherPhoto={() => {
                setNotice(null);
                keepBooklet(null);
                photos.current = [];
                setPhotoCount(0);
              }}
              onSkip={skipBooklet}
              onContinue={continueRead}
            />
          ) : (
            <BookletDrop
              lang={lang}
              onFiles={(files) => void readPhotos(files)}
              onSkip={skipBooklet}
              reading={reading}
              enter={dropEnter}
              ghost={question}
            />
          )}
          <input
            ref={retakeInput}
            type="file"
            accept="image/*"
            hidden
            onChange={(e) => {
              retake(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
          {!reading && !typingOpen && !confirming && !notice && (
            <p className="ct-demo body-sm">
              <button
                type="button"
                className="im-textbtn"
                onClick={() => {
                  setTypeError(null);
                  setTypingOpen(true);
                }}
              >
                {t("counter.typeBooklet")}
              </button>
            </p>
          )}
        </main>
      )}

      {step === "2" && (
        <main className="ct-stage" key="s2">
          <DateWheel
            lang={lang}
            today={asOf}
            target={target}
            minYear={wheelMin}
            maxYear={wheelMax}
            onChange={onBirth}
            onPhaseChange={setWheelPhase}
            goBack={wheelBack}
            autoFocus
          />
          {wheelPhase !== "year" && (
            <p className="ct-wheel-back body-sm">
              {wheelPhase === "day" && (
                <button type="button" className="im-textbtn control" onClick={() => stepBack("month")}>
                  ‹ {t("counter.wheel.month")}
                </button>
              )}
              <button type="button" className="im-textbtn control" onClick={() => stepBack("year")}>
                ‹ {t("counter.wheel.year")}
              </button>
            </p>
          )}
          {pendingBirth && askedAge != null && Math.abs(ageOn(pendingBirth.iso, asOf) - askedAge) > 1 ? (
            // The booklet and the question disagree: the pharmacist decides, nothing is taken silently.
            <div className="ct-confirm" role="alert">
              <p className="body-sm">
                {t("counter.ageConflict", {
                  date: swissDate(pendingBirth.iso),
                  age: ageOn(pendingBirth.iso, asOf),
                  asked: askedAge,
                })}
              </p>
              <div className="ct-confirm-choices">
                <button type="button" className="im-tile control" onClick={() => void confirmBirth(pendingBirth, 0, true)}>
                  {t("counter.useBooklet", { date: swissDate(pendingBirth.iso) })}
                </button>
                <button type="button" className="im-tile control" onClick={chooseAskedAge}>
                  {t("counter.useQuestion", { asked: askedAge })}
                </button>
              </div>
            </div>
          ) : pendingBirth ? (
            <div className="ct-confirm">
              <p className="body-sm">
                {target
                  ? t("counter.birthFromBooklet", { date: swissDate(pendingBirth.iso) })
                  : t("counter.birthPicked", { date: swissDate(pendingBirth.iso) })}
              </p>
              <button type="button" className="im-tile control is-primary" onClick={() => void confirmBirth(pendingBirth, 0)}>
                {t("counter.confirm")}
              </button>
            </div>
          ) : null}
        </main>
      )}

      {step === "c" && choice && (
        // The booklet and the question disagree: the pharmacist decides, nothing is taken silently.
        <main className="ct-stage" key="sc">
          <p className="ct-asked body">{question}</p>
          <div className="ct-confirm" role="alert">
            <p className="body-sm">{choice.text}</p>
            <div className="ct-confirm-choices">
              {choice.options.map((o) => (
                <button key={o.label} type="button" className="im-tile control" onClick={o.pick}>
                  {o.label}
                </button>
              ))}
            </div>
          </div>
        </main>
      )}

      {(step === "3" || step === "5") && (
        <main className="ct-stage" key={`s${step}`}>
          {problem ? <p className="ct-asked body">{question}</p> : <Thinking lang={lang} />}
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
        <main className="ct-scroll" key="s6">
          <div className="ct-col">
          {p?.intent === "out_of_scope" && <p className="lead">{t("assistant.outOfScope")}</p>}
          {/* Vaccines outside our codes go to the documents; without an answer from them, say so. */}
          {others.length > 0 && !docs?.answer && (
            <p className="lead">{t("assistant.notInSources", { list: others.join(", ") })}</p>
          )}
          {/* Nothing else to show (a service gave an empty answer): never a blank screen. */}
          {nothingToShow && <p className="lead">{t("assistant.dontKnow")}</p>}
          {!cantonAnswer && ((parsed?.plan === "unknown" && p?.intent !== "out_of_scope") ||
            (parsed?.plan === "rag" && !docs?.answer && others.length === 0)) && (
            <p className="lead">{t("assistant.dontKnow")}</p>
          )}
          {/* "Not in the documents, check here": a plain line, and only when it is the whole answer;
              never above the engine's cards, which did answer (bug 17). */}
          {!cantonAnswer && !(result && result.vaccines.length > 0) && docs?.kind === "unknown" && docs.answer && (
            <p className="lead">{docs.answer}</p>
          )}

          {cantonAnswer && (
            // "May a pharmacy in GE give RSV?": the cantonal table answers, with its source.
            <section className="ct-docs">
              <h2 className="ui-label">{t("counter.fromCanton")}</h2>
              <p className="body ct-docs-text">{cantonAnswer.answer}</p>
              {(cantonAnswer.citations ?? []).map((c) => {
                const src = source(c);
                return (
                  <figure key={c.id} className="im-source">
                    <blockquote className="quote" lang="en">
                      „{src.quote}“
                    </blockquote>
                    <figcaption className="caption">
                      {[src.document, src.version && t("details.version", { version: src.version })]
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

          {plan && (
            <VisitPlan
              visits={plan}
              onGo={(vaccine) => goToCard(document.querySelector(".ct-col"), vaccine)}
            />
          )}
          {result && (
            <Answer
              lang={lang}
              summary={summary(result, asOf, skipped.length, t, !!plan)}
              vaccines={result.vaccines.map((v) => vaccineCard(v, result.citations, asOf, t))}
              afterScan={records.length > 0 && (p?.vaccines ?? []).length === 0}
              texture="vapor"
              absorb
            />
          )}

          {!cantonAnswer && docs?.answer && docs.kind !== "unknown" && (
            <section className="ct-docs">
              <h2 className="ui-label">{t("counter.fromDocuments")}</h2>
              <p className="body ct-docs-text">{docs.answer}</p>
            </section>
          )}

          {records.length > 0 && (
            <section className="ct-records">
              <button type="button" className="im-textbtn control" aria-expanded={showRecords} onClick={() => setShowRecords(!showRecords)}>
                {t("counter.records", { count: records.length })}
              </button>
              {showRecords && (
                <ul className="body-sm">
                  {records.map((r, i) => (
                    <li key={`${i}-${r.id}`}>
                      <span className="ct-rec-date">{recordDate(r)}</span>
                      <span>{recordLabel(r, t)}</span>
                      {needsCheck(r) && <span className="ct-check">{t("assistant.check")}</span>}
                    </li>
                  ))}
                </ul>
              )}
              {warnings.length > 0 && <Notes lines={warnings.map((w) => warningText(w, t))} />}
            </section>
          )}

          </div>
        </main>
      )}

      {/* Beside the answer, level with its summary: a further question about the same person and
          "Neue Person". Outside the scroll, so they stay put while the answer moves (design: WeitereFragen). */}
      {step === "6" && (
        <aside className="ct-side" key="s6-side">
          {/* Part A of the brief: the patient explainer, as a QR the person scans to keep it on the
              phone. The data ride in the link's "#…" part, which never reaches a server. */}
          {memoUrl && (
            <section className="ct-memo" aria-label={t("counter.memo.title")}>
              <h2 className="vaccine-name ct-memo-h">{t("counter.memo.title")}</h2>
              <a className="ct-memo-qr" href={memoUrl} target="_blank" rel="noreferrer noopener">
                <QrCode text={memoUrl} size={168} label={t("counter.memo.qr")} />
              </a>
              <p className="caption ct-memo-note">{t("counter.memo.scan")}</p>
              <a className="im-tile control ct-memo-open" href={memoUrl} target="_blank" rel="noreferrer noopener">
                {t("counter.memo.open")}
              </a>
            </section>
          )}
          {/* The further question opens its own window; its tile weighs as much as "Neue Person". */}
          <button type="button" className="im-tile vaccine-name ct-ask" onClick={() => setAskOpen(true)} aria-haspopup="dialog">
            <span>{t("counter.ask")}</span>
            <svg className="ct-ask-arrow" width="22" height="10" viewBox="0 0 22 10" aria-hidden="true">
              <path d="M0 5h20M16 1l4 4-4 4" fill="none" stroke="currentColor" strokeWidth="1.2" />
            </svg>
          </button>
          <button type="button" className="im-tile vaccine-name ct-new" onClick={reset}>
            {t("counter.newPerson")}
          </button>
        </aside>
      )}

      {step === "6" && askOpen && (
        <div
          className="ct-ask-layer"
          role="dialog"
          aria-modal="true"
          aria-label={t("counter.ask")}
          onMouseDown={(e) => e.target === e.currentTarget && setAskOpen(false)}
          onKeyDown={(e) => e.key === "Escape" && setAskOpen(false)}
        >
          <div className="ct-ask-box">
            <QueryField
              lang={lang}
              value={text}
              onChange={setText}
              onSubmit={(q) => {
                setAskOpen(false);
                submit(q);
              }}
              listening={dictation.listening}
              onMic={dictation.supported ? (on) => (on ? dictation.start() : dictation.stop()) : undefined}
              placeholder={t("counter.nextQuestion")}
              autoFocus
            />
            <button type="button" className="im-textbtn control ct-ask-close" onClick={() => setAskOpen(false)}>
              {t("details.close")}
            </button>
          </div>
        </div>
      )}

      {problem && step !== "in" && (
        <p className="ct-problem body" role="alert">
          {problem.kind === "failed"
            ? t("assistant.failed", { status: problem.status ?? 0 })
            : t(`counter.problem.${problem.kind}`)}{" "}
          <button type="button" className="im-textbtn control" onClick={problem.retry}>
            {t("form.retry")}
          </button>
        </p>
      )}
    </div>
  );
}

/** Reading notes under the booklet's records in the answer, one line each. */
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
