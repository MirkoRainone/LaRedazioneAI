"""Automated backend tests for browser extraction, verification, pipeline, and REST API."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

import app.main as main_module
from app.config import Settings, get_settings, normalize_database_url
from app.database import Base, Edition, create_db_engine, get_db
from app.main import app, reset_rate_limiter
from app.schemas import RawNewsItem, ScrapedSource
from app.services.browser_agent import PlaywrightBrowserAgent
from app.services.llm_provider import LLMService
from app.services.pipeline import NewsroomPipeline, is_item_recent


def test_browser_agent_html_extraction_and_antibot_detection() -> None:
    agent = PlaywrightBrowserAgent()

    clean_html = """
    <html><head><title>Notizia Tech</title></head>
    <body>
      <nav>Menu home contatti</nav>
      <article>
        <p>Un consorzio europeo ha stanziato 1,4 miliardi di euro per supercomputer dedicati ai modelli open-weight.</p>
        <p>Le infrastrutture saranno accessibili a università e startup nei prossimi ventiquattro mesi.</p>
      </article>
    </body></html>
    """
    extracted = agent.extract_from_html(clean_html, "https://example.org/news")
    assert "1,4 miliardi di euro" in extracted
    assert not agent.is_blocked_or_paywalled(clean_html, "Notizia Tech")

    captcha_html = "<html><title>Attention Required! | Cloudflare</title><body>Verify you are human</body></html>"
    assert agent.is_blocked_or_paywalled(captcha_html, "Attention Required! | Cloudflare")


def test_clustering_and_cross_source_verification() -> None:
    items = [
        RawNewsItem(
            outlet_name="ANSA Tecnologia",
            title="Europa lancia piano da 1,4 miliardi per supercomputer AI aperti",
            url="https://example.org/ansa",
            category="tech_ai",
        ),
        RawNewsItem(
            outlet_name="Punto Informatico",
            title="Piano Europa da 1,4 miliardi per nuovi supercomputer AI open-weight",
            url="https://example.org/pi",
            category="tech_ai",
        ),
        RawNewsItem(
            outlet_name="ANSA Economia",
            title="Inflazione Eurozona stabile al 2,1 per cento",
            url="https://example.org/eco",
            category="tech_ai",
        ),
    ]
    clusters = NewsroomPipeline.cluster_items(items, category="tech_ai", max_clusters=3)
    assert len(clusters) == 2
    assert len(clusters[0].items) == 2

    llm = LLMService(Settings(gemini_api_key="", llm_provider="gemini"))
    sources = [
        ScrapedSource(
            outlet_name="ANSA Tecnologia",
            url="https://example.org/ansa",
            original_title="Titolo ANSA",
            full_text=(
                "Il programma europeo destina 1,4 miliardi di euro per estendere i supercomputer pubblici alle PMI. "
                "I fondi copriranno ventiquattro mesi di sviluppo."
            ),
            snippet="Il programma europeo destina 1,4 miliardi di euro...",
            accessed_via_browser=True,
        ),
        ScrapedSource(
            outlet_name="Punto Informatico",
            url="https://example.org/pi",
            original_title="Titolo PI",
            full_text=(
                "Il programma europeo destina 1,4 miliardi di euro per estendere i supercomputer pubblici alle startup. "
                "L'Italia parteciperà con un nodo ad alta capacità."
            ),
            snippet="Il programma europeo destina 1,4 miliardi di euro...",
            accessed_via_browser=True,
        ),
    ]
    report = asyncio.run(llm.verify_sources(clusters[0], sources))
    assert report.verification_score >= 60
    assert len(report.verified_facts) >= 1


def test_full_pipeline_and_api_endpoints(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "test_newsroom.db"
    test_engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=test_engine)
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    class StubBrowserAgent(PlaywrightBrowserAgent):
        async def visit_and_extract(self, item: RawNewsItem) -> ScrapedSource:
            return ScrapedSource(
                outlet_name=item.outlet_name,
                url=item.url,
                original_title=item.title,
                full_text=item.summary_hint or item.title,
                snippet=self.build_snippet(item.summary_hint or item.title),
                accessed_via_browser=True,
            )

        async def find_corroborating_sources(self, query: str, category: str, existing_urls: set[str], max_results: int = 2):
            return []

    async def empty_discover(self, category: str, per_feed_limit: int = 5):
        return []

    monkeypatch.setattr(NewsroomPipeline, "discover_rss_items", empty_discover)

    settings = Settings(gemini_api_key="", llm_provider="gemini", max_clusters_per_category=1)
    pipeline = NewsroomPipeline(
        settings=settings,
        browser_agent=StubBrowserAgent(),
        llm_service=LLMService(settings),
        session_factory=TestSession,
    )
    created = asyncio.run(pipeline.run_edition(use_fallback_if_empty=True))
    assert created == 3

    def override_get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    async def noop_edition() -> None:
        main_module.state.is_running = False

    monkeypatch.setattr(main_module, "SessionLocal", TestSession)
    monkeypatch.setattr(main_module, "run_scheduled_edition", noop_edition)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            status_resp = client.get("/api/status")
            assert status_resp.status_code == 200
            status_data = status_resp.json()
            assert status_data["total_articles"] == 3
            assert status_data["articles_by_category"]["tech_ai"] == 1

            list_resp = client.get("/api/articles")
            assert list_resp.status_code == 200
            articles = list_resp.json()
            assert len(articles) == 3

            tech_resp = client.get("/api/articles?category=tech_ai")
            assert tech_resp.status_code == 200
            tech_articles = tech_resp.json()
            assert len(tech_articles) == 1
            assert tech_articles[0]["category"] == "tech_ai"

            article_id = tech_articles[0]["id"]
            detail_resp = client.get(f"/api/articles/{article_id}")
            assert detail_resp.status_code == 200
            detail = detail_resp.json()
            assert len(detail["sources"]) >= 2
            assert detail["verification_score"] > 0
    finally:
        app.dependency_overrides.clear()


def test_google_consent_detection_and_recency_filter() -> None:
    agent = PlaywrightBrowserAgent()
    lang_dump = (
        "- Italiano - Deutsch - English - Español - Français - Tutte le lingue "
        "- Afrikaans - azərbaycan - bosanski - català - euskara"
    )
    assert agent.is_junk_or_consent_text(lang_dump)
    assert agent.is_blocked_or_paywalled(
        f"<html><body>{lang_dump}</body></html>",
        "Before you continue to Google",
        "https://consent.google.com/m?continue=https://news.google.com/...",
    )

    assert not is_item_recent(
        {"published": "Tue, 30 May 2023 10:00:00 GMT"},
        "https://www.ansa.it/notizia",
        max_age_days=7,
    )
    assert not is_item_recent(
        {},
        "https://www.ansa.it/sito/notizie/tecnologia/internet_social/2023/05/30/tim-berners-lee.html",
        max_age_days=7,
    )
    now_rfc = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")
    assert is_item_recent(
        {"published": now_rfc},
        "https://www.ansa.it/notizia-fresca",
        max_age_days=7,
    )


def test_publish_article_and_trigger_edition_endpoints(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "test_publish.db"
    test_engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=test_engine)
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    def override_get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    seed_db = TestSession()
    stale = Edition(status="running", provider_used="gemini")
    seed_db.add(stale)
    seed_db.commit()
    stale_id = stale.id
    seed_db.close()

    async def noop_edition() -> None:
        main_module.state.is_running = False

    monkeypatch.setenv("ADMIN_API_KEY", "test-secret-key")
    monkeypatch.setenv("ENABLE_AUTONOMOUS_SCHEDULER", "false")
    get_settings.cache_clear()
    reset_rate_limiter()
    monkeypatch.setattr(main_module, "SessionLocal", TestSession)
    monkeypatch.setattr(main_module, "run_scheduled_edition", noop_edition)
    main_module.state.is_running = False
    app.dependency_overrides[get_db] = override_get_db
    auth_headers = {"X-API-Key": "test-secret-key"}

    try:
        with TestClient(app) as client:
            check_db = TestSession()
            cleaned = check_db.query(Edition).filter(Edition.id == stale_id).first()
            assert cleaned is not None
            assert cleaned.status == "failed"
            check_db.close()

            payload = {
                "category": "tech_ai",
                "title": "Nuovi standard aperti per agenti AI nel web",
                "subtitle": "Verifica incrociata su due testate internazionali",
                "summary": "Due testate confermano la convergenza su protocolli aperti e sandbox.",
                "content_markdown": "## Analisi\n\nSecondo **TechCrunch** e **ANSA** i nuovi standard aumentano la sicurezza.",
                "verification_score": 88,
                "consensus_level": "alto",
                "verified_facts": ["Protocolli aperti adottati per l'esecuzione in sandbox."],
                "single_source_claims": [],
                "discrepancies": [],
                "sources": [
                    {
                        "outlet_name": "ANSA Tecnologia",
                        "url": "https://www.ansa.it/esempio",
                        "original_title": "Standard AI aperti",
                        "extracted_snippet": "Testo verificato da ANSA.",
                        "accessed_via_browser": False,
                    },
                    {
                        "outlet_name": "TechCrunch",
                        "url": "https://techcrunch.com/esempio",
                        "original_title": "Open AI agent standards",
                        "extracted_snippet": "Verified summary from TechCrunch.",
                        "accessed_via_browser": False,
                    },
                ],
                "provider_used": "antigravity",
            }
            unauth_resp = client.post("/api/articles/publish", json=payload)
            assert unauth_resp.status_code == 401

            wrong_resp = client.post(
                "/api/articles/publish",
                json=payload,
                headers={"X-API-Key": "wrong-key"},
            )
            assert wrong_resp.status_code == 401

            pub_resp = client.post("/api/articles/publish", json=payload, headers=auth_headers)
            assert pub_resp.status_code == 201
            created_article = pub_resp.json()
            assert created_article["sources_count"] == 2

            detail_resp = client.get(f"/api/articles/{created_article['id']}")
            assert detail_resp.status_code == 200
            assert detail_resp.json()["title"] == payload["title"]

            status_resp = client.get("/api/status")
            assert status_resp.status_code == 200
            assert status_resp.json()["last_provider_used"] == "antigravity"
            assert status_resp.json()["scheduler_enabled"] is False

            main_module.state.is_running = False
            run_resp = client.post("/api/editions/run", headers=auth_headers)
            assert run_resp.status_code == 200
            assert run_resp.json()["status"] == "started"
            assert run_resp.json()["is_running"] is True
    finally:
        main_module.state.is_running = False
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        reset_rate_limiter()


def test_production_endpoints_batch_delete_health_and_ratelimit(
    tmp_path: Path, monkeypatch
) -> None:
    assert (
        normalize_database_url("postgres://user:pass@host/db")
        == "postgresql+psycopg://user:pass@host/db"
    )
    assert (
        normalize_database_url("postgresql://user:pass@host/db")
        == "postgresql+psycopg://user:pass@host/db"
    )
    assert normalize_database_url("sqlite:///./newsroom.db") == "sqlite:///./newsroom.db"

    db_file = tmp_path / "test_prod.db"
    test_engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=test_engine)
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    def override_get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setenv("ADMIN_API_KEY", "")
    monkeypatch.setenv("ENABLE_AUTONOMOUS_SCHEDULER", "false")
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "100")
    get_settings.cache_clear()
    reset_rate_limiter()
    monkeypatch.setattr(main_module, "SessionLocal", TestSession)
    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            health_resp = client.get("/api/health")
            assert health_resp.status_code == 200
            assert health_resp.json()["status"] == "ok"
            assert health_resp.json()["database"] == "ok"

            sample_article = {
                "category": "economia",
                "title": "Banca centrale mantiene approccio prudente sui tassi",
                "subtitle": "Analisi multi-fonte sui mercati europei",
                "summary": "Due testate confermano la linea prudente della banca centrale.",
                "content_markdown": "## Mercati\n\nSecondo **ANSA** e **Il Sole 24 Ore** prevale la cautela.",
                "verification_score": 90,
                "consensus_level": "alto",
                "verified_facts": ["Linea prudente confermata dai verbali."],
                "single_source_claims": [],
                "discrepancies": [],
                "sources": [
                    {
                        "outlet_name": "ANSA Economia",
                        "url": "https://www.ansa.it/economia-1",
                        "original_title": "Tassi stabili",
                        "extracted_snippet": "Linea prudente confermata.",
                        "accessed_via_browser": False,
                    }
                ],
                "provider_used": "antigravity",
            }
            # Fail-closed when ADMIN_API_KEY is empty
            fail_closed = client.post("/api/articles/publish", json=sample_article)
            assert fail_closed.status_code == 503

            # Enable API key for batch publish and delete
            monkeypatch.setenv("ADMIN_API_KEY", "prod-key-123")
            get_settings.cache_clear()
            headers = {"X-API-Key": "prod-key-123"}

            second_article = {
                **sample_article,
                "category": "attualita",
                "title": "Nuovo piano per la sicurezza ferroviaria in Europa",
            }
            batch_payload = {
                "provider_used": "antigravity",
                "articles": [sample_article, second_article, sample_article],
            }
            batch_resp = client.post(
                "/api/editions/publish", json=batch_payload, headers=headers
            )
            assert batch_resp.status_code == 201
            batch_data = batch_resp.json()
            assert batch_data["published_count"] == 2
            assert batch_data["skipped_duplicates"] == 1

            list_resp = client.get("/api/articles?limit=1&offset=0")
            assert list_resp.status_code == 200
            assert list_resp.headers.get("X-Total-Count") == "2"
            assert len(list_resp.json()) == 1

            first_slug = batch_data["articles"][0]["slug"]
            first_detail = client.get(f"/api/articles/{first_slug}")
            assert first_detail.status_code == 200
            detail_json = first_detail.json()
            assert detail_json["topic_tag"] != ""
            assert len(detail_json["key_metrics"]) >= 2
            assert len(detail_json["framing_comparison"]) >= 1
            assert detail_json["sources"][0]["source_tier"] == 1
            assert "Tier 1" in detail_json["sources"][0]["source_tier_label"]

            topic_name = detail_json["topic_tag"]
            topic_resp = client.get("/api/articles", params={"topic": topic_name})
            assert topic_resp.status_code == 200
            assert len(topic_resp.json()) >= 1

            # Test evolving story update_if_exists=True
            updated_payload = {
                "provider_used": "antigravity",
                "articles": [
                    {
                        **second_article,
                        "subtitle": "Aggiornamento serale sul piano ferroviario",
                        "verification_score": 95,
                        "update_if_exists": True,
                    }
                ],
            }
            upd_resp = client.post(
                "/api/editions/publish", json=updated_payload, headers=headers
            )
            assert upd_resp.status_code == 201
            upd_data = upd_resp.json()
            assert upd_data["updated_count"] == 1
            assert upd_data["articles"][0]["updated_at"] is not None

            excl_resp = client.get(f"/api/articles?exclude_slug={first_slug}")
            assert excl_resp.status_code == 200
            assert all(item["slug"] != first_slug for item in excl_resp.json())

            del_resp = client.delete(f"/api/articles/{first_slug}", headers=headers)
            assert del_resp.status_code == 200
            assert del_resp.json()["deleted"] is True

            missing_resp = client.delete(f"/api/articles/{first_slug}", headers=headers)
            assert missing_resp.status_code == 404

            # Rate limiting check
            monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "2")
            get_settings.cache_clear()
            reset_rate_limiter()
            assert client.get("/api/status").status_code == 200
            assert client.get("/api/status").status_code == 200
            assert client.get("/api/status").status_code == 429
            # /api/health bypasses rate limit
            assert client.get("/api/health").status_code == 200
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        reset_rate_limiter()
