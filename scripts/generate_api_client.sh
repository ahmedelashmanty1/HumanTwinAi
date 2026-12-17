#!/usr/bin/env bash
# Regenerate packages/api-client/src/schema.d.ts from the FastAPI app's OpenAPI schema.
# Needs no running server: the schema is exported straight from the app object.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT/packages/api-client"

(cd "$ROOT/services/api" && uv run --quiet python scripts_export_openapi.py "$OUT/openapi.json")
(cd "$OUT" && npm exec --no -- openapi-typescript openapi.json -o src/schema.d.ts)
echo "API client types regenerated: packages/api-client/src/schema.d.ts"
