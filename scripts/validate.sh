#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

echo "[1/4] Compiling Python sources"
python3 -m compileall -q services demo packages/python

echo "[2/4] Parsing JSON and TOML"
python3 -c 'from pathlib import Path; import json, tomllib; [json.loads(p.read_text()) for p in Path(".").rglob("*.json") if not {"node_modules", ".venv"} & set(p.parts)]; [tomllib.loads(p.read_text()) for p in Path(".").rglob("*.toml") if not {"node_modules", ".venv"} & set(p.parts)]; print("JSON and TOML are valid")'

echo "[3/4] Checking required files"
for file in .env.example .dockerignore package-lock.json services/requirements.lock docker-compose.yml apps/web/src/App.tsx services/api/alembic.ini observability/otel-collector.yaml; do
  test -s "$file"
done

echo "[4/4] Checking shell scripts"
bash -n scripts/*.sh
sh -n infra/postgres/init-databases.sh

echo "AtlasOps static validation passed."
