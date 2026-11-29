"""Playwright-based Browser Agent for inspecting news pages and finding corroborating sources."""

from __future__ import annotations

import logging
import re
from typing import Optional
from urllib.parse import quote_plus

import feedparser
import httpx
import trafilatura
from bs4 import BeautifulSoup

from app.schemas import RawNewsItem, ScrapedSource
from app.utils import STOPWORDS

logger = logging.getLogger(__name__)

ANTI_BOT_MARKERS = (
    "verify you are human",
    "cf-browser-verification",
    "attention required! | cloudflare",
    "g-recaptcha",
    "hcaptcha",
    "enable javascript and cookies to continue",
    "abbonati per continuare a leggere",
    "articolo riservato agli abbonati",
    "subscribe to continue reading",
    "before you continue to google",
    "prima di continuare su google",
    "prima di continuare su youtube",
    "consent.google.com",
)

CONSENT_LANGUAGE_MARKERS = (
    "tutte le lingue",
    "afrikaans",
    "azərbaycan",
    "bosanski",
    "català",
    "euskara",
)


class PlaywrightBrowserAgent:
    """Autonomous browser agent using headless Chromium to extract article contents."""

    def __init__(self, timeout_ms: int = 12000) -> None:
        self.timeout_ms = timeout_ms

    @staticmethod
    def is_junk_or_consent_text(text: str) -> bool:
        """Detect Google consent boilerplate or language selector dumps."""
        if not text:
            return False
        lowered = text.lower()
        if (
            "before you continue to google" in lowered
            or "prima di continuare su google" in lowered
        ):
            return True
        language_hits = sum(1 for marker in CONSENT_LANGUAGE_MARKERS if marker in lowered)
        return language_hits >= 2

    @staticmethod
    def is_blocked_or_paywalled(html: str, title: str = "", final_url: str = "") -> bool:
        """Detect anti-bot gates, CAPTCHAs, consent walls, or hard paywalls without attempting bypass."""
        lowered_url = (final_url or "").lower()
        if "consent.google." in lowered_url or "consent.youtube." in lowered_url:
            return True
        combined = f"{title}\n{html[:8000]}".lower()
        if any(marker in combined for marker in ANTI_BOT_MARKERS):
            return True
        return PlaywrightBrowserAgent.is_junk_or_consent_text(f"{title}\n{html[:8000]}")

    @staticmethod
    def extract_from_html(html: str, url: str = "") -> str:
        """Extract clean main article text from rendered HTML."""
        if not html:
            return ""
        extracted = trafilatura.extract(
            html,
            url=url or None,
            include_comments=False,
            include_tables=False,
            favor_precision=True,
        )
        if extracted and len(extracted.strip()) >= 120:
            return re.sub(r"\s+", " ", extracted).strip()

        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "aside"]):
            tag.decompose()

        container = soup.find("article") or soup.find("main") or soup.body or soup
        paragraphs = [
            p.get_text(" ", strip=True)
            for p in container.find_all("p")
            if len(p.get_text(" ", strip=True)) >= 35
        ]
        text = " ".join(paragraphs)
        return re.sub(r"\s+", " ", text).strip()

    @staticmethod
    def build_snippet(text: str, max_chars: int = 320) -> str:
        """Create a readable snippet from extracted text."""
        cleaned = re.sub(r"\s+", " ", text).strip()
        if len(cleaned) <= max_chars:
            return cleaned
        cutoff = cleaned.rfind(" ", 0, max_chars)
        return f"{cleaned[: cutoff if cutoff > 80 else max_chars]}..."

    async def _fetch_rendered_html(self, url: str) -> tuple[str, str, str]:
        """Load URL in headless Chromium and return (title, html, final_url)."""
        from playwright.async_api import async_playwright

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            try:
                context = await browser.new_context(
                    user_agent=(
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/128.0.0.0 Safari/537.36"
                    ),
                    locale="it-IT",
                )
                page = await context.new_page()
                await page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
                await page.wait_for_timeout(800)
                await page.evaluate(
                    """() => {
                        const selectors = [
                            '[id*="cookie"]', '[class*="cookie"]',
                            '[id*="consent"]', '[class*="consent"]',
                            '[class*="modal"]', '[role="dialog"]'
                        ];
                        for (const sel of selectors) {
                            document.querySelectorAll(sel).forEach(el => {
                                if (el && el.innerText && el.innerText.length < 1500) {
                                    el.remove();
                                }
                            });
                        }
                    }"""
                )
                title = await page.title()
                html = await page.content()
                return title or "", html or "", page.url or url
            finally:
                await browser.close()

    @staticmethod
    def _usable_summary_hint(item: RawNewsItem) -> str:
        """Return summary_hint only when it is informative and not consent junk or title echo."""
        summary_clean = re.sub(r"\s+", " ", item.summary_hint or "").strip()
        if len(summary_clean) < 80:
            return ""
        if PlaywrightBrowserAgent.is_junk_or_consent_text(summary_clean):
            return ""
        title_clean = re.sub(r"\s+", " ", item.title or "").strip()
        if summary_clean.lower() == title_clean.lower():
            return ""
        if len(summary_clean) <= len(title_clean) + 25:
            return ""
        return summary_clean

    async def visit_and_extract(self, item: RawNewsItem) -> Optional[ScrapedSource]:
        """Inspect a candidate article URL via Playwright, with clean fallback to summary hint."""
        try:
            page_title, html, final_url = await self._fetch_rendered_html(item.url)
            if self.is_blocked_or_paywalled(html, page_title, final_url):
                logger.info("Skipping blocked/paywalled/consent URL without bypass: %s", item.url)
                usable_hint = self._usable_summary_hint(item)
                if usable_hint:
                    return ScrapedSource(
                        outlet_name=item.outlet_name,
                        url=item.url,
                        original_title=item.title,
                        full_text=usable_hint,
                        snippet=self.build_snippet(usable_hint),
                        accessed_via_browser=False,
                    )
                return None

            extracted_text = self.extract_from_html(html, final_url or item.url)
            if len(extracted_text) >= 120 and not self.is_junk_or_consent_text(extracted_text):
                resolved_url = (
                    final_url
                    if final_url
                    and final_url.startswith("http")
                    and "consent.google." not in final_url.lower()
                    and "news.google." not in final_url.lower()
                    else item.url
                )
                return ScrapedSource(
                    outlet_name=item.outlet_name,
                    url=resolved_url,
                    original_title=item.title or page_title,
                    full_text=extracted_text[:6000],
                    snippet=self.build_snippet(extracted_text),
                    accessed_via_browser=True,
                )
        except Exception as exc:
            logger.debug("Playwright visit fallback for %s (%s): %s", item.outlet_name, item.url, exc)

        usable_hint = self._usable_summary_hint(item)
        if usable_hint:
            return ScrapedSource(
                outlet_name=item.outlet_name,
                url=item.url,
                original_title=item.title,
                full_text=usable_hint,
                snippet=self.build_snippet(usable_hint),
                accessed_via_browser=False,
            )
        return None

    async def find_corroborating_sources(
        self,
        query: str,
        category: str,
        existing_urls: set[str],
        max_results: int = 2,
    ) -> list[RawNewsItem]:
        """Search Google News RSS for independent outlets covering the same story."""
        keywords = [
            w for w in re.findall(r"[A-Za-zÀ-ÿ0-9]{4,}", query)
            if w.lower() not in STOPWORDS
        ][:6]
        if not keywords:
            return []

        search_query = quote_plus(" ".join(keywords))
        rss_url = f"https://news.google.com/rss/search?q={search_query}&hl=it&gl=IT&ceid=IT:it"
        found: list[RawNewsItem] = []

        try:
            async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
                resp = await client.get(rss_url)
                resp.raise_for_status()
            feed = feedparser.parse(resp.text)
            for entry in feed.entries:
                link = getattr(entry, "link", "")
                title = getattr(entry, "title", "")
                if not link or not title or link in existing_urls:
                    continue
                outlet = "Fonte Web"
                if " - " in title:
                    parts = title.rsplit(" - ", 1)
                    title, outlet = parts[0].strip(), parts[1].strip()
                found.append(
                    RawNewsItem(
                        outlet_name=outlet,
                        title=title,
                        url=link,
                        category=category,
                        summary_hint=BeautifulSoup(
                            getattr(entry, "summary", ""), "html.parser"
                        ).get_text(" ", strip=True),
                    )
                )
                existing_urls.add(link)
                if len(found) >= max_results:
                    break
        except Exception as exc:
            logger.debug("Corroborating source search unavailable: %s", exc)

        return found
