import secrets
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_env: Literal["development", "production"] = "development"
    database_url: str = "sqlite:///./starter.db"
    web_origin: str = "http://localhost:5173"
    web_dist: str = ""  # built web app (web/dist) to serve from this origin; set in the production image
    jwt_secret: SecretStr | None = None
    use_ai: bool = False
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-4.1-mini"
    monthly_limit: int = Field(default=100, ge=1)

    @field_validator("database_url")
    @classmethod
    def _psycopg_driver(cls, url: str) -> str:
        """Hosted PostgreSQL (Railway, Supabase) hands out postgres:// or postgresql:// URLs.
        SQLAlchemy would then look for psycopg2, which isn't installed; name psycopg (v3) instead."""
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url.removeprefix(prefix)
        return url


settings = Settings()
if settings.app_env == "production" and not settings.jwt_secret:
    raise RuntimeError("Provide JWT_SECRET in production")
if not settings.jwt_secret:
    settings.jwt_secret = SecretStr(secrets.token_urlsafe(48))
if len(settings.jwt_secret.get_secret_value()) < 32:
    raise RuntimeError("JWT_SECRET must have 32 or more characters")
if settings.use_ai and not settings.openai_api_key:
    raise RuntimeError("Set OPENAI_API_KEY for live generation")
