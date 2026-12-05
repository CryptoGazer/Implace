/**
 * "Dazu finde ich in den offiziellen Dokumenten nichts…" (the documents' answer of kind
 * "unknown"). Alone on the answer step it is the answer: the lead line. Above the engine's ready
 * cards it read as if there were no answer at all (bug 17): there it is only a small note under
 * the cards, where the documents' answer would stand.
 */
export function notFoundLine(
  docs: { kind: string; answer: string } | null | undefined,
  cards: number,
): "lead" | "note" | null {
  if (!docs || docs.kind !== "unknown" || !docs.answer) return null;
  return cards > 0 ? "note" : "lead";
}
