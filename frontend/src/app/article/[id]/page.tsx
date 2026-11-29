import type { Metadata } from "next";
import Link from "next/link";
import { notFound, permanentRedirect } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  Clock,
  ExternalLink,
  Globe,
  Hash,
  Info,
  Newspaper,
  ShieldCheck,
} from "lucide-react";
import {
  SITE_URL,
  consensusBadgeStyle,
  estimateReadingMinutes,
  extractDisplayDomain,
  fetchArticleDetail,
  fetchArticlesPage,
  fetchStatus,
  tierBadgeStyle,
} from "@/lib/api";
import { NewsHeader } from "@/components/NewsHeader";
import { MarkdownArticle } from "@/components/MarkdownArticle";
import { ShareBar } from "@/components/ShareBar";
import { AudioReaderButton } from "@/components/AudioReaderButton";
import { BookmarkButton } from "@/components/BookmarkButton";

export const dynamic = "force-dynamic";

interface ArticlePageProps {
  params: { id: string };
}

export async function generateMetadata({ params }: ArticlePageProps): Promise<Metadata> {
  const { article } = await fetchArticleDetail(params.id);
  if (!article) {
    return {
      title: "Articolo non trovato",
      description: "L'articolo richiesto non è disponibile su La Redazione AI.",
    };
  }

  const canonicalPath = `/article/${article.slug}`;
  return {
    title: article.title,
    description: article.summary,
    alternates: {
      canonical: canonicalPath,
    },
    openGraph: {
      type: "article",
      locale: "it_IT",
      url: `${SITE_URL}${canonicalPath}`,
      title: article.title,
      description: article.summary,
      publishedTime: article.published_at,
      section: article.category_label,
    },
    twitter: {
      card: "summary_large_image",
      title: article.title,
      description: article.summary,
    },
  };
}

export default async function ArticleDetailPage({ params }: ArticlePageProps) {
  const [{ article, offline }, status] = await Promise.all([
    fetchArticleDetail(params.id),
    fetchStatus(),
  ]);

  if (!article && !offline) {
    notFound();
  }

  if (article && /^\d+$/.test(params.id) && article.slug && params.id !== article.slug) {
    permanentRedirect(`/article/${article.slug}`);
  }

  const [relatedResult, dossierResult] = article
    ? await Promise.all([
        fetchArticlesPage({
          category: article.category,
          excludeSlug: article.slug,
          limit: 3,
          offset: 0,
        }),
        article.topic_tag
          ? fetchArticlesPage({
              topic: article.topic_tag,
              excludeSlug: article.slug,
              limit: 3,
              offset: 0,
            })
          : Promise.resolve({ articles: [] }),
      ])
    : [{ articles: [] }, { articles: [] }];

  const articleUrl = article ? `${SITE_URL}/article/${article.slug}` : SITE_URL;
  const readingMinutes = article ? estimateReadingMinutes(article.content_markdown) : 1;

  const jsonLd = article
    ? {
        "@context": "https://schema.org",
        "@type": "NewsArticle",
        headline: article.title,
        description: article.summary,
        datePublished: article.published_at,
        ...(article.updated_at ? { dateModified: article.updated_at } : {}),
        articleSection: article.category_label,
        inLanguage: "it-IT",
        mainEntityOfPage: articleUrl,
        author: {
          "@type": "Organization",
          name: "La Redazione AI",
        },
        publisher: {
          "@type": "Organization",
          name: "La Redazione AI",
          url: SITE_URL,
        },
      }
    : null;

  return (
    <div className="flex flex-1 flex-col bg-paper">
      <NewsHeader status={status} />

      {jsonLd && (
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
        />
      )}

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-sm font-semibold text-stone-700 hover:text-accent"
        >
          <ArrowLeft className="h-4 w-4" />
          Torna alla Prima Pagina
        </Link>

        {!article ? (
          <div className="mt-6 rounded-xl border border-stone-300 bg-white p-8 text-center">
            <h2 className="font-serif text-2xl font-bold text-ink">
              Servizio temporaneamente non disponibile
            </h2>
            <p className="mt-2 text-sm text-muted">
              Impossibile contattare il server editoriale in questo momento. Riprova tra poco.
            </p>
          </div>
        ) : (
          <>
            <div className="mt-6 grid gap-8 lg:grid-cols-12">
              <article className="lg:col-span-7 rounded-xl border border-stone-300 bg-white p-6 sm:p-8 shadow-sm">
                <div className="flex flex-wrap items-center gap-2.5 text-xs">
                  <span className="font-bold uppercase tracking-wider text-accent">
                    {article.category_label}
                  </span>
                  {article.topic_tag && (
                    <Link
                      href={`/?topic=${encodeURIComponent(article.topic_tag)}`}
                      className="inline-flex items-center gap-1 rounded-full bg-stone-100 px-2.5 py-0.5 font-medium text-stone-700 hover:bg-stone-200"
                    >
                      <Hash className="h-3 w-3 text-accent" />
                      {article.topic_tag}
                    </Link>
                  )}
                  <span className="text-stone-300">•</span>
                  <span className="text-muted">
                    Pubblicato il{" "}
                    {new Date(article.published_at).toLocaleString("it-IT", {
                      day: "2-digit",
                      month: "long",
                      year: "numeric",
                      hour: "2-digit",
                      minute: "2-digit",
                      timeZone: "Europe/Rome",
                    })}
                  </span>
                  {article.updated_at && (
                    <span className="rounded-full border border-sky-300 bg-sky-50 px-2 py-0.5 text-[11px] font-semibold text-sky-800">
                      Aggiornato{" "}
                      {new Date(article.updated_at).toLocaleString("it-IT", {
                        day: "2-digit",
                        month: "short",
                        hour: "2-digit",
                        minute: "2-digit",
                        timeZone: "Europe/Rome",
                      })}
                    </span>
                  )}
                  <span className="text-stone-300">•</span>
                  <span className="inline-flex items-center gap-1 text-muted">
                    <Clock className="h-3.5 w-3.5" />
                    {readingMinutes} min di lettura
                  </span>
                </div>

                <h1 className="mt-3 font-serif text-3xl font-bold leading-tight text-ink sm:text-4xl">
                  {article.title}
                </h1>
                <p className="mt-3 text-lg font-medium text-stone-600">{article.subtitle}</p>

                <div className="mt-4 flex flex-wrap items-center gap-2.5">
                  <AudioReaderButton
                    label="Ascolta articolo"
                    text={`${article.title}. ${article.subtitle}. ${article.summary}. ${article.content_markdown}`}
                  />
                  <BookmarkButton article={article} />
                </div>

                <div className="mt-4">
                  <ShareBar url={articleUrl} title={article.title} />
                </div>

                <div className="my-6 border-y border-stone-200 bg-paper/70 px-4 py-3 text-sm text-stone-700">
                  <span className="font-semibold text-ink">In sintesi: </span>
                  {article.summary}
                </div>

                <MarkdownArticle markdown={article.content_markdown} />
              </article>

              <aside className="lg:col-span-5 space-y-6">
                <section className="rounded-xl border border-stone-300 bg-white p-5 shadow-sm">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <ShieldCheck className="h-5 w-5 text-emerald-700" />
                      <h2 className="font-serif text-xl font-bold text-ink">
                        Dietro la Notizia — Verifica AI
                      </h2>
                    </div>
                  </div>

                  {(() => {
                    const badge = consensusBadgeStyle(article.consensus_level);
                    return (
                      <div className="mt-4 rounded-lg border border-stone-200 bg-paper p-4">
                        <div className="flex items-center justify-between">
                          <span
                            className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${badge.bg} ${badge.text} ${badge.border}`}
                          >
                            {badge.label}
                          </span>
                          <span className="text-lg font-bold text-ink">
                            {article.verification_score}/100
                          </span>
                        </div>
                        <div className="mt-2.5 h-2.5 w-full overflow-hidden rounded-full bg-stone-200">
                          <div
                            className="h-full rounded-full bg-emerald-600 transition-all"
                            style={{
                              width: `${Math.min(100, Math.max(0, article.verification_score))}%`,
                            }}
                          />
                        </div>
                        <p className="mt-2 text-xs text-muted">
                          Calcolato confrontando {article.sources_count} fonti indipendenti.{" "}
                          <Link href="/metodologia" className="font-semibold text-accent hover:underline">
                            Come funziona
                          </Link>
                        </p>
                      </div>
                    );
                  })()}

                  {article.key_metrics && article.key_metrics.length > 0 && (
                    <div className="mt-5 border-t border-stone-200 pt-4">
                      <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-ink">
                        <BarChart3 className="h-3.5 w-3.5 text-accent" />
                        <span>I Numeri Chiave</span>
                      </div>
                      <div className="mt-2.5 grid grid-cols-2 gap-2.5">
                        {article.key_metrics.map((metric, idx) => (
                          <div
                            key={idx}
                            className="rounded-lg border border-stone-200 bg-paper px-3 py-2"
                          >
                            <p className="font-serif text-base font-bold text-ink">
                              {metric.value}
                            </p>
                            <p className="text-[11px] text-muted">{metric.label}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="mt-5 space-y-4">
                    <div>
                      <h3 className="text-xs font-bold uppercase tracking-wider text-emerald-800">
                        Fatti Confermati da Più Fonti
                      </h3>
                      {article.verified_facts.length > 0 ? (
                        <ul className="mt-2 space-y-2">
                          {article.verified_facts.map((fact, idx) => (
                            <li
                              key={idx}
                              className="flex items-start gap-2 text-xs leading-relaxed text-stone-700"
                            >
                              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
                              <span>{fact}</span>
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p className="mt-1 text-xs text-muted">
                          Nessun fatto incrociato multi-fonte rilevato.
                        </p>
                      )}
                    </div>

                    {article.framing_comparison && article.framing_comparison.length > 0 && (
                      <div className="border-t border-stone-200 pt-4">
                        <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-stone-700">
                          <Newspaper className="h-3.5 w-3.5 text-accent" />
                          <span>Il Taglio delle Testate (Framing)</span>
                        </div>
                        <ul className="mt-2 space-y-2">
                          {article.framing_comparison.map((item, idx) => (
                            <li
                              key={idx}
                              className="rounded border border-stone-200 bg-paper px-2.5 py-2 text-xs leading-relaxed text-stone-700"
                            >
                              {item}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {article.single_source_claims.length > 0 && (
                      <div className="border-t border-stone-200 pt-4">
                        <h3 className="text-xs font-bold uppercase tracking-wider text-amber-800">
                          Dettagli a Fonte Singola
                        </h3>
                        <ul className="mt-2 space-y-2">
                          {article.single_source_claims.map((claim, idx) => (
                            <li
                              key={idx}
                              className="flex items-start gap-2 text-xs leading-relaxed text-stone-700"
                            >
                              <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                              <span>{claim}</span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {article.discrepancies.length > 0 && (
                      <div className="border-t border-stone-200 pt-4">
                        <h3 className="text-xs font-bold uppercase tracking-wider text-accent">
                          Discrepanze / Note di Attenzione
                        </h3>
                        <ul className="mt-2 space-y-2">
                          {article.discrepancies.map((disc, idx) => (
                            <li
                              key={idx}
                              className="flex items-start gap-2 text-xs leading-relaxed text-stone-700"
                            >
                              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
                              <span>{disc}</span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                </section>

                <section className="rounded-xl border border-stone-300 bg-white p-5 shadow-sm">
                  <div className="flex items-center gap-2">
                    <Globe className="h-5 w-5 text-accent" />
                    <h2 className="font-serif text-xl font-bold text-ink">
                      Fonti Consultate ({article.sources.length})
                    </h2>
                  </div>
                  <div className="mt-4 space-y-3">
                    {article.sources.map((src) => {
                      const tierStyle = tierBadgeStyle(src.source_tier);
                      return (
                        <div
                          key={src.id}
                          className="rounded-lg border border-stone-200 bg-paper p-3.5"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="text-xs font-bold uppercase tracking-wide text-ink">
                              {src.outlet_name}
                            </span>
                            <span className="rounded bg-stone-200 px-2 py-0.5 text-[10px] font-semibold text-stone-700">
                              {extractDisplayDomain(src.url)}
                            </span>
                          </div>
                          <div className="mt-1.5">
                            <span
                              className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold ${tierStyle.bg} ${tierStyle.text} ${tierStyle.border}`}
                            >
                              {src.source_tier_label || tierStyle.label}
                            </span>
                          </div>
                          <p className="mt-2 text-sm font-semibold text-stone-900">
                            {src.original_title}
                          </p>
                          <p className="mt-1.5 text-xs leading-relaxed text-stone-600">
                            {src.extracted_snippet}
                          </p>
                          <a
                            href={src.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-accent hover:underline"
                          >
                            Apri fonte originale
                            <ExternalLink className="h-3 w-3" />
                          </a>
                        </div>
                      );
                    })}
                  </div>
                </section>
              </aside>
            </div>

            {dossierResult.articles.length > 0 && article.topic_tag && (
              <section className="mt-12 border-t border-stone-300 pt-8">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="flex items-center gap-2 font-serif text-2xl font-bold text-ink">
                    <Hash className="h-5 w-5 text-accent" />
                    Segui la vicenda • Dossier {article.topic_tag}
                  </h2>
                  <Link
                    href={`/?topic=${encodeURIComponent(article.topic_tag)}`}
                    className="text-xs font-semibold text-accent hover:underline"
                  >
                    Vedi tutto il dossier
                  </Link>
                </div>
                <div className="mt-5 grid gap-5 md:grid-cols-3">
                  {dossierResult.articles.map((item) => (
                    <article
                      key={item.id}
                      className="flex flex-col justify-between rounded-xl border border-stone-300 bg-white p-5 hover:shadow-md transition-shadow"
                    >
                      <div>
                        <span className="text-[11px] font-medium text-muted">
                          {new Date(item.published_at).toLocaleDateString("it-IT", {
                            day: "2-digit",
                            month: "short",
                            year: "numeric",
                            timeZone: "Europe/Rome",
                          })}
                        </span>
                        <Link href={`/article/${item.slug}`}>
                          <h3 className="mt-1.5 font-serif text-lg font-bold leading-snug text-ink hover:text-accent transition-colors">
                            {item.title}
                          </h3>
                        </Link>
                        <p className="mt-2 line-clamp-2 text-xs leading-relaxed text-stone-600">
                          {item.summary}
                        </p>
                      </div>
                      <Link
                        href={`/article/${item.slug}`}
                        className="mt-4 inline-flex items-center gap-1 text-xs font-semibold text-accent hover:underline"
                      >
                        Leggi puntata
                        <ArrowRight className="h-3.5 w-3.5" />
                      </Link>
                    </article>
                  ))}
                </div>
              </section>
            )}

            {relatedResult.articles.length > 0 && (
              <section className="mt-12 border-t border-stone-300 pt-8">
                <h2 className="font-serif text-2xl font-bold text-ink">
                  Altre notizie in {article.category_label}
                </h2>
                <div className="mt-5 grid gap-5 md:grid-cols-3">
                  {relatedResult.articles.map((rel) => {
                    const relBadge = consensusBadgeStyle(rel.consensus_level);
                    return (
                      <article
                        key={rel.id}
                        className="flex flex-col justify-between rounded-xl border border-stone-300 bg-white p-5 hover:shadow-md transition-shadow"
                      >
                        <div>
                          <span
                            className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold ${relBadge.bg} ${relBadge.text} ${relBadge.border}`}
                          >
                            {rel.verification_score}% • {rel.sources_count} fonti
                          </span>
                          <Link href={`/article/${rel.slug}`}>
                            <h3 className="mt-2.5 font-serif text-lg font-bold leading-snug text-ink hover:text-accent transition-colors">
                              {rel.title}
                            </h3>
                          </Link>
                          <p className="mt-2 line-clamp-2 text-xs leading-relaxed text-stone-600">
                            {rel.summary}
                          </p>
                        </div>
                        <Link
                          href={`/article/${rel.slug}`}
                          className="mt-4 inline-flex items-center gap-1 text-xs font-semibold text-accent hover:underline"
                        >
                          Leggi articolo
                          <ArrowRight className="h-3.5 w-3.5" />
                        </Link>
                      </article>
                    );
                  })}
                </div>
              </section>
            )}
          </>
        )}
      </main>
    </div>
  );
}
