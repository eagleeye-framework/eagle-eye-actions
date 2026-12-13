#!/usr/bin/env bash
set -euo pipefail

: "${GITHUB_SHA:?A verified commit SHA is required}"
: "${EAGLE_EYE_DEPLOY_NATION:?Select pl or it}"
case "$EAGLE_EYE_DEPLOY_NATION" in pl|it) ;; *) echo 'Unsupported deployment nation' >&2; exit 1 ;; esac
env_file="${EAGLE_EYE_ENV_DIR:-/etc/eagle-eye}/${EAGLE_EYE_DEPLOY_NATION}.env"
if [[ ! -r "$env_file" ]]; then
  # A socket-mounted runner can access the daemon while lacking host file mounts.
  # Read the host file into a private, short-lived directory; never print it.
  umask 077
  env_dir=$(mktemp -d "${TMPDIR:-/tmp}/eagle-eye-deploy.XXXXXXXX")
  trap 'rm -rf -- "$env_dir"' EXIT
  host_env_file="$env_file"
  env_file="$env_dir/eagle-eye.env"
  reader_image='eclipse-temurin:27.0.1.1_4-jre-resolute'
  if ! docker run --rm --network none --read-only --log-driver none --user 0:0 \
    --mount "type=bind,src=$host_env_file,dst=/run/eagle-eye.env,readonly" \
    --entrypoint /bin/cat "$reader_image" /run/eagle-eye.env > "$env_file"; then
    printf 'Cannot read server env file through Docker: %s. Check that it exists on the Docker host.\n' "$host_env_file" >&2
    exit 1
  fi
fi

# Shell values override Compose interpolation from the shared env file.
export EAGLE_EYE_IMAGE="eagle-eye:$GITHUB_SHA"
compose=(docker compose --env-file "$env_file" --file compose.eagle-eye.yaml --project-name "eagle-eye-$EAGLE_EYE_DEPLOY_NATION")
"${compose[@]}" config --quiet
"${compose[@]}" config --format json | python3 -c '
import json, os, sys
try:
    env = json.load(sys.stdin)["services"]["eagle-eye"]["environment"]
    nation = os.environ["EAGLE_EYE_DEPLOY_NATION"]
    if (env.get("EAGLE_EYE_KAFKA_TOPICS") != "eagle-eye.raw-reports." + nation
            or env.get("EAGLE_EYE_MONGO_COLLECTION") != "feed_history_" + nation):
        raise ValueError()
except Exception:
    sys.exit("Kafka topic and Mongo collection must match deployment nation")
'
docker network inspect backbone > /dev/null
shopt -s nullglob
jars=(target/eagle-eye-*.jar)
if (( ${#jars[@]} != 1 )); then
  printf 'Expected exactly one verified target/eagle-eye-*.jar artifact.\n' >&2
  exit 1
fi
build_dir=$(mktemp -d "${TMPDIR:-/tmp}/eagle-eye-image.XXXXXXXX")
trap 'rm -rf -- "$build_dir" "${env_dir:-}"' EXIT
cp -- "${jars[0]}" "$build_dir/eagle-eye.jar"
docker build --file .github/docker/Dockerfile.runtime --tag "$EAGLE_EYE_IMAGE" "$build_dir"
"${compose[@]}" up --detach --no-build --pull never --no-deps \
  --wait --wait-timeout 60 eagle-eye

# Remove only unused commit-tagged images belonging to this application.
# Docker remains the final authority if container usage changes during cleanup.
if images=$(docker image ls --format '{{.Repository}}:{{.Tag}}' --filter 'reference=eagle-eye:*'); then
  while IFS= read -r candidate; do
    [[ "$candidate" =~ ^eagle-eye:[0-9a-f]{40}$ ]] || continue
    [[ "$candidate" == "$EAGLE_EYE_IMAGE" ]] && continue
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
