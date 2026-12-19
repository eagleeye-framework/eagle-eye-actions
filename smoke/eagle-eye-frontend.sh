#!/usr/bin/env bash
set -euo pipefail

[[ -s dist/index.html ]] || { echo 'Expected verified frontend dist/index.html' >&2; exit 1; }
log_file=$(mktemp)
python3 -m http.server 18743 --bind 127.0.0.1 --directory dist > "$log_file" 2>&1 &
server_pid=$!
trap 'kill "$server_pid" 2>/dev/null || true; wait "$server_pid" 2>/dev/null || true; rm -f -- "$log_file"' EXIT
for attempt in {1..30}; do
  if curl --silent --fail http://127.0.0.1:18743/ > /dev/null; then
    echo 'Verified frontend serves its index successfully'
    exit 0
  fi
  kill -0 "$server_pid" 2>/dev/null || { cat "$log_file" >&2; exit 1; }
  sleep 1
done
echo 'Frontend startup smoke timed out' >&2
exit 1
