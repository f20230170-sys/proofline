#!/usr/bin/env bash
# Local synthetic demo only. Never load the native DATABASE_URL or persist a provider key.
set -eu
cd "$(dirname "$0")"
case "${1:-}" in
  up|check|stats|down) ;;
  *) echo "Usage: bash groq.sh up|check|stats|down" >&2; exit 2 ;;
esac
unset COMPOSE_PROFILES PROOFLINE_DB_PASSWORD PROOFLINE_ADMIN_PASSWORD
project=proofline-groq
settings=.demo/groq.env
umask 077
docker compose version >/dev/null
if [ "$1" = up ]; then
  if [ -z "${GROQ_API_KEY:-}" ]; then
    echo "Export GROQ_API_KEY in this terminal before starting." >&2
    exit 1
  fi
  for model in "${PROOFLINE_DECIDE_DIR:-$HOME/.cache/proofline-cpu/decide}" "${PROOFLINE_BGE_DIR:-$HOME/.cache/proofline-bge/bge}"; do
    if [ ! -d "$model" ]; then echo "Missing model directory: $model" >&2; exit 1; fi
  done
  if [ ! -e "$settings" ]; then
    previous=$(docker volume ls -q --filter "label=com.docker.compose.project=$project")
    if [ -n "$previous" ]; then
      echo "Restore $settings for the existing Docker ledger." >&2
      exit 1
    fi
    mkdir -p .demo
    python3 -c 'import secrets, sys
with open(sys.argv[1], "x") as f:
    for k in ("PROOFLINE_DB_PASSWORD", "PROOFLINE_ADMIN_PASSWORD"):
        print(k + "=" + secrets.token_hex(32), file=f)' "$settings"
  fi
fi
if [ ! -s "$settings" ]; then echo "Missing settings: $settings" >&2; exit 1; fi
stack() { docker compose -p "$project" --env-file "$settings" -f compose.groq.yaml "$@"; }
check() {
  stack exec -T api python -c 'import httpx; httpx.get("http://127.0.0.1:8000/ready",trust_env=False).raise_for_status()'
  stack exec -T api python -m deployment
}
case "$1" in
  up)
    stack config --quiet
    stack up --build --wait --wait-timeout 240
    check
    echo "Open http://127.0.0.1:8001 — synthetic invoices only"
    ;;
  check) check ;;
  stats) stack stats --no-stream ;;
  down) stack down ;;
esac
