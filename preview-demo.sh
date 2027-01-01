#!/usr/bin/env bash
# Loopback-only copy of the anonymous stack. Never run the EC2 script on a Mac.
set +x
# Do not propagate a key to the builder, plugins, or other containers.
reader_input=${GROQ_API_KEY:-}
unset GROQ_API_KEY
set -eo pipefail
cd "$(dirname "$0")"
umask 077
unset COMPOSE_PROFILES COMPOSE_FILE PROOFLINE_DB_PASSWORD PROOFLINE_ADMIN_PASSWORD
project=proofline-preview
state="$HOME/.config/$project"
mkdir -p "$state"
chmod 700 "$state"
settings="$state/database.env"
export DEMO_HOST=localhost
export PROOFLINE_DECIDE_DIR="${PROOFLINE_DECIDE_DIR:-$HOME/.cache/proofline-cpu/decide}"
export PROOFLINE_BGE_DIR="${PROOFLINE_BGE_DIR:-$HOME/.cache/proofline-bge/bge}"
export DEMO_GROQ_FILE="$state/preview.secret"
files=(-f compose.public.yaml -f compose.preview.yaml)
mode=${1:-offline}
case "$mode" in
  groq) files+=(-f compose.public-groq.yaml -f compose.preview-groq.yaml) ;;
  offline|down|status) ;;
  *) echo 'Usage: bash preview-demo.sh [offline|groq|status|down]' >&2; exit 2 ;;
esac
stack() { docker compose -p "$project" --env-file "$settings" "${files[@]}" "$@"; }
docker compose version >/dev/null
if [[ $mode == status ]]; then
  reader=$(docker ps -q --filter "label=com.docker.compose.project=$project" --filter label=com.docker.compose.service=groq-reader)
  [[ -n "$reader" ]] || { echo "Groq reader is not running."; exit 1; }
  docker exec "$reader" python -m groq_bridge
  exit
fi
if [[ $mode == down ]]; then
  test -s "$settings" || { echo "Missing preview settings"; exit 1; }
  stack down --remove-orphans
  rm -f "$DEMO_GROQ_FILE"
  exit
fi
if [[ ! -s "$settings" ]]; then
  test -z "$(docker volume ls -q --filter "label=com.docker.compose.project=$project")" || { echo "Restore your preview settings."; exit 1; }
  (set -C
   { echo "PROOFLINE_ADMIN_PASSWORD=$(openssl rand -hex 32)"
     echo "PROOFLINE_DB_PASSWORD=$(openssl rand -hex 32)"
   } > "$settings")
fi
for path in "$PROOFLINE_DECIDE_DIR" "$PROOFLINE_BGE_DIR"; do
  test -d "$path" || { echo "Missing cached model: $path"; exit 1; }
done
if [[ $mode == groq ]]; then
  echo "Use only a Groq Free organization. No paid fallback."
  if [[ -z "$reader_input" ]]; then
    IFS= read -r -s -p "Groq API key (hidden): " reader_input
    echo
  fi
  [[ "$reader_input" == gsk_* && ${#reader_input} -ge 24 && "$reader_input" != *[[:space:]]* ]] || { echo "Unexpected key format"; exit 1; }
  # Compose mounts file secrets as-is. The reader has no DAC override and
  # Docker Desktop can map the Mac owner's UID differently in the container.
  # Only the owning account can traverse the enclosing 0700 directory.
  tmp=$(mktemp "$state/.reader.XXXXXXXX")
  trap 'rm -f "$tmp"' EXIT
  printf '%s' "$reader_input" > "$tmp"
  unset reader_input
  chmod 0444 "$tmp"
  mv -f "$tmp" "$DEMO_GROQ_FILE"
  trap - EXIT
fi
unset reader_input
stack config -q
docker build --build-arg LOCAL_AI=1 -t proofline:preview .
if [[ $mode == groq ]]; then
  # A file replacement changes the bind mount's inode, not the service spec.
  stack up -d --force-recreate --wait --wait-timeout 150 groq-reader
fi
stack up -d --remove-orphans --wait --wait-timeout 240 edge
if [[ $mode == offline ]]; then
  rm -f "$DEMO_GROQ_FILE"
fi
stack_mode="$mode"
curl -fsS --retry 6 --retry-connrefused --retry-delay 1 --max-time 20 http://127.0.0.1:18001/api/v1/overview | python3 -c 'import json,sys; d=json.load(sys.stdin);assert d.get("publicDemo") and d.get("pdfUploads") and d.get("groqReader") is (sys.argv[1]=="groq")' "$stack_mode"
echo "Open http://localhost:18001 in Chrome · $mode · synthetic test PDFs only"
