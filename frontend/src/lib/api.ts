export interface KeyMetric {
  value: string;
  label: string;
}

export interface SourceItem {
  id: number;
  outlet_name: string;
  url: string;
  original_title: string;
  extracted_snippet: string;
  accessed_via_browser: boolean;
  scraped_at: string;
  source_tier?: number;
  source_tier_label?: string;
}

export interface ArticleCard {
  id: number;
  slug: string;
  category: string;
  category_label: string;
  title: string;
  subtitle: string;
  summary: string;
  verification_score: number;
  consensus_level: "alto" | "medio" | "parziale" | string;
  verified_facts: string[];
  sources_count: number;
  outlets: string[];
  published_at: string;
  topic_tag?: string;
  updated_at?: string | null;
}

export interface ArticleDetail extends ArticleCard {
  content_markdown: string;
  single_source_claims: string[];
  discrepancies: string[];
  framing_comparison?: string[];
  key_metrics?: KeyMetric[];
  sources: SourceItem[];
}

export interface NewsroomStatus {
  llm_provider: string;
  llm_model: string;
  schedule_interval_minutes: number;
  is_running: boolean;
  last_edition_at: string | null;
  last_edition_status: string | null;
  last_provider_used: string | null;
  next_run_at: string | null;
  total_articles: number;
  articles_by_category: Record<string, number>;
  scheduler_enabled?: boolean;
}

export const SITE_URL = (
  process.env.NEXT_PUBLIC_SITE_URL || "http://localhost:3000"
).replace(/\/$/, "");

export function getApiBase(): string {
  if (typeof window !== "undefined") {
    return "";
  }
  return (
    process.env.BACKEND_INTERNAL_URL ||
    process.env.NEXT_PUBLIC_API_URL ||
    "http://127.0.0.1:8000"
  ).replace(/\/$/, "");
}

async function fetchWithTimeout(
  url: string,
  options: RequestInit = {},
  timeoutMs = 8000
): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, {
      ...options,
      cache: "no-store",
      signal: controller.signal,
    });
  } finally {
    clearTimeout(timer);
  }
}

export const CATEGORY_TABS = [
  { key: "all", label: "Tutte le Notizie" },
  { key: "tech_ai", label: "Tech, AI & Innovazione" },
  { key: "economia", label: "Economia, Finanza & Mercati" },
  { key: "attualita", label: "Attualità & Cronaca" },
] as const;

export interface FetchArticlesPageOptions {
  category?: string;
  topic?: string;
  search?: string;
  limit?: number;
  offset?: number;
  excludeSlug?: string;
}

export async function fetchArticlesPage(
  opts: FetchArticlesPageOptions = {}
): Promise<{ articles: ArticleCard[]; total: number; offline: boolean }> {
  const {
    category = "all",
    topic = "",
    search = "",
    limit = 12,
    offset = 0,
    excludeSlug = "",
  } = opts;
  const params = new URLSearchParams();
  if (category && category !== "all") params.set("category", category);
  if (topic.trim()) params.set("topic", topic.trim());
  if (search.trim()) params.set("search", search.trim());
  if (excludeSlug.trim()) params.set("exclude_slug", excludeSlug.trim());
  params.set("limit", String(limit));
  params.set("offset", String(offset));

  try {
    const res = await fetchWithTimeout(
      `${getApiBase()}/api/articles?${params.toString()}`
    );
    if (!res.ok) return { articles: [], total: 0, offline: true };
    const articles = (await res.json()) as ArticleCard[];
    const headerTotal = Number(res.headers.get("X-Total-Count"));
    const total = Number.isFinite(headerTotal) && headerTotal >= 0
      ? headerTotal
      : articles.length;
    return { articles, total, offline: false };
  } catch {
    return { articles: [], total: 0, offline: true };
  }
}

export async function fetchArticles(
  category = "all",
  search = ""
): Promise<{ articles: ArticleCard[]; offline: boolean }> {
  const res = await fetchArticlesPage({ category, search, limit: 20, offset: 0 });
  return { articles: res.articles, offline: res.offline };
}

export async function fetchArticleDetail(
  idOrSlug: string
): Promise<{ article: ArticleDetail | null; offline: boolean }> {
  try {
    const res = await fetchWithTimeout(
      `${getApiBase()}/api/articles/${encodeURIComponent(idOrSlug)}`
    );
    if (res.status === 404) return { article: null, offline: false };
    if (!res.ok) return { article: null, offline: true };
    return { article: (await res.json()) as ArticleDetail, offline: false };
  } catch {
    return { article: null, offline: true };
  }
}

export async function fetchStatus(): Promise<NewsroomStatus | null> {
  try {
    const res = await fetchWithTimeout(`${getApiBase()}/api/status`);
    if (!res.ok) return null;
    return (await res.json()) as NewsroomStatus;
  } catch {
    return null;
  }
}

export function estimateReadingMinutes(markdown: string): number {
  const words = markdown
    .replace(/[#*_`>\[\]()-]/g, " ")
    .trim()
    .split(/\s+/)
    .filter(Boolean).length;
  return Math.max(1, Math.round(words / 200));
}

export function extractDisplayDomain(url: string): string {
  try {
    const parsed = new URL(url);
    const host = parsed.hostname.replace(/^www\./, "");
    if (host.includes("vertexaisearch.cloud.google.com")) {
      return "Fonte verificata";
    }
    return host || "Fonte web";
  } catch {
    return "Fonte web";
  }
}

export function tierBadgeStyle(tier?: number): {
  label: string;
  bg: string;
  text: string;
  border: string;
} {
  if (tier === 1) {
    return {
      label: "Tier 1 • Agenzia / Istituzione",
      bg: "bg-emerald-50",
      text: "text-emerald-800",
      border: "border-emerald-300",
    };
  }
  if (tier === 2) {
    return {
      label: "Tier 2 • Testata Principale",
      bg: "bg-sky-50",
      text: "text-sky-800",
      border: "border-sky-300",
    };
  }
  return {
    label: "Tier 3 • Specialistica",
    bg: "bg-stone-100",
    text: "text-stone-700",
    border: "border-stone-300",
  };
}

export function consensusBadgeStyle(level: string): {
  label: string;
  bg: string;
  text: string;
  border: string;
} {
  switch (level) {
    case "alto":
      return {
        label: "Consenso Alto",
        bg: "bg-emerald-50",
        text: "text-emerald-800",
        border: "border-emerald-300",
      };
    case "medio":
      return {
        label: "Consenso Medio",
        bg: "bg-amber-50",
        text: "text-amber-800",
        border: "border-amber-300",
      };
    default:
      return {
        label: "Verifica Parziale",
        bg: "bg-stone-100",
        text: "text-stone-700",
        border: "border-stone-300",
      };
  }
}
