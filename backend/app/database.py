"""SQLAlchemy database configuration and ORM models."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Generator

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    inspect,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Session, relationship, sessionmaker

from app.config import get_settings, normalize_database_url


def utc_now() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Declarative base for SQLAlchemy models."""


class Edition(Base):
    """Represents a single autonomous editorial run."""

    __tablename__ = "editions"

    id = Column(Integer, primary_key=True, index=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    status = Column(String(32), default="running", nullable=False)
    articles_count = Column(Integer, default=0, nullable=False)
    provider_used = Column(String(64), default="fallback", nullable=False)

    articles = relationship(
        "Article",
        back_populates="edition",
        cascade="all, delete-orphan",
    )


class Article(Base):
    """Published multi-source verified article."""

    __tablename__ = "articles"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String(255), unique=True, index=True, nullable=False)
    edition_id = Column(Integer, ForeignKey("editions.id"), index=True, nullable=False)
    category = Column(String(64), index=True, nullable=False)
    title = Column(String(300), nullable=False)
    subtitle = Column(String(500), nullable=False)
    summary = Column(Text, nullable=False)
    content_markdown = Column(Text, nullable=False)
    verification_score = Column(Integer, default=0, nullable=False)
    consensus_level = Column(String(32), default="parziale", nullable=False)
    verified_facts_json = Column(Text, default="[]", nullable=False)
    single_source_claims_json = Column(Text, default="[]", nullable=False)
    discrepancies_json = Column(Text, default="[]", nullable=False)
    framing_json = Column(Text, default="[]", nullable=False)
    key_metrics_json = Column(Text, default="[]", nullable=False)
    topic_tag = Column(String(120), default="", index=True, nullable=False)
    sources_count = Column(Integer, default=0, nullable=False)
    published_at = Column(DateTime(timezone=True), default=utc_now, index=True, nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=True)

    edition = relationship("Edition", back_populates="articles")
    sources = relationship(
        "SourceItem",
        back_populates="article",
        cascade="all, delete-orphan",
    )

    @staticmethod
    def _parse_json_list(raw: str | None) -> list[str]:
        if not raw:
            return []
        try:
            data = json.loads(raw)
            return [str(item) for item in data] if isinstance(data, list) else []
        except json.JSONDecodeError:
            return []

    @property
    def verified_facts(self) -> list[str]:
        """Return parsed list of cross-verified facts."""
        return self._parse_json_list(self.verified_facts_json)

    @property
    def single_source_claims(self) -> list[str]:
        """Return parsed list of single-source details."""
        return self._parse_json_list(self.single_source_claims_json)

    @property
    def discrepancies(self) -> list[str]:
        """Return parsed list of inter-source discrepancies."""
        return self._parse_json_list(self.discrepancies_json)

    @property
    def framing_comparison(self) -> list[str]:
        """Return parsed list of outlet framing comparisons."""
        return self._parse_json_list(self.framing_json)

    @property
    def key_metrics(self) -> list[dict[str, str]]:
        """Return parsed list of key metrics ({value, label})."""
        if not self.key_metrics_json:
            return []
        try:
            data = json.loads(self.key_metrics_json)
            if not isinstance(data, list):
                return []
            out: list[dict[str, str]] = []
            for item in data:
                if isinstance(item, dict) and "value" in item and "label" in item:
                    out.append({"value": str(item["value"]), "label": str(item["label"])})
            return out
        except json.JSONDecodeError:
            return []


class SourceItem(Base):
    """Original outlet article inspected by the Browser Agent."""

    __tablename__ = "source_items"

    id = Column(Integer, primary_key=True, index=True)
    article_id = Column(Integer, ForeignKey("articles.id"), nullable=False)
    outlet_name = Column(String(120), nullable=False)
    url = Column(String(1000), nullable=False)
    original_title = Column(String(400), nullable=False)
    extracted_snippet = Column(Text, nullable=False)
    accessed_via_browser = Column(Boolean, default=False, nullable=False)
    scraped_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    article = relationship("Article", back_populates="sources")


def create_db_engine(database_url: str | None = None):
    """Create a SQLAlchemy engine configured for SQLite or PostgreSQL."""
    raw_url = database_url if database_url is not None else get_settings().database_url
    url = normalize_database_url(raw_url)
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(url, pool_pre_ping=True, pool_recycle=300)


engine = create_db_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db(target_engine=None) -> None:
    """Create database tables and auto-migrate new columns if missing."""
    eng = target_engine or engine
    Base.metadata.create_all(bind=eng)
    try:
        inspector = inspect(eng)
        if "articles" in inspector.get_table_names():
            existing_cols = {c["name"] for c in inspector.get_columns("articles")}
            migrations = [
                ("framing_json", "ALTER TABLE articles ADD COLUMN framing_json TEXT NOT NULL DEFAULT '[]'"),
                ("key_metrics_json", "ALTER TABLE articles ADD COLUMN key_metrics_json TEXT NOT NULL DEFAULT '[]'"),
                ("topic_tag", "ALTER TABLE articles ADD COLUMN topic_tag VARCHAR(120) NOT NULL DEFAULT ''"),
                ("updated_at", "ALTER TABLE articles ADD COLUMN updated_at TIMESTAMP NULL"),
            ]
            with eng.begin() as conn:
                for col_name, ddl in migrations:
                    if col_name not in existing_cols:
                        conn.execute(text(ddl))
    except Exception:
        pass


def get_db() -> Generator[Session, None, None]:
    """Yield a database session for FastAPI dependency injection."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
