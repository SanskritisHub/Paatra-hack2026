"""Print the Railway service variables, ready to paste into Variables -> Raw Editor.

    cd fastapi
    .venv/Scripts/python scripts/railway_vars.py paatra-production.up.railway.app

Every run makes NEW secrets. Run it once per deployment and keep the output in a password manager:
a new PAATRA_DATA_KEY makes every stored profile unreadable, and a new PAATRA_HMAC_PEPPER cuts every
existing session off. Vendor keys (Sarvam, Groq, Twilio) are copied from .env when it has them;
otherwise you get a <placeholder> to replace. The variables go to stdout; notes go to stderr.
"""

import sys
from pathlib import Path
from secrets import token_urlsafe

from cryptography.fernet import Fernet
from dotenv import dotenv_values

VENDOR_KEYS = (
    "SARVAM_API_KEY", "SARVAM_API_KEY_BACKUPS", "GROQ_API_KEY", "GROQ_API_KEY_BACKUPS",
    "TWILIO_ACCOUNT_SID", "TWILIO_API_KEY_SID", "TWILIO_API_KEY_SECRET", "TWILIO_AUTH_TOKEN",
    "TWILIO_WHATSAPP_FROM",
)
REQUIRED = ("SARVAM_API_KEY", "GROQ_API_KEY")


def main() -> None:
    if len(sys.argv) not in (2, 3):
        sys.exit("usage: python scripts/railway_vars.py <your-app.up.railway.app> [path/to/.env]")
    domain = sys.argv[1].removeprefix("https://").removeprefix("http://").strip("/")
    if not domain or "/" in domain or "." not in domain:
        sys.exit(f"Expected a domain such as paatra-production.up.railway.app, got {sys.argv[1]!r}")
    env_file = Path(sys.argv[2] if len(sys.argv) == 3 else ".env")
    local = {k: v for k, v in dotenv_values(env_file).items() if v} if env_file.is_file() else {}

    base = f"https://{domain}"
    webhook_secret = token_urlsafe(24)
    lines = [
        "APP_ENV=production",
        "PORT=8000",
        "DATABASE_URL=${{Postgres.DATABASE_URL}}",
        f"PUBLIC_BASE_URL={base}",
        f"WEB_ORIGIN={base}",
        "COOKIE_SECURE=true",
        "LOG_STDOUT=true",
        f"JWT_SECRET={token_urlsafe(48)}",
        f"PAATRA_DATA_KEY={Fernet.generate_key().decode()}",
        f"PAATRA_HMAC_PEPPER={token_urlsafe(32)}",
        f"TWILIO_WEBHOOK_SECRET={webhook_secret}",
    ]
    for key in VENDOR_KEYS:
        if key in local:
            lines.append(f"{key}={local[key]}")
        elif key in REQUIRED:
            lines.append(f"{key}=<paste your {key}>")
    print("\n".join(lines))

    missing = [k for k in REQUIRED if k not in local]
    print(f"\nRead vendor keys from {env_file.resolve()}" if local else f"\nNo {env_file} found: fill in the placeholders.",
          file=sys.stderr)
    if missing:
        print("Replace the <placeholders> for: " + ", ".join(missing), file=sys.stderr)
    print(f"Twilio sandbox 'When a message comes in' (POST): {base}/api/v1/whatsapp/twilio/{webhook_secret}",
          file=sys.stderr)
    print("Save this whole output in a password manager now. Re-running it makes different secrets.",
          file=sys.stderr)


if __name__ == "__main__":
    main()
