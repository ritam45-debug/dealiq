"""Application settings, loaded from environment variables / backend/.env.

Secrets (database URL, API keys) are only ever read here, server-side.
"""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "DEALIQ"
    tagline: str = "Intelligence Behind Every Deal."
    version: str = "0.1.0"

    env: str = Field(default="development", alias="DEALIQ_ENV")
    log_level: str = Field(default="INFO", alias="DEALIQ_LOG_LEVEL")
    cors_origins_raw: str = Field(default="http://localhost:3000", alias="DEALIQ_CORS_ORIGINS")
    rate_limit_per_minute: int = Field(default=120, alias="DEALIQ_RATE_LIMIT_PER_MINUTE", ge=1)

    database_url: SecretStr | None = Field(default=None, alias="DATABASE_URL")
    supabase_url: str | None = Field(default=None, alias="SUPABASE_URL")
    supabase_service_role_key: SecretStr | None = Field(default=None, alias="SUPABASE_SERVICE_ROLE_KEY")

    # LLM provider is pluggable. Default is Gemini (Google AI Studio); Anthropic
    # stays supported as an alternate backend — see docs/ARCHITECTURE.md §5a.
    llm_provider: str = Field(default="gemini", alias="DEALIQ_LLM_PROVIDER")  # gemini | anthropic
    gemini_api_key: SecretStr | None = Field(default=None, alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-2.5-flash", alias="DEALIQ_GEMINI_MODEL")
    # Embedding model is pinned independently of the generation model above — the
    # pgvector column (document_chunks.embedding) is a fixed vector(768) dimension,
    # so changing this needs a new migration, not just a config change.
    gemini_embedding_model: str = Field(default="text-embedding-004", alias="DEALIQ_GEMINI_EMBEDDING_MODEL")
    gemini_embedding_dimensions: int = Field(default=768, alias="DEALIQ_GEMINI_EMBEDDING_DIMENSIONS")
    anthropic_api_key: SecretStr | None = Field(default=None, alias="ANTHROPIC_API_KEY")
    llm_model: str = Field(default="claude-sonnet-5-5", alias="DEALIQ_LLM_MODEL")

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.cors_origins_raw.split(",") if o.strip()]

    @property
    def database_configured(self) -> bool:
        return bool(self.database_url and self.database_url.get_secret_value())

    @property
    def llm_configured(self) -> bool:
        """True if the *selected* provider has a key set. Each provider's key is
        checked independently so switching DEALIQ_LLM_PROVIDER doesn't silently
        report 'configured' off the other provider's leftover key."""
        if self.llm_provider == "gemini":
            return bool(self.gemini_api_key and self.gemini_api_key.get_secret_value())
        if self.llm_provider == "anthropic":
            return bool(self.anthropic_api_key and self.anthropic_api_key.get_secret_value())
        return False


@lru_cache
def get_settings() -> Settings:
    return Settings()
