import type { Metadata } from "next";
import { Jost, Source_Serif_4 } from "next/font/google";
import "./globals.css";

import { LocaleProvider } from "@/components/locale-provider";

// The design's pair A: Jost for names, interface and numbers; Source Serif 4 for the voice.
const jost = Jost({
  subsets: ["latin", "latin-ext"],
  weight: ["400", "500", "600", "700", "800"],
  variable: "--font-jost",
});
const serif = Source_Serif_4({
  subsets: ["latin", "latin-ext"],
  style: ["normal", "italic"],
  axes: ["opsz"],
  variable: "--font-source-serif",
});

export const metadata: Metadata = {
  title: "Implace",
  description: "Implace – Impfnavigator für die Apotheke · assistant de vaccination en pharmacie",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="de-CH" className={`${jost.variable} ${serif.variable} h-full antialiased`}>
      <body className="min-h-full">
        <LocaleProvider>{children}</LocaleProvider>
      </body>
    </html>
  );
}
