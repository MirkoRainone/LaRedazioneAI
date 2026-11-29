"""Pydantic schemas for pipeline data transfer and REST API responses."""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class RawNewsItem(BaseModel):
    """A candidate news entry discovered from an RSS feed or search."""

    outlet_name: str
    title: str
    url: str
    category: str
    published_hint: str = ""
    summary_hint: str = ""


class NewsCluster(BaseModel):
    """A group of candidate items reporting on the same underlying event."""

    topic_id: str
    category: str
    topic_title: str
    items: list[RawNewsItem] = Field(default_factory=list)


class ScrapedSource(BaseModel):
    """Cleaned article text extracted from an outlet page."""

    outlet_name: str
    url: str
    original_title: str
    full_text: str
    snippet: str
    accessed_via_browser: bool = False


class VerificationReport(BaseModel):
    """Structured cross-source verification assessment."""

    verification_score: int = Field(ge=0, le=100)
    consensus_level: Literal["alto", "medio", "parziale"]
    verified_facts: list[str] = Field(default_factory=list)
    single_source_claims: list[str] = Field(default_factory=list)
    discrepancies: list[str] = Field(default_factory=list)


class DraftedArticle(BaseModel):
    """Editorial article drafted by the Chief Editor AI."""

    title: str
    subtitle: str
    summary: str
    content_markdown: str


class KeyMetric(BaseModel):
    """Highlighted numeric figure extracted for quick visual comprehension."""

    value: str
    label: str


class SourceItemOut(BaseModel):
    """Public representation of a source inspected for an article."""

    id: int
    outlet_name: str
    url: str
    original_title: str
    extracted_snippet: str
    accessed_via_browser: bool
    scraped_at: datetime
    source_tier: int = 3
    source_tier_label: str = "Tier 3 • Fonte Specialistica"


class ArticleCardOut(BaseModel):
    """Summary card representation of a published article."""

    id: int
    slug: str
    category: str
    category_label: str
    title: str
    subtitle: str
    summary: str
    verification_score: int
    consensus_level: str
    verified_facts: list[str]
    sources_count: int
    outlets: list[str]
    published_at: datetime
    topic_tag: str = ""
    updated_at: Optional[datetime] = None


class ArticleDetailOut(ArticleCardOut):
    """Full article detail including verification report and inspected sources."""

    content_markdown: str
    single_source_claims: list[str]
    discrepancies: list[str]
    framing_comparison: list[str] = Field(default_factory=list)
    key_metrics: list[KeyMetric] = Field(default_factory=list)
    sources: list[SourceItemOut]


class StatusOut(BaseModel):
    """Public status of the autonomous newsroom scheduler."""

    llm_provider: str
    llm_model: str
    schedule_interval_minutes: int
    is_running: bool
    last_edition_at: Optional[datetime] = None
    last_edition_status: Optional[str] = None
    last_provider_used: Optional[str] = None
    next_run_at: Optional[datetime] = None
    total_articles: int
    articles_by_category: dict[str, int]
    scheduler_enabled: bool = False


class EditionTriggerOut(BaseModel):
    """Response returned when triggering a manual newsroom edition run."""

    status: Literal["started", "already_running"]
    is_running: bool


class PublishSourceIn(BaseModel):
    """Source payload accepted when publishing an article from an external agent."""

    outlet_name: str
    url: str
    original_title: str
    extracted_snippet: str
    accessed_via_browser: bool = False


class PublishArticleIn(BaseModel):
    """Article payload accepted by POST /api/articles/publish."""

    category: Literal["tech_ai", "economia", "attualita"]
    title: str
    subtitle: str
    summary: str
    content_markdown: str
    verification_score: int = Field(ge=0, le=100)
    consensus_level: Literal["alto", "medio", "parziale"]
    verified_facts: list[str] = Field(default_factory=list)
    single_source_claims: list[str] = Field(default_factory=list)
    discrepancies: list[str] = Field(default_factory=list)
    topic_tag: str = ""
    framing_comparison: list[str] = Field(default_factory=list)
    key_metrics: list[KeyMetric] = Field(default_factory=list)
    update_if_exists: bool = False
    sources: list[PublishSourceIn] = Field(min_length=1)
    provider_used: str = "antigravity"


class PublishEditionIn(BaseModel):
    """Batch edition payload accepted by POST /api/editions/publish."""

    provider_used: str = "antigravity"
    articles: list[PublishArticleIn] = Field(min_length=1, max_length=20)


class PublishEditionOut(BaseModel):
    """Summary returned after publishing a full batch edition."""

    edition_id: int
    provider_used: str
    published_count: int
    updated_count: int = 0
    skipped_duplicates: int
    articles: list[ArticleCardOut]


class HealthOut(BaseModel):
    """Liveness and database readiness payload for PaaS health checks."""

    status: Literal["ok"]
    database: Literal["ok"]
    articles_count: int
    scheduler_enabled: bool


class DeleteArticleOut(BaseModel):
    """Response returned after deleting an article."""

    deleted: bool
    id: int
