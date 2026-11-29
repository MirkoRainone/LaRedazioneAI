import type { Metadata } from "next";
import { SITE_URL } from "@/lib/api";
import { SiteFooter } from "@/components/SiteFooter";
import "./globals.css";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: {
    default: "La Redazione AI — Quotidiano Verificato Multi-Fonte",
    template: "%s | La Redazione AI",
  },
  description:
    "Quotidiano digitale italiano con fact-checking incrociato multi-fonte su Tech & AI, Economia e Attualità.",
  alternates: {
    canonical: "/",
    types: {
      "application/rss+xml": "/rss.xml",
    },
  },
  openGraph: {
    type: "website",
    locale: "it_IT",
    siteName: "La Redazione AI",
    title: "La Redazione AI — Quotidiano Verificato Multi-Fonte",
    description:
      "Ogni notizia è confrontata su più testate indipendenti e pubblicata con indice di consenso e fonti originali.",
  },
  twitter: {
    card: "summary_large_image",
    title: "La Redazione AI — Quotidiano Verificato Multi-Fonte",
    description:
      "Notizie verificate su più testate indipendenti con punteggio di consenso e fonti trasparenti.",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="it">
      <body className="flex min-h-screen flex-col bg-paper text-ink font-sans antialiased">
        <div className="flex flex-1 flex-col">{children}</div>
        <SiteFooter />
      </body>
    </html>
  );
}
