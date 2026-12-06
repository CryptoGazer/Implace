/**
 * The documents' answer for the latest request. The screen asks the documents once right after
 * the parse, before the engine's follow-up questions; after the last answer it asks again with
 * them (chronic disease, pregnancy, "Weiss nicht" = null), so the text under the cards does not
 * contradict them (bugs.md, P3). Whatever request is current when one settles is waited for;
 * an earlier one, even if it answers or fails later, is dropped.
 */
export async function latestAnswer<T>(current: () => Promise<T> | null): Promise<T | null> {
  for (;;) {
    const pending = current();
    if (!pending) return null;
    try {
      const found = await pending;
      if (current() === pending) return found;
    } catch (e) {
      if (current() === pending) throw e;
    }
  }
}
