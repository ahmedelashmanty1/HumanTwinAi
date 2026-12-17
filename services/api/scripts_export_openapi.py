"""Write the API's OpenAPI schema to a file (used by scripts/generate_api_client.sh)."""

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("KG_ENABLED", "false")  # exporting the schema needs no graph

from app.main import app  # noqa: E402

target = Path(sys.argv[1] if len(sys.argv) > 1 else "openapi.json")
target.write_text(json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(f"OpenAPI schema written to {target}")
