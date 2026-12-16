import secrets
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_env: Literal["development", "production"] = "development"
    database_url: str = "sqlite:///./starter.db"
    web_origin: str = "http://localhost:5173"
    jwt_secret: SecretStr | None = None
    use_ai: bool = False
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-4.1-mini"
    monthly_limit: int = Field(default=100, ge=1)


settings = Settings()
if settings.app_env == "production" and not settings.jwt_secret:
    raise RuntimeError("Provide JWT_SECRET in production")
if not settings.jwt_secret:
    settings.jwt_secret = SecretStr(secrets.token_urlsafe(48))
if len(settings.jwt_secret.get_secret_value()) < 32:
    raise RuntimeError("JWT_SECRET must have 32 or more characters")
if settings.use_ai and not settings.openai_api_key:
    raise RuntimeError("Set OPENAI_API_KEY for live generation")
