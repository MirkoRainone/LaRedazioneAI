"""Application configuration loaded from environment variables and .env."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized settings for AI Newsroom."""

    environment: str = "development"
    admin_api_key: str = ""
    allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    enable_autonomous_scheduler: bool = False
    rate_limit_per_minute: int = 120
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    telegram_allowed_user_ids: str = ""
    telegram_webhook_secret: str = ""
    telegram_polling: bool = False
    next_public_site_url: str = "http://localhost:3000"

    llm_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.1-flash-lite"
    hf_api_key: str = ""
    hf_model: str = "Qwen/Qwen2.5-72B-Instruct"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1"
    schedule_interval_minutes: int = 60
    max_clusters_per_category: int = 3
    max_article_age_days: int = 7
    database_url: str = "sqlite:///./newsroom.db"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def normalized_database_url(self) -> str:
        """Normalize postgres:// and postgresql:// URLs to use psycopg driver."""
        return normalize_database_url(self.database_url)

    @property
    def cors_origins(self) -> list[str]:
        """Parse comma-separated allowed CORS origins."""
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


def normalize_database_url(url: str) -> str:
    """Convert standard Postgres URLs to SQLAlchemy psycopg3 format."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
