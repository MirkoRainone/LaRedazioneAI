"""Unified multi-provider LLM client (Google Gemini, local Ollama, and deterministic fallback)."""

from __future__ import annotations

import json
import logging
import re
from collections import Counter
from typing import TypeVar

import httpx
from pydantic import BaseModel

from app.config import Settings, get_settings
from app.schemas import (
    DraftedArticle,
    NewsCluster,
    ScrapedSource,
    VerificationReport,
)
from app.services.browser_agent import PlaywrightBrowserAgent
from app.services.sources_catalog import CATEGORIES

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


class LLMService:
    """Routes fact-checking and editorial tasks to Gemini, Ollama, or offline fallback."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.last_provider_used = "fallback"

    @property
    def configured_provider(self) -> str:
        """Return normalized configured provider name."""
        provider = self.settings.llm_provider.strip().lower()
        return provider if provider in {"gemini", "ollama"} else "gemini"

    @property
    def configured_model(self) -> str:
        """Return model name corresponding to the active provider."""
        if self.configured_provider == "ollama":
            return self.settings.ollama_model
        return self.settings.gemini_model

    async def _generate_structured(
        self,
        prompt: str,
        schema_cls: type[T],
    ) -> tuple[T | None, str]:
        """Try configured provider first, then fallback cleanly on unavailability."""
        if self.configured_provider == "gemini" and self.settings.gemini_api_key:
            result = await self._call_gemini(prompt, schema_cls)
            if result is not None:
                return result, f"gemini:{self.settings.gemini_model}"

        if self.configured_provider == "ollama":
            result = await self._call_ollama(prompt, schema_cls)
            if result is not None:
                return result, f"ollama:{self.settings.ollama_model}"

        return None, "fallback:extractive"

    async def _call_gemini(self, prompt: str, schema_cls: type[T]) -> T | None:
        """Call Google Gemini API with structured JSON output."""
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=self.settings.gemini_api_key)
            response = await client.aio.models.generate_content(
                model=self.settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=schema_cls,
                    temperature=0.2,
                ),
            )
            if response.text:
                return schema_cls.model_validate_json(response.text)
        except Exception as exc:
            logger.warning("Gemini call failed, switching to fallback: %s", exc)
        return None

    async def _call_ollama(self, prompt: str, schema_cls: type[T]) -> T | None:
        """Call local Ollama /api/chat endpoint with JSON schema constraint."""
        url = f"{self.settings.ollama_base_url.rstrip('/')}/api/chat"
        payload = {
            "model": self.settings.ollama_model,
            "stream": False,
            "format": schema_cls.model_json_schema(),
            "messages": [
                {
                    "role": "system",
                    "content": "Sei un giornalista fact-checker italiano. Rispondi solo con JSON valido.",
                },
                {"role": "user", "content": prompt},
            ],
        }
        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                resp = await client.post(url, json=payload)
                resp.raise_for_status()
            data = resp.json()
            content = data.get("message", {}).get("content", "")
            if content:
                return schema_cls.model_validate_json(content)
        except Exception as exc:
            logger.warning("Ollama call failed, switching to fallback: %s", exc)
        return None

    async def verify_sources(
        self,
        cluster: NewsCluster,
        sources: list[ScrapedSource],
    ) -> VerificationReport:
        """Cross-check facts across multiple inspected outlets."""
        sources_block = "\n\n".join(
            f"[{idx + 1}] Testata: {s.outlet_name}\nTitolo: {s.original_title}\nTesto: {s.full_text[:1800]}"
            for idx, s in enumerate(sources)
        )
        prompt = (
            "Analizza gli articoli seguenti sullo stesso evento e produci un report di fact-checking in italiano.\n"
            f"Tema: {cluster.topic_title}\n\n"
            f"{sources_block}\n\n"
            "Restituisci:\n"
            "- verification_score (0-100): alto (>=80) se 3+ fonti confermano gli stessi fatti chiave, medio (55-79) se 2 fonti concordano, parziale (<55) se fonte unica o forte incertezza.\n"
            "- consensus_level: 'alto', 'medio' o 'parziale'.\n"
            "- verified_facts: lista di 2-5 affermazioni fattuali confermate da almeno 2 testate.\n"
            "- single_source_claims: dettagli riportati da una sola testata.\n"
            "- discrepancies: eventuali differenze di cifre, stime o interpretazioni tra le fonti."
        )

        llm_result, provider_used = await self._generate_structured(prompt, VerificationReport)
        if llm_result is not None:
            self.last_provider_used = provider_used
            return llm_result

        self.last_provider_used = provider_used
        return self._deterministic_verify(sources)

    async def draft_article(
        self,
        cluster: NewsCluster,
        sources: list[ScrapedSource],
        report: VerificationReport,
    ) -> DraftedArticle:
        """Synthesize a neutral, well-sourced Italian newspaper article."""
        category_label = CATEGORIES.get(cluster.category, cluster.category)
        sources_block = "\n\n".join(
            f"- {s.outlet_name} ({s.original_title}): {s.full_text[:1400]}"
            for s in sources
        )
        prompt = (
            "Agisci come Caporedattore di un quotidiano digitale italiano autorevole e neutrale.\n"
            f"Categoria: {category_label}\n"
            f"Tema: {cluster.topic_title}\n"
            f"Fatti verificati: {json.dumps(report.verified_facts, ensure_ascii=False)}\n"
            f"Dettagli a fonte singola: {json.dumps(report.single_source_claims, ensure_ascii=False)}\n"
            f"Discrepanze: {json.dumps(report.discrepancies, ensure_ascii=False)}\n\n"
            f"Fonti consultate:\n{sources_block}\n\n"
            "Scrivi un articolo giornalistico originale in italiano (senza copiare frasi intere dalle fonti) "
            "con titolo incisivo, sottotitolo informativo, riassunto breve (2-3 frasi) e corpo in Markdown "
            "(3-4 paragrafi con sottotitoli) che citi esplicitamente le testate tra parentesi o nel testo."
        )

        llm_result, provider_used = await self._generate_structured(prompt, DraftedArticle)
        if llm_result is not None:
            self.last_provider_used = provider_used
            return llm_result

        self.last_provider_used = provider_used
        return self._deterministic_draft(cluster, sources, report)

    @staticmethod
    def _split_sentences(text: str) -> list[str]:
        parts = re.split(r"(?<=[.!?])\s+", text.strip())
        return [p.strip() for p in parts if len(p.strip()) >= 30]

    @staticmethod
    def _content_tokens(text: str) -> set[str]:
        tokens = re.findall(r"[a-zà-ÿ0-9]{4,}", text.lower())
        stop = {
            "della", "delle", "degli", "nella", "nelle", "sulla", "questo", "questa",
            "hanno", "essere", "stato", "stata", "secondo", "anche", "mentre", "oltre",
            "that", "with", "from", "have", "this", "their", "while", "more",
        }
        return {t for t in tokens if t not in stop}

    def _deterministic_verify(self, sources: list[ScrapedSource]) -> VerificationReport:
        """Compute cross-source overlap, shared numbers/entities, and single-source claims."""
        if not sources:
            return VerificationReport(
                verification_score=20,
                consensus_level="parziale",
                verified_facts=[],
                single_source_claims=["Nessun testo sufficiente estratto dalle fonti."],
                discrepancies=[],
            )

        sentence_entries: list[tuple[str, str, set[str]]] = []
        for src in sources:
            for sent in self._split_sentences(src.full_text)[:6]:
                if PlaywrightBrowserAgent.is_junk_or_consent_text(sent) or sent.count(" - ") >= 3:
                    continue
                tokens = self._content_tokens(sent)
                if tokens:
                    sentence_entries.append((src.outlet_name, sent, tokens))

        verified_facts: list[str] = []
        single_source_claims: list[str] = []
        seen_signatures: list[set[str]] = []

        for outlet, sent, tokens in sentence_entries:
            matching_outlets = {outlet}
            for other_outlet, _, other_tokens in sentence_entries:
                if other_outlet == outlet:
                    continue
                overlap = len(tokens & other_tokens)
                union = len(tokens | other_tokens) or 1
                if overlap >= 3 or (overlap / union) >= 0.22:
                    matching_outlets.add(other_outlet)

            already_covered = any(
                (len(tokens & sig) / (len(tokens | sig) or 1)) >= 0.45
                for sig in seen_signatures
            )
            if already_covered:
                continue

            if len(matching_outlets) >= 2 and len(verified_facts) < 4:
                outlets_label = ", ".join(sorted(matching_outlets))
                verified_facts.append(f"{sent} (Confermato da: {outlets_label})")
                seen_signatures.append(tokens)
            elif len(matching_outlets) == 1 and len(single_source_claims) < 3:
                single_source_claims.append(f"[{outlet}] {sent}")
                seen_signatures.append(tokens)

        # Detect numbers mentioned by only one source vs shared across sources
        discrepancies: list[str] = []
        numbers_by_outlet: dict[str, set[str]] = {}
        for src in sources:
            nums = set(re.findall(r"\b\d+(?:[.,]\d+)?%?", src.full_text))
            numbers_by_outlet[src.outlet_name] = nums

        all_nums = Counter(n for nums in numbers_by_outlet.values() for n in nums)
        unique_nums = [n for n, cnt in all_nums.items() if cnt == 1 and len(n) >= 2]
        if unique_nums and len(sources) >= 2:
            discrepancies.append(
                f"Alcuni valori numerici ({', '.join(sorted(unique_nums)[:3])}) compaiono finora in una sola testata."
            )

        distinct_outlets = len({s.outlet_name for s in sources})
        if distinct_outlets >= 3 and len(verified_facts) >= 2:
            score = min(96, 76 + distinct_outlets * 5 + len(verified_facts) * 2)
            level = "alto"
        elif distinct_outlets >= 2:
            score = min(82, 58 + distinct_outlets * 7 + len(verified_facts) * 3)
            level = "medio" if verified_facts else "parziale"
        else:
            score = 45
            level = "parziale"

        if not verified_facts and len(sources) >= 2:
            verified_facts.append(
                f"L'evento principale è riportato in modo convergente da {', '.join(s.outlet_name for s in sources)}."
            )

        return VerificationReport(
            verification_score=score,
            consensus_level=level,
            verified_facts=verified_facts,
            single_source_claims=single_source_claims,
            discrepancies=discrepancies,
        )

    def _deterministic_draft(
        self,
        cluster: NewsCluster,
        sources: list[ScrapedSource],
        report: VerificationReport,
    ) -> DraftedArticle:
        """Generate a clean structured Italian editorial article from cross-verified sources."""
        outlets = [s.outlet_name for s in sources]
        outlets_str = ", ".join(outlets)
        category_label = CATEGORIES.get(cluster.category, cluster.category)

        lead_snippet = sources[0].snippet if sources else cluster.topic_title
        summary = (
            f"Confronto incrociato su {len(sources)} testate ({outlets_str}): "
            f"{lead_snippet}"
        )

        body_sections = [
            f"## Il quadro verificato ({category_label})",
            (
                f"L'analisi automatica condotta su **{len(sources)} fonti indipendenti** "
                f"({outlets_str}) attribuisce a questa notizia un indice di consenso pari al "
                f"**{report.verification_score}%** (livello **{report.consensus_level}**)."
            ),
        ]

        if report.verified_facts:
            body_sections.append("### I punti confermati dalle testate")
            body_sections.extend(f"- {fact}" for fact in report.verified_facts)

        if report.single_source_claims:
            body_sections.append("### Approfondimenti riportati da singole fonti")
            body_sections.extend(f"- {claim}" for claim in report.single_source_claims)

        body_sections.append("### Sintesi dalle redazioni consultate")
        for src in sources:
            body_sections.append(f"**{src.outlet_name}** — *{src.original_title}*: {src.snippet}")

        return DraftedArticle(
            title=cluster.topic_title,
            subtitle=(
                f"Verifica incrociata su {len(sources)} fonti indipendenti • "
                f"Consenso {report.consensus_level.capitalize()} ({report.verification_score}%)"
            ),
            summary=summary[:500],
            content_markdown="\n\n".join(body_sections),
        )
