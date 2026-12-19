from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class PaatraSettings(BaseSettings):
    """Paatra settings from fastapi/.env. Secrets never leave the server."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    sarvam_api_key: SecretStr | None = None
    sarvam_api_key_backups: SecretStr | None = None  # comma-separated; tried in order if a key is rejected
    sarvam_tts_model: str = "bulbul:v3"
    sarvam_stt_model: str = "saaras:v4"  # Sarvam's recommended STT model (docs, 19 Dec 2026)

    groq_api_key: SecretStr | None = None
    groq_api_key_backups: SecretStr | None = None  # comma-separated; tried in order if a key is rejected
    groq_model: str = "openai/gpt-oss-120b"
    groq_vision_model: str = "qwen/qwen3.8-27b"  # reads document photos (M08); image input + strict JSON schema

    twilio_account_sid: str | None = None
    twilio_api_key_sid: str | None = None
    twilio_api_key_secret: SecretStr | None = None
    twilio_auth_token: SecretStr | None = None      # needed to verify webhook signatures
    twilio_whatsapp_from: str = "whatsapp:+14155238886"  # Twilio sandbox sender
    twilio_webhook_secret: str = ""                  # random path segment, used if no auth token
    public_base_url: str = ""                        # tunnel URL, e.g. https://xyz.trycloudflare.com

    paatra_data_key: SecretStr | None = None         # Fernet key for profiles at rest
    hmac_pepper: str = Field(default="dev-pepper-change-me", alias="PAATRA_HMAC_PEPPER")
    retention_days: int = 60
    web_origin: str = "http://localhost:5173"
    cookie_secure: bool = False                      # True behind HTTPS
    log_stdout: bool = False                         # also print the request log; hosts like Railway show stdout
    app_env: str = "development"                     # APP_ENV, shared with app/config.py


settings = PaatraSettings()
# Fail at startup, not on the first family's request: a deploy without these must never go live.
if settings.app_env == "production":
    if not settings.paatra_data_key:
        raise RuntimeError("Set PAATRA_DATA_KEY in production (a Fernet key; keep it, or stored profiles are lost)")
    if settings.hmac_pepper == "dev-pepper-change-me":
        raise RuntimeError("Set PAATRA_HMAC_PEPPER in production (random, at least 32 characters)")
