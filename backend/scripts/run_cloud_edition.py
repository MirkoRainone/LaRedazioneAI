"""Lightweight cloud edition runner for GitHub Actions & Telegram /edizione."""

from __future__ import annotations

import argparse
import asyncio
import html
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.utils import (  # noqa: E402
    CATEGORIES,
    extract_fallback_framing,
    extract_fallback_key_metrics,
    get_source_tier,
    infer_topic_tag,
)
from scripts.fetch_candidates import (  # noqa: E402
    CLUSTERING_STOPWORDS,
    gather_candidates,
    is_promotional_or_offtopic,
)
from scripts.publish_edition import (  # noqa: E402
    format_telegram_digest,
    publish_to_api,
    resolve_payload_urls,
    send_telegram_notification,
)


async def find_corroboration_via_google_rss(
    client: httpx.AsyncClient,
    query: str,
    existing_outlets: set[str],
    max_extra: int = 2,
) -> list[dict[str, Any]]:
    """Find independent corroborating sources via Google News RSS using stdlib XML."""
    keywords = [
        w for w in re.findall(r"[A-Za-zÀ-ÿ0-9]{4,}", query)
        if w.lower() not in CLUSTERING_STOPWORDS
    ][:6]
    if not keywords:
        return []

    rss_url = f"https://news.google.com/rss/search?q={quote_plus(' '.join(keywords))}&hl=it&gl=IT&ceid=IT:it"
    extras: list[dict[str, Any]] = []
    try:
        resp = await client.get(rss_url, timeout=8.0)
        resp.raise_for_status()
        root = ET.fromstring(resp.text.strip())
        for item in root.findall(".//item"):
            raw_title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            desc = re.sub(r"<[^>]+>", " ", html.unescape(item.findtext("description") or "")).strip()
            source_el = item.find("source")
            outlet = (source_el.text or "").strip() if source_el is not None else ""
            source_home = (source_el.attrib.get("url") or "").strip() if source_el is not None else ""

            if not outlet and " - " in raw_title:
                raw_title, outlet = raw_title.rsplit(" - ", 1)
                raw_title = raw_title.strip()
                outlet = outlet.strip()

            if not raw_title or not link:
                continue
            if is_promotional_or_offtopic(raw_title, link, summary=desc):
                continue
            if outlet.lower() in {o.lower() for o in existing_outlets}:
                continue

            existing_outlets.add(outlet or "Fonte Web")
            extras.append(
                {
                    "outlet_name": outlet or "Fonte Web",
                    "tier": get_source_tier(outlet or "Fonte Web", source_home or link),
                    "title": raw_title,
                    "url": link,
                    "summary_hint": desc[:320],
                }
            )
            if len(extras) >= max_extra:
                break
    except Exception:
        pass
    return extras


def _build_deterministic_article(
    cluster: dict[str, Any],
    sources: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build a clean structured Italian article when GEMINI_API_KEY is absent or fails."""
    category = cluster["category"]
    category_label = CATEGORIES.get(category, category)
    topic_title = cluster["topic_title"]
    outlets = [s["outlet_name"] for s in sources]
    outlets_str = ", ".join(outlets)
    distinct = len(set(outlets))
    score = 84 if distinct >= 3 else (70 if distinct == 2 else 50)
    level = "alto" if distinct >= 3 else ("medio" if distinct == 2 else "parziale")

    lead_hint = next((s.get("summary_hint") for s in sources if s.get("summary_hint")), topic_title)
    verified_facts = [
        f"La notizia è riportata concordemente da {distinct} fonti indipendenti ({outlets_str})."
    ]
    for src in sources[:3]:
        if src.get("summary_hint"):
            verified_facts.append(f"[{src['outlet_name']}] {src['summary_hint']}")

    body_parts = [
        f"## Il punto ({category_label})",
        f"Secondo quanto riportato da **{outlets_str}**, {lead_hint}",
        "### Confronto tra le testate consultate",
    ]
    for src in sources:
        snippet = src.get("summary_hint") or src["title"]
        body_parts.append(f"- **{src['outlet_name']}**: *{src['title']}* — {snippet}")

    topic_tag = infer_topic_tag(category, topic_title)
    key_metrics = extract_fallback_key_metrics(verified_facts, lead_hint, score, distinct)
    framing = extract_fallback_framing(
        [{"outlet_name": s["outlet_name"], "original_title": s["title"], "url": s["url"]} for s in sources]
    )

    return {
        "category": category,
        "title": topic_title,
        "subtitle": f"Verifica incrociata su {distinct} fonti ({outlets_str})",
        "summary": f"Confronto tra {outlets_str}: {lead_hint}"[:420],
        "content_markdown": "\n\n".join(body_parts),
        "verification_score": score,
        "consensus_level": level,
        "verified_facts": verified_facts[:4],
        "single_source_claims": [],
        "discrepancies": [],
        "topic_tag": topic_tag,
        "framing_comparison": framing,
        "key_metrics": key_metrics,
        "sources": [
            {
                "outlet_name": s["outlet_name"],
                "url": s["url"],
                "original_title": s["title"],
                "extracted_snippet": s.get("summary_hint") or s["title"],
                "accessed_via_browser": False,
            }
            for s in sources
        ],
    }


def _normalize_llm_article(
    parsed: dict[str, Any],
    cluster: dict[str, Any],
    sources: list[dict[str, Any]],
) -> dict[str, Any]:
    """Normalize structured JSON returned by Gemini or Hugging Face into PublishArticleIn format."""
    level = str(parsed.get("consensus_level", "medio")).lower().strip()
    if level not in {"alto", "medio", "parziale"}:
        level = "medio"

    score = int(parsed.get("verification_score", 78))
    score = max(0, min(100, score))

    return {
        "category": cluster["category"],
        "is_promotional": bool(parsed.get("is_promotional", False)),
        "title": str(parsed.get("title") or cluster["topic_title"])[:280],
        "subtitle": str(parsed.get("subtitle") or "Verifica incrociata multi-fonte")[:480],
        "summary": str(parsed.get("summary") or cluster["topic_title"])[:500],
        "content_markdown": str(parsed.get("content_markdown") or ""),
        "verification_score": score,
        "consensus_level": level,
        "verified_facts": [str(x) for x in parsed.get("verified_facts", [])][:5],
        "single_source_claims": [str(x) for x in parsed.get("single_source_claims", [])][:4],
        "discrepancies": [str(x) for x in parsed.get("discrepancies", [])][:3],
        "topic_tag": str(
            parsed.get("topic_tag")
            or infer_topic_tag(cluster["category"], cluster["topic_title"])
        )[:100],
        "framing_comparison": [str(x) for x in parsed.get("framing_comparison", [])][:4],
        "key_metrics": [
            {"value": str(m.get("value", "")), "label": str(m.get("label", ""))}
            for m in parsed.get("key_metrics", [])
            if isinstance(m, dict) and m.get("value") and m.get("label")
        ][:4],
        "sources": [
            {
                "outlet_name": s["outlet_name"],
                "url": s["url"],
                "original_title": s["title"],
                "extracted_snippet": s.get("summary_hint") or s["title"],
                "accessed_via_browser": False,
            }
            for s in sources
        ],
    }


async def generate_article_with_gemini_or_fallback(
    client: httpx.AsyncClient,
    cluster: dict[str, Any],
    gemini_api_key: str,
    gemini_model: str = "gemini-3.1-flash-lite",
    hf_api_key: str = "",
    hf_model: str = "Qwen/Qwen2.5-72B-Instruct",
) -> dict[str, Any]:
    """Synthesize and cross-verify one news cluster via Gemini, Hugging Face, or fallback."""
    sources = list(cluster.get("sources", []))
    existing_outlets = {s["outlet_name"] for s in sources}
    if len(existing_outlets) < 2:
        extras = await find_corroboration_via_google_rss(
            client, cluster["topic_title"], existing_outlets, max_extra=2
        )
        sources.extend(extras)

    if not gemini_api_key and not hf_api_key:
        return _build_deterministic_article(cluster, sources)

    category_label = CATEGORIES.get(cluster["category"], cluster["category"])
    sources_block = "\n\n".join(
        f"- {s['outlet_name']} (Tier {s.get('tier', 3)}): Titolo: {s['title']}\n  Sintesi: {s.get('summary_hint') or s['title']}"
        for s in sources
    )
    prompt = (
        "Sei il Caporedattore di 'La Redazione AI', quotidiano digitale italiano imparziale e rigoroso.\n"
        f"Categoria: {category_label}\n"
        f"Notizia candidata: {cluster['topic_title']}\n\n"
        f"Fonti raccolte:\n{sources_block}\n\n"
        "REGOLA EDITORIALE: imposta \"is_promotional\": true se si tratta di offerte commerciali, sconti "
        "Black Friday/Cyber Monday, link affiliati, consigli per gli acquisti o guide alla manutenzione di elettrodomestici.\n"
        "Restituisci ESCLUSIVAMENTE un oggetto JSON valido (senza markdown fence) con questi campi:\n"
        "{\n"
        '  "is_promotional": false,\n'
        '  "title": "Titolo giornalistico incisivo in italiano",\n'
        '  "subtitle": "Sottotitolo informativo di una riga",\n'
        '  "summary": "Riassunto di 2 frasi (max 350 caratteri)",\n'
        '  "content_markdown": "Articolo originale in italiano in Markdown (3 paragrafi con sottotitoli ## e ###, citando esplicitamente le testate in grassetto)",\n'
        '  "verification_score": 85,\n'
        '  "consensus_level": "alto | medio | parziale",\n'
        '  "verified_facts": ["2-4 fatti confermati da più fonti"],\n'
        '  "single_source_claims": ["eventuali dettagli presenti in una sola fonte"],\n'
        '  "discrepancies": ["eventuali differenze di enfasi o cifre"],\n'
        '  "topic_tag": "Etichetta breve di dossier (2-4 parole, es. Macroeconomia & BCE)",\n'
        '  "framing_comparison": ["Testata: su cosa mette l accento"],\n'
        '  "key_metrics": [{"value": "dato", "label": "descrizione breve"}]\n'
        "}"
    )

    if gemini_api_key:
        endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{gemini_model}:generateContent"
        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.2,
            },
        }
        try:
            resp = await client.post(
                endpoint, params={"key": gemini_api_key}, json=body, timeout=40.0
            )
            resp.raise_for_status()
            raw_text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            return _normalize_llm_article(json.loads(raw_text), cluster, sources)
        except Exception:
            pass

    if hf_api_key:
        try:
            hf_resp = await client.post(
                "https://router.huggingface.co/v1/chat/completions",
                headers={"Authorization": f"Bearer {hf_api_key}"},
                json={
                    "model": hf_model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.2,
                },
                timeout=40.0,
            )
            hf_resp.raise_for_status()
            content = hf_resp.json()["choices"][0]["message"]["content"].strip()
            if content.startswith("```"):
                content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content)
            return _normalize_llm_article(json.loads(content), cluster, sources)
        except Exception:
            pass

    return _build_deterministic_article(cluster, sources)


def select_important_clusters(
    candidates_by_category: dict[str, list[dict[str, Any]]],
    max_per_category: int = 4,
) -> list[dict[str, Any]]:
    """Select multi-source or Tier-1 clusters per category (single fallback if none), capped at 20."""
    selected: list[dict[str, Any]] = []
    limit = max(1, max_per_category)
    for cat in CATEGORIES:
        clusters = candidates_by_category.get(cat, [])
        cat_picked: list[dict[str, Any]] = []
        for cluster in clusters:
            sources = cluster.get("sources", [])
            is_multi_source = len(sources) >= 2
            has_tier1 = any(int(s.get("tier", 3)) == 1 for s in sources)
            if is_multi_source or has_tier1:
                cat_picked.append(cluster)
            if len(cat_picked) >= limit:
                break
        if not cat_picked and clusters:
            cat_picked.append(clusters[0])
        selected.extend(cat_picked)
    return selected[:20]


async def build_cloud_edition_payload(
    api_url: str = "",
    per_category: int = 4,
    max_age_hours: int = 36,
    gemini_api_key: str = "",
    gemini_model: str = "gemini-3.1-flash-lite",
    hf_api_key: str = "",
    hf_model: str = "Qwen/Qwen2.5-72B-Instruct",
    existing_articles: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Gather fresh RSS candidates, synthesize articles in parallel, and resolve URLs."""
    discovery = await gather_candidates(
        api_url=api_url,
        max_age_hours=max_age_hours,
        per_category=max(6, per_category + 2),
        existing_articles=existing_articles,
    )
    selected_clusters = select_important_clusters(
        discovery["candidates"],
        max_per_category=per_category,
    )

    if not selected_clusters:
        return {"provider_used": "cloud-gemini" if gemini_api_key else "cloud-fallback", "articles": []}

    semaphore = asyncio.Semaphore(4)

    async def _bounded_generate(
        client: httpx.AsyncClient,
        cluster: dict[str, Any],
    ) -> dict[str, Any]:
        async with semaphore:
            return await generate_article_with_gemini_or_fallback(
                client,
                cluster,
                gemini_api_key=gemini_api_key,
                gemini_model=gemini_model,
                hf_api_key=hf_api_key,
                hf_model=hf_model,
            )

    async with httpx.AsyncClient(timeout=40.0, follow_redirects=True) as client:
        raw_articles = await asyncio.gather(
            *[_bounded_generate(client, cluster) for cluster in selected_clusters]
        )

    articles: list[dict[str, Any]] = []
    for art in raw_articles:
        is_promo_flag = bool(art.pop("is_promotional", False))
        if is_promo_flag or is_promotional_or_offtopic(
            art.get("title", ""),
            category=art.get("category", ""),
            summary=art.get("summary", ""),
        ):
            continue
        articles.append(art)

    if not articles:
        return {"provider_used": "cloud-gemini" if gemini_api_key else "cloud-fallback", "articles": []}

    if gemini_api_key:
        provider_label = f"gemini:{gemini_model}"
    elif hf_api_key:
        provider_label = f"hf:{hf_model}"
    else:
        provider_label = "cloud:rss-synthesis"
    payload = {"provider_used": provider_label, "articles": articles}
    return await resolve_payload_urls(payload)


def wake_backend(api_url: str) -> None:
    """Ping /api/health to wake sleeping free-tier PaaS backends (Render)."""
    health_url = f"{api_url.rstrip('/')}/api/health"
    for attempt in range(2):
        try:
            resp = httpx.get(health_url, timeout=60.0)
            if resp.status_code == 200:
                return
        except Exception:
            if attempt == 0:
                continue


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a lightweight cloud edition and publish it.")
    parser.add_argument("--api-url", default=os.getenv("NEWSROOM_API_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--api-key", default=os.getenv("ADMIN_API_KEY", ""))
    parser.add_argument("--site-url", default=os.getenv("NEXT_PUBLIC_SITE_URL", "http://localhost:3000"))
    parser.add_argument("--per-category", type=int, default=4)
    parser.add_argument("--max-age-hours", type=int, default=36)
    parser.add_argument("--gemini-api-key", default=os.getenv("GEMINI_API_KEY", ""))
    parser.add_argument("--gemini-model", default=os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite"))
    parser.add_argument("--hf-api-key", default=os.getenv("HF_API_KEY", ""))
    parser.add_argument("--hf-model", default=os.getenv("HF_MODEL", "Qwen/Qwen2.5-72B-Instruct"))
    parser.add_argument("--telegram-bot-token", default=os.getenv("TELEGRAM_BOT_TOKEN", ""))
    parser.add_argument("--telegram-chat-id", default=os.getenv("TELEGRAM_CHAT_ID", ""))
    args = parser.parse_args()

    if not args.api_key:
        print("Errore: --api-key o ADMIN_API_KEY obbligatoria.", file=sys.stderr)
        sys.exit(1)

    wake_backend(args.api_url)
    payload = asyncio.run(
        build_cloud_edition_payload(
            api_url=args.api_url,
            per_category=args.per_category,
            max_age_hours=args.max_age_hours,
            gemini_api_key=args.gemini_api_key,
            gemini_model=args.gemini_model,
            hf_api_key=args.hf_api_key,
            hf_model=args.hf_model,
        )
    )
    if not payload.get("articles"):
        print(json.dumps({"published_count": 0, "reason": "no_new_candidates"}))
        return

    result = publish_to_api(payload, api_url=args.api_url, api_key=args.api_key)
    if args.telegram_bot_token and args.telegram_chat_id and result.get("articles"):
        digest = format_telegram_digest(result, site_url=args.site_url)
        result["telegram_sent"] = send_telegram_notification(
            args.telegram_bot_token,
            args.telegram_chat_id,
            digest,
        )

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
