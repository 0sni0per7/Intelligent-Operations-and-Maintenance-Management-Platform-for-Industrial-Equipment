#! /usr/bin/env bash

set -e
set -x

cd backend
FASTAPI_ENV=development uv run python scripts/generate_openapi.py > ../openapi.json
cd ..
mv openapi.json frontend/
bun run --filter frontend generate-client
bun run lint
