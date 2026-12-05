import type { VaccineAssessment } from "@/lib/api";

/** Placeholder status colours until the design pass. */
export const STATUS_CLASS: Record<VaccineAssessment["status"], string> = {
  UP_TO_DATE: "bg-emerald-100 text-emerald-900",
  BOOSTER_DUE: "bg-amber-100 text-amber-900",
  CATCH_UP_NEEDED: "bg-amber-100 text-amber-900",
  SERIES_IN_PROGRESS: "bg-sky-100 text-sky-900",
  NOT_INDICATED: "bg-zinc-100 text-zinc-700",
  INFO_MISSING: "bg-violet-100 text-violet-900",
  UNREADABLE_ENTRY: "bg-red-100 text-red-900",
};
