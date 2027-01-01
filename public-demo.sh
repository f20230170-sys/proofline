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
if [[ ${1:-} == down ]]; then
  test -s "$envfile" || { echo "Missing demo environment"; exit 1; }
  export DEMO_HOST=unused.invalid
  sudo env DEMO_HOST=unused.invalid PROOFLINE_DECIDE_DIR="$PROOFLINE_DECIDE_DIR" PROOFLINE_BGE_DIR="$PROOFLINE_BGE_DIR" docker compose --env-file "$envfile" -f compose.public.yaml -p proofline-public down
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
compose() {
  sudo env DEMO_HOST="$host" PROOFLINE_DECIDE_DIR="$PROOFLINE_DECIDE_DIR" PROOFLINE_BGE_DIR="$PROOFLINE_BGE_DIR" docker compose --env-file "$envfile" -p proofline-public -f compose.public.yaml "$@"
}
compose config -q
echo "Preparing a separate demo at $host. The team database is not used."
sudo docker build --build-arg LOCAL_AI=1 -t proofline:public .
compose up -d --wait --wait-timeout 200 api
compose exec -T api python - <<'PY'
import json
import urllib.request
import urllib.error
base = "http://127.0.0.1:8000/api/v1/"
with urllib.request.urlopen(base+"overview", timeout=25) as r:
    d = json.load(r)
    if not (d.get("publicDemo") and d["access"]["role"] == "demo" and not d["jobs"] and d["samples"] and "Secure" in r.headers.get("Set-Cookie","")):
        raise SystemExit("Not an empty anonymous sample dashboard. Refusing to publish.")
try:
    urllib.request.urlopen(base+"invoices",data=b"{}",timeout=5)
except urllib.error.HTTPError as e:
    if e.code != 403:
        raise
else:
    raise SystemExit("Expected upload restriction. Refusing to publish.")
PY
compose up -d edge
for attempt in {1..36}; do
  if curl -fsS --max-time 5 --resolve "$host:443:127.0.0.1" "https://$host/api/v1/overview" 2>/dev/null | python3 -c 'import json,sys; d=json.load(sys.stdin);sys.exit(not (d.get("publicDemo") and d["access"]["role"]=="demo"))' 2>/dev/null; then
    echo "Local TLS check passed. Test on a different network before submitting: https://$host/"
    exit 0
  fi
  sleep 5
done
echo "HTTPS not verified. Check DNS, security group ports 80/443, and certificate issuance."
compose logs --tail=12 edge
exit 1
