#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
if [ ! -d .venv ]; then python3 -m venv .venv; fi
. .venv/bin/activate
python -m pip install -q -r requirements.txt
if [ ! -f web/dist/index.html ]; then (cd web && npm ci && npm run build); fi
if ! command -v tesseract >/dev/null; then echo "Tesseract missing. Install it to enable OCR."; fi
exec python -m uvicorn app:app --host 127.0.0.1 --port 8000
