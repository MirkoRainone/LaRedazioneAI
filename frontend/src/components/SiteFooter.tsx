import Link from "next/link";
import { Rss, ShieldCheck } from "lucide-react";

export function SiteFooter() {
  return (
    <footer className="mt-16 border-t border-stone-300 bg-white/70">
      <div className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-8 text-xs text-muted sm:px-6 md:flex-row md:items-center md:justify-between">
        <div className="max-w-2xl space-y-1.5">
          <div className="flex items-center gap-2 font-serif text-sm font-bold text-ink">
            <ShieldCheck className="h-4 w-4 text-emerald-700" />
            <span>LA REDAZIONE AI</span>
          </div>
          <p className="leading-relaxed">
            Trasparenza AI (Art. 50 Regolamento UE 2024/1689): gli articoli di questa testata sono
            redatti con il supporto di sistemi di intelligenza artificiale attraverso sintesi e verifica
            incrociata di fonti giornalistiche indipendenti pubblicamente accessibili.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-5 font-medium text-stone-700">
          <Link href="/" className="hover:text-accent transition-colors">
            Prima Pagina
          </Link>
          <Link href="/metodologia" className="hover:text-accent transition-colors">
            Metodologia &amp; Verifica
          </Link>
          <a
            href="/rss.xml"
            className="inline-flex items-center gap-1 hover:text-accent transition-colors"
          >
            <Rss className="h-3.5 w-3.5 text-accent" />
            Feed RSS
          </a>
        </div>
      </div>
    </footer>
  );
}
