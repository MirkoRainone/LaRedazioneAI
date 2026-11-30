"""Telegram Bot command handler (/edizione, /stato, /id) via Webhook or Polling."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any, Callable

import httpx
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.config import Settings, get_settings
from app.database import Article, Edition, SessionLocal, SourceItem
from app.utils import (
    CATEGORIES,
    extract_fallback_framing,
    extract_fallback_key_metrics,
    infer_topic_tag,
    slugify,
)

logger = logging.getLogger(__name__)

_edition_lock = asyncio.Lock()


def is_user_authorized(user_id: int | str, username: str, allowed_csv: str) -> bool:
    """Check whether a Telegram user ID or @username is permitted to run /edizione."""
    cleaned = (allowed_csv or "").strip()
    if not cleaned:
        return True
    allowed_tokens = {tok.strip().lower() for tok in cleaned.split(",") if tok.strip()}
    uid_str = str(user_id).strip().lower()
    uname = (username or "").strip().lower().lstrip("@")
    candidates = {uid_str}
    if uname:
        candidates.add(uname)
        candidates.add(f"@{uname}")
    return bool(candidates & allowed_tokens)


async def send_telegram_message(
    bot_token: str,
    chat_id: int | str,
    text_html: str,
) -> bool:
    """Send a Telegram HTML message asynchronously via Bot API."""
    if not bot_token or not chat_id:
        return False
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                url,
                json={
                    "chat_id": chat_id,
                    "text": text_html,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": False,
                },
            )
            resp.raise_for_status()
            return True
    except Exception as exc:
        logger.warning("Telegram sendMessage failed: %s", exc)
        return False


def _save_edition_to_db(
    db: Session,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Persist generated cloud edition articles into DB and return card summaries."""
    provider_used = str(payload.get("provider_used") or "cloud")
    edition = Edition(status="completed", articles_count=0, provider_used=provider_used)
    db.add(edition)
    db.flush()

    existing_slugs = {row[0] for row in db.query(Article.slug).all()}
    created_ids: list[int] = []
    skipped = 0
    now = datetime.now(timezone.utc)

    for idx, item in enumerate(payload.get("articles", [])):
        slug = slugify(item["title"])
        if slug in existing_slugs:
            skipped += 1
            continue
        existing_slugs.add(slug)

        metrics = item.get("key_metrics") or extract_fallback_key_metrics(
            item.get("verified_facts", []),
            item.get("summary", ""),
            int(item.get("verification_score", 75)),
            len(item.get("sources", [])),
        )
        framing = item.get("framing_comparison") or extract_fallback_framing(
            item.get("sources", [])
        )
        topic_tag = (item.get("topic_tag") or "").strip() or infer_topic_tag(
            item["category"], item["title"]
        )

        article = Article(
            slug=slug,
            edition_id=edition.id,
            category=item["category"],
            title=item["title"],
            subtitle=item["subtitle"],
            summary=item["summary"],
            content_markdown=item["content_markdown"],
            verification_score=int(item["verification_score"]),
            consensus_level=item["consensus_level"],
            verified_facts_json=json.dumps(item.get("verified_facts", []), ensure_ascii=False),
            single_source_claims_json=json.dumps(
                item.get("single_source_claims", []), ensure_ascii=False
            ),
            discrepancies_json=json.dumps(item.get("discrepancies", []), ensure_ascii=False),
            framing_json=json.dumps(framing, ensure_ascii=False),
            key_metrics_json=json.dumps(metrics, ensure_ascii=False),
            topic_tag=topic_tag,
            sources_count=len(item.get("sources", [])),
            published_at=now,
        )
        db.add(article)
        db.flush()

        for src in item.get("sources", []):
            db.add(
                SourceItem(
                    article_id=article.id,
                    outlet_name=src["outlet_name"],
                    url=src["url"],
                    original_title=src["original_title"],
                    extracted_snippet=src["extracted_snippet"],
                    accessed_via_browser=bool(src.get("accessed_via_browser", False)),
                )
            )
        created_ids.append(article.id)

    edition.articles_count = len(created_ids)
    db.commit()

    published_articles = (
        db.query(Article)
        .options(joinedload(Article.sources))
        .filter(Article.id.in_(created_ids))
        .order_by(Article.id.desc())
        .all()
        if created_ids
        else []
    )

    return {
        "edition_id": edition.id,
        "provider_used": provider_used,
        "published_count": len(created_ids),
        "skipped_duplicates": skipped,
        "articles": [
            {
                "id": a.id,
                "slug": a.slug,
                "title": a.title,
                "category": a.category,
                "category_label": CATEGORIES.get(a.category, a.category),
                "verification_score": a.verification_score,
            }
            for a in published_articles
        ],
    }


async def execute_telegram_edition_task(
    chat_id: int | str,
    settings: Settings,
    session_factory: Callable[[], Session] = SessionLocal,
    per_category: int | None = None,
) -> None:
    """Run RSS discovery + Gemini/fallback synthesis, save to DB, and broadcast to channel."""
    if _edition_lock.locked():
        await send_telegram_message(
            settings.telegram_bot_token,
            chat_id,
            "⏳ C'è già un'edizione in corso. Attendi qualche secondo che termini.",
        )
        return

    async with _edition_lock:
        try:
            from scripts.publish_edition import format_telegram_digest
            from scripts.run_cloud_edition import build_cloud_edition_payload

            db = session_factory()
            try:
                rows = (
                    db.query(Article.slug, Article.title)
                    .order_by(Article.id.desc())
                    .limit(100)
                    .all()
                )
                existing_articles = [{"slug": r[0], "title": r[1]} for r in rows]
                existing_slugs = {r[0] for r in rows}
            finally:
                db.close()

            target_per_category = max(
                1, min(6, per_category if per_category is not None else settings.max_clusters_per_category)
            )
            payload = await build_cloud_edition_payload(
                api_url="",
                per_category=target_per_category,
                max_age_hours=36,
                gemini_api_key=settings.gemini_api_key,
                gemini_model=settings.gemini_model,
                hf_api_key=settings.hf_api_key,
                hf_model=settings.hf_model,
                existing_articles=existing_articles,
            )

            # Filter against existing DB articles before saving
            db = session_factory()
            try:
                all_existing_slugs = existing_slugs | {row[0] for row in db.query(Article.slug).all()}
                fresh_articles = [
                    art
                    for art in payload.get("articles", [])
                    if slugify(art["title"]) not in all_existing_slugs
                ]
                if not fresh_articles:
                    await send_telegram_message(
                        settings.telegram_bot_token,
                        chat_id,
                        "ℹ️ Nessuna nuova notizia rilevante rispetto a quelle già pubblicate sul sito.",
                    )
                    return

                payload["articles"] = fresh_articles
                result = _save_edition_to_db(db, payload)
            finally:
                db.close()

            channel_sent = False
            if settings.telegram_chat_id and result["articles"]:
                digest = format_telegram_digest(result, site_url=settings.next_public_site_url)
                channel_sent = await send_telegram_message(
                    settings.telegram_bot_token,
                    settings.telegram_chat_id,
                    digest,
                )

            channel_note = (
                f" e postato su {settings.telegram_chat_id}" if channel_sent else ""
            )
            await send_telegram_message(
                settings.telegram_bot_token,
                chat_id,
                (
                    f"✅ <b>Edizione #{result['edition_id']} completata!</b>\n"
                    f"Pubblicati <b>{result['published_count']}</b> nuovi articoli sul sito"
                    f"{channel_note}.\n\n"
                    f"🌐 {settings.next_public_site_url}"
                ),
            )
        except Exception as exc:
            logger.exception("Telegram /edizione failed")
            await send_telegram_message(
                settings.telegram_bot_token,
                chat_id,
                f"❌ Errore durante la generazione dell'edizione: <code>{exc}</code>",
            )


async def handle_telegram_update(
    update: dict[str, Any],
    settings: Settings | None = None,
    session_factory: Callable[[], Session] = SessionLocal,
    run_in_background: bool = True,
) -> dict[str, Any]:
    """Process one incoming Telegram update for /start, /id, /stato, and /edizione."""
    cfg = settings or get_settings()
    message = update.get("message")
    if not isinstance(message, dict):
        return {"handled": False, "reason": "not_a_message"}

    chat = message.get("chat") or {}
    if chat.get("type") != "private":
        return {"handled": False, "reason": "non_private_chat"}

    text = (message.get("text") or "").strip()
    if not text.startswith("/"):
        return {"handled": False, "reason": "not_a_command"}

    command = text.split()[0].split("@")[0].lower()
    chat_id = chat.get("id")
    sender = message.get("from") or {}
    user_id = sender.get("id", chat_id)
    username = sender.get("username", "")

    if command in {"/start", "/id", "/help"}:
        reply = (
            "🗞 <b>La Redazione AI — Controllo Remoto</b>\n\n"
            f"Il tuo ID Telegram è: <code>{user_id}</code>\n\n"
            "<b>Comandi disponibili:</b>\n"
            "• /edizione — Pubblica le notizie più importanti dai 32 feed RSS (fino a 4 per categoria, puoi anche scrivere <code>/edizione 5</code>)\n"
            "• /stato — Mostra numero articoli e ultima edizione\n"
            "• /id — Mostra il tuo ID Telegram"
        )
        await send_telegram_message(cfg.telegram_bot_token, chat_id, reply)
        return {"handled": True, "command": command}

    if command == "/stato":
        db = session_factory()
        try:
            total = db.query(func.count(Article.id)).scalar() or 0
            last_ed = (
                db.query(Edition)
                .order_by(Edition.created_at.desc(), Edition.id.desc())
                .first()
            )
            last_str = (
                last_ed.created_at.strftime("%d/%m/%Y %H:%M UTC")
                if last_ed and last_ed.created_at
                else "Nessuna"
            )
            provider = last_ed.provider_used if last_ed else "n/d"
        finally:
            db.close()

        reply = (
            "📊 <b>Stato Redazione AI</b>\n"
            f"• Articoli in archivio: <b>{total}</b>\n"
            f"• Ultima edizione: <b>{last_str}</b> ({provider})\n"
            f"• Sito: {cfg.next_public_site_url}"
        )
        await send_telegram_message(cfg.telegram_bot_token, chat_id, reply)
        return {"handled": True, "command": command}

    if command == "/edizione":
        if not is_user_authorized(user_id, username, cfg.telegram_allowed_user_ids):
            await send_telegram_message(
                cfg.telegram_bot_token,
                chat_id,
                f"⛔ Non sei autorizzato a lanciare edizioni.\nIl tuo ID Telegram è: <code>{user_id}</code>",
            )
            return {"handled": True, "command": command, "authorized": False}

        requested_per_cat: int | None = None
        parts = text.split()
        if len(parts) > 1 and parts[1].isdigit():
            requested_per_cat = max(1, min(6, int(parts[1])))

        await send_telegram_message(
            cfg.telegram_bot_token,
            chat_id,
            "⏳ Avvio raccolta dai 32 feed RSS e pubblicazione delle notizie principali… Attendi 30–60 secondi.",
        )
        if run_in_background:
            asyncio.create_task(
                execute_telegram_edition_task(
                    chat_id, cfg, session_factory, per_category=requested_per_cat
                )
            )
        else:
            await execute_telegram_edition_task(
                chat_id, cfg, session_factory, per_category=requested_per_cat
            )
        return {"handled": True, "command": command, "authorized": True}

    await send_telegram_message(
        cfg.telegram_bot_token,
        chat_id,
        "Comando non riconosciuto. Usa /edizione, /stato o /id.",
    )
    return {"handled": True, "command": "unknown"}


async def poll_telegram_updates_loop() -> None:
    """Long-poll Telegram getUpdates when TELEGRAM_POLLING=true (local/non-webhook mode)."""
    settings = get_settings()
    token = settings.telegram_bot_token
    if not token:
        return

    base = f"https://api.telegram.org/bot{token}"
    offset = 0

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(f"{base}/deleteWebhook", json={"drop_pending_updates": False})
    except Exception as exc:
        logger.debug("Telegram deleteWebhook skipped: %s", exc)

    logger.info("Telegram bot polling started.")
    while True:
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(
                    f"{base}/getUpdates",
                    params={
                        "offset": offset,
                        "timeout": 20,
                        "allowed_updates": json.dumps(["message"]),
                    },
                )
                data = resp.json()
            if data.get("ok"):
                for upd in data.get("result", []):
                    offset = max(offset, int(upd["update_id"]) + 1)
                    await handle_telegram_update(upd)
        except asyncio.CancelledError:
            logger.info("Telegram bot polling stopped.")
            raise
        except Exception as exc:
            logger.debug("Telegram polling retry after error: %s", exc)
            await asyncio.sleep(5)
