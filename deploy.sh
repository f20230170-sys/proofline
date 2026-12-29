#!/usr/bin/env bash
# Loopback-only synthetic workspaces. Never reset the ledger or forward provider keys.
set -eu
cd "$(dirname "$0")"
if [ "$#" != 2 ]; then echo "Usage: bash deploy.sh lightweight|recommended|evaluation up|check|smoke|stats|down" >&2; exit 2; fi
profile=$1
service=worker
args=(-f compose.yaml)
case "$profile" in
  lightweight) args=(-f compose.lightweight.yaml); service=api ;;
  recommended) ;;
  evaluation) args+=(-f compose.evaluation.yaml) ;;
  *) echo "Unknown deployment" >&2; exit 2 ;;
esac
case "$2" in up|check|smoke|stats|down) ;; *) echo "Unknown action" >&2; exit 2 ;; esac
unset COMPOSE_PROFILES PROOFLINE_DB_PASSWORD PROOFLINE_ADMIN_PASSWORD
docker compose version >/dev/null
umask 077
mkdir -p .demo
export PROOFLINE_PEOPLE="./.demo/$profile.people.json"
settings=.demo/"$profile".env
if [ "$2" = up ]; then
  py=python3
  if [ -x .venv/bin/python ]; then py=.venv/bin/python; fi
  if [ ! -f "$PROOFLINE_PEOPLE" ] && [ ! -f "$settings" ]; then
    previous=$(docker volume ls -q --filter "label=com.docker.compose.project=proofline-$profile")
    if [ -n "$previous" ]; then
      echo "Existing ledger detected. Restore its .demo settings instead of replacing credentials." >&2; exit 1
    fi
    "$py" demo_access.py "$PROOFLINE_PEOPLE"
    "$py" -c 'import secrets,sys
with open(sys.argv[1], "x") as f:
    for key in ("PROOFLINE_DB_PASSWORD", "PROOFLINE_ADMIN_PASSWORD"):
        f.write(key + "=" + secrets.token_hex(32) + "\n")' "$settings"
  fi
fi
if [ ! -s "$settings" ] || [ ! -s "$PROOFLINE_PEOPLE" ]; then
  echo "Missing local settings. Run up first or restore your original .demo files." >&2; exit 1
fi
stack() { docker compose --project-name "proofline-$profile" --env-file "$settings" "${args[@]}" "$@"; }
check() {
  stack exec -T api python -c "import httpx; httpx.get('http://127.0.0.1:8000/ready', trust_env=False).raise_for_status()"
  stack exec -T "$service" python -m deployment
}
case "$2" in
  up)
    stack config --quiet
    stack up --build --wait --wait-timeout 240
    echo "Open http://127.0.0.1:8000 and use a local key from $PROOFLINE_PEOPLE"
    check || { echo "Services started, preflight incomplete. See docs/DEPLOYMENT.md." >&2; exit 1; }
    ;;
  check) check ;;
  smoke) check; stack exec -T api python -m deployment_smoke ;;
  stats)
    running=$(stack ps -q)
    if [ -z "$running" ]; then echo "No running services" >&2; exit 1; fi
    docker stats --no-stream $running
    ;;
  down) stack down ;;
esac
