#!/usr/bin/env bash
# Checks the way in (Caddy -> API) on a real Docker stack, with offline fake adapters:
#   1. /health answers through Caddy, and the web app is served on /. /health/ready says
#      ok, and says 503 naming Qdrant once Qdrant is stopped.
#   2. A forged X-Forwarded-For does not change the address the API sees, and two different
#      clients are told apart (the API sees real addresses, not Caddy's).
#   3. A slow SSE stream arrives event by event, uncompressed.
# No paid service is called. Run from anywhere:  scripts/check_edge.sh
set -euo pipefail
cd "$(dirname "$0")/.."

PROJECT=${PROJECT:-ccedgecheck}
ENV_FILE=.env
FAILED=0

# The services read .env. A real one may hold provider keys, so this check never uses it.
if [ -e "$ENV_FILE" ]; then
  echo "A .env exists. Move it away first: this check must run with the offline fakes only."
  exit 1
fi

# Plain HTTP on the edge network, and a tight auth limit so that one address is easy to spot.
sed -e 's/^SITE_ADDRESS=.*/SITE_ADDRESS=:80/' .env.example > "$ENV_FILE"
echo "CLAUSECHECK_RATE_LIMIT_AUTH_PER_IP=1" >> "$ENV_FILE"

compose() {
  docker compose -p "$PROJECT" --env-file "$ENV_FILE" -f deploy/docker-compose.yml "$@"
}

cleanup() {
  docker rm -f "${PROJECT}-client-a" "${PROJECT}-client-b" >/dev/null 2>&1 || true
  compose -f deploy/docker-compose.check.yml down -v --rmi local >/dev/null 2>&1 || true
  rm -f "$ENV_FILE"  # the one made below
}
trap cleanup EXIT

check() { # description, expected, actual
  if [ "$2" = "$3" ]; then echo "ok    $1"; else echo "FAIL  $1: expected '$2', got '$3'"; FAILED=1; fi
}

probe() { # client, probe arguments...
  local client=$1; shift
  docker exec -i "$client" python - "$@" < scripts/edge_probe.py
}

wait_for_edge() {
  for _ in $(seq 60); do
    probe "${PROJECT}-client-a" health http://caddy/health >/dev/null 2>&1 && return 0
    sleep 1
  done
  return 1
}

echo "== bringing the stack up"
compose up -d --build --wait --wait-timeout 300 caddy postgres qdrant api >/dev/null
for name in a b; do
  docker run -d --name "${PROJECT}-client-$name" --network "${PROJECT}_edge" \
    --entrypoint sleep "${PROJECT}-api" 600 >/dev/null
done
wait_for_edge || { echo "FAIL  the edge never became ready"; exit 1; }

echo "== 1. health through Caddy"
check "GET /health" '200 {"status":"ok"}' "$(probe "${PROJECT}-client-a" health http://caddy/health)"

check "GET / serves the web app" "200 True" "$(probe "${PROJECT}-client-a" page http://caddy/)"

check "GET /health/ready, everything up" \
  '200 {"status":"ok","checks":{"postgres":"ok","qdrant":"ok"}}' \
  "$(probe "${PROJECT}-client-a" ready http://caddy/health/ready)"
compose stop qdrant >/dev/null
check "GET /health/ready, Qdrant stopped" \
  '503 {"status":"unavailable","checks":{"postgres":"ok","qdrant":"failed"}}' \
  "$(probe "${PROJECT}-client-a" ready http://caddy/health/ready)"
check "GET /health, Qdrant stopped (still alive)" '200 {"status":"ok"}' \
  "$(probe "${PROJECT}-client-a" health http://caddy/health)"

echo "== 2. forwarded address"
URL=http://caddy/api/auth/google/login
check "client A, first request" 302 "$(probe "${PROJECT}-client-a" login $URL 203.0.113.1)"
check "client A again, other forged address (same caller, so limited)" 429 \
  "$(probe "${PROJECT}-client-a" login $URL 203.0.113.2)"
check "client B (another real address, so not limited)" 302 \
  "$(probe "${PROJECT}-client-b" login $URL 203.0.113.1)"

echo "== 3. streaming through Caddy (API replaced by the mock server)"
compose -f deploy/docker-compose.check.yml up -d --force-recreate --no-deps api >/dev/null
STREAM=
for _ in $(seq 30); do
  STREAM=$(probe "${PROJECT}-client-a" stream http://caddy/api/chat 2>/dev/null) && break
  sleep 1
done
if [ -z "$STREAM" ]; then
  echo "FAIL  no stream through Caddy; the API said:"
  compose -f deploy/docker-compose.check.yml logs --tail 20 api
  exit 1
fi
echo "$STREAM" | head -4
check "stream is not compressed" "content-encoding: none" "$(echo "$STREAM" | head -1)"
FIRST=$(echo "$STREAM" | sed -n 2p | cut -d' ' -f1)
LAST=$(echo "$STREAM" | tail -1 | cut -d' ' -f1)
SPREAD_OK=$(python3 -c "print('yes' if float('$LAST') - float('$FIRST') >= 2 and float('$FIRST') < 3 else 'no')")
check "first event is early and the rest follow over time (first ${FIRST}s, last ${LAST}s)" yes "$SPREAD_OK"

[ "$FAILED" = 0 ] && echo "all edge checks passed" || { echo "SOME EDGE CHECKS FAILED"; exit 1; }
