import type { Metadata } from "next";
import Link from "next/link";
import { ArrowLeft, CheckCircle2, Layers, Scale, ShieldCheck } from "lucide-react";
import { fetchStatus } from "@/lib/api";
import { NewsHeader } from "@/components/NewsHeader";

export const metadata: Metadata = {
  title: "Metodologia e Trasparenza AI",
  description:
    "Come La Redazione AI seleziona le fonti, confronta i fatti tra testate indipendenti e calcola l'indice di consenso 0-100.",
};

export const dynamic = "force-dynamic";

export default async function MetodologiaPage() {
  const status = await fetchStatus();

  return (
    <div className="flex flex-1 flex-col bg-paper">
      <NewsHeader status={status} />

      <main className="mx-auto w-full max-w-4xl flex-1 px-4 py-8 sm:px-6">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-sm font-semibold text-stone-700 hover:text-accent"
        >
          <ArrowLeft className="h-4 w-4" />
          Torna alla Prima Pagina
        </Link>

        <div className="mt-6 space-y-8 rounded-xl border border-stone-300 bg-white p-6 sm:p-10 shadow-sm">
          <div className="border-b border-stone-200 pb-6">
            <p className="text-xs font-bold uppercase tracking-widest text-accent">
              Carta Editoriale &amp; Trasparenza
            </p>
            <h1 className="mt-2 font-serif text-3xl font-bold text-ink sm:text-4xl">
              Come verifichiamo ogni notizia
            </h1>
            <p className="mt-3 text-base leading-relaxed text-stone-600">
              La Redazione AI pubblica notizie su Tecnologia &amp; AI, Economia e Attualità
              applicando un protocollo trasparente di confronto incrociato multi-fonte prima della
              pubblicazione.
            </p>
          </div>

          <section className="space-y-3">
            <div className="flex items-center gap-2">
              <Layers className="h-5 w-5 text-accent" />
              <h2 className="font-serif text-2xl font-bold text-ink">
                1. Selezione e Gerarchia delle Fonti (Tier 1–3)
              </h2>
            </div>
            <p className="text-sm leading-relaxed text-stone-700">
              Ogni notizia nasce dal monitoraggio di feed ufficiali recenti e dalla verifica incrociata
              su testate indipendenti, distinguendo l&apos;autorevolezza delle fonti:
            </p>
            <ul className="space-y-2 text-sm text-stone-700">
              <li className="flex items-start gap-2">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
                <span>
                  <strong>Tier 1 (Fonti primarie e agenzie):</strong> agenzie di stampa nazionali e
                  internazionali e istituzioni pubbliche (ANSA, AGI, Adnkronos, BBC, BCE, Eurostat,
                  documenti ufficiali governativi).
                </span>
              </li>
              <li className="flex items-start gap-2">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
                <span>
                  <strong>Tier 2 (Quotidiani e testate nazionali/internazionali):</strong> testate
                  generaliste ed economico-tecnologiche riconosciute (Il Sole 24 Ore, La Repubblica,
                  SkyTG24, Milano Finanza, TechCrunch, The Verge, CNBC).
                </span>
              </li>
              <li className="flex items-start gap-2">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
                <span>
                  <strong>Tier 3 (Testate specialistiche o di parte):</strong> blog tecnici o
                  comunicati di settore, sempre segnalati come fonte singola se non confermati altrove.
                </span>
              </li>
            </ul>
          </section>

          <section className="space-y-3 border-t border-stone-200 pt-6">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-5 w-5 text-emerald-700" />
              <h2 className="font-serif text-2xl font-bold text-ink">
                2. Significato dell&apos;Indice di Consenso (0–100)
              </h2>
            </div>
            <div className="grid gap-4 sm:grid-cols-3">
              <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-4">
                <p className="text-xs font-bold uppercase text-emerald-800">80–100 • Consenso Alto</p>
                <p className="mt-1 text-xs leading-relaxed text-emerald-900">
                  I fatti chiave e le cifre principali sono confermati in modo convergente da 3 o più
                  fonti indipendenti.
                </p>
              </div>
              <div className="rounded-lg border border-amber-200 bg-amber-50/70 p-4">
                <p className="text-xs font-bold uppercase text-amber-800">55–79 • Consenso Medio</p>
                <p className="mt-1 text-xs leading-relaxed text-amber-900">
                  Almeno 2 testate confermano il nucleo dell&apos;evento, ma alcuni dettagli restano in
                  evoluzione.
                </p>
              </div>
              <div className="rounded-lg border border-stone-300 bg-stone-100 p-4">
                <p className="text-xs font-bold uppercase text-stone-700">&lt; 55 • Verifica Parziale</p>
                <p className="mt-1 text-xs leading-relaxed text-stone-700">
                  Notizia in sviluppo con fonte unica o stime divergenti segnalate nel riquadro
                  discrepanze.
                </p>
              </div>
            </div>
          </section>

          <section className="space-y-3 border-t border-stone-200 pt-6">
            <div className="flex items-center gap-2">
              <Scale className="h-5 w-5 text-accent" />
              <h2 className="font-serif text-2xl font-bold text-ink">
                3. Trasparenza AI &amp; Fonti Originali
              </h2>
            </div>
            <p className="text-sm leading-relaxed text-stone-700">
              In conformità ai principi di trasparenza sull&apos;uso dell&apos;intelligenza artificiale
              (Art. 50 del Regolamento UE 2024/1689 — EU AI Act), dichiariamo esplicitamente che i
              testi pubblicati sono sintetizzati con l&apos;ausilio di un agente AI a partire dalle
              fonti elencate in calce a ciascun articolo. Ogni dossier separa sempre i{" "}
              <strong>fatti confermati da più fonti</strong> dai{" "}
              <strong>dettagli riportati da una sola testata</strong> e dalle{" "}
              <strong>eventuali discrepanze</strong>, includendo i link diretti alle fonti originali.
            </p>
          </section>
        </div>
      </main>
    </div>
  );
}
