#!/usr/bin/env bash
set -euo pipefail

if [[ ! "${GITHUB_SHA:-}" =~ ^[0-9a-f]{40}$ ]]; then
  echo 'A verified commit SHA is required' >&2
  exit 1
fi
jar=build/libs/eagle-eye-gateway.jar
[[ -s "$jar" ]] || { echo "Expected verified Gateway JAR at $jar" >&2; exit 1; }

export EAGLE_EYE_GATEWAY_IMAGE="eagle-eye-gateway:$GITHUB_SHA"
trap 'rm -rf -- "${build_dir:-}" "${env_dir:-}"' EXIT
compose=(docker compose)
env_file="${EAGLE_EYE_GATEWAY_ENV_FILE:-}"
if [[ -n "$env_file" ]]; then
  if [[ ! -r "$env_file" ]]; then
    # The Docker daemon can read host files absent from a containerized runner.
    umask 077
    env_dir=$(mktemp -d "${TMPDIR:-/tmp}/eagle-eye-gateway-env.XXXXXXXX")
    host_env_file="$env_file"
    env_file="$env_dir/gateway.env"
    reader_image='eclipse-temurin:27.0.1.1_4-jre-resolute'
    if ! docker run --rm --network none --read-only --log-driver none --user 0:0 \
      --mount "type=bind,src=$host_env_file,dst=/run/gateway.env,readonly" \
      --entrypoint /bin/cat "$reader_image" /run/gateway.env > "$env_file"; then
      printf 'Cannot read Gateway env file through Docker: %s. Check that it exists on the Docker host.\n' "$host_env_file" >&2
      exit 1
    fi
  fi
  compose+=(--env-file "$env_file")
fi
compose+=(--file compose.eagle-eye-gateway.yaml --project-name eagle-eye-gateway)
"${compose[@]}" config --quiet
docker network inspect backbone >/dev/null

build_dir=$(mktemp -d "${TMPDIR:-/tmp}/eagle-eye-gateway-image.XXXXXXXX")
cp -- "$jar" "$build_dir/eagle-eye-gateway.jar"
docker build --file .github/docker/Dockerfile.runtime --tag "$EAGLE_EYE_GATEWAY_IMAGE" "$build_dir"
"${compose[@]}" up --detach --no-build --pull never --no-deps --wait --wait-timeout 60 eagle-eye-gateway
