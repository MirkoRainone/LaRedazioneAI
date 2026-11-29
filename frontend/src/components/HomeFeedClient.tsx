"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  Bookmark,
  CheckCircle2,
  Hash,
  Newspaper,
  Search,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import {
  CATEGORY_TABS,
  consensusBadgeStyle,
  fetchArticlesPage,
  type ArticleCard,
  type NewsroomStatus,
} from "@/lib/api";
import { AudioReaderButton } from "@/components/AudioReaderButton";
import { BookmarkButton, useSavedArticles } from "@/components/BookmarkButton";

interface HomeFeedClientProps {
  initialArticles: ArticleCard[];
  initialTotal: number;
  initialStatus: NewsroomStatus | null;
  initialOffline: boolean;
  initialTopic?: string;
}

const PAGE_SIZE = 12;

export function HomeFeedClient({
  initialArticles,
  initialTotal,
  initialStatus,
  initialOffline,
  initialTopic = "",
}: HomeFeedClientProps) {
  const [selectedCategory, setSelectedCategory] = useState<string>("all");
  const [selectedTopic, setSelectedTopic] = useState<string>(initialTopic);
  const [searchInput, setSearchInput] = useState<string>("");
  const [debouncedSearch, setDebouncedSearch] = useState<string>("");
  const [articles, setArticles] = useState<ArticleCard[]>(initialArticles);
  const [total, setTotal] = useState<number>(initialTotal);
  const [loading, setLoading] = useState<boolean>(false);
  const [loadingMore, setLoadingMore] = useState<boolean>(false);
  const [offline, setOffline] = useState<boolean>(initialOffline);
  const savedArticles = useSavedArticles();
  const isFirstRender = useRef(true);

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(searchInput);
    }, 300);
    return () => clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    if (isFirstRender.current) {
      isFirstRender.current = false;
      return;
    }

    if (selectedCategory === "saved") {
      return;
    }

    let active = true;
    async function loadFiltered() {
      setLoading(true);
      const result = await fetchArticlesPage({
        category: selectedCategory,
        topic: selectedTopic,
        search: debouncedSearch,
        limit: PAGE_SIZE,
        offset: 0,
      });
      if (!active) return;
      setArticles(result.articles);
      setTotal(result.total);
      setOffline(result.offline);
      setLoading(false);
    }

    loadFiltered();
    return () => {
      active = false;
    };
  }, [selectedCategory, selectedTopic, debouncedSearch]);

  async function handleLoadMore() {
    setLoadingMore(true);
    try {
      const result = await fetchArticlesPage({
        category: selectedCategory,
        topic: selectedTopic,
        search: debouncedSearch,
        limit: PAGE_SIZE,
        offset: articles.length,
      });
      if (!result.offline) {
        setArticles((prev) => {
          const seen = new Set(prev.map((a) => a.id));
          const merged = [...prev];
          for (const item of result.articles) {
            if (!seen.has(item.id)) merged.push(item);
          }
          return merged;
        });
        setTotal(result.total);
      }
    } finally {
      setLoadingMore(false);
    }
  }

  function getCategoryCount(key: string): number | null {
    if (!initialStatus) return null;
    if (key === "all") return initialStatus.total_articles;
    return initialStatus.articles_by_category[key] ?? 0;
  }

  const isSavedTab = selectedCategory === "saved";
  const displayedArticles = isSavedTab
    ? savedArticles.filter((a) => {
        const q = debouncedSearch.trim().toLowerCase();
        if (!q) return true;
        return (
          a.title.toLowerCase().includes(q) ||
          a.summary.toLowerCase().includes(q) ||
          (a.topic_tag ?? "").toLowerCase().includes(q)
        );
      })
    : articles;

  const showBriefing =
    !isSavedTab &&
    selectedCategory === "all" &&
    !selectedTopic &&
    !debouncedSearch.trim() &&
    displayedArticles.length >= 2;

  const briefingItems = displayedArticles.slice(0, 4);
  const briefingAudioText = briefingItems
    .map(
      (item, idx) =>
        `Notizia ${idx + 1}, ${item.category_label}: ${item.title}. ${item.summary}`
    )
    .join(" ");

  const leadArticle = displayedArticles[0] ?? null;
  const secondaryArticles = displayedArticles.slice(1);
  const hasMore = !isSavedTab && articles.length < total;

  return (
    <>
      <nav className="sticky top-0 z-10 border-b border-stone-300 bg-paper/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-col gap-3 px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <div className="flex flex-wrap items-center gap-1.5">
            {CATEGORY_TABS.map((tab) => {
              const isActive = selectedCategory === tab.key;
              const count = getCategoryCount(tab.key);
              return (
                <button
                  key={tab.key}
                  type="button"
                  onClick={() => setSelectedCategory(tab.key)}
                  className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition-colors ${
                    isActive
                      ? "bg-ink text-paper"
                      : "bg-stone-200/70 text-stone-700 hover:bg-stone-300/70"
                  }`}
                >
                  {tab.label}
                  {count !== null && (
                    <span
                      className={`ml-1.5 rounded-full px-1.5 py-0.5 text-[10px] ${
                        isActive ? "bg-paper/20 text-paper" : "bg-stone-300/80 text-stone-700"
                      }`}
                    >
                      {count}
                    </span>
                  )}
                </button>
              );
            })}

            <button
              type="button"
              onClick={() => setSelectedCategory("saved")}
              className={`inline-flex items-center gap-1 rounded-full px-3.5 py-1.5 text-xs font-semibold transition-colors ${
                isSavedTab
                  ? "bg-amber-700 text-white"
                  : "bg-stone-200/70 text-stone-700 hover:bg-stone-300/70"
              }`}
            >
              <Bookmark className="h-3 w-3" />
              <span>Salvati</span>
              <span
                className={`ml-1 rounded-full px-1.5 py-0.5 text-[10px] ${
                  isSavedTab ? "bg-white/20 text-white" : "bg-stone-300/80 text-stone-700"
                }`}
              >
                {savedArticles.length}
              </span>
            </button>
          </div>

          <div className="relative w-full sm:w-64">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-stone-400" />
            <input
              type="search"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Cerca notizie o fonti..."
              className="w-full rounded-full border border-stone-300 bg-white py-1.5 pl-9 pr-3 text-sm text-ink placeholder:text-stone-400 focus:border-ink focus:outline-none"
            />
          </div>
        </div>
      </nav>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
        {selectedTopic && !isSavedTab && (
          <div className="mb-6 flex items-center justify-between gap-3 rounded-lg border border-stone-300 bg-white px-4 py-3 text-sm">
            <div className="flex items-center gap-2">
              <Hash className="h-4 w-4 text-accent" />
              <span>
                Stai leggendo il dossier tematico: <strong>{selectedTopic}</strong>
              </span>
            </div>
            <button
              type="button"
              onClick={() => setSelectedTopic("")}
              className="inline-flex items-center gap-1 rounded-full border border-stone-300 px-3 py-1 text-xs font-semibold text-stone-700 hover:border-ink"
            >
              <X className="h-3.5 w-3.5" />
              Mostra tutti
            </button>
          </div>
        )}

        {offline && !isSavedTab && (
          <div className="mb-6 flex items-start gap-3 rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0" />
            <div>
              <p className="font-semibold">Servizio editoriale momentaneamente non raggiungibile</p>
              <p className="mt-0.5 text-amber-800">
                Impossibile recuperare gli articoli in questo momento. Riprova tra qualche istante.
              </p>
            </div>
          </div>
        )}

        {loading && !isSavedTab ? (
          <div className="grid gap-6 md:grid-cols-2">
            {[1, 2, 3, 4].map((skeleton) => (
              <div
                key={skeleton}
                className="h-56 animate-pulse rounded-lg border border-stone-200 bg-stone-100"
              />
            ))}
          </div>
        ) : displayedArticles.length === 0 ? (
          <div className="rounded-lg border border-stone-300 bg-white p-10 text-center">
            <Newspaper className="mx-auto h-10 w-10 text-stone-400" />
            <h2 className="mt-3 font-serif text-2xl font-bold text-ink">
              {isSavedTab ? "Nessun articolo salvato" : "Nessun articolo trovato"}
            </h2>
            <p className="mt-1 text-sm text-muted">
              {isSavedTab
                ? "Clicca su 'Salva' in qualsiasi notizia per ritrovarla qui e leggerla con calma."
                : "Prova a cambiare categoria, dossier o criterio di ricerca."}
            </p>
          </div>
        ) : (
          <div className="space-y-10">
            {showBriefing && (
              <section className="rounded-xl border border-stone-300 bg-white p-5 sm:p-6 shadow-sm">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-stone-200 pb-4">
                  <div className="flex items-center gap-2">
                    <Sparkles className="h-5 w-5 text-accent" />
                    <div>
                      <h2 className="font-serif text-xl font-bold text-ink">
                        L&apos;Edizione in 60 secondi
                      </h2>
                      <p className="text-xs text-muted">
                        I fatti essenziali di oggi verificati su più testate indipendenti
                      </p>
                    </div>
                  </div>
                  <AudioReaderButton text={briefingAudioText} label="Ascolta rassegna" />
                </div>

                <div className="mt-4 grid gap-4 md:grid-cols-2 lg:grid-cols-4">
                  {briefingItems.map((item, idx) => (
                    <Link
                      key={item.id}
                      href={`/article/${item.slug}`}
                      className="group flex flex-col justify-between rounded-lg border border-stone-200 bg-paper p-3.5 transition-colors hover:border-ink"
                    >
                      <div>
                        <div className="flex items-center justify-between gap-2 text-[11px]">
                          <span className="font-bold text-accent">
                            0{idx + 1} • {item.category_label.split(" ")[0]}
                          </span>
                          <span className="font-semibold text-emerald-800">
                            {item.verification_score}/100
                          </span>
                        </div>
                        <h3 className="mt-1.5 line-clamp-2 font-serif text-sm font-bold leading-snug text-ink group-hover:text-accent transition-colors">
                          {item.title}
                        </h3>
                        <p className="mt-1.5 line-clamp-2 text-xs leading-relaxed text-stone-600">
                          {item.summary}
                        </p>
                      </div>
                      <span className="mt-2 inline-flex items-center gap-1 text-[11px] font-semibold text-accent">
                        Approfondisci
                        <ArrowRight className="h-3 w-3" />
                      </span>
                    </Link>
                  ))}
                </div>
              </section>
            )}

            {leadArticle && (
              <section className="editorial-rule pt-6">
                <div className="grid gap-6 rounded-xl border border-stone-300 bg-white p-6 shadow-sm lg:grid-cols-12">
                  <div className="lg:col-span-8 flex flex-col justify-between">
                    <div>
                      <div className="flex flex-wrap items-center gap-2.5">
                        <span className="text-xs font-bold uppercase tracking-wider text-accent">
                          Apertura • {leadArticle.category_label}
                        </span>
                        {(() => {
                          const badge = consensusBadgeStyle(leadArticle.consensus_level);
                          return (
                            <span
                              className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${badge.bg} ${badge.text} ${badge.border}`}
                            >
                              <ShieldCheck className="h-3.5 w-3.5" />
                              {badge.label} • {leadArticle.verification_score}%
                            </span>
                          );
                        })()}
                        {leadArticle.topic_tag && (
                          <button
                            type="button"
                            onClick={() => {
                              setSelectedCategory("all");
                              setSelectedTopic(leadArticle.topic_tag || "");
                            }}
                            className="inline-flex items-center gap-1 rounded-full bg-stone-100 px-2.5 py-0.5 text-xs font-medium text-stone-700 hover:bg-stone-200"
                          >
                            <Hash className="h-3 w-3 text-accent" />
                            {leadArticle.topic_tag}
                          </button>
                        )}
                        {leadArticle.updated_at && (
                          <span className="rounded-full border border-sky-300 bg-sky-50 px-2 py-0.5 text-[11px] font-semibold text-sky-800">
                            Aggiornato
                          </span>
                        )}
                      </div>

                      <Link href={`/article/${leadArticle.slug}`}>
                        <h2 className="mt-3 font-serif text-3xl font-bold leading-tight text-ink hover:text-accent transition-colors sm:text-4xl">
                          {leadArticle.title}
                        </h2>
                      </Link>
                      <p className="mt-2 text-base font-medium text-stone-600">
                        {leadArticle.subtitle}
                      </p>
                      <p className="mt-4 text-sm leading-relaxed text-stone-700">
                        {leadArticle.summary}
                      </p>
                    </div>

                    <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-stone-200 pt-4">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="text-xs font-medium text-muted">Fonti confrontate:</span>
                        {leadArticle.outlets.map((outlet) => (
                          <span
                            key={outlet}
                            className="rounded bg-stone-100 px-2 py-0.5 text-xs font-medium text-stone-700"
                          >
                            {outlet}
                          </span>
                        ))}
                      </div>
                      <div className="flex items-center gap-3">
                        <BookmarkButton article={leadArticle} />
                        <Link
                          href={`/article/${leadArticle.slug}`}
                          className="inline-flex items-center gap-1.5 text-sm font-semibold text-accent hover:underline"
                        >
                          Leggi dossier e verifica
                          <ArrowRight className="h-4 w-4" />
                        </Link>
                      </div>
                    </div>
                  </div>

                  <div className="lg:col-span-4 rounded-lg border border-stone-200 bg-paper p-4">
                    <p className="text-xs font-bold uppercase tracking-wider text-stone-500">
                      Fatti Confermati dal Confronto
                    </p>
                    <ul className="mt-3 space-y-2.5">
                      {leadArticle.verified_facts.slice(0, 3).map((fact, idx) => (
                        <li
                          key={idx}
                          className="flex items-start gap-2 text-xs leading-relaxed text-stone-700"
                        >
                          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
                          <span>{fact}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </section>
            )}

            {secondaryArticles.length > 0 && (
              <section className="border-t border-stone-300 pt-8">
                <h3 className="mb-5 font-serif text-2xl font-bold text-ink">
                  Le altre notizie verificate
                </h3>
                <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
                  {secondaryArticles.map((article) => {
                    const badge = consensusBadgeStyle(article.consensus_level);
                    return (
                      <article
                        key={article.id}
                        className="flex flex-col justify-between rounded-xl border border-stone-300 bg-white p-5 transition-shadow hover:shadow-md"
                      >
                        <div>
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-[11px] font-bold uppercase tracking-wider text-accent">
                              {article.category_label}
                            </span>
                            <span
                              className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${badge.bg} ${badge.text} ${badge.border}`}
                            >
                              {article.verification_score}% • {article.sources_count} fonti
                            </span>
                          </div>

                          <div className="mt-2 flex flex-wrap items-center gap-1.5">
                            {article.topic_tag && (
                              <button
                                type="button"
                                onClick={() => {
                                  setSelectedCategory("all");
                                  setSelectedTopic(article.topic_tag || "");
                                }}
                                className="inline-flex items-center gap-1 rounded-full bg-stone-100 px-2 py-0.5 text-[10px] font-medium text-stone-700 hover:bg-stone-200"
                              >
                                <Hash className="h-2.5 w-2.5 text-accent" />
                                {article.topic_tag}
                              </button>
                            )}
                            {article.updated_at && (
                              <span className="rounded-full border border-sky-300 bg-sky-50 px-2 py-0.5 text-[10px] font-semibold text-sky-800">
                                Aggiornato
                              </span>
                            )}
                          </div>

                          <Link href={`/article/${article.slug}`}>
                            <h4 className="mt-2.5 font-serif text-xl font-bold leading-snug text-ink hover:text-accent transition-colors">
                              {article.title}
                            </h4>
                          </Link>
                          <p className="mt-2 line-clamp-3 text-sm leading-relaxed text-stone-600">
                            {article.summary}
                          </p>
                        </div>

                        <div className="mt-5 border-t border-stone-200 pt-3">
                          <div className="flex flex-wrap gap-1.5">
                            {article.outlets.map((outlet) => (
                              <span
                                key={outlet}
                                className="rounded bg-stone-100 px-2 py-0.5 text-[11px] font-medium text-stone-700"
                              >
                                {outlet}
                              </span>
                            ))}
                          </div>
                          <div className="mt-3 flex items-center justify-between text-xs">
                            <span className="text-muted">
                              {new Date(article.published_at).toLocaleDateString("it-IT", {
                                timeZone: "Europe/Rome",
                              })}
                            </span>
                            <div className="flex items-center gap-2">
                              <BookmarkButton article={article} compact />
                              <Link
                                href={`/article/${article.slug}`}
                                className="inline-flex items-center gap-1 font-semibold text-accent hover:underline"
                              >
                                Verifica fonti
                                <ArrowRight className="h-3.5 w-3.5" />
                              </Link>
                            </div>
                          </div>
                        </div>
                      </article>
                    );
                  })}
                </div>
              </section>
            )}

            {hasMore && (
              <div className="pt-2 text-center">
                <button
                  type="button"
                  onClick={handleLoadMore}
                  disabled={loadingMore}
                  className="inline-flex items-center gap-2 rounded-full border border-stone-400 bg-white px-6 py-2.5 text-sm font-semibold text-ink transition-colors hover:border-ink hover:bg-stone-100 disabled:opacity-50"
                >
                  {loadingMore ? "Caricamento..." : "Carica altri articoli"}
                </button>
              </div>
            )}
          </div>
        )}
      </main>
    </>
  );
}
