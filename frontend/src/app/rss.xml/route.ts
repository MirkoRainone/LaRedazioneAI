import { SITE_URL, fetchArticlesPage } from "@/lib/api";

export const dynamic = "force-dynamic";

function escapeXml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

export async function GET() {
  const { articles } = await fetchArticlesPage({ limit: 30, offset: 0 });

  const itemsXml = articles
    .map((article) => {
      const link = `${SITE_URL}/article/${article.slug}`;
      const pubDate = new Date(article.published_at).toUTCString();
      return `    <item>
      <title>${escapeXml(article.title)}</title>
      <link>${escapeXml(link)}</link>
      <guid isPermaLink="true">${escapeXml(link)}</guid>
      <pubDate>${escapeXml(pubDate)}</pubDate>
      <category>${escapeXml(article.category_label)}</category>
      <description>${escapeXml(article.summary)}</description>
    </item>`;
    })
    .join("\n");

  const rssXml = `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>La Redazione AI — Quotidiano Verificato Multi-Fonte</title>
    <link>${escapeXml(SITE_URL)}</link>
    <description>Notizie su Tech &amp; AI, Economia e Attualità verificate su più testate indipendenti.</description>
    <language>it-IT</language>
    <atom:link href="${escapeXml(SITE_URL)}/rss.xml" rel="self" type="application/rss+xml" />
${itemsXml}
  </channel>
</rss>
`;

  return new Response(rssXml, {
    headers: {
      "Content-Type": "application/rss+xml; charset=utf-8",
      "Cache-Control": "public, s-maxage=300, stale-while-revalidate=600",
    },
  });
}
