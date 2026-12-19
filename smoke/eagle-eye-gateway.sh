#!/usr/bin/env bash
set -euo pipefail

jar=build/libs/eagle-eye-gateway.jar
[[ -s "$jar" ]] || { echo "Expected verified Gateway JAR at $jar" >&2; exit 1; }
log_file=$(mktemp)
pid=''
cleanup() {
  if [[ -n "$pid" ]]; then kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; fi
  rm -f -- "$log_file"
}
trap cleanup EXIT

java -jar "$jar" --server.address=127.0.0.1 --server.port=0 > "$log_file" 2>&1 &
pid=$!
for ((attempt=0; attempt<60; attempt++)); do
  port=$(sed -nE 's/.*Netty started on port ([0-9]+).*/\1/p' "$log_file" | tail -n 1)
  if [[ -n "$port" ]] && curl --silent --fail --max-time 2 "http://127.0.0.1:$port/actuator/health" |
    python3 -c 'import json, sys; sys.exit(json.load(sys.stdin).get("status") != "UP")' 2>/dev/null; then
    echo 'Gateway health returned UP'
    exit 0
  fi
  kill -0 "$pid" 2>/dev/null || break
  sleep 1
done
cat "$log_file"
echo 'Gateway failed the startup health check' >&2
exit 1
