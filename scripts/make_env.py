"""Create a local .env from .env.example with random development secrets (never overwrites an existing .env).

Usage: python3 scripts/make_env.py
"""

import secrets
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
target = root / ".env"
if target.exists():
    sys.exit(".env already exists; edit it by hand.")

pg = secrets.token_hex(16)
values = {
    "POSTGRES_PASSWORD": pg,
    "DATABASE_URL": f"postgresql+asyncpg://humantwin:{pg}@localhost:5433/humantwin",
    "S3_ACCESS_KEY": "humantwin-dev",
    "S3_SECRET_KEY": secrets.token_hex(16),
    "JWT_SECRET": secrets.token_hex(32),
}
lines = []
for line in (root / ".env.example").read_text().splitlines():
    key = line.split("=", 1)[0]
    lines.append(f"{key}={values[key]}" if key in values and not line.startswith("#") else line)
target.write_text("\n".join(lines) + "\n")
target.chmod(0o600)
print("Wrote .env with random development secrets.")
