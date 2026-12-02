"""FastAPI application with optional background scheduler, API-key auth, rate limiting, and public REST endpoints."""

from __future__ import annotations

import asyncio
import json
import logging
import secrets
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, text
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.database import Article, Edition, SessionLocal, SourceItem, get_db, init_db
from app.schemas import (
    ArticleCardOut,
    ArticleDetailOut,
    DeleteArticleOut,
    EditionTriggerOut,
    HealthOut,
    KeyMetric,
    PublishArticleIn,
    PublishEditionIn,
    PublishEditionOut,
    SourceItemOut,
    StatusOut,
)
from app.utils import (
    CATEGORIES,
    extract_fallback_framing,
    extract_fallback_key_metrics,
    get_source_tier,
    get_source_tier_label,
    infer_topic_tag,
    slugify,
)

logger = logging.getLogger(__name__)


class SchedulerState:
    """Tracks optional background edition execution state."""

    def __init__(self) -> None:
        self.scheduler: Any = None
        self.is_running: bool = False
        self.lock = asyncio.Lock()


state = SchedulerState()
_rate_buckets: dict[str, deque[float]] = defaultdict(deque)


def reset_rate_limiter() -> None:
    """Clear in-memory rate limit counters (used by tests)."""
    _rate_buckets.clear()


def require_admin_api_key(
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
) -> str:
    """Enforce fail-closed API key authentication for mutating endpoints."""
    settings = get_settings()
    if not settings.admin_api_key:
        raise HTTPException(
            status_code=503,
            detail="ADMIN_API_KEY non configurata sul server.",
        )
    if not x_api_key or not secrets.compare_digest(x_api_key, settings.admin_api_key):
        raise HTTPException(
            status_code=401,
            detail="API key non valida o mancante.",
        )
    return x_api_key


async def run_scheduled_edition() -> None:
    """Execute one autonomous edition safely when optional local scraper deps are enabled."""
    if state.lock.locked():
        logger.info("Scheduled edition skipped because previous run is still active.")
        return

    from app.services.pipeline import NewsroomPipeline

    async with state.lock:
        state.is_running = True
        try:
            pipeline = NewsroomPipeline()
            created = await pipeline.run_edition()
            logger.info("Autonomous edition completed: %s new articles published.", created)
        except Exception:
            logger.exception("Autonomous edition failed.")
        finally:
            state.is_running = False


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize DB, clean stale runs, and optionally start APScheduler when enabled."""
    settings = get_settings()
    init_db()

    db = SessionLocal()
    try:
        stale_editions = db.query(Edition).filter(Edition.status == "running").all()
        for stale in stale_editions:
            stale.status = "failed"
        untagged = db.query(Article).filter(Article.topic_tag == "").all()
        for art in untagged:
            art.topic_tag = infer_topic_tag(art.category, art.title)
        if stale_editions or untagged:
            db.commit()
        has_articles = db.query(Article.id).first() is not None
    finally:
        db.close()

    if settings.enable_autonomous_scheduler:
        from apscheduler.schedulers.asyncio import AsyncIOScheduler

        scheduler = AsyncIOScheduler(timezone=timezone.utc)
        scheduler.add_job(
            run_scheduled_edition,
            "interval",
            minutes=max(5, settings.schedule_interval_minutes),
            id="autonomous_newsroom_edition",
            replace_existing=True,
        )
        scheduler.start()
        state.scheduler = scheduler

        if not has_articles:
            asyncio.create_task(run_scheduled_edition())
    else:
        logger.info("Autonomous scheduler disabled (Antigravity publisher mode).")

    polling_task: asyncio.Task | None = None
    if settings.telegram_polling and settings.telegram_bot_token:
        from app.services.telegram_bot import poll_telegram_updates_loop

        polling_task = asyncio.create_task(poll_telegram_updates_loop())

    try:
        yield
    finally:
        if polling_task is not None:
            polling_task.cancel()
            try:
                await polling_task
            except asyncio.CancelledError:
                pass
        if state.scheduler is not None:
            state.scheduler.shutdown(wait=False)
            state.scheduler = None


app = FastAPI(
    title="AI Newsroom API",
    description="API pubblica del quotidiano digitale con verifica incrociata multi-fonte.",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Key"],
    expose_headers=["X-Total-Count"],
)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    """Simple sliding-window per-IP rate limiter for public HTTP requests."""
    settings = get_settings()
    limit = settings.rate_limit_per_minute
    path = request.url.path

    if limit > 0 and request.method != "OPTIONS" and path != "/api/health":
        forwarded = request.headers.get("x-forwarded-for", "")
        client_ip = (
            forwarded.split(",")[0].strip()
            if forwarded
            else (request.client.host if request.client else "unknown")
        )
        now = time.monotonic()
        bucket = _rate_buckets[client_ip]
        while bucket and now - bucket[0] >= 60.0:
            bucket.popleft()
        if len(bucket) >= limit:
            return JSONResponse(
                status_code=429,
                content={"detail": "Troppe richieste, riprova tra poco."},
            )
        bucket.append(now)

    return await call_next(request)


def _to_card_out(article: Article) -> ArticleCardOut:
    topic_tag = getattr(article, "topic_tag", "") or infer_topic_tag(
        article.category, article.title
    )
    return ArticleCardOut(
        id=article.id,
        slug=article.slug,
        category=article.category,
        category_label=CATEGORIES.get(article.category, article.category),
        title=article.title,
        subtitle=article.subtitle,
        summary=article.summary,
        verification_score=article.verification_score,
        consensus_level=article.consensus_level,
        verified_facts=article.verified_facts,
        sources_count=article.sources_count,
        outlets=[src.outlet_name for src in article.sources],
        published_at=article.published_at,
        topic_tag=topic_tag,
        updated_at=getattr(article, "updated_at", None),
    )


def _to_detail_out(article: Article) -> ArticleDetailOut:
    card = _to_card_out(article)
    raw_framing = getattr(article, "framing_comparison", [])
    framing = raw_framing if raw_framing else extract_fallback_framing(article.sources)
    raw_metrics = getattr(article, "key_metrics", [])
    metrics_dicts = (
        raw_metrics
        if raw_metrics
        else extract_fallback_key_metrics(
            article.verified_facts,
            article.summary,
            article.verification_score,
            article.sources_count,
        )
    )
    sources_out = []
    for src in article.sources:
        tier = get_source_tier(src.outlet_name, src.url)
        sources_out.append(
            SourceItemOut(
                id=src.id,
                outlet_name=src.outlet_name,
                url=src.url,
                original_title=src.original_title,
                extracted_snippet=src.extracted_snippet,
                accessed_via_browser=src.accessed_via_browser,
                scraped_at=src.scraped_at,
                source_tier=tier,
                source_tier_label=get_source_tier_label(tier),
            )
        )

    return ArticleDetailOut(
        **card.model_dump(),
        content_markdown=article.content_markdown,
        single_source_claims=article.single_source_claims,
        discrepancies=article.discrepancies,
        framing_comparison=framing,
        key_metrics=[KeyMetric(**m) for m in metrics_dicts],
        sources=sources_out,
    )


def _create_article_record(
    db: Session,
    edition_id: int,
    payload: PublishArticleIn,
    slug: str,
    published_at: datetime,
) -> Article:
    """Persist one verified Article and its SourceItem rows inside an active transaction."""
    topic_tag = payload.topic_tag.strip() or infer_topic_tag(payload.category, payload.title)
    metrics_payload = [m.model_dump() for m in payload.key_metrics]
    article = Article(
        slug=slug,
        edition_id=edition_id,
        category=payload.category,
        title=payload.title,
        subtitle=payload.subtitle,
        summary=payload.summary,
        content_markdown=payload.content_markdown,
        verification_score=payload.verification_score,
        consensus_level=payload.consensus_level,
        verified_facts_json=json.dumps(payload.verified_facts, ensure_ascii=False),
        single_source_claims_json=json.dumps(
            payload.single_source_claims, ensure_ascii=False
        ),
        discrepancies_json=json.dumps(payload.discrepancies, ensure_ascii=False),
        framing_json=json.dumps(payload.framing_comparison, ensure_ascii=False),
        key_metrics_json=json.dumps(metrics_payload, ensure_ascii=False),
        topic_tag=topic_tag,
        sources_count=len(payload.sources),
        published_at=published_at,
    )
    db.add(article)
    db.flush()

    for src in payload.sources:
        db.add(
            SourceItem(
                article_id=article.id,
                outlet_name=src.outlet_name,
                url=src.url,
                original_title=src.original_title,
                extracted_snippet=src.extracted_snippet,
                accessed_via_browser=src.accessed_via_browser,
            )
        )
    return article


def _update_article_record(
    db: Session,
    article: Article,
    payload: PublishArticleIn,
    updated_at: datetime,
) -> Article:
    """Update an evolving story in place while preserving its slug and original published_at."""
    article.subtitle = payload.subtitle
    article.summary = payload.summary
    article.content_markdown = payload.content_markdown
    article.verification_score = payload.verification_score
    article.consensus_level = payload.consensus_level
    article.verified_facts_json = json.dumps(payload.verified_facts, ensure_ascii=False)
    article.single_source_claims_json = json.dumps(
        payload.single_source_claims, ensure_ascii=False
    )
    article.discrepancies_json = json.dumps(payload.discrepancies, ensure_ascii=False)
    article.framing_json = json.dumps(payload.framing_comparison, ensure_ascii=False)
    article.key_metrics_json = json.dumps(
        [m.model_dump() for m in payload.key_metrics], ensure_ascii=False
    )
    article.topic_tag = payload.topic_tag.strip() or infer_topic_tag(
        payload.category, payload.title
    )
    article.sources_count = len(payload.sources)
    article.updated_at = updated_at

    article.sources.clear()
    db.flush()
    for src in payload.sources:
        db.add(
            SourceItem(
                article_id=article.id,
                outlet_name=src.outlet_name,
                url=src.url,
                original_title=src.original_title,
                extracted_snippet=src.extracted_snippet,
                accessed_via_browser=src.accessed_via_browser,
            )
        )
    return article


@app.get("/api/health", response_model=HealthOut)
def health_check(db: Session = Depends(get_db)) -> HealthOut:
    """Liveness & DB readiness probe for Render/Railway health checks."""
    settings = get_settings()
    db.execute(text("SELECT 1"))
    articles_count = db.query(func.count(Article.id)).scalar() or 0
    return HealthOut(
        status="ok",
        database="ok",
        articles_count=articles_count,
        scheduler_enabled=settings.enable_autonomous_scheduler,
    )


@app.get("/api/articles", response_model=list[ArticleCardOut])
def list_articles(
    response: Response,
    category: Optional[str] = Query(default=None),
    topic: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    exclude_slug: Optional[str] = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[ArticleCardOut]:
    """Return published articles ordered newest-first, setting X-Total-Count for pagination."""
    base_query = db.query(Article)
    if category and category != "all":
        base_query = base_query.filter(Article.category == category)
    if topic:
        base_query = base_query.filter(Article.topic_tag == topic.strip())
    if exclude_slug:
        base_query = base_query.filter(Article.slug != exclude_slug)
    if search:
        pattern = f"%{search.strip()}%"
        base_query = base_query.filter(
            Article.title.ilike(pattern)
            | Article.subtitle.ilike(pattern)
            | Article.summary.ilike(pattern)
        )

    total_count = base_query.count()
    response.headers["X-Total-Count"] = str(total_count)

    articles = (
        base_query.options(joinedload(Article.sources))
        .order_by(Article.published_at.desc(), Article.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [_to_card_out(article) for article in articles]


@app.get("/api/articles/{article_id}", response_model=ArticleDetailOut)
def get_article(article_id: str, db: Session = Depends(get_db)) -> ArticleDetailOut:
    """Return full article details, cross-verification report, and inspected sources."""
    query = db.query(Article).options(joinedload(Article.sources))
    if article_id.isdigit():
        article = query.filter(Article.id == int(article_id)).first()
    else:
        article = query.filter(Article.slug == article_id).first()

    if article is None:
        raise HTTPException(status_code=404, detail="Articolo non trovato")

    return _to_detail_out(article)


@app.get("/api/status", response_model=StatusOut)
def get_status(db: Session = Depends(get_db)) -> StatusOut:
    """Return newsroom status, active provider info, and category counts."""
    settings = get_settings()
    last_edition = (
        db.query(Edition)
        .order_by(Edition.created_at.desc(), Edition.id.desc())
        .first()
    )

    rows = (
        db.query(Article.category, func.count(Article.id))
        .group_by(Article.category)
        .all()
    )
    by_category = {cat: 0 for cat in CATEGORIES}
    for cat, count in rows:
        by_category[cat] = count

    next_run_at: Optional[datetime] = None
    if state.scheduler is not None:
        job = state.scheduler.get_job("autonomous_newsroom_edition")
        if job is not None:
            next_run_at = job.next_run_time

    provider = settings.llm_provider.strip().lower()
    model = settings.ollama_model if provider == "ollama" else settings.gemini_model

    return StatusOut(
        llm_provider=provider,
        llm_model=model,
        schedule_interval_minutes=settings.schedule_interval_minutes,
        is_running=state.is_running,
        last_edition_at=last_edition.created_at if last_edition else None,
        last_edition_status=last_edition.status if last_edition else None,
        last_provider_used=last_edition.provider_used if last_edition else None,
        next_run_at=next_run_at,
        total_articles=sum(by_category.values()),
        articles_by_category=by_category,
        scheduler_enabled=settings.enable_autonomous_scheduler,
    )


@app.post("/api/editions/run", response_model=EditionTriggerOut)
async def trigger_edition_run(
    _: str = Depends(require_admin_api_key),
) -> EditionTriggerOut:
    """Trigger an autonomous newsroom edition immediately when local scraper deps exist."""
    try:
        import app.services.pipeline  # noqa: F401
    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail="Pipeline autonoma non disponibile in questa build leggera.",
        ) from exc

    if state.lock.locked() or state.is_running:
        return EditionTriggerOut(status="already_running", is_running=True)

    state.is_running = True
    asyncio.create_task(run_scheduled_edition())
    return EditionTriggerOut(status="started", is_running=True)


@app.post("/api/articles/publish", response_model=ArticleDetailOut, status_code=201)
def publish_article(
    payload: PublishArticleIn,
    _: str = Depends(require_admin_api_key),
    db: Session = Depends(get_db),
) -> ArticleDetailOut:
    """Publish a single pre-verified article from an authorized research agent."""
    edition = Edition(
        status="completed",
        articles_count=1,
        provider_used=payload.provider_used.strip() or "antigravity",
    )
    db.add(edition)
    db.flush()

    base_slug = slugify(payload.title)
    slug = base_slug
    if db.query(Article.id).filter(Article.slug == slug).first() is not None:
        slug = f"{base_slug}-{int(datetime.now(timezone.utc).timestamp())}"

    article = _create_article_record(
        db=db,
        edition_id=edition.id,
        payload=payload,
        slug=slug,
        published_at=datetime.now(timezone.utc),
    )
    db.commit()

    loaded = (
        db.query(Article)
        .options(joinedload(Article.sources))
        .filter(Article.id == article.id)
        .first()
    )
    assert loaded is not None
    return _to_detail_out(loaded)


@app.post("/api/editions/publish", response_model=PublishEditionOut, status_code=201)
def publish_edition(
    payload: PublishEditionIn,
    _: str = Depends(require_admin_api_key),
    db: Session = Depends(get_db),
) -> PublishEditionOut:
    """Publish a full batch edition atomically with slug-based duplicate skipping."""
    provider_used = payload.provider_used.strip() or "antigravity"
    edition = Edition(
        status="completed",
        articles_count=0,
        provider_used=provider_used,
    )
    db.add(edition)
    db.flush()

    existing_by_slug = {a.slug: a for a in db.query(Article).all()}
    touched_ids: list[int] = []
    published_count = 0
    updated_count = 0
    skipped_duplicates = 0
    now = datetime.now(timezone.utc)

    for idx, item in enumerate(payload.articles):
        candidate_slug = slugify(item.title)
        existing = existing_by_slug.get(candidate_slug)
        if existing is not None:
            if item.update_if_exists:
                _update_article_record(db=db, article=existing, payload=item, updated_at=now)
                if existing.id not in touched_ids:
                    touched_ids.append(existing.id)
                updated_count += 1
            else:
                skipped_duplicates += 1
            continue

        article = _create_article_record(
            db=db,
            edition_id=edition.id,
            payload=item,
            slug=candidate_slug,
            published_at=now - timedelta(seconds=idx),
        )
        existing_by_slug[candidate_slug] = article
        touched_ids.append(article.id)
        published_count += 1

    edition.articles_count = published_count + updated_count
    db.commit()

    published_articles = (
        db.query(Article)
        .options(joinedload(Article.sources))
        .filter(Article.id.in_(touched_ids))
        .order_by(Article.id.desc())
        .all()
        if touched_ids
        else []
    )

    return PublishEditionOut(
        edition_id=edition.id,
        provider_used=provider_used,
        published_count=published_count,
        updated_count=updated_count,
        skipped_duplicates=skipped_duplicates,
        articles=[_to_card_out(a) for a in published_articles],
    )


@app.delete("/api/articles/{article_id}", response_model=DeleteArticleOut)
def delete_article(
    article_id: str,
    _: str = Depends(require_admin_api_key),
    db: Session = Depends(get_db),
) -> DeleteArticleOut:
    """Delete an article (by numeric ID or slug) and its associated sources."""
    if article_id.isdigit():
        article = db.query(Article).filter(Article.id == int(article_id)).first()
    else:
        article = db.query(Article).filter(Article.slug == article_id).first()

    if article is None:
        raise HTTPException(status_code=404, detail="Articolo non trovato")

    deleted_id = article.id
    db.delete(article)
    db.commit()
    return DeleteArticleOut(deleted=True, id=deleted_id)


@app.post("/api/telegram/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_secret: Optional[str] = Header(
        default=None, alias="X-Telegram-Bot-Api-Secret-Token"
    ),
) -> dict[str, Any]:
    """Handle Telegram Bot updates (/edizione, /stato, /id) via webhook."""
    settings = get_settings()
    if settings.telegram_webhook_secret:
        if not x_telegram_secret or not secrets.compare_digest(
            x_telegram_secret, settings.telegram_webhook_secret
        ):
            raise HTTPException(status_code=401, detail="Secret Telegram non valido.")

    from app.services.telegram_bot import handle_telegram_update

    update = await request.json()
    await handle_telegram_update(update, settings=settings, run_in_background=True)
    return {"ok": True}


@app.api_route("/api/cron/edition", methods=["GET", "POST"])
async def trigger_cron_edition(
    per_category: int = Query(default=4, ge=1, le=6),
    _: str = Depends(require_admin_api_key),
) -> JSONResponse:
    """Protected endpoint for external schedulers (e.g. cron-job.org) to trigger a cloud edition."""
    from app.services.telegram_bot import _edition_lock, execute_telegram_edition_task

    if _edition_lock.locked():
        return JSONResponse(
            status_code=200,
            content={"status": "already_running", "is_running": True},
        )

    settings = get_settings()
    asyncio.create_task(
        execute_telegram_edition_task(
            chat_id="",
            settings=settings,
            per_category=per_category,
        )
    )
    return JSONResponse(
        status_code=202,
        content={"status": "started", "is_running": True, "per_category": per_category},
    )
