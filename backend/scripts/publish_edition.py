"""Publish an Antigravity-researched newsroom edition with real URL resolution and X-API-Key auth."""

from __future__ import annotations

import argparse
import asyncio
import html
import json
import os
import sys
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import httpx

TRACKING_QUERY_KEYS = {
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
    "oc",
    "ref",
    "ref_src",
}


def clean_tracking_params(url: str) -> str:
    """Strip common analytics and tracking query parameters while keeping core query args."""
    if not url:
        return url
    parsed = urlparse(url)
    filtered_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in TRACKING_QUERY_KEYS
    ]
    cleaned = parsed._replace(query=urlencode(filtered_params))
    return urlunparse(cleaned)


async def resolve_redirect_url(client: httpx.AsyncClient, url: str) -> str:
    """Follow redirects on grounding/shortened links to obtain the canonical publisher URL."""
    if not url or not url.startswith("http"):
        return url

    lowered = url.lower()
    should_probe = any(
        marker in lowered
        for marker in ("vertexaisearch.cloud.google.com", "news.google.com/rss/articles", "t.co/", "bit.ly/")
    )
    if not should_probe:
        return clean_tracking_params(url)

    try:
        resp = await client.head(url, follow_redirects=True)
        final_url = str(resp.url)
        if resp.status_code >= 400 or final_url == url:
            resp = await client.get(url, follow_redirects=True)
            final_url = str(resp.url)

        final_lower = final_url.lower()
        if (
            final_url.startswith("http")
            and "consent.google." not in final_lower
            and "consent.youtube." not in final_lower
            and "vertexaisearch.cloud.google.com" not in final_lower
        ):
            return clean_tracking_params(final_url)
    except Exception:
        pass

    return clean_tracking_params(url)


async def resolve_payload_urls(payload: dict[str, Any]) -> dict[str, Any]:
    """Resolve and clean all source URLs inside an edition payload concurrently."""
    articles = payload.get("articles", [])
    async with httpx.AsyncClient(
        timeout=8.0,
        follow_redirects=True,
        headers={"User-Agent": "Mozilla/5.0 (compatible; LaRedazioneAI/2.0)"},
    ) as client:
        tasks = []
        refs = []
        for article in articles:
            for src in article.get("sources", []):
                refs.append(src)
                tasks.append(resolve_redirect_url(client, src.get("url", "")))
        resolved = await asyncio.gather(*tasks)
        for src, final_url in zip(refs, resolved):
            src["url"] = final_url
    return payload


def publish_to_api(payload: dict[str, Any], api_url: str, api_key: str) -> dict[str, Any]:
    """POST the verified edition payload to POST /api/editions/publish with X-API-Key."""
    endpoint = f"{api_url.rstrip('/')}/api/editions/publish"
    with httpx.Client(timeout=20.0) as client:
        resp = client.post(
            endpoint,
            json=payload,
            headers={"X-API-Key": api_key, "Content-Type": "application/json"},
        )
        resp.raise_for_status()
        return resp.json()


def format_telegram_digest(edition_result: dict[str, Any], site_url: str) -> str:
    """Build a clean HTML Telegram digest message for the published/updated edition."""
    base_url = site_url.rstrip("/")
    articles = edition_result.get("articles", [])
    lines = ["<b>🗞 LA REDAZIONE AI — Nuova Edizione Verificata</b>\n"]

    for idx, art in enumerate(articles[:12], start=1):
        title = html.escape(str(art.get("title", "")))
        category = html.escape(str(art.get("category_label", art.get("category", ""))))
        score = art.get("verification_score", 0)
        slug = art.get("slug", art.get("id", ""))
        link = html.escape(f"{base_url}/article/{slug}")
        lines.append(
            f"{idx}. <b>{title}</b>\n"
            f"   <i>{category}</i> • Consenso <b>{score}/100</b> • <a href=\"{link}\">Leggi dossier</a>"
        )

    if len(articles) > 12:
        lines.append(f"<i>+ altri {len(articles) - 12} approfondimenti pubblicati sul sito</i>")

    lines.append(f"\n🌐 <a href=\"{html.escape(base_url)}\">Apri La Redazione AI</a>")
    return "\n\n".join(lines)


def send_telegram_notification(bot_token: str, chat_id: str, message_html: str) -> bool:
    """Send the edition summary to a Telegram channel/chat via Bot API."""
    endpoint = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                endpoint,
                json={
                    "chat_id": chat_id,
                    "text": message_html,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": False,
                },
            )
            resp.raise_for_status()
            return True
    except Exception as exc:
        print(f"Avviso Telegram non inviato: {exc}", file=sys.stderr)
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Resolve source URLs and publish a verified edition.")
    parser.add_argument("--input", required=True, help="Path to edition JSON file, or '-' for stdin.")
    parser.add_argument(
        "--api-url",
        default=os.getenv("NEWSROOM_API_URL", "http://127.0.0.1:8000"),
        help="Target backend base URL.",
    )
    parser.add_argument(
        "--api-key",
        default=os.getenv("ADMIN_API_KEY", ""),
        help="Admin X-API-Key for publishing.",
    )
    parser.add_argument(
        "--skip-url-resolve",
        action="store_true",
        help="Skip HTTP redirect resolution and only strip tracking parameters.",
    )
    parser.add_argument(
        "--telegram-bot-token",
        default=os.getenv("TELEGRAM_BOT_TOKEN", ""),
        help="Optional Telegram Bot API token for channel digest broadcast.",
    )
    parser.add_argument(
        "--telegram-chat-id",
        default=os.getenv("TELEGRAM_CHAT_ID", ""),
        help="Optional Telegram channel (@canale or numeric ID).",
    )
    parser.add_argument(
        "--site-url",
        default=os.getenv("NEXT_PUBLIC_SITE_URL", "http://localhost:3000"),
        help="Public frontend URL used inside Telegram links.",
    )
    args = parser.parse_args()

    if not args.api_key:
        print("Errore: --api-key o variabile ADMIN_API_KEY obbligatoria.", file=sys.stderr)
        sys.exit(1)

    raw_text = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
    payload = json.loads(raw_text)

    if args.skip_url_resolve:
        for article in payload.get("articles", []):
            for src in article.get("sources", []):
                src["url"] = clean_tracking_params(src.get("url", ""))
    else:
        payload = asyncio.run(resolve_payload_urls(payload))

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
