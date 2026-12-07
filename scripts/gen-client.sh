#!/usr/bin/env bash
# Generate the TypeScript API client from the FastAPI OpenAPI schema.
# The backend does not need to run: the script reads the schema from the app object.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/frontend/src/lib/api/generated"
mkdir -p "$OUT"
(cd "$ROOT/backend" && uv run python -c "import json; from app.main import app; print(json.dumps(app.openapi(), indent=2))") > "$OUT/openapi.json"
(cd "$ROOT/frontend" && npx openapi-typescript "$OUT/openapi.json" -o "$OUT/schema.d.ts")
echo "API client generated in $OUT"
