"use client";

import Link from "next/link";
import { AlertTriangle, RotateCcw } from "lucide-react";

export default function GlobalError({
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div className="mx-auto flex max-w-2xl flex-1 flex-col items-center justify-center px-4 py-20 text-center">
      <AlertTriangle className="h-12 w-12 text-accent" />
      <h1 className="mt-4 font-serif text-3xl font-bold text-ink">
        Si è verificato un problema temporaneo
      </h1>
      <p className="mt-2 text-sm text-muted">
        Non siamo riusciti a caricare questa pagina in questo momento.
      </p>
      <div className="mt-6 flex items-center gap-3">
        <button
          type="button"
          onClick={reset}
          className="inline-flex items-center gap-2 rounded-full bg-ink px-5 py-2.5 text-sm font-semibold text-paper hover:bg-accent transition-colors"
        >
          <RotateCcw className="h-4 w-4" />
          Riprova
        </button>
        <Link
          href="/"
          className="rounded-full border border-stone-300 bg-white px-5 py-2.5 text-sm font-semibold text-ink hover:border-ink"
        >
          Prima Pagina
        </Link>
      </div>
    </div>
  );
}
