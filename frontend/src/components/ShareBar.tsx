"use client";

import { useState } from "react";
import { Check, Copy, Share2 } from "lucide-react";

interface ShareBarProps {
  url: string;
  title: string;
}

export function ShareBar({ url, title }: ShareBarProps) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  }

  const encodedUrl = encodeURIComponent(url);
  const encodedTitle = encodeURIComponent(title);

  return (
    <div className="flex flex-wrap items-center gap-2 border-y border-stone-200 py-3 text-xs">
      <span className="inline-flex items-center gap-1.5 font-semibold text-stone-600 mr-1">
        <Share2 className="h-3.5 w-3.5" />
        Condividi:
      </span>
      <button
        type="button"
        onClick={handleCopy}
        className="inline-flex items-center gap-1.5 rounded-full border border-stone-300 bg-paper px-3 py-1 font-medium text-stone-800 hover:border-ink transition-colors"
      >
        {copied ? (
          <>
            <Check className="h-3.5 w-3.5 text-emerald-700" />
            <span className="text-emerald-800">Copiato!</span>
          </>
        ) : (
          <>
            <Copy className="h-3.5 w-3.5" />
            <span>Copia link</span>
          </>
        )}
      </button>
      <a
        href={`https://wa.me/?text=${encodedTitle}%20${encodedUrl}`}
        target="_blank"
        rel="noopener noreferrer"
        className="rounded-full border border-stone-300 bg-white px-3 py-1 font-medium text-stone-800 hover:border-ink transition-colors"
      >
        WhatsApp
      </a>
      <a
        href={`https://twitter.com/intent/tweet?text=${encodedTitle}&url=${encodedUrl}`}
        target="_blank"
        rel="noopener noreferrer"
        className="rounded-full border border-stone-300 bg-white px-3 py-1 font-medium text-stone-800 hover:border-ink transition-colors"
      >
        X
      </a>
      <a
        href={`https://www.linkedin.com/sharing/share-offsite/?url=${encodedUrl}`}
        target="_blank"
        rel="noopener noreferrer"
        className="rounded-full border border-stone-300 bg-white px-3 py-1 font-medium text-stone-800 hover:border-ink transition-colors"
      >
        LinkedIn
      </a>
    </div>
  );
}
