// Types of implace.js: the design system's index.d.ts (docs/design/implace) plus the app's
// additions: BookletDrop `onFiles`, Clarify `extra`, Source lang 'it', `monthNames`.
import type { CSSProperties, ReactElement, ReactNode } from 'react';

export type Lang = 'de' | 'fr' | 'it' | 'en';
export type Status = 'current' | 'series' | 'booster' | 'catchup' | 'missing' | 'illegible' | 'notRecommended';

/** Background texture. A = condensate droplets, B = scribbles of straight strokes with a line boil that never loops. Parent must be position: relative. */
export interface TextureProps {
  /** 'fog' (A, sparse condensate droplets) or 'lines' (B, straight-stroke scribbles re-traced every boil frame, never looping). */
  variant?: 'fog' | 'lines';
  /** 0..1 — use TEXTURE_STEPS[step]. */
  density?: number;
  /** Fog only: large droplets per dust droplet on the light steps — use TEXTURE_BIG[step] || 0. */
  bigMix?: number;
  /** App addition: share of the fine dust (0–1), default 1; the first steps show only droplets. */
  dust?: number;
  /** Share of the screen height over the fog's edge that a few stray droplets climb to (0 = none). */
  reach?: number;
  /** Lab trial: the droplets as sparkling-water bubbles that rise (rim, clear middle, a light). Default false. */
  sparkle?: boolean;
  /** Lab trial: dense uneven vapour drawn with grain, thicker as the answer nears. Default false. */
  vapor?: boolean;
  /** 0..1 — optional short surge of the band. Not used in the scenario. */
  flood?: number;
  /** Step 6: pass a new truthy value and the fog's points fly into the needles of the syringes
   *  rendered with `absorb` (they carry data-im-sink) inside the same parent. */
  absorb?: string | number | boolean;
  /** Overrides prefers-reduced-motion. */
  reducedMotion?: boolean;
  className?: string;
  style?: CSSProperties;
  seed?: number;
}

/** Step 0: the name types itself, holds, erases. Click or any key skips. */
/** Where the splash caret stood when it finished, in viewport pixels. Hand it to QueryField `from`. */
export interface CaretRect {
  left: number;
  top: number;
  width: number;
  height: number;
}

export interface SplashProps {
  text?: string;
  lang?: Lang;
  /** Called once the word is gone; the caret stays solid on screen. `caret` is null under reduced motion. */
  onDone?: (caret: CaretRect | null) => void;
  /** Fill the parent instead of the viewport. */
  contained?: boolean;
  reducedMotion?: boolean;
}

/** EN / DE / FR, top right. */
export interface LangSwitchProps {
  value?: Lang;
  onChange?: (lang: Lang) => void;
  langs?: Lang[];
  label?: string;
}

/** Step 1: one field, microphone, syringe send button. */
export interface QueryFieldProps {
  lang?: Lang;
  value?: string;
  defaultValue?: string;
  onChange?: (text: string) => void;
  onSubmit?: (text: string) => void;
  onMic?: (on: boolean) => void;
  listening?: boolean;
  placeholder?: string;
  autoFocus?: boolean;
  disabled?: boolean;
  /** Grow the field out of this caret (Splash `onDone`) instead of appearing: ~580 ms, glass → mist. Read once, on mount. */
  from?: CaretRect | Element | null;
  reducedMotion?: boolean;
  /** Hover hint on the syringe: it leans, the plunger gives, the send word pops out onto a half circle cupped around its foot. Default "arc"; false = none. */
  sendHint?: SendHint | false;
  /** Hover hint on the microphone: the capsule lifts and turns glass, the speak word bursts out onto a half circle above. Default true. */
  micHint?: boolean;
  /** Play both hover hints on their own for this many ms once the field is in (after sign-in / the splash). Default 0. */
  hintFor?: number;
}

/** The syringe's hover hint: the send word cupped around its foot, mirroring the microphone's arch. */
export type SendHint = 'arc';

/** The syringe send button with its hover hint; QueryField renders it. */
export interface SendButtonProps {
  lang?: Lang;
  /** aria-label; default the language's send word. */
  label?: string;
  /** The word that hops out; default the language's send word. */
  hintText?: string;
  pressed?: boolean;
  disabled?: boolean;
  /** Nothing to send: not pressable, no hint. */
  empty?: boolean;
  hint?: SendHint | false;
  reducedMotion?: boolean;
  /** Show the hover hint without a pointer. */
  show?: boolean;
  type?: 'submit' | 'button';
  onClick?: (e: unknown) => void;
}

/** Step 1.5: drop zone for the vaccination booklet, skippable. */
export interface BookletDropProps {
  lang?: Lang;
  onFile?: (file: File) => void;
  /** App addition: every dropped or picked photo at once (the reader takes up to 12). */
  onFiles?: (files: File[]) => void;
  onSkip?: () => void;
  /** Server is reading the booklet. */
  reading?: boolean;
  accept?: string;
  /** App addition: play the entrance from the question field (read on mount only). */
  enter?: boolean;
  /** App addition: the question, wiped away by the entrance. */
  ghost?: string;
}

/** Server codes from reading the booklet. "code:N" is about photo N (1-based, in upload order). */
export type BookletWarning =
  | `photo_small:${number}`
  | `photo_blurry:${number}`
  | `photo_dark:${number}`
  | `page_unreadable:${number}`
  | `not_an_image:${number}`
  | 'no_entries'
  | 'too_many_photos'
  | 'service_unavailable'
  | 'birth_date_conflict'
  | 'birth_date_unclear';

/**
 * Step 1.5 when the booklet was not (fully) read. Shown in place of BookletDrop.
 * a) partly: a line per problem photo, "Neu aufnehmen" retakes that photo only;
 * b) not at all (no_entries, too_many_photos, service_unavailable, or every photo unreadable): "Impfungen eintippen" first;
 * c) birth date unclear: continue to the wheel.
 */
export interface BookletNoticeProps {
  lang?: Lang;
  /** Server codes, see BookletWarning. Unknown codes are shown as they are. */
  warnings: string[];
  /** How many photos were sent; when all of them are unreadable it counts as b). */
  photos?: number;
  /** Retake only photo `index` (1-based). */
  onRetake?: (index: number) => void;
  /** Type the vaccinations (BookletText). */
  onType?: () => void;
  onOtherPhoto?: () => void;
  onSkip?: () => void;
  /** Go on with what was read (a, c). Falls back to onSkip. */
  onContinue?: () => void;
}

/** Vaccinations typed from the booklet, one per line. Enter = new line, Ctrl/⌘ + Enter = send. */
export interface BookletTextProps {
  lang?: Lang;
  value?: string;
  defaultValue?: string;
  onChange?: (text: string) => void;
  onSubmit?: (text: string) => void;
  /** Server is reading the text; the field is read-only, the plunger stays pressed. */
  reading?: boolean;
  /** One line above the field; the text stays. */
  error?: string | null;
  placeholder?: string;
  autoFocus?: boolean;
  /** The line above the field; default: one vaccination per line. */
  hint?: string;
  /** Initial height in lines; default 3. */
  rows?: number;
}

/** Sign-in: QueryField's field with login and password lines; a padlock in the syringe's place opens and morphs into the send syringe. Success = busy ends with no error. */
export interface SignInProps {
  lang?: Lang;
  onSubmit?(login: string, password: string): void;
  busy?: boolean;
  error?: 'failed' | 'tooMany' | 'expired' | null;
  /** Seconds, with error 'tooMany'. */
  retryAfter?: number;
  /** After the padlock has become the syringe: show QueryField in its place. */
  onUnlocked?(): void;
  /** The splash caret to grow out of, as QueryField. */
  from?: CaretRect | Element | null;
  autoFocus?: boolean;
  reducedMotion?: boolean;
}

/** Step 1.5: the pharmacist confirms an entry the booklet reader was unsure of, one at a time. */
export interface EntryCheckProps {
  lang?: Lang;
  /** As read: the disease (never a product or brand), the date as precisely as it was read ("1977", "06.2013", "14.05.2019"), the line as written, and what made it unsure. */
  entry: { label: string; date: string; asWritten?: string; doubt: 'date' | 'product' | 'other' };
  /** Crop of the photo with this booklet line, about 3:1, up to 560px wide; none: no image block. */
  image?: string;
  /** 1-based; shown as "1 von 3". */
  index: number;
  total: number;
  /** Entries already answered; they rise, blur and fade as in Clarify. */
  history?: { question: string; answer: string }[];
  /** "Stimmt", 240ms after the tile is chosen. */
  onConfirm?(): void;
  /** "Unleserlich", 240ms after the tile is chosen. */
  onIllegible?(): void;
  /** "Korrigieren" opens BookletText in place, prefilled with the entry; this gets its text. */
  onCorrect?(text: string): void;
  /** The server is reading the correction (as BookletText). */
  reading?: boolean;
  /** One line above the correction field (as BookletText). */
  error?: string | null;
  /** Keys 1–3 pick a tile; default true. */
  hotkeys?: boolean;
  reducedMotion?: boolean;
}

export interface ReadWarnings {
  /** Nothing usable was read: show b). */
  failed: boolean;
  /** Codes that concern the whole booklet. */
  whole: Array<'no_entries' | 'too_many_photos' | 'service_unavailable'>;
  allUnreadable: boolean;
  /** One line per photo with a problem: its hardest code. */
  lines: Array<{ n: number; code: string; hard: boolean }>;
  date: 'birth_date_conflict' | 'birth_date_unclear' | null;
}

export interface BirthDate {
  year: number;
  month: number;
  day: number;
  /** YYYY-MM-DD */
  iso: string;
}

/** Step 2: years (fisheye ball) → months (clock ring) → days (table of numbers). */
export interface DateWheelProps {
  lang?: Lang;
  /** Default: today − 110 years. */
  minYear?: number;
  /** Default: today − 16 years. */
  maxYear?: number;
  /** Where the ball rests. Default 1958. */
  initialYear?: number;
  /** Days after this date are inactive. Default: now. */
  today?: string | Date;
  /** Date read from the booklet: the wheel spins to it by itself. */
  target?: { year: number; month?: number; day?: number } | null;
  onChange?: (date: BirthDate) => void;
  onPhaseChange?: (phase: 'year' | 'month' | 'day') => void;
  /** App addition: step back to the year or the month; a new `key` each time. */
  goBack?: { to: 'year' | 'month'; key: number } | null;
  /** Side of the square, px. Default 400 (wheel-size). */
  size?: number;
  reducedMotion?: boolean;
  autoFocus?: boolean;
}

/** Steps 3 and 5: three bouncing dots. */
export interface ThinkingProps {
  lang?: Lang;
  label?: string;
  reducedMotion?: boolean;
  className?: string;
}

export interface ClarifyOption {
  id: string;
  label: string;
}

/** Step 4: question line + borderless tiles; answered questions climb, blur and fade. */
export interface ClarifyProps {
  lang?: Lang;
  history?: { question: string; answer: string }[];
  /** null when no question is left. */
  question?: string | null;
  options?: ClarifyOption[];
  onAnswer?: (id: string, option: ClarifyOption) => void;
  /** App addition: shown under the current question's tiles (e.g. the list of conditions). */
  extra?: ReactNode;
  /** Height of the area, px. Default 440. */
  height?: number;
  /** 0..1 — the fixed level of the current question. Default 0.52. */
  anchor?: number;
  /** Keys 1–9 pick options. Default true. */
  hotkeys?: boolean;
  reducedMotion?: boolean;
}

/** Vertical syringe filled with the texture's own substance: level = protection, nervous motion = urgency. */
export interface SyringeProps {
  status?: Status;
  /** Same variant as the background texture: droplets ('fog') or boiling straight-stroke hatching ('lines'). Default 'fog'. */
  texture?: 'fog' | 'lines' | 'vapor';
  level?: number;
  storm?: number;
  murky?: boolean;
  /** App addition: the substance in grey at the given level (a shot needed, but not here / not yet). */
  grey?: boolean;
  /** App addition: particles relative to the default (0.5–2.5). Default 1. */
  density?: number;
  height?: number;
  width?: number;
  /** ms before the fill starts (without absorb). */
  delay?: number;
  play?: boolean;
  /** Fill only with the points the Texture sends in through the needle; self-fills after 3 s if none arrive. */
  absorb?: boolean;
  reducedMotion?: boolean;
  seed?: number;
  className?: string;
}

export interface Source {
  /** Verbatim text. Never a paraphrase. */
  quote: string;
  document: string;
  version?: string;
  date?: string;
  page?: number | string;
  url?: string;
  // App addition: 'it' for the Italian Impfplan (D01-IT); the design's strings fall back to DE.
  lang?: Lang | 'it';
}

/** One vaccine: syringe + name, status in words, the calculation steps, due, place, payment; click opens why and sources. */
export interface VaccineCardProps {
  /** App addition: due now (e.g. an overdue series dose): never folded away in Answer. */
  urgent?: boolean;
  /** App addition: the syringe's own look (the shot to give), over the status default. */
  syringe?: { level?: number; storm?: number; murky?: boolean; grey?: boolean; density?: number };
  lang?: Lang;
  /** By disease or antigen — never a product or brand. */
  name: string;
  status: Status;
  statusText?: string;
  due?: string;
  /** 'here' → "hier erlaubt", 'doctor' → "Arzt nötig", or own text. */
  place?: 'here' | 'doctor' | string | null;
  /** 'insurance' → "Kasse übernimmt", 'self' → "Selbstzahlung", or own text. */
  payment?: 'insurance' | 'self' | string | null;
  why?: string;
  calculation?: { label: string; value?: string }[];
  sources?: Source[];
  open?: boolean;
  defaultOpen?: boolean;
  onToggle?: (open: boolean) => void;
  delay?: number;
  play?: boolean;
  syringeHeight?: number;
  /** Substance in the syringe: same variant as the background texture. */
  texture?: 'fog' | 'lines' | 'vapor';
  /** Fill from the absorbed fog (step 6). */
  absorb?: boolean;
  reducedMotion?: boolean;
  /** App addition: plays the sources hint once on arrival (the first card). */
  intro?: boolean;
}

/** Step 6: summary line, vaccines two per row; after a scan, action first, the rest folded. */
export interface AnswerProps {
  lang?: Lang;
  summary?: string;
  vaccines: (VaccineCardProps & { id?: string })[];
  afterScan?: boolean;
  /** Substance in the syringes: same variant as the background texture. */
  texture?: 'fog' | 'lines' | 'vapor';
  /** Syringes fill from the fog: pair with Texture's `absorb`. */
  absorb?: boolean;
  play?: boolean;
  /** ms between syringe fills. Default 140. */
  stagger?: number;
  reducedMotion?: boolean;
}

export interface IconProps {
  name: Status | 'mic' | 'booklet' | 'external' | 'caret';
  size?: number;
  title?: string;
  className?: string;
  style?: CSSProperties;
}

export declare function Texture(props: TextureProps): ReactElement;
export declare function Splash(props: SplashProps): ReactElement;
export declare function LangSwitch(props: LangSwitchProps): ReactElement;
export declare function QueryField(props: QueryFieldProps): ReactElement;
/** One visit of the plan: "Heute hier" (now, on mist), "Beim Arzt", "Ab <date>"; names only. */
export interface Visit { id: string; label: string; now: boolean; items: { vaccine: string; label: string }[] }
export interface VisitPlanProps { visits: Visit[]; onGo?: (vaccine: string) => void }
/** The visit plan above the cards (design: VisitPlan): one column per visit, left to right in time. */
export declare function VisitPlan(props: VisitPlanProps): ReactElement | null;
/** Scroll to a vaccine's card (data-vaccine), unfolding the folded rest if needed, and light it up once. */
export declare function goToCard(root: ParentNode | null, vaccine: string, reducedMotion?: boolean): void;
export declare function BookletDrop(props: BookletDropProps): ReactElement;
export declare function BookletNotice(props: BookletNoticeProps): ReactElement;
export declare function BookletText(props: BookletTextProps): ReactElement;
export declare function readWarnings(warnings: string[], photos?: number): ReadWarnings;
export declare function DateWheel(props: DateWheelProps): ReactElement;
export declare function Thinking(props: ThinkingProps): ReactElement;
export declare function Clarify(props: ClarifyProps): ReactElement;
export declare function EntryCheck(props: EntryCheckProps): ReactElement;
export declare function SignIn(props: SignInProps): ReactElement;
export declare function Syringe(props: SyringeProps): ReactElement;
export declare function VaccineCard(props: VaccineCardProps): ReactElement;
export declare function Answer(props: AnswerProps): ReactElement;
export declare function Icon(props: IconProps): ReactElement | null;
export declare function SendSyringe(props: { pressed?: boolean }): ReactElement;
export declare function SendButton(props: SendButtonProps): ReactElement;
export declare const SEND_HINTS: SendHint[];

/** The dictation button with its hover hint; QueryField renders it. */
export interface MicButtonProps {
  lang?: Lang;
  listening?: boolean;
  disabled?: boolean;
  onMic?: (on: boolean) => void;
  hint?: boolean;
  /** The word that bursts out; default the language's speak word. */
  hintText?: string;
  reducedMotion?: boolean;
  /** Show the hover hint without a pointer. */
  show?: boolean;
}
export declare function MicButton(props: MicButtonProps): ReactElement;
/** Compact microphone (16 × 24, the height of the syringe's barrel); stacked above the syringe in QueryField. */
export declare function MicCompact(props: { on?: boolean }): ReactElement;

/** Texture density per scenario step. */
export declare const TEXTURE_STEPS: Record<'0' | '1' | '1.5' | '2' | '3' | '4' | '5' | '6', number>;
/** Large-droplet share on the light steps (1 and 1.5). */
export declare const TEXTURE_BIG: Partial<Record<string, number>>;
/** App addition: share of the fine dust per step (0 = only droplets, 1 = all); default 1. */
export declare const TEXTURE_DUST: Partial<Record<string, number>>;
export declare const TEXTURE_REACH: Partial<Record<string, number>>;
export declare const STATUS_LOOK: Record<Status, { level: number | null; storm: number; murky?: boolean }>;
export declare const ACTION_STATUSES: Status[];
export declare const STATUS_ORDER: Status[];
export declare function monthNames(lang: Lang): string[];
