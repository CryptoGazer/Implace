// Types of implace.js: the design system's index.d.ts (docs/design/implace) plus the app's
// additions: BookletDrop `onFiles`, Clarify `extra`, `monthNames`.
import type { CSSProperties, ReactElement, ReactNode } from 'react';

export type Lang = 'de' | 'fr' | 'en';
export type Status = 'current' | 'series' | 'booster' | 'catchup' | 'missing' | 'illegible' | 'notRecommended';

/** Background texture. A = condensate droplets, B = scribbles of straight strokes with a line boil that never loops. Parent must be position: relative. */
export interface TextureProps {
  /** 'fog' (A, sparse condensate droplets) or 'lines' (B, straight-stroke scribbles re-traced every boil frame, never looping). */
  variant?: 'fog' | 'lines';
  /** 0..1 — use TEXTURE_STEPS[step]. */
  density?: number;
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
export interface SplashProps {
  text?: string;
  lang?: Lang;
  onDone?: () => void;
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
  texture?: 'fog' | 'lines';
  level?: number;
  storm?: number;
  murky?: boolean;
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
  // App addition: 'it' for the Italian Impfplan (D01-IT); the design's strings fall back to DE.
  /** Verbatim text. Never a paraphrase. */
  quote: string;
  document: string;
  version?: string;
  date?: string;
  page?: number | string;
  url?: string;
  lang?: Lang | 'it';
}

/** One vaccine: syringe + name, status (word + glyph), due, place, payment; click opens why, calculation, sources. */
export interface VaccineCardProps {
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
  texture?: 'fog' | 'lines';
  /** Fill from the absorbed fog (step 6). */
  absorb?: boolean;
  reducedMotion?: boolean;
}

/** Step 6: summary line, vaccines two per row; after a scan, action first, the rest folded. */
export interface AnswerProps {
  lang?: Lang;
  summary?: string;
  vaccines: (VaccineCardProps & { id?: string })[];
  afterScan?: boolean;
  /** Substance in the syringes: same variant as the background texture. */
  texture?: 'fog' | 'lines';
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
export declare function BookletDrop(props: BookletDropProps): ReactElement;
export declare function BookletNotice(props: BookletNoticeProps): ReactElement;
export declare function BookletText(props: BookletTextProps): ReactElement;
export declare function readWarnings(warnings: string[], photos?: number): ReadWarnings;
export declare function DateWheel(props: DateWheelProps): ReactElement;
export declare function Thinking(props: ThinkingProps): ReactElement;
export declare function Clarify(props: ClarifyProps): ReactElement;
export declare function Syringe(props: SyringeProps): ReactElement;
export declare function VaccineCard(props: VaccineCardProps): ReactElement;
export declare function Answer(props: AnswerProps): ReactElement;
export declare function Icon(props: IconProps): ReactElement | null;
export declare function SendSyringe(props: { pressed?: boolean }): ReactElement;
/** Compact microphone (16 × 24, the height of the syringe's barrel); stacked above the syringe in QueryField. */
export declare function MicCompact(props: { on?: boolean }): ReactElement;

/** Texture density per scenario step. */
export declare const TEXTURE_STEPS: Record<'0' | '1' | '1.5' | '2' | '3' | '4' | '5' | '6', number>;
export declare const STATUS_LOOK: Record<Status, { level: number | null; storm: number; murky?: boolean }>;
export declare const ACTION_STATUSES: Status[];
export declare const STATUS_ORDER: Status[];
export declare function monthNames(lang: Lang): string[];
