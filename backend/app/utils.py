"""Lightweight shared utilities, source authority tiers, and fallback enrichment helpers."""

from __future__ import annotations

import re
from typing import Any

CATEGORIES: dict[str, str] = {
    "tech_ai": "Tech, AI & Innovazione",
    "economia": "Economia, Finanza & Mercati",
    "attualita": "Attualità & Cronaca",
}

STOPWORDS: set[str] = {
    "della", "delle", "degli", "dello", "nella", "nelle", "sulla", "sulle",
    "per", "con", "che", "una", "uno", "gli", "alla", "alle", "dalla",
    "dalle", "come", "dopo", "prima", "nuovo", "nuova", "nuovi", "nuove",
    "italia", "mondo", "oggi", "verso", "tra", "fra", "sul", "del", "nel",
    "the", "and", "for", "with", "that", "from", "into", "over", "after",
    "new", "says", "will", "more", "about",
}

SOURCE_TIERS: dict[str, int] = {
    # Tier 1: Agenzie primarie e istituzioni pubbliche
    "ansa": 1,
    "ansa tecnologia": 1,
    "ansa economia": 1,
    "ansa cronaca": 1,
    "ansa politica": 1,
    "ansa mondo": 1,
    "ansa top news": 1,
    "agi": 1,
    "adnkronos": 1,
    "reuters": 1,
    "associated press": 1,
    "ap news": 1,
    "bbc": 1,
    "bbc world": 1,
    "bbc news": 1,
    "bce": 1,
    "ecb": 1,
    "ecb press": 1,
    "eurostat": 1,
    "opec": 1,
    "rtve": 1,
    "commissione europea": 1,
    "ministero degli esteri": 1,
    "farnesina": 1,
    # Tier 2: Quotidiani e testate principali nazionali/internazionali
    "il sole 24 ore": 2,
    "il sole 24 ore finanza": 2,
    "la repubblica": 2,
    "la repubblica economia": 2,
    "la repubblica cronaca": 2,
    "la repubblica esteri": 2,
    "corriere della sera": 2,
    "corriere economia": 2,
    "il post": 2,
    "euronews italia": 2,
    "euronews business": 2,
    "internazionale": 2,
    "al jazeera": 2,
    "wired italia": 2,
    "tom's hardware italia": 2,
    "agenda digitale": 2,
    "skytg24": 2,
    "sky tg24": 2,
    "milano finanza": 2,
    "teleborsa": 2,
    "cnbc": 2,
    "cnbc markets": 2,
    "techcrunch": 2,
    "the verge": 2,
    "ars technica": 2,
    "the guardian": 2,
    "cbs news": 2,
    "morningstar": 2,
    "borsa italiana": 2,
    "avvenire": 2,
    "domani": 2,
    "openai": 2,
    "cisco": 2,
}


def slugify(text: str) -> str:
    """Create a URL-safe slug from a headline."""
    clean = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return clean[:90] or "notizia"


def get_source_tier(outlet_name: str, url: str = "") -> int:
    """Return source authority tier: 1 (primary/agency), 2 (major outlet), 3 (specialist/other)."""
    normalized = (outlet_name or "").strip().lower()
    if normalized in SOURCE_TIERS:
        return SOURCE_TIERS[normalized]

    for key, tier in SOURCE_TIERS.items():
        if key in normalized:
            return tier

    lowered_url = (url or "").lower()
    if any(
        dom in lowered_url
        for dom in (
            "europa.eu",
            "ecb.europa.eu",
            "esteri.it",
            "ansa.it",
            "bbc.co",
            "reuters.com",
            "opec.org",
            "rtve.es",
            "adnkronos.com",
            "agi.it",
        )
    ):
        return 1
    if any(
        dom in lowered_url
        for dom in (
            "ilsole24ore.com",
            "repubblica.it",
            "corriere.it",
            "techcrunch.com",
            "theverge.com",
            "cnbc.com",
            "milanofinanza.it",
            "aljazeera.com",
            "internazionale.it",
            "tg24.sky.it",
            "wired.it",
            "ilpost.it",
        )
    ):
        return 2
    return 3


def get_source_tier_label(tier: int) -> str:
    """Return human-readable Italian label for a source tier."""
    if tier == 1:
        return "Tier 1 • Agenzia / Istituzione"
    if tier == 2:
        return "Tier 2 • Testata Nazionale/Int."
    return "Tier 3 • Fonte Specialistica"


def infer_topic_tag(category: str, title: str) -> str:
    """Infer a concise thematic dossier tag when none is explicitly set."""
    lowered = (title or "").lower()
    rules = [
        (("openai", "apple", "shirudo", "linux", "ebpf"), "Sicurezza & Big Tech AI"),
        (("spacex", "neuralink", "musk", "starlink", "orbita"), "Ecosistema SpaceX & AI"),
        (("bce", "inflazione", "tassi", "nagel", "fiducia", "eurozona"), "Macroeconomia & BCE"),
        (("opec", "petrolio", "energia"), "Mercati Energetici"),
        (("manovra", "sciopero", "cgil", "pensioni", "bilancio"), "Manovra & Lavoro"),
        (("kuwait", "iran", "droni", "rheinmetall"), "Crisi Medio Oriente"),
        (("spagna", "feijoo", "feijóo", "sanchez", "sánchez", "vox"), "Voto in Europa"),
    ]
    for keywords, tag in rules:
        if any(k in lowered for k in keywords):
            return tag
    defaults = {
        "tech_ai": "Frontiera AI & Tech",
        "economia": "Congiuntura & Mercati",
        "attualita": "Fatti & Geopolitica",
    }
    return defaults.get(category, "Dossier Verificato")


def extract_fallback_key_metrics(
    verified_facts: list[str],
    summary: str,
    verification_score: int,
    sources_count: int,
) -> list[dict[str, str]]:
    """Derive 2-4 clean key figures from verified facts if none were explicitly stored."""
    metrics: list[dict[str, str]] = [
        {"value": f"{verification_score}/100", "label": "Indice di consenso"},
        {"value": f"{sources_count} testate", "label": "Fonti incrociate"},
    ]
    combined = " ".join(verified_facts) + " " + (summary or "")
    matches = re.findall(
        r"\b(\d+(?:[.,]\d+)?(?:\s*%|\s*miliardi|\s*milioni|\s*punti|\s*seggi|\s*anni|\s*pagine))\b",
        combined,
        flags=re.IGNORECASE,
    )
    seen: set[str] = set()
    for m in matches:
        clean_val = re.sub(r"\s+", " ", m.strip())
        if clean_val.lower() not in seen and len(metrics) < 4:
            seen.add(clean_val.lower())
            metrics.append({"value": clean_val, "label": "Dato chiave verificato"})
    return metrics


def extract_fallback_framing(sources: list[Any]) -> list[str]:
    """Generate a transparent per-outlet framing comparison from inspected source snippets."""
    framing: list[str] = []
    for src in sources[:4]:
        outlet = getattr(src, "outlet_name", "") or (
            src.get("outlet_name", "Fonte") if isinstance(src, dict) else "Fonte"
        )
        title = getattr(src, "original_title", "") or (
            src.get("original_title", "") if isinstance(src, dict) else ""
        )
        url = getattr(src, "url", "") or (
            src.get("url", "") if isinstance(src, dict) else ""
        )
        tier = get_source_tier(outlet, url)
        tier_short = (
            "Fonte primaria/agenzia"
            if tier == 1
            else ("Testata principale" if tier == 2 else "Fonte di settore")
        )
        if title:
            framing.append(f"{outlet} ({tier_short}): pone l'accento su «{title}».")
    return framing
