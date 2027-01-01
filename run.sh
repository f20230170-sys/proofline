#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
case "${1:-}" in
  ""|--demo|--teams|--lightweight|--check|--check-models|--check-postgres) ;;
  *) echo "Unknown run.sh option: $1" >&2; exit 2 ;;
esac
if [ "$#" -gt 1 ] || { [ "$#" -eq 1 ] && [ -z "$1" ]; }; then
  echo "Usage: bash run.sh [--demo|--teams|--lightweight|--check|--check-models|--check-postgres]" >&2
  exit 2
fi
case "${1:-}" in
  --check*)
    # Set isolation BEFORE importing app, pytest or any model adapter.
    unset PROOFLINE_DEPLOYMENT PROOFLINE_ENABLE_JEV
    unset PROOFLINE_PROBE_PID WORKSPACE_KEY MANAGER_KEY
    unset TEST_DATABASE_URL DATABASE_URL GROQ_API_KEY OPENAI_API_KEY TYPESAFE_API_KEY NOTIFY_URL
    unset PROOFLINE_ACCESS_FILE EXTERNAL_WORKER
    unset PROOFLINE_SAFE_TRACING LANGSMITH_API_KEY LANGCHAIN_API_KEY
    unset PROOFLINE_ORDER_LOOKUP PROOFLINE_READER_BUDGET
    export LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false
    export PROOFLINE_READER=off PROOFLINE_OCR=tesseract EMBEDDINGS=0
    export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
    unset PYTEST_ADDOPTS PYTEST_PLUGINS PYTHONPATH PYTHONHOME
    ;;
esac

# A new VS Code shell may select an older, unlinked Homebrew Node first.
# Prefer the keg-only Node 24 for this process; never modify shell profiles.
if [ "$(uname -s)" = Darwin ]; then
  prefix=/opt/homebrew
  if command -v brew >/dev/null; then prefix=$(brew --prefix); fi
  if [ -x "$prefix/opt/node@24/bin/node" ]; then
    export PATH="$prefix/opt/node@24/bin:$prefix/bin:$PATH"
  fi
fi
if [ ! -x .venv/bin/python ]; then
  if [ -e .venv ]; then
    echo "Incomplete .venv. See README.md to restore it without overwriting files." >&2
    exit 1
  fi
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
if [[ ${1:-} == --check* ]]; then
  # Legacy Mac unit checks use an isolated fixture. PostgreSQL creates its own cluster.
  if [ "$1" != "--check-postgres" ]; then
    export DATABASE_URL=sqlite:///:memory:
  fi
  python -c 'import platform, sys
print(platform.system(), platform.machine(), sys.version.split()[0])
if sys.version_info[:2] != (3,12):
    sys.exit("Use a Python 3.12 .venv. See README.md.")'
  python -m pip install --disable-pip-version-check -q -r requirements-dev.txt
  python -m pip check
fi
if [ "${1:-}" = --check-postgres ]; then
  exec env PYTHONPATH=. python tests/check_postgres.py
fi

if [ "${1:-}" = --check-models ]; then
  export PYTHONPATH=.:tests
  export NO_PROXY=localhost,127.0.0.1 no_proxy=localhost,127.0.0.1
  if [ ! -x .venv-ocr/bin/python ]; then
    echo "Missing optional .venv-ocr. See docs/LOCAL_READING.md." >&2
    exit 1
  fi
  .venv-ocr/bin/python -m pip check
  echo "Checking isolated PP-OCR mobile with a synthetic invoice…"
  python tests/live_readers.py mobile
  echo "Checking installed Ollama text and image readers on loopback… If unavailable, see docs/LOCAL_READING.md."
  python tests/live_readers.py ollama
  echo "Checking optional local order and policy checkpoints…"
  decide=${PROOFLINE_DECIDE_DIR:-$HOME/.cache/proofline-cpu/decide}
  bge=${PROOFLINE_BGE_DIR:-$HOME/.cache/proofline-bge/bge}
  if [ -d "$decide" ] && [ -d "$bge" ]; then
    PROOFLINE_VERIFY_DECIDE="$decide" PROOFLINE_VERIFY_BGE="$bge" \
      python -m pytest -qs tests/live_retrieval.py
  elif [ -d "$decide" ]; then
    PROOFLINE_VERIFY_DECIDE="$decide" python -m pytest -qs tests/live_decide.py
    echo "Not checked: optional BGE checkpoint (docs/RETRIEVAL.md)."
  else
    echo "Not checked: optional GLiNER + BGE pair (docs/RETRIEVAL.md)."
  fi
  exit 0
fi

if [ "${1:-}" = --check ]; then
  if ! node -e 'process.exit(Number(process.versions.node.split(".")[0] !== "24"))' || ! npm --version; then
    echo "Node 24 or npm unavailable. Check: brew --prefix node@24" >&2
    exit 1
  fi
  node --version
  if ! command -v tesseract >/dev/null || ! tesseract --list-langs | grep -qx eng; then
    echo "Need Tesseract with eng. Check brew install tesseract and TESSDATA_PREFIX." >&2
    exit 1
  fi
  tesseract --version | head -1
  unset PROOFLINE_DECIDE_DIR PROOFLINE_BGE_DIR
  echo "Building UI and checking synthetic invoices; no occupied API port needed."
  (
    cd web
    if [ ! -x node_modules/.bin/vite ] || [ package-lock.json -nt node_modules/.package-lock.json ]; then
      npm ci --no-audit --no-fund
    fi
    npm run build
  )
  python -m pytest -qs --tb=short tests/check_mac.py tests/test_core.py::test_scan \
    tests/test_unfamiliar.py::test_low_confidence_vendor_scan \
    tests/test_unfamiliar.py::test_scan_binary_does_not_hide_blur \
    tests/test_unfamiliar.py::test_scan_quality \
    tests/test_ledger.py::test_race_consumes_once
  echo "Core check passed. Start a fresh local ledger with: bash run.sh --demo"
  exit 0
fi
python -m pip install -q -r requirements.txt
if [ ! -f web/dist/index.html ] || [ -n "$(find web/src web/public web/index.html web/package*.json web/tsconfig*.json -newer web/dist/index.html -print -quit)" ]; then
  if ! command -v npm >/dev/null || ! node --version >/dev/null || ! npm --version >/dev/null; then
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
  unset PROOFLINE_DEPLOYMENT PROOFLINE_ENABLE_JEV
  unset PROOFLINE_ACCESS_FILE GROQ_API_KEY OPENAI_API_KEY TYPESAFE_API_KEY NOTIFY_URL EXTERNAL_WORKER
  unset PROOFLINE_SAFE_TRACING PROOFLINE_ORDER_LOOKUP
  unset LANGSMITH_TRACING LANGCHAIN_TRACING_V2 LANGSMITH_API_KEY LANGCHAIN_API_KEY
  export LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false
  mkdir -p .demo
  demo_dir=$(mktemp -d .demo/session.XXXXXXXX)
  unset DATABASE_URL
  if [ "$1" = "--lightweight" ]; then
    export DATABASE_URL="sqlite:///$demo_dir/proofline.db"
    unset PROOFLINE_DECIDE_DIR PROOFLINE_BGE_DIR
    export PROOFLINE_DEPLOYMENT=lightweight PROOFLINE_OCR=tesseract
    export EMBEDDINGS=0 PROOFLINE_READER=off PROOFLINE_READER_BUDGET=1
  fi
  if [ "$1" = "--teams" ] || [ "$1" = "--lightweight" ]; then
    unset WORKSPACE_KEY MANAGER_KEY
    export PROOFLINE_ACCESS_FILE="$demo_dir/people.json"
    python demo_access.py "$PROOFLINE_ACCESS_FILE"
    if [ "$1" = "--teams" ]; then
      echo "Individual sign-in: open $PROOFLINE_ACCESS_FILE locally. Do not share its keys."
    fi
  fi
  if [ "$1" != "--lightweight" ]; then
    exec python postgres_demo.py "$1"
  fi
  echo "Legacy lightweight ledger at $demo_dir/proofline.db; external integrations disabled."
fi
if ! command -v tesseract >/dev/null; then echo "Tesseract missing. Install it to enable OCR."; fi
if [ "${1:-}" = --lightweight ]; then
  exec python -m uvicorn demo_access:walkthrough --factory --no-proxy-headers --no-access-log --host 127.0.0.1 --port 8000
fi
exec python -m uvicorn app:app --no-access-log --host 127.0.0.1 --port 8000
