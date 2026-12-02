"""Unit tests for source tiers, RSS-first candidate filtering, and publisher URL resolution."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import httpx

from app.config import Settings
from app.services.sources_catalog import RSS_SOURCES, get_source_tier
from app.services.telegram_bot import handle_telegram_update, is_user_authorized
from scripts.fetch_candidates import (
    cluster_candidates,
    is_already_covered,
    is_promotional_or_offtopic,
    is_within_hours,
    parse_rss_xml_fallback,
)
from scripts.publish_edition import (
    clean_tracking_params,
    format_telegram_digest,
    resolve_redirect_url,
)
from scripts.run_cloud_edition import select_important_clusters


def test_source_tier_classification() -> None:
    assert sum(len(v) for v in RSS_SOURCES.values()) >= 30
    assert get_source_tier("ANSA Tecnologia") == 1
    assert get_source_tier("ANSA Cronaca") == 1
    assert get_source_tier("BCE", "https://www.ecb.europa.eu/press") == 1
    assert get_source_tier("Il Sole 24 Ore") == 2
    assert get_source_tier("Wired Italia") == 2
    assert get_source_tier("Il Post") == 2
    assert get_source_tier("TechCrunch") == 2
    assert get_source_tier("Blog Indipendente") == 3

    assert is_promotional_or_offtopic(
        "Ultimi giorni di Black Friday Engwe: prezzi mai visti su e-bike",
        "https://greenmove.hwupgrade.it/news/promo.html",
        "tech_ai",
    )
    assert is_promotional_or_offtopic(
        "Ti serve un gimbal e non un'action cam? Questa offerta Cyber Monday fa al caso tuo",
        "https://www.tomshw.it/smartphone/offerta-gimbal",
        "tech_ai",
    )
    assert is_promotional_or_offtopic(
        "Robot aspirapolvere: guida alla manutenzione per una casa sempre smart",
        "https://www.tomshw.it/altro/robot-aspirapolvere",
        "tech_ai",
    )
    assert is_promotional_or_offtopic(
        "Cyber Monday: la corsa agli sconti prosegue tra tech e beauty",
        "https://www.wired.it/article/cyber-monday",
        "tech_ai",
    )
    assert is_promotional_or_offtopic(
        "Serie A: il Como batte la Juventus 3-0",
        "https://www.ansa.it/sito/notizie/sport/calcio/partita.html",
        "attualita",
    )
    assert not is_promotional_or_offtopic(
        "La Spagna in massa al voto: Feijoo verso la vittoria",
        "https://www.ansa.it/sito/notizie/mondo/spagna.html",
        "attualita",
    )


def test_clean_tracking_params_and_redirect_resolution() -> None:
    dirty = "https://www.ansa.it/notizia?id=42&utm_source=x&utm_medium=social&fbclid=123"
    assert clean_tracking_params(dirty) == "https://www.ansa.it/notizia?id=42"

    def handler(request: httpx.Request) -> httpx.Response:
        if "vertexaisearch.cloud.google.com" in str(request.url):
            return httpx.Response(
                302,
                headers={
                    "Location": "https://www.ilsole24ore.com/art/economia?utm_campaign=ai&id=9"
                },
            )
        return httpx.Response(200, text="ok")

    transport = httpx.MockTransport(handler)

    async def run() -> str:
        async with httpx.AsyncClient(transport=transport, follow_redirects=True) as client:
            return await resolve_redirect_url(
                client,
                "https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc123",
            )

    resolved = asyncio.run(run())
    assert resolved == "https://www.ilsole24ore.com/art/economia?id=9"


def test_candidate_recency_deduplication_and_clustering() -> None:
    now = datetime.now(timezone.utc)
    assert is_within_hours(now - timedelta(hours=10), max_age_hours=36, now=now)
    assert not is_within_hours(now - timedelta(hours=60), max_age_hours=36, now=now)

    existing = [
        {
            "slug": "eurozona-inflazione-al-4-e-svolta-restrittiva-bce",
            "title": "Eurozona, inflazione al 4% e svolta restrittiva BCE a dicembre",
        }
    ]
    assert is_already_covered(
        "Inflazione Eurozona al 4%, attesa svolta BCE a dicembre", existing
    )
    assert not is_already_covered(
        "SpaceX ottiene via libera FCC per costellazione orbitale", existing
    )

    items = [
        {
            "outlet_name": "ANSA Economia",
            "tier": 1,
            "title": "Borsa Milano chiude in rialzo trainata dai titoli bancari",
            "url": "https://www.ansa.it/1",
            "category": "economia",
            "published_at": now.isoformat(),
            "summary_hint": "...",
        },
        {
            "outlet_name": "Il Sole 24 Ore",
            "tier": 2,
            "title": "Borsa Milano in rialzo: corrono i titoli bancari a Piazza Affari",
            "url": "https://www.ilsole24ore.com/1",
            "category": "economia",
            "published_at": now.isoformat(),
            "summary_hint": "...",
        },
        {
            "outlet_name": "Blog Locale",
            "tier": 3,
            "title": "Evento culturale in provincia",
            "url": "https://example.org/2",
            "category": "economia",
            "published_at": (now - timedelta(hours=5)).isoformat(),
            "summary_hint": "...",
        },
    ]
    clusters = cluster_candidates(items, per_category=2)
    assert len(clusters) == 2
    assert len(clusters[0]["sources"]) == 2


def test_telegram_digest_formatting() -> None:
    edition_result = {
        "edition_id": 5,
        "articles": [
            {
                "title": "OpenAI & Apple: scontro sui segreti",
                "slug": "openai-apple-scontro",
                "category_label": "Tech, AI & Innovazione",
                "verification_score": 93,
            }
        ],
    }
    msg = format_telegram_digest(edition_result, site_url="https://la-redazione-ai.vercel.app/")
    assert "LA REDAZIONE AI" in msg
    assert "OpenAI &amp; Apple" in msg
    assert "93/100" in msg
    assert "https://la-redazione-ai.vercel.app/article/openai-apple-scontro" in msg


def test_stdlib_rss_xml_fallback_and_telegram_commands(monkeypatch) -> None:
    sample_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
      <channel>
        <title>Test Feed</title>
        <item>
          <title>Notizia &amp; Test</title>
          <link>https://www.ansa.it/notizia-1</link>
          <pubDate>Sun, 29 Nov 2026 18:00:00 GMT</pubDate>
          <description>&lt;p&gt;Testo pulito &lt;b&gt;RSS&lt;/b&gt;&lt;/p&gt;</description>
        </item>
      </channel>
    </rss>"""
    parsed = parse_rss_xml_fallback(sample_xml)
    assert len(parsed) == 1
    assert parsed[0]["title"] == "Notizia & Test"
    assert parsed[0]["link"] == "https://www.ansa.it/notizia-1"

    assert is_user_authorized(12345, "mario", "")
    assert is_user_authorized(12345, "mario", "99999, 12345")
    assert is_user_authorized(12345, "Mario", "@mario")
    assert not is_user_authorized(12345, "mario", "99999")

    sent_messages: list[tuple[int | str, str]] = []

    async def fake_send(bot_token: str, chat_id: int | str, text_html: str) -> bool:
        sent_messages.append((chat_id, text_html))
        return True

    import app.services.telegram_bot as tg_mod

    monkeypatch.setattr(tg_mod, "send_telegram_message", fake_send)

    cfg = Settings(
        telegram_bot_token="fake-token",
        telegram_allowed_user_ids="777",
        next_public_site_url="https://example.vercel.app",
    )

    res_id = asyncio.run(
        handle_telegram_update(
            {
                "message": {
                    "chat": {"id": 777, "type": "private"},
                    "from": {"id": 777, "username": "owner"},
                    "text": "/id",
                }
            },
            settings=cfg,
        )
    )
    assert res_id["handled"] is True
    assert "777" in sent_messages[-1][1]

    res_denied = asyncio.run(
        handle_telegram_update(
            {
                "message": {
                    "chat": {"id": 999, "type": "private"},
                    "from": {"id": 999, "username": "intruder"},
                    "text": "/edizione",
                }
            },
            settings=cfg,
        )
    )
    assert res_denied["authorized"] is False
    assert "Non sei autorizzato" in sent_messages[-1][1]


def test_select_important_clusters_and_large_digest() -> None:
    candidates = {
        "tech_ai": [
            {"topic_title": "T1 multi", "category": "tech_ai", "sources": [{"tier": 2}, {"tier": 2}]},
            {"topic_title": "T2 tier1", "category": "tech_ai", "sources": [{"tier": 1}]},
            {"topic_title": "T3 multi", "category": "tech_ai", "sources": [{"tier": 2}, {"tier": 3}]},
            {"topic_title": "T4 tier3 single", "category": "tech_ai", "sources": [{"tier": 3}]},
            {"topic_title": "T5 tier1 extra", "category": "tech_ai", "sources": [{"tier": 1}]},
        ],
        "economia": [
            {"topic_title": "E1 single", "category": "economia", "sources": [{"tier": 3}]},
        ],
        "attualita": [
            {"topic_title": "A1 single", "category": "attualita", "sources": [{"tier": 3}]},
            {"topic_title": "A2 single", "category": "attualita", "sources": [{"tier": 3}]},
        ],
    }
    picked = select_important_clusters(candidates, max_per_category=4)
    titles = [c["topic_title"] for c in picked]
    # T4 (single tier-3) is skipped; E1/A1 act as single fallback for categories without multi/Tier-1
    assert titles == [
        "T1 multi",
        "T2 tier1",
        "T3 multi",
        "T5 tier1 extra",
        "E1 single",
        "A1 single",
    ]

    many_articles = [
        {
            "title": f"Notizia {i}",
            "slug": f"notizia-{i}",
            "category_label": "Tech, AI & Innovazione",
            "verification_score": 88,
        }
        for i in range(1, 15)
    ]
    digest = format_telegram_digest({"articles": many_articles}, site_url="https://la-redazione-ai.vercel.app")
    assert "Notizia 12" in digest
    assert "Notizia 13" not in digest
    assert "+ altri 2 approfondimenti pubblicati sul sito" in digest


def test_cron_edition_endpoint(monkeypatch) -> None:
    from fastapi.testclient import TestClient
    import app.main as main_module
    import app.services.telegram_bot as tg_mod

    main_module.get_settings.cache_clear()
    monkeypatch.setenv("ADMIN_API_KEY", "test-cron-secret")
    main_module.get_settings.cache_clear()

    triggered: list[tuple[int | str, int | None]] = []

    async def fake_execute(chat_id, settings, per_category=None, **_kwargs) -> None:
        triggered.append((chat_id, per_category))

    monkeypatch.setattr(tg_mod, "execute_telegram_edition_task", fake_execute)

    try:
        with TestClient(main_module.app) as client:
            unauth = client.post("/api/cron/edition")
            assert unauth.status_code == 401

            resp_post = client.post(
                "/api/cron/edition?per_category=5",
                headers={"X-API-Key": "test-cron-secret"},
            )
            assert resp_post.status_code == 202
            assert resp_post.json() == {
                "status": "started",
                "is_running": True,
                "per_category": 5,
            }

            resp_get = client.get(
                "/api/cron/edition",
                headers={"X-API-Key": "test-cron-secret"},
            )
            assert resp_get.status_code == 202
            assert resp_get.json()["status"] == "started"

        assert triggered == [("", 5), ("", 4)]
    finally:
        main_module.get_settings.cache_clear()
