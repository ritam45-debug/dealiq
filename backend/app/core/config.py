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
        return bool(self.anthropic_api_key and self.anthropic_api_key.get_secret_value())


@lru_cache
def get_settings() -> Settings:
    return Settings()
