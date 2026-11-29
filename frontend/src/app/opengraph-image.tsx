import { ImageResponse } from "next/og";

export const runtime = "edge";
export const alt = "La Redazione AI — Quotidiano Verificato Multi-Fonte";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function OpenGraphImage() {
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
          padding: "56px 64px",
          borderTop: "12px solid #991B1B",
        }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            borderBottom: "2px solid #D6D3D1",
            paddingBottom: "20px",
          }}
        >
          <span
            style={{
              fontSize: 22,
              fontWeight: 700,
              letterSpacing: "0.2em",
              color: "#991B1B",
            }}
          >
            FACT-CHECKING MULTI-FONTE
          </span>
          <span style={{ fontSize: 20, color: "#57534E" }}>
            Tech &amp; AI • Economia • Attualità
          </span>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: "18px" }}>
          <div style={{ fontSize: 72, fontWeight: 800, fontFamily: "Georgia, serif" }}>
            LA REDAZIONE AI
          </div>
          <div style={{ fontSize: 30, color: "#44403C", lineHeight: 1.35 }}>
            Ogni notizia confrontata su più testate indipendenti, con indice di consenso e fonti
            originali verificabili.
          </div>
        </div>

        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            borderTop: "2px solid #D6D3D1",
            paddingTop: "20px",
            fontSize: 20,
            color: "#166534",
            fontWeight: 600,
          }}
        >
          <span>Verifica incrociata trasparente • Edizione Italiana</span>
          <span style={{ color: "#57534E" }}>Redazione Antigravity</span>
        </div>
      </div>
    ),
    { ...size }
  );
}
