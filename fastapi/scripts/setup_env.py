from pathlib import Path
from secrets import token_hex

with Path(".env").open("x") as f:
    f.write(Path(".env.example").read_text())
    f.write(f"JWT_SECRET={token_hex(32)}\nDB_PASSWORD={token_hex(24)}\n")
