from pathlib import Path
from secrets import token_hex

# .env points at the Docker PostgreSQL database (docker compose up -d db), with its own random password.
password = token_hex(24)
example = Path(".env.example").read_text().replace(
    "DATABASE_URL=sqlite:///./starter.db",
    f"DATABASE_URL=postgresql+psycopg://starter:{password}@localhost:5432/starter",
)
with Path(".env").open("x") as f:
    f.write(example)
    f.write(f"JWT_SECRET={token_hex(32)}\nDB_PASSWORD={password}\n")
