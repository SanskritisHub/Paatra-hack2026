from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class PaatraSettings(BaseSettings):
    """Paatra settings from fastapi/.env. Secrets never leave the server."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    sarvam_api_key: SecretStr | None = None
    sarvam_tts_model: str = "bulbul:v3"
    sarvam_stt_model: str = "saaras:v4"  # Sarvam's recommended STT model (docs, 19 Dec 2026)

    groq_api_key: SecretStr | None = None
    groq_model: str = "openai/gpt-oss-120b"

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


settings = PaatraSettings()
