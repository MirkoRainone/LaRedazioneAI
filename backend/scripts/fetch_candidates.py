"""Zero-token RSS-first news candidate discovery & archive deduplication for Antigravity."""

from __future__ import annotations

import argparse
import asyncio
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import httpx

try:
    import feedparser  # type: ignore
except ImportError:
    feedparser = None  # type: ignore

try:
    from bs4 import BeautifulSoup  # type: ignore
except ImportError:
    BeautifulSoup = None  # type: ignore

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.sources_catalog import CATEGORIES, RSS_SOURCES, get_source_tier  # noqa: E402
from app.utils import STOPWORDS, slugify  # noqa: E402


CLUSTERING_STOPWORDS = STOPWORDS | {
    "batte",
    "contro",
    "primo",
    "prima",
    "secondo",
    "grande",
    "grandi",
    "black",
    "friday",
    "cyber",
    "monday",
    "spagna",
    "francia",
    "germania",
    "stati",
    "uniti",
    "europa",
    "europea",
    "anno",
    "anni",
    "giorno",
    "giorni",
}

PROMO_MARKERS = (
    "prezzi mai visti",
    "prezzo shock",
    "prezzo più basso",
    "prezzo piu basso",
    "minimo storico",
    "codice sconto",
    "sconto esclusivo",
    "sconti fino",
    "corsa agli sconti",
    "offerta lampo",
    "questa offerta",
    "in offerta",
    "migliori offerte",
    "offerte amazon",
    "offerte tech",
    "offerte del giorno",
    "su amazon",
    "sottocosto",
    "coupon",
    "black friday",
    "cyber monday",
    "prime day",
    "festa delle offerte",
    "fa al caso tuo",
    "da non perdere",
    "imperdibile",
    "guida all'acquisto",
    "guida alla manutenzione",
    "guida alla scelta",
    "come scegliere",
    "come pulire",
    "robot aspirapolvere",
    "friggitrice ad aria",
    "ti serve un gimbal",
    "migliori smartphone sotto",
    "migliori notebook",
    "migliori smart tv",
    "affiliate",
)

PROMO_URL_MARKERS = (
    "/offerte",
    "/sconti",
    "/shopping",
    "/deals",
    "/guida-allacquisto",
    "/guida-acquisto",
    "/consigli-per-gli-acquisti",
    "tag=",
    "amzn.to",
)

PROMO_SUMMARY_MARKERS = (
    "link affiliat",
    "commissione",
    "codice sconto",
    "su amazon",
    "prezzo scontato",
    "minimo storico",
    "offerta cyber monday",
    "offerta black friday",
)

SPORT_URL_MARKERS = (
    "/sport/",
    "/calcio/",
    "/tennis/",
    "/formula-1/",
    "/motogp/",
    "greenmove.hwupgrade.it",
)

SPORT_TITLE_MARKERS = (
    "serie a:",
    "serie a,",
    "champions league",
    "europa league",
    "coppa italia",
    "coppa davis",
    "trionfo di fila in davis",
    "fantacalcio",
    "calciomercato",
    "motogp",
    "formula 1",
)


def is_promotional_or_offtopic(
    title: str,
    url: str = "",
    category: str = "",
    summary: str = "",
) -> bool:
    """Return True if an item is a commercial deal/affiliate post, shopping/care guide, or sports."""
    lowered_title = (title or "").lower()
    lowered_url = (url or "").lower()
    lowered_summary = (summary or "").lower()

    if any(marker in lowered_title for marker in PROMO_MARKERS):
        return True
    if any(marker in lowered_url for marker in PROMO_URL_MARKERS):
        return True
    if any(marker in lowered_summary for marker in PROMO_SUMMARY_MARKERS):
        return True
    if ("offerta" in lowered_title or "sconto" in lowered_title or "sconti" in lowered_title) and any(
        hint in lowered_title
        for hint in ("amazon", "euro", "€", "%", "cyber", "black friday", "gimbal", "action cam", "tv", "notebook", "smartphone")
    ):
        return True
    if any(marker in lowered_url for marker in SPORT_URL_MARKERS):
        return True
    if category == "attualita" and any(marker in lowered_title for marker in SPORT_TITLE_MARKERS):
        return True
    return False


def extract_keywords(text: str) -> set[str]:
    """Extract normalized content keywords from a headline."""
    tokens = re.findall(r"[a-zà-ÿ0-9]{4,}", text.lower())
    return {t for t in tokens if t not in CLUSTERING_STOPWORDS}


def parse_entry_datetime(entry: Any, url: str = "") -> datetime | None:
    """Extract UTC publication datetime from an RSS entry or URL date segment."""
    for attr in ("published_parsed", "updated_parsed"):
        parsed_struct = entry.get(attr) if hasattr(entry, "get") else getattr(entry, attr, None)
        if parsed_struct is not None:
            try:
                return datetime(*parsed_struct[:6], tzinfo=timezone.utc)
            except (TypeError, ValueError):
                pass

    for attr in ("published", "updated"):
        raw = entry.get(attr) if hasattr(entry, "get") else getattr(entry, attr, None)
        if raw:
            try:
                dt = parsedate_to_datetime(str(raw).strip())
                return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
            except (TypeError, ValueError):
                pass

    if url:
        match = re.search(r"/((?:19|20)\d{2})/(\d{2})/(\d{2})/", url)
        if match:
            try:
                return datetime(
                    int(match.group(1)),
                    int(match.group(2)),
                    int(match.group(3)),
                    tzinfo=timezone.utc,
                )
            except ValueError:
                pass
    return None


def is_within_hours(entry_dt: datetime | None, max_age_hours: int, now: datetime | None = None) -> bool:
    """Return True if timestamp falls within max_age_hours, or if no date could be parsed."""
    if entry_dt is None:
        return True
    ref = now or datetime.now(timezone.utc)
    return entry_dt >= ref - timedelta(hours=max_age_hours)


def is_already_covered(title: str, existing_articles: list[dict[str, Any]]) -> bool:
    """Detect whether a candidate story substantially overlaps an already published article."""
    cand_slug = slugify(title)
    cand_tokens = extract_keywords(title)

    for existing in existing_articles:
        if existing.get("slug") == cand_slug:
            return True
        existing_tokens = extract_keywords(existing.get("title", ""))
        if not cand_tokens or not existing_tokens:
            continue
        overlap = len(cand_tokens & existing_tokens)
        min_len = min(len(cand_tokens), len(existing_tokens))
        if min_len >= 2 and (overlap / min_len) >= 0.5:
            return True
    return False


def cluster_candidates(
    items: list[dict[str, Any]],
    per_category: int = 4,
) -> list[dict[str, Any]]:
    """Cluster recent items on the same story and rank by outlets count and source tier."""
    clusters: list[tuple[set[str], dict[str, Any]]] = []

    for item in items:
        tokens = extract_keywords(item["title"])
        matched = False
        for cluster_tokens, cluster in clusters:
            overlap = len(tokens & cluster_tokens)
            min_len = min(len(tokens), len(cluster_tokens)) or 1
            outlets = {s["outlet_name"] for s in cluster["sources"]}
            if (
                overlap >= 2
                and (overlap / min_len) >= 0.34
                and item["outlet_name"] not in outlets
            ):
                cluster["sources"].append(item)
                cluster_tokens |= tokens
                matched = True
                break

        if not matched:
            clusters.append(
                (
                    set(tokens),
                    {
                        "topic_title": item["title"],
                        "category": item["category"],
                        "sources": [item],
                    },
                )
            )

    def rank_key(cluster: dict[str, Any]) -> tuple[int, int, str]:
        sources = cluster["sources"]
        best_tier = min(s["tier"] for s in sources)
        newest = max((s["published_at"] or "") for s in sources)
        return (len(sources), -best_tier, newest)

    ranked = sorted((c for _, c in clusters), key=rank_key, reverse=True)
    return ranked[:per_category]


def _strip_html(raw: str) -> str:
    """Clean HTML markup into plain whitespace-normalized text."""
    if not raw:
        return ""
    if BeautifulSoup is not None:
        return BeautifulSoup(raw, "html.parser").get_text(" ", strip=True)
    text = re.sub(r"<[^>]+>", " ", html.unescape(raw))
    return re.sub(r"\s+", " ", text).strip()


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1].lower() if "}" in tag else tag.lower()


def parse_rss_xml_fallback(xml_text: str) -> list[dict[str, str]]:
    """Lightweight RSS/Atom parser using only Python's standard library."""
    entries: list[dict[str, str]] = []
    if not xml_text:
        return entries
    try:
        root = ET.fromstring(xml_text.strip())
    except ET.ParseError:
        return entries

    for elem in root.iter():
        tag = _local_tag(elem.tag)
        if tag not in {"item", "entry"}:
            continue
        title = ""
        link = ""
        published = ""
        summary = ""
        for child in elem:
            ctag = _local_tag(child.tag)
            text_val = (child.text or "").strip()
            if ctag == "title" and not title:
                title = html.unescape(text_val)
            elif ctag == "link" and not link:
                href = (child.attrib.get("href") or "").strip()
                link = href or text_val
            elif ctag in {"pubdate", "published", "updated", "date"} and not published:
                published = text_val
            elif ctag in {"description", "summary", "content"} and not summary:
                summary = text_val
        if title and link:
            entries.append(
                {
                    "title": title,
                    "link": link,
                    "published": published,
                    "summary": summary,
                }
            )
    return entries


async def fetch_feed(
    client: httpx.AsyncClient,
    category: str,
    outlet_name: str,
    feed_url: str,
    max_age_hours: int,
) -> list[dict[str, Any]]:
    """Download and parse one RSS feed concurrently."""
    items: list[dict[str, Any]] = []
    try:
        resp = await client.get(feed_url)
        resp.raise_for_status()
        now = datetime.now(timezone.utc)

        if feedparser is not None:
            parsed_entries = feedparser.parse(resp.text).entries[:15]
        else:
            parsed_entries = parse_rss_xml_fallback(resp.text)[:15]

        for entry in parsed_entries:
            title = (
                entry.get("title", "") if isinstance(entry, dict) else getattr(entry, "title", "")
            ).strip()
            link = (
                entry.get("link", "") if isinstance(entry, dict) else getattr(entry, "link", "")
            ).strip()
            if not title or not link:
                continue
            raw_summary = (
                (entry.get("summary", "") or entry.get("description", ""))
                if isinstance(entry, dict)
                else (getattr(entry, "summary", "") or getattr(entry, "description", ""))
            )
            summary_clean = _strip_html(str(raw_summary))
            if is_promotional_or_offtopic(title, link, category, summary=summary_clean):
                continue
            entry_dt = parse_entry_datetime(entry, link)
            if not is_within_hours(entry_dt, max_age_hours=max_age_hours, now=now):
                continue
            items.append(
                {
                    "outlet_name": outlet_name,
                    "tier": get_source_tier(outlet_name, link),
                    "title": title,
                    "url": link,
                    "category": category,
                    "published_at": entry_dt.isoformat() if entry_dt else None,
                    "summary_hint": summary_clean[:320],
                }
            )
    except Exception:
        pass
    return items


async def fetch_existing_articles(client: httpx.AsyncClient, api_url: str) -> list[dict[str, Any]]:
    """Fetch recent published articles from the newsroom API for duplicate filtering."""
    if not api_url:
        return []
    try:
        resp = await client.get(f"{api_url.rstrip('/')}/api/articles?limit=100", timeout=5.0)
        if resp.status_code == 200:
            data = resp.json()
            return data if isinstance(data, list) else []
    except Exception:
        pass
    return []


async def gather_candidates(
    api_url: str,
    max_age_hours: int,
    per_category: int,
    existing_articles: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Collect, filter, deduplicate, and cluster recent news across all categories."""
    async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
        known_articles = (
            existing_articles
            if existing_articles is not None
            else await fetch_existing_articles(client, api_url)
        )
        tasks = [
            fetch_feed(client, category, outlet_name, feed_url, max_age_hours)
            for category, feeds in RSS_SOURCES.items()
            for outlet_name, feed_url in feeds
        ]
        feed_results = await asyncio.gather(*tasks)

    by_category: dict[str, list[dict[str, Any]]] = {cat: [] for cat in CATEGORIES}
    for batch in feed_results:
        for item in batch:
            if not is_already_covered(item["title"], known_articles):
                by_category[item["category"]].append(item)

    clustered = {
        cat: cluster_candidates(items, per_category=per_category)
        for cat, items in by_category.items()
    }
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "max_age_hours": max_age_hours,
        "existing_checked": len(known_articles),
        "candidates": clustered,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch fresh RSS candidates for Antigravity newsroom.")
    parser.add_argument("--api-url", default="http://127.0.0.1:8000", help="Newsroom API base URL for deduplication.")
    parser.add_argument("--max-age-hours", type=int, default=36, help="Maximum candidate age in hours.")
    parser.add_argument("--per-category", type=int, default=6, help="Clusters per category to output.")
    parser.add_argument("--output", default="", help="Optional path to save JSON output.")
    args = parser.parse_args()

    payload = asyncio.run(
        gather_candidates(
            api_url=args.api_url,
            max_age_hours=args.max_age_hours,
            per_category=args.per_category,
        )
    )
    rendered = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        print(rendered)


if __name__ == "__main__":
    main()
