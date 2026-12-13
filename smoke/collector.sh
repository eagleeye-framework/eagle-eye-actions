#!/usr/bin/env bash
set -euo pipefail
shopt -s nullglob
jars=(target/eagle-eye-collector-*.jar)
(( ${#jars[@]} == 1 )) || { echo 'Expected one packaged collector JAR' >&2; exit 1; }
log_file=$(mktemp)
pid=''
cleanup() {
  if [[ -n "$pid" ]]; then kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; fi
  rm -f -- "$log_file"
}
trap cleanup EXIT
# CLI arguments override any host .env so CI never starts collection.
java -jar "${jars[0]}" --spring.config.import= --eagle-eye.collection.enabled=false   --eagle-eye.allnewsapi.api-key= --spring.main.keep-alive=true > "$log_file" 2>&1 &
pid=$!
for ((i=0; i<60; i++)); do
  if grep -q 'Started EagleEyeCollectorApplication' "$log_file"; then
    echo 'Collector started with collection disabled and no credentials or broker'
    exit 0
  fi
  if ! kill -0 "$pid" 2>/dev/null; then cat "$log_file"; exit 1; fi
  sleep 1
done
cat "$log_file"
echo 'Collector startup timed out' >&2
exit 1
