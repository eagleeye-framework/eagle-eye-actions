#!/usr/bin/env bash
set -euo pipefail
shopt -s nullglob
jars=(target/eagle-eye-*.jar)
(( ${#jars[@]} == 1 )) || { echo 'Expected one packaged application JAR' >&2; exit 1; }
log_file=$(mktemp)
pid=''
cleanup() {
  if [[ -n "$pid" ]]; then kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; fi
  rm -f -- "$log_file"
}
trap cleanup EXIT
# CLI arguments override any host .env; no processing function is registered.
java -jar "${jars[0]}" --spring.config.import= --spring.cloud.function.definition= --spring.cloud.stream.function.autodetect=false \
  --spring.cloud.stream.bindings.rawReports-in-0.consumer.auto-startup=false \
  --spring.main.keep-alive=true > "$log_file" 2>&1 &
pid=$!
for ((i=0; i<60; i++)); do
  if grep -q 'Started EagleEyeApplication' "$log_file"; then
    echo 'Eagle Eye started without provider credentials or a Kafka broker'
    exit 0
  fi
  if ! kill -0 "$pid" 2>/dev/null; then tail -n 100 "$log_file"; exit 1; fi
  sleep 1
done
tail -n 100 "$log_file"
echo 'Eagle Eye startup timed out' >&2
exit 1
