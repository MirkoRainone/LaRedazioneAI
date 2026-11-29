"use client";

import { useEffect, useState } from "react";
import { Bookmark } from "lucide-react";
import type { ArticleCard } from "@/lib/api";

const STORAGE_KEY = "newsroom_saved_articles";
const BOOKMARKS_EVENT = "newsroom-bookmarks-changed";

function readSavedFromStorage(): ArticleCard[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as ArticleCard[]) : [];
  } catch {
    return [];
  }
}

export function useSavedArticles(): ArticleCard[] {
  const [saved, setSaved] = useState<ArticleCard[]>([]);

  useEffect(() => {
    setSaved(readSavedFromStorage());
    const sync = () => setSaved(readSavedFromStorage());
    window.addEventListener(BOOKMARKS_EVENT, sync);
    window.addEventListener("storage", sync);
    return () => {
      window.removeEventListener(BOOKMARKS_EVENT, sync);
      window.removeEventListener("storage", sync);
    };
  }, []);

  return saved;
}

interface BookmarkButtonProps {
  article: ArticleCard;
  compact?: boolean;
}

export function BookmarkButton({ article, compact = false }: BookmarkButtonProps) {
  const [isSaved, setIsSaved] = useState(false);

  useEffect(() => {
    const sync = () => {
      const list = readSavedFromStorage();
      setIsSaved(list.some((item) => item.slug === article.slug));
    };
    sync();
    window.addEventListener(BOOKMARKS_EVENT, sync);
    return () => window.removeEventListener(BOOKMARKS_EVENT, sync);
  }, [article.slug]);

  function toggleBookmark() {
    const current = readSavedFromStorage();
    const exists = current.some((item) => item.slug === article.slug);
    const updated = exists
      ? current.filter((item) => item.slug !== article.slug)
      : [article, ...current];
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(updated));
    window.dispatchEvent(new Event(BOOKMARKS_EVENT));
  }

  return (
    <button
      type="button"
      onClick={toggleBookmark}
      title={isSaved ? "Rimuovi dai salvati" : "Salva da leggere dopo"}
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-medium transition-colors ${
        isSaved
          ? "border-amber-400 bg-amber-50 text-amber-800"
          : "border-stone-300 bg-white text-stone-700 hover:border-ink"
      }`}
    >
      <Bookmark className={`h-3.5 w-3.5 ${isSaved ? "fill-amber-600 text-amber-700" : ""}`} />
      {!compact && <span>{isSaved ? "Salvato" : "Salva"}</span>}
    </button>
  );
}
