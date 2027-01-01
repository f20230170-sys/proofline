#!/usr/bin/env bash
# Ubuntu EC2, Docker Compose v2. Isolated project; no private profile or ledger.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
state="$HOME/.config/proofline-public"
envfile="$state/database.env"
mkdir -p "$state"
export PROOFLINE_DECIDE_DIR="${PROOFLINE_DECIDE_DIR:-$HOME/.cache/proofline-cpu/decide}"
export PROOFLINE_BGE_DIR="${PROOFLINE_BGE_DIR:-$HOME/.cache/proofline-bge/bge}"
set +x
unset GROQ_API_KEY
mode=offline
extra=()
if [[ ${1:-} == groq ]]; then
  mode=groq
  shift
  extra=(-f compose.public-groq.yaml)
fi
compose() {
  sudo env DEMO_HOST="$host" PROOFLINE_DECIDE_DIR="$PROOFLINE_DECIDE_DIR" PROOFLINE_BGE_DIR="$PROOFLINE_BGE_DIR" DEMO_GROQ_FILE="$state/reader.mounted" docker compose --env-file "$envfile" -p proofline-public -f compose.public.yaml "${extra[@]}" "$@"
}
if [[ ${1:-} == status ]]; then
  reader=$(sudo docker ps -q --filter label=com.docker.compose.project=proofline-public --filter label=com.docker.compose.service=groq-reader)
  [[ -n "$reader" ]] || { echo "Groq reader is not running."; exit 1; }
  sudo docker exec "$reader" python -m groq_bridge
  exit
fi
if [[ ${1:-} == down ]]; then
  test -s "$envfile" || { echo "Missing public settings"; exit 1; }
  host=unused.invalid
  compose down --remove-orphans
  exit
fi
if [[ -n ${1:-} ]]; then
  host=$1
else
  meta=http://169.254.169.254/latest
  token=$(curl --noproxy '*' --max-time 4 -fsS -X PUT "$meta/api/token" -H 'X-aws-ec2-metadata-token-ttl-seconds: 60')
  ip=$(curl --noproxy '*' --max-time 4 -fsS -H "X-aws-ec2-metadata-token: $token" "$meta/meta-data/public-ipv4")
  unset token
  python3 -c 'import ipaddress,sys; assert ipaddress.IPv4Address(sys.argv[1]).is_global' "$ip"
  host="proofline-${ip//./-}.sslip.io"
fi
[[ "$host" =~ ^[A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z]{2,}$ ]] || { echo "Supply only a DNS hostname"; exit 1; }
if [[ ! -s "$envfile" ]]; then
  ( set -o noclobber
    {
      echo "PROOFLINE_ADMIN_PASSWORD=$(openssl rand -hex 32)"
      echo "PROOFLINE_DB_PASSWORD=$(openssl rand -hex 32)"
    } > "$envfile"
  )
fi
export DEMO_HOST="$host"
if [[ "$mode" == groq ]]; then
  echo "Use a dedicated Groq Free organization only. No paid fallback."
  echo "Press Ctrl+C to cancel. Blank reuses your previously saved demo key."
  IFS= read -r -s -p "Groq API key (hidden): " reader_key
  echo
  if [[ -n "$reader_key" ]]; then
    [[ "$reader_key" == gsk_* && ${#reader_key} -ge 24 && "$reader_key" != *[[:space:]]* ]] || { echo "Unexpected key format."; exit 1; }
    tmp=$(mktemp "$state/reader.XXXXXXXX")
    printf '%s' "$reader_key" > "$tmp"
    mv -f "$tmp" "$state/reader.key"
  fi
  unset reader_key
  test -s "$state/reader.key" || { echo "No demo key provided"; exit 1; }
  chmod 600 "$state/reader.key"
  # Compose mounts file secrets with their host ownership. The reader drops all capabilities.
  sudo install -m 0400 -o root -g root "$state/reader.key" "$state/reader.mounted"
fi
compose config -q
echo "Preparing a separate demo at $host. The team database is not used."
sudo docker build --build-arg LOCAL_AI=1 -t proofline:public .
if [[ $mode == groq ]]; then
  compose up -d --force-recreate --wait --wait-timeout 150 groq-reader
else
  # Turn off egress before switching back to the ordinary public profile.
  sudo docker ps -q --filter label=com.docker.compose.project=proofline-public --filter label=com.docker.compose.service=groq-reader | xargs -r sudo docker stop
fi
compose up -d --remove-orphans --wait --wait-timeout 200 api
compose exec -T api python - "$mode" <<'PY'
import json,sys
import urllib.request
import urllib.error
base = "http://127.0.0.1:8000/api/v1/"
with urllib.request.urlopen(base+"overview", timeout=25) as r:
    d = json.load(r)
    if not d.get("pdfUploads"):
        raise SystemExit("Public PDF intake is missing.")
    if d.get("groqReader") is not (sys.argv[1] == "groq"):
        raise SystemExit("Requested reader mode did not match the deployed API.")
    if not (d.get("publicDemo") and d["access"]["role"] == "demo" and not d["jobs"] and d["samples"] and "Secure" in r.headers.get("Set-Cookie","")):
        raise SystemExit("Not an empty anonymous sample dashboard. Refusing to publish.")
try:
    urllib.request.urlopen(base+"invoices",data=b"{}",timeout=5)
except urllib.error.HTTPError as e:
    if e.code != 403:
        raise
else:
    raise SystemExit("Expected JSON invoice rejection. Refusing to publish.")
PY
compose up -d --force-recreate edge
for attempt in {1..36}; do
  if curl -fsS --max-time 5 --resolve "$host:443:127.0.0.1" "https://$host/api/v1/overview" 2>/dev/null | python3 -c 'import json,sys; d=json.load(sys.stdin);sys.exit(not (d.get("publicDemo") and d["access"]["role"]=="demo"))' 2>/dev/null; then
    echo "Reader mode: $mode (configuration only, not a live inference check)."
    echo "Local TLS check passed. Test on a different network before submitting: https://$host/"
    exit 0
  fi
  sleep 5
done
echo "HTTPS not verified. Check DNS, security group ports 80/443, and certificate issuance."
compose logs --tail=12 edge
exit 1
