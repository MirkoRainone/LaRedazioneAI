import Link from "next/link";
import { ArrowLeft, Newspaper } from "lucide-react";

export default function NotFound() {
  return (
    <div className="mx-auto flex max-w-2xl flex-1 flex-col items-center justify-center px-4 py-20 text-center">
      <Newspaper className="h-12 w-12 text-stone-400" />
      <p className="mt-4 text-xs font-bold uppercase tracking-widest text-accent">Errore 404</p>
      <h1 className="mt-2 font-serif text-3xl font-bold text-ink">
        Articolo o pagina non trovata
      </h1>
      <p className="mt-2 text-sm text-muted">
        La notizia richiesta potrebbe essere stata rimossa o l&apos;indirizzo non è corretto.
      </p>
      <Link
        href="/"
        className="mt-6 inline-flex items-center gap-2 rounded-full bg-ink px-5 py-2.5 text-sm font-semibold text-paper hover:bg-accent transition-colors"
      >
        <ArrowLeft className="h-4 w-4" />
        Torna alla Prima Pagina
      </Link>
    </div>
  );
}
