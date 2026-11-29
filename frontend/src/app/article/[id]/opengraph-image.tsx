import { ImageResponse } from "next/og";
import { fetchArticleDetail } from "@/lib/api";

export const runtime = "edge";
export const dynamic = "force-dynamic";
export const alt = "Articolo verificato — La Redazione AI";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default async function ArticleOgImage({
  params,
}: {
  params: { id: string };
}) {
  const { article } = await fetchArticleDetail(params.id);

  const title = article?.title || "La Redazione AI — Notizia Verificata";
  const category = article?.category_label || "Inchiesta Verificata";
  const score = article?.verification_score ?? 90;
  const sourcesCount = article?.sources_count ?? 3;
  const outlets = article?.outlets.slice(0, 3).join(" • ") || "Fonti indipendenti";

  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          backgroundColor: "#FAF8F5",
          color: "#161616",
          padding: "52px 60px",
          borderTop: "12px solid #991B1B",
        }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
          }}
        >
          <span
            style={{
              fontSize: 22,
              fontWeight: 700,
              letterSpacing: "0.14em",
              color: "#991B1B",
            }}
          >
            {category.toUpperCase()}
          </span>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              backgroundColor: "#ECFDF5",
              color: "#166534",
              border: "2px solid #6EE7B7",
              borderRadius: "999px",
              padding: "8px 20px",
              fontSize: 22,
              fontWeight: 700,
            }}
          >
            Consenso {score}/100 • {sourcesCount} fonti
          </div>
        </div>

        <div
          style={{
            display: "flex",
            flexDirection: "column",
            gap: "16px",
          }}
        >
          <div
            style={{
              fontSize: title.length > 90 ? 44 : 52,
              fontWeight: 800,
              lineHeight: 1.18,
              fontFamily: "Georgia, serif",
            }}
          >
            {title}
          </div>
        </div>

        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            borderTop: "2px solid #D6D3D1",
            paddingTop: "20px",
            fontSize: 21,
            color: "#57534E",
          }}
        >
          <span style={{ fontWeight: 800, color: "#161616", fontFamily: "Georgia, serif" }}>
            LA REDAZIONE AI
          </span>
          <span>Fonti: {outlets}</span>
        </div>
      </div>
    ),
    { ...size }
  );
}
