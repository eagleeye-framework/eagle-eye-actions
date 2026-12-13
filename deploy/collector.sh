#!/usr/bin/env bash
set -euo pipefail

: "${GITHUB_SHA:?A verified commit SHA is required}"
: "${EAGLE_EYE_DEPLOY_NATION:?Select the collector nation to deploy}"
if [[ ! "$EAGLE_EYE_DEPLOY_NATION" =~ ^[a-z]{2}$ ]]; then
  printf 'Deployment nation must be a lowercase two-letter country code.\n' >&2
  exit 1
fi
env_file="${EAGLE_EYE_COLLECTOR_ENV_DIR:-/etc/eagle-eye-collector}/${EAGLE_EYE_DEPLOY_NATION}.env"
if [[ ! -r "$env_file" ]]; then
  # A socket-mounted runner can access the daemon while lacking host file mounts.
  # Read the host file into a private, short-lived directory; never print it.
  umask 077
  env_dir=$(mktemp -d "${TMPDIR:-/tmp}/eagle-eye-collector-deploy.XXXXXXXX")
  trap 'rm -rf -- "$env_dir"' EXIT
  host_env_file="$env_file"
  env_file="$env_dir/eagle-eye.env"
  reader_image='eclipse-temurin:27.0.1.1_4-jre-resolute'
  if ! docker run --rm --network none --read-only --log-driver none --user 0:0 \
    --mount "type=bind,src=$host_env_file,dst=/run/collector.env,readonly" \
    --entrypoint /bin/cat "$reader_image" /run/collector.env > "$env_file"; then
    printf 'Cannot read server env file through Docker: %s. Check that it exists on the Docker host.\n' "$host_env_file" >&2
    exit 1
  fi
fi

# Shell values override Compose interpolation from the shared env file.
export EAGLE_EYE_COLLECTOR_IMAGE="eagle-eye-collector:$GITHUB_SHA"
compose=(docker compose --env-file "$env_file" --file compose.collector.yaml --project-name "eagle-eye-collector-$EAGLE_EYE_DEPLOY_NATION")
"${compose[@]}" config --quiet
# Validate rendered configuration without printing secrets. Never source server .env as shell code.
"${compose[@]}" config --format json | python3 -c '
import json, os, sys
try:
    env = json.load(sys.stdin)["services"]["collector"]["environment"]
    nation = os.environ["EAGLE_EYE_DEPLOY_NATION"]
    # SPRING_APPLICATION_JSON takes precedence over environment placeholders in Spring.
    extra = json.loads(env.get("SPRING_APPLICATION_JSON") or "{}")
    collector = extra.get("eagle-eye", {}).get("collector", {})
    actual = extra.get("eagle-eye.collector.nation-id", collector.get("nation-id", collector.get("nationId", env.get("EAGLE_EYE_COLLECTOR_NATION_ID"))))
    topic = extra.get("eagle-eye.collector.topic", collector.get("topic", env.get("EAGLE_EYE_COLLECTOR_TOPIC")))
    if actual != nation or topic != "eagle-eye.raw-reports." + nation:
        raise ValueError()
except Exception:
    sys.exit("Collector country/topic configuration does not match deployment nation")
'
docker network inspect backbone > /dev/null
shopt -s nullglob
jars=(target/eagle-eye-collector-*.jar)
if (( ${#jars[@]} != 1 )); then
  printf 'Expected exactly one verified target/eagle-eye-collector-*.jar artifact.\n' >&2
  exit 1
fi
build_dir=$(mktemp -d "${TMPDIR:-/tmp}/eagle-eye-collector-image.XXXXXXXX")
trap 'rm -rf -- "$build_dir" "${env_dir:-}"' EXIT
cp -- "${jars[0]}" "$build_dir/eagle-eye-collector.jar"
docker build --file .github/docker/Dockerfile.runtime --tag "$EAGLE_EYE_COLLECTOR_IMAGE" "$build_dir"
"${compose[@]}" up --detach --no-build --pull never --no-deps \
  --wait --wait-timeout 60 collector

# Remove only unused commit-tagged images belonging to this application.
# Docker remains the final authority if container usage changes during cleanup.
if images=$(docker image ls --format '{{.Repository}}:{{.Tag}}' --filter 'reference=eagle-eye-collector:*'); then
  while IFS= read -r candidate; do
    [[ "$candidate" =~ ^eagle-eye-collector:[0-9a-f]{40}$ ]] || continue
    [[ "$candidate" == "$EAGLE_EYE_COLLECTOR_IMAGE" ]] && continue
    if containers=$(docker ps -a --quiet --filter "ancestor=$candidate"); then
      if [[ -z "$containers" ]]; then
        docker image rm "$candidate" || printf 'Could not remove unused image %s; leaving it in place.\n' "$candidate" >&2
      fi
    else
      printf 'Could not inspect containers for %s; leaving it in place.\n' "$candidate" >&2
    fi
  done <<< "$images"
else
  printf 'Could not list application images; skipping cleanup.\n' >&2
fi
