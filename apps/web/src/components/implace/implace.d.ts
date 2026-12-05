// Types of implace.js: the design system's index.d.ts (docs/design/implace) plus the app's two
// additions, BookletDrop `onFiles` and Clarify `extra`.
import type { CSSProperties, ReactElement, ReactNode } from "react";

export type Lang = "de" | "fr" | "en";
export type Status =
  | "current"
  | "series"
  | "booster"
  | "catchup"
  | "missing"
  | "illegible"
  | "notRecommended";

export interface TextureProps {
  variant?: "fog" | "lines";
  /** 0..1 — use TEXTURE_STEPS[step]. */
  density?: number;
  flood?: number;
  /** Step 6: a new truthy value sends the fog's points into the syringes rendered with `absorb`. */
  absorb?: string | number | boolean;
  reducedMotion?: boolean;
  className?: string;
  style?: CSSProperties;
  seed?: number;
}

export interface SplashProps {
  text?: string;
  lang?: Lang;
  onDone?: () => void;
  contained?: boolean;
  reducedMotion?: boolean;
}

export interface LangSwitchProps {
  value?: Lang;
  onChange?: (lang: Lang) => void;
  langs?: Lang[];
  label?: string;
}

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

export interface BookletDropProps {
  lang?: Lang;
  onFile?: (file: File) => void;
  /** App addition: every dropped or picked photo at once (the reader takes up to 12). */
  onFiles?: (files: File[]) => void;
  onSkip?: () => void;
  reading?: boolean;
  accept?: string;
}

export interface BirthDate {
  year: number;
  month: number;
  day: number;
  /** YYYY-MM-DD */
  iso: string;
}

export interface DateWheelProps {
  lang?: Lang;
  minYear?: number;
  maxYear?: number;
  initialYear?: number;
  today?: string | Date;
  /** Date read from the booklet: the wheel spins to it by itself. */
  target?: { year: number; month?: number; day?: number } | null;
  onChange?: (date: BirthDate) => void;
  onPhaseChange?: (phase: "year" | "month" | "day") => void;
  size?: number;
  reducedMotion?: boolean;
  autoFocus?: boolean;
}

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

export interface ClarifyProps {
  lang?: Lang;
  history?: { question: string; answer: string }[];
  /** null when no question is left. */
  question?: string | null;
  options?: ClarifyOption[];
  /** App addition: shown under the current question's tiles (e.g. the list of conditions). */
  extra?: ReactNode;
  onAnswer?: (id: string, option: ClarifyOption) => void;
  height?: number;
  anchor?: number;
  hotkeys?: boolean;
  reducedMotion?: boolean;
}

export interface SyringeProps {
  status?: Status;
  texture?: "fog" | "lines";
  level?: number;
  storm?: number;
  murky?: boolean;
  height?: number;
  width?: number;
  delay?: number;
  play?: boolean;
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
  lang?: Lang;
}

export interface VaccineCardProps {
  lang?: Lang;
  /** By disease or antigen — never a product or brand. */
  name: string;
  status: Status;
  statusText?: string;
  due?: string;
  /** 'here' → "hier erlaubt", 'doctor' → "Arzt nötig" (shown strong), or own text. */
  place?: "here" | "doctor" | string | null;
  /** 'insurance' → "Kasse übernimmt", 'self' → "Selbstzahlung", or own text. */
  payment?: "insurance" | "self" | string | null;
  why?: string;
  calculation?: { label: string; value?: string }[];
  sources?: Source[];
  open?: boolean;
  defaultOpen?: boolean;
  onToggle?: (open: boolean) => void;
  delay?: number;
  play?: boolean;
  syringeHeight?: number;
  texture?: "fog" | "lines";
  absorb?: boolean;
  reducedMotion?: boolean;
}

export interface AnswerProps {
  lang?: Lang;
  summary?: string;
  vaccines: (VaccineCardProps & { id?: string })[];
  afterScan?: boolean;
  texture?: "fog" | "lines";
  absorb?: boolean;
  play?: boolean;
  stagger?: number;
  reducedMotion?: boolean;
}

export interface IconProps {
  name: Status | "mic" | "booklet" | "external" | "caret";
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
export declare function DateWheel(props: DateWheelProps): ReactElement;
export declare function Thinking(props: ThinkingProps): ReactElement;
export declare function Clarify(props: ClarifyProps): ReactElement;
export declare function Syringe(props: SyringeProps): ReactElement;
export declare function VaccineCard(props: VaccineCardProps): ReactElement;
export declare function Answer(props: AnswerProps): ReactElement;
export declare function Icon(props: IconProps): ReactElement | null;
export declare function SendSyringe(props: { pressed?: boolean }): ReactElement;
export declare function MicCompact(props: { on?: boolean }): ReactElement;

export declare const TEXTURE_STEPS: Record<"0" | "1" | "1.5" | "2" | "3" | "4" | "5" | "6", number>;
export declare const STATUS_LOOK: Record<
  Status,
  { level: number | null; storm: number; murky?: boolean }
>;
export declare const ACTION_STATUSES: Status[];
export declare const STATUS_ORDER: Status[];
export declare function monthNames(lang: Lang): string[];
