import Link from "next/link";
import { BookOpen, Bot, Clock, Rss, ShieldCheck } from "lucide-react";
import type { NewsroomStatus } from "@/lib/api";
import { ThemeToggle } from "@/components/ThemeToggle";

interface NewsHeaderProps {
  status: NewsroomStatus | null;
}

function formatDateIt(iso: string | null): string {
  if (!iso) return "In attesa della prima edizione";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "Aggiornamento recente";
  return d.toLocaleString("it-IT", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Europe/Rome",
  });
}

export function NewsHeader({ status }: NewsHeaderProps) {
  const todayLabel = new Date().toLocaleDateString("it-IT", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "Europe/Rome",
  });

  const lastProvider = status?.last_provider_used ?? "";
  let providerLabel = "Redazione Antigravity";
  if (status) {
    if (lastProvider.startsWith("fallback")) {
      providerLabel = "Modalità Estrattiva";
    } else if (lastProvider.startsWith("antigravity") || !status.scheduler_enabled) {
      providerLabel = "Redazione Antigravity";
    } else {
      providerLabel = `${status.llm_provider.toUpperCase()} (${status.llm_model})`;
    }
  }

  return (
    <header className="border-b border-stone-300 bg-paper">
      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-stone-200 py-2 text-xs text-muted">
          <div className="flex items-center gap-3 capitalize">
            <span className="font-medium text-ink" suppressHydrationWarning>
              {todayLabel}
            </span>
            <span className="hidden sm:inline text-stone-400">•</span>
            <span className="hidden sm:inline">Edizione Pubblica Verificata</span>
          </div>

          <div className="flex flex-wrap items-center gap-4">
            <span className="inline-flex items-center gap-1.5">
              <Bot className="h-3.5 w-3.5 text-accent" />
              <span>{providerLabel}</span>
            </span>
            <span className="inline-flex items-center gap-1.5">
              <Clock className="h-3.5 w-3.5" />
              <span>Ultima ed.: {formatDateIt(status?.last_edition_at ?? null)}</span>
            </span>
            <Link
              href="/metodologia"
              className="inline-flex items-center gap-1 font-medium text-stone-700 hover:text-accent transition-colors"
            >
              <BookOpen className="h-3.5 w-3.5" />
              <span>Metodologia</span>
            </Link>
            <a
              href="/rss.xml"
              className="inline-flex items-center gap-1 font-medium text-stone-700 hover:text-accent transition-colors"
              title="Feed RSS 2.0"
            >
              <Rss className="h-3.5 w-3.5 text-accent" />
              <span>RSS</span>
            </a>
            <ThemeToggle />
          </div>
        </div>

        <div className="py-6 text-center">
          <Link href="/" className="inline-block group">
            <p className="text-[11px] font-semibold uppercase tracking-[0.28em] text-accent">
              Fact-Checking Multi-Fonte &amp; Verifica Indipendente
            </p>
            <h1 className="mt-1 font-serif text-4xl font-bold tracking-tight text-ink sm:text-5xl group-hover:text-accent transition-colors">
              LA REDAZIONE AI
            </h1>
          </Link>
          <p className="mx-auto mt-2 max-w-2xl text-sm text-muted">
            Ogni notizia è selezionata dalle principali testate, confrontata su più fonti indipendenti e
            pubblicata con punteggio di consenso e collegamenti diretti agli articoli originali.
          </p>
          {status && (
            <div className="mt-3 inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-800">
              <ShieldCheck className="h-3.5 w-3.5" />
              <span>{status.total_articles} inchieste verificate disponibili in archivio</span>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
