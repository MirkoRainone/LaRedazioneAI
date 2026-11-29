"""Autonomous multi-stage newsroom pipeline: discovery, clustering, browser inspection, verification, publishing."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Callable

import feedparser
import httpx
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import Article, Edition, SessionLocal, SourceItem
from app.schemas import NewsCluster, RawNewsItem, ScrapedSource
from app.services.browser_agent import PlaywrightBrowserAgent, STOPWORDS
from app.services.llm_provider import LLMService
from app.services.sources_catalog import CATEGORIES, FALLBACK_CLUSTERS, RSS_SOURCES
from app.utils import slugify

logger = logging.getLogger(__name__)


def extract_keywords(title: str) -> set[str]:
    """Extract significant lowercase tokens from a news title for clustering."""
    tokens = re.findall(r"[a-zà-ÿ0-9]{4,}", title.lower())
    return {t for t in tokens if t not in STOPWORDS}


def is_item_recent(entry: Any, url: str, max_age_days: int = 7) -> bool:
    """Return True if an RSS entry is within max_age_days, or has no parseable date."""
    item_dt: datetime | None = None

    for attr in ("published_parsed", "updated_parsed"):
        parsed_struct = entry.get(attr) if hasattr(entry, "get") else getattr(entry, attr, None)
        if parsed_struct is not None:
            try:
                item_dt = datetime(*parsed_struct[:6], tzinfo=timezone.utc)
                break
            except (TypeError, ValueError):
                pass

    if item_dt is None:
        for attr in ("published", "updated"):
            raw_date = entry.get(attr) if hasattr(entry, "get") else getattr(entry, attr, None)
            if raw_date:
                try:
                    parsed_dt = parsedate_to_datetime(str(raw_date).strip())
                    if parsed_dt.tzinfo is None:
                        parsed_dt = parsed_dt.replace(tzinfo=timezone.utc)
                    else:
                        parsed_dt = parsed_dt.astimezone(timezone.utc)
                    item_dt = parsed_dt
                    break
                except (TypeError, ValueError):
                    pass

    if item_dt is None and url:
        match = re.search(r"/((?:19|20)\d{2})/(\d{2})/(\d{2})/", url)
        if match:
            try:
                item_dt = datetime(
                    int(match.group(1)),
                    int(match.group(2)),
                    int(match.group(3)),
                    tzinfo=timezone.utc,
                )
            except ValueError:
                pass

    if item_dt is None:
        return True

    cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)
    return item_dt >= cutoff


class NewsroomPipeline:
    """Orchestrates discovery, browser inspection, cross-verification, and persistence."""

    def __init__(
        self,
        settings: Settings | None = None,
        browser_agent: PlaywrightBrowserAgent | None = None,
        llm_service: LLMService | None = None,
        session_factory: Callable[[], Session] = SessionLocal,
    ) -> None:
        self.settings = settings or get_settings()
        self.browser_agent = browser_agent or PlaywrightBrowserAgent()
        self.llm_service = llm_service or LLMService(self.settings)
        self.session_factory = session_factory

    async def discover_rss_items(self, category: str, per_feed_limit: int = 15) -> list[RawNewsItem]:
        """Collect latest headlines from open RSS feeds for a given category."""
        feeds = RSS_SOURCES.get(category, [])
        items: list[RawNewsItem] = []

        async with httpx.AsyncClient(timeout=7.0, follow_redirects=True) as client:
            for outlet_name, feed_url in feeds:
                try:
                    resp = await client.get(feed_url)
                    resp.raise_for_status()
                    parsed = feedparser.parse(resp.text)
                    for entry in parsed.entries[:per_feed_limit]:
                        title = getattr(entry, "title", "").strip()
                        link = getattr(entry, "link", "").strip()
                        if not title or not link:
                            continue
                        if not is_item_recent(
                            entry, link, max_age_days=self.settings.max_article_age_days
                        ):
                            continue
                        raw_summary = getattr(entry, "summary", "") or getattr(entry, "description", "")
                        summary_clean = BeautifulSoup(raw_summary, "html.parser").get_text(" ", strip=True)
                        items.append(
                            RawNewsItem(
                                outlet_name=outlet_name,
                                title=title,
                                url=link,
                                category=category,
                                published_hint=getattr(entry, "published", ""),
                                summary_hint=summary_clean[:1200],
                            )
                        )
                except Exception as exc:
                    logger.debug("RSS fetch skipped for %s (%s): %s", outlet_name, feed_url, exc)

        return items

    @staticmethod
    def cluster_items(items: list[RawNewsItem], category: str, max_clusters: int = 3) -> list[NewsCluster]:
        """Group headlines covering the same underlying event across distinct outlets."""
        clusters: list[tuple[set[str], NewsCluster]] = []

        for item in items:
            tokens = extract_keywords(item.title)
            matched = False
            for cluster_tokens, cluster in clusters:
                overlap = len(tokens & cluster_tokens)
                existing_outlets = {existing.outlet_name for existing in cluster.items}
                if overlap >= 2 and item.outlet_name not in existing_outlets:
                    cluster.items.append(item)
                    cluster_tokens |= tokens
                    matched = True
                    break

            if not matched:
                topic_slug = slugify(item.title)[:50]
                clusters.append(
                    (
                        set(tokens),
                        NewsCluster(
                            topic_id=f"{category}-{topic_slug}",
                            category=category,
                            topic_title=item.title,
                            items=[item],
                        ),
                    )
                )

        # Prefer clusters already confirmed by multiple outlets
        ranked = sorted(
            (cluster for _, cluster in clusters),
            key=lambda c: len({item.outlet_name for item in c.items}),
            reverse=True,
        )
        return ranked[:max_clusters]

    async def enrich_cluster_with_corroboration(self, cluster: NewsCluster) -> NewsCluster:
        """Ensure at least 2 distinct outlets are present by searching Google News RSS when needed."""
        distinct_outlets = {item.outlet_name for item in cluster.items}
        if len(distinct_outlets) >= 2:
            return cluster

        existing_urls = {item.url for item in cluster.items}
        extra = await self.browser_agent.find_corroborating_sources(
            query=cluster.topic_title,
            category=cluster.category,
            existing_urls=existing_urls,
            max_results=2,
        )
        for item in extra:
            if item.outlet_name not in distinct_outlets:
                cluster.items.append(item)
                distinct_outlets.add(item.outlet_name)
        return cluster

    async def process_cluster(self, cluster: NewsCluster) -> tuple[dict, list[ScrapedSource]] | None:
        """Run browser inspection, cross-verification, and editorial synthesis on one story cluster."""
        enriched = await self.enrich_cluster_with_corroboration(cluster)
        scraped_sources: list[ScrapedSource] = []
        for raw_item in enriched.items[:4]:
            scraped = await self.browser_agent.visit_and_extract(raw_item)
            if scraped is not None:
                scraped_sources.append(scraped)

        if not scraped_sources:
            return None

        verification = await self.llm_service.verify_sources(enriched, scraped_sources)
        draft = await self.llm_service.draft_article(enriched, scraped_sources, verification)
        article_payload = {
            "category": enriched.category,
            "title": draft.title,
            "subtitle": draft.subtitle,
            "summary": draft.summary,
            "content_markdown": draft.content_markdown,
            "verification_score": verification.verification_score,
            "consensus_level": verification.consensus_level,
            "verified_facts": verification.verified_facts,
            "single_source_claims": verification.single_source_claims,
            "discrepancies": verification.discrepancies,
        }
        return article_payload, scraped_sources

    async def run_edition(self, use_fallback_if_empty: bool = True) -> int:
        """Execute a full autonomous edition across all configured categories."""
        db = self.session_factory()
        edition = Edition(status="running", provider_used=self.llm_service.configured_provider)
        db.add(edition)
        db.commit()
        db.refresh(edition)

        created_count = 0
        try:
            for category in CATEGORIES:
                raw_items = await self.discover_rss_items(category)
                clusters = (
                    self.cluster_items(
                        raw_items,
                        category=category,
                        max_clusters=self.settings.max_clusters_per_category,
                    )
                    if raw_items
                    else []
                )

                if not clusters and use_fallback_if_empty:
                    clusters = FALLBACK_CLUSTERS.get(category, [])[: self.settings.max_clusters_per_category]

                for cluster in clusters:
                    result = await self.process_cluster(cluster)
                    if result is None:
                        continue
                    payload, scraped_sources = result

                    base_slug = slugify(payload["title"])
                    existing = db.query(Article).filter(Article.slug == base_slug).first()
                    if existing is not None:
                        continue

                    article = Article(
                        slug=base_slug,
                        edition_id=edition.id,
                        category=payload["category"],
                        title=payload["title"],
                        subtitle=payload["subtitle"],
                        summary=payload["summary"],
                        content_markdown=payload["content_markdown"],
                        verification_score=payload["verification_score"],
                        consensus_level=payload["consensus_level"],
                        verified_facts_json=json.dumps(payload["verified_facts"], ensure_ascii=False),
                        single_source_claims_json=json.dumps(
                            payload["single_source_claims"], ensure_ascii=False
                        ),
                        discrepancies_json=json.dumps(payload["discrepancies"], ensure_ascii=False),
                        sources_count=len(scraped_sources),
                        published_at=datetime.now(timezone.utc),
                    )
                    db.add(article)
                    db.flush()

                    for src in scraped_sources:
                        db.add(
                            SourceItem(
                                article_id=article.id,
                                outlet_name=src.outlet_name,
                                url=src.url,
                                original_title=src.original_title,
                                extracted_snippet=src.snippet,
                                accessed_via_browser=src.accessed_via_browser,
                            )
                        )
                    created_count += 1

            edition.status = "completed"
            edition.articles_count = created_count
            edition.provider_used = self.llm_service.last_provider_used
            db.commit()
            return created_count
        except Exception:
            logger.exception("Edition run failed")
            edition.status = "failed"
            db.commit()
            raise
        finally:
            db.close()
