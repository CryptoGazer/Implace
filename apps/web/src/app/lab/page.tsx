import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { LabLoader } from "@/components/lab/lab-loader";

// A look-only page for tuning the texture, the syringes and the plan: local development only.
export const metadata: Metadata = { title: "Lab · Implace", robots: { index: false, follow: false } };

export default function LabPage() {
  if (process.env.NODE_ENV === "production") notFound();
  return <LabLoader />;
}
