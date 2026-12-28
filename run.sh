#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
if [ "$#" -gt 1 ] || { [ "$#" -eq 1 ] && [ "$1" != "--demo" ] && [ "$1" != "--teams" ]; }; then
  echo "Usage: bash run.sh [--demo|--teams]" >&2
  exit 2
fi
if [ ! -x .venv/bin/python ]; then
  py=python3
  if command -v python3.12 >/dev/null; then py=python3.12; fi
  "$py" -m venv .venv || {
    echo "Could not create .venv. See the Mac setup troubleshooting in README.md." >&2
    exit 1
  }
fi
if [ ! -r .venv/bin/activate ] || ! .venv/bin/python -m pip --version >/dev/null 2>&1; then
  echo "Incomplete .venv (activation or pip missing). See the Mac setup troubleshooting in README.md." >&2
  exit 1
fi
. .venv/bin/activate
python -m pip install -q -r requirements.txt
if [ ! -f web/dist/index.html ] || [ web/src/main.tsx -nt web/dist/index.html ] || [ web/src/style.css -nt web/dist/index.html ] || [ web/src/PolicyEvidence.tsx -nt web/dist/index.html ]; then
  if ! command -v npm >/dev/null; then
    echo "This Git checkout needs Node.js and npm to build the UI. Use Node 24, then retry." >&2
    exit 1
  fi
  (cd web && npm ci && npm run build)
fi
if [ "$#" -eq 1 ]; then
  # Never use an inherited external database, provider, trace sink or webhook.
  # Explicit loopback-only readers may be exercised on the synthetic demo.
  case "${PROOFLINE_READER:-off}" in
    nuextract3|nuextract3-image) ;;
    *) unset PROOFLINE_READER ;;
  esac
  unset PROOFLINE_ACCESS_FILE OPENAI_API_KEY TYPESAFE_API_KEY NOTIFY_URL EXTERNAL_WORKER
  unset PROOFLINE_SAFE_TRACING
  unset LANGSMITH_TRACING LANGCHAIN_TRACING_V2 LANGSMITH_API_KEY LANGCHAIN_API_KEY
  export LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false
  mkdir -p .demo
  demo_dir=$(mktemp -d .demo/session.XXXXXXXX)
  export DATABASE_URL="sqlite:///$demo_dir/proofline.db"
  if [ "$1" = "--teams" ]; then
    unset WORKSPACE_KEY MANAGER_KEY
    export PROOFLINE_ACCESS_FILE="$demo_dir/people.json"
    python demo_access.py "$PROOFLINE_ACCESS_FILE"
    echo "Individual sign-in: open $PROOFLINE_ACCESS_FILE locally. Do not share its keys."
  fi
  echo "Synthetic demo: fresh ledger at $demo_dir/proofline.db; external integrations disabled."
fi
if ! command -v tesseract >/dev/null; then echo "Tesseract missing. Install it to enable OCR."; fi
exec python -m uvicorn app:app --no-access-log --host 127.0.0.1 --port 8000
