import type { Metadata } from "next";

import { MemoView } from "@/components/memo/memo-view";

// The person's data stay in the link's "#…" part on their phone: no referrer, no indexing.
export const metadata: Metadata = {
  title: "Impf-Merkblatt · Implace",
  referrer: "no-referrer",
  robots: { index: false, follow: false },
};

export default function MerkblattPage() {
  return <MemoView />;
}
