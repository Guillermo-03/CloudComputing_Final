#!/usr/bin/env bash
# Builds one Lambda zip per function into backend/dist/.
#   ./build.sh            -> dist/api.zip, dist/ai.zip
#   ./build.sh api        -> only dist/api.zip
# Zip layout (handler = functions.<name>.handler.handler):
#   functions/__init__.py, functions/<name>/..., ai_core/..., db/ (api only), deps
set -euo pipefail
cd "$(dirname "$0")"

if [ $# -gt 0 ]; then FUNCS=("$@"); else FUNCS=(api ai); fi
PY_VERSION=3.13
PLATFORM=manylinux2014_x86_64
RDS_CA_URL=https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem
CA_NAME=rds-global-bundle.pem

rm -rf .build && mkdir -p .build dist

for fn in "${FUNCS[@]}"; do
  src="functions/$fn"
  [ -d "$src" ] || { echo "no such function: $fn" >&2; exit 1; }
  out=".build/$fn"
  mkdir -p "$out/functions"

  # Dependencies for the Lambda platform (binary wheels only).
  if grep -qvE '^\s*(#|$)' "$src/requirements.txt" 2>/dev/null; then
    python3 -m pip install -q -r "$src/requirements.txt" -t "$out" \
      --platform "$PLATFORM" --implementation cp --python-version "$PY_VERSION" \
      --only-binary=:all: --upgrade
  fi

  cp functions/__init__.py "$out/functions/"
  cp -R "$src" "$out/functions/$fn"
  cp -R ai_core "$out/ai_core"
  if [ "$fn" = "api" ]; then
    mkdir -p "$out/db"
    cp db/__init__.py db/migrate.py "$out/db/" 2>/dev/null || true
    cp db/*.sql "$out/db/" 2>/dev/null || true
  fi

  # Never ship tests, caches, env files or keys.
  # Keep *.dist-info: scramp (pg8000) reads its own version metadata at import time.
  find "$out" \( -name '__pycache__' -o -name 'tests' \) -prune -exec rm -rf {} +
  find "$out" \( -name '.env*' -o -name '*.pem' -o -name 'requirements*.txt' -o -name '*.pyc' \) -delete

  # api talks to RDS over verified TLS: bundle the public RDS CA certificates.
  # Downloaded at build time, never committed (*.pem is git-ignored).
  if [ "$fn" = "api" ]; then
    ca="$out/functions/api/$CA_NAME"
    curl -fsSL --retry 3 --max-time 60 -o "$ca" "$RDS_CA_URL"
    if ! grep -q 'BEGIN CERTIFICATE' "$ca" || grep -q 'PRIVATE KEY' "$ca"; then
      echo "refusing: $RDS_CA_URL did not return a certificate bundle" >&2; exit 1
    fi
  fi

  rm -f "dist/$fn.zip"
  (cd "$out" && zip -qr9 "../../dist/$fn.zip" .)
  if unzip -Z1 "dist/$fn.zip" | grep -v "^functions/api/$CA_NAME\$" | grep -qE '\.env|\.pem$'; then
    echo "refusing: secret-like file inside dist/$fn.zip" >&2; exit 1
  fi
  printf '%-8s %s\n' "$fn.zip" "$(du -h "dist/$fn.zip" | cut -f1)"
done
