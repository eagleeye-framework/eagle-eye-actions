#!/usr/bin/env bash
set -euo pipefail

if [[ ! "${GITHUB_SHA:-}" =~ ^[0-9a-f]{40}$ ]]; then
  echo 'A verified commit SHA is required' >&2
  exit 1
fi
jar=build/libs/eagle-eye-gateway.jar
[[ -s "$jar" ]] || { echo "Expected verified Gateway JAR at $jar" >&2; exit 1; }

export EAGLE_EYE_GATEWAY_IMAGE="eagle-eye-gateway:$GITHUB_SHA"
compose=(docker compose --file compose.eagle-eye-gateway.yaml --project-name eagle-eye-gateway)
"${compose[@]}" config --quiet
docker network inspect backbone >/dev/null

build_dir=$(mktemp -d "${TMPDIR:-/tmp}/eagle-eye-gateway-image.XXXXXXXX")
trap 'rm -rf -- "$build_dir"' EXIT
cp -- "$jar" "$build_dir/eagle-eye-gateway.jar"
docker build --file .github/docker/Dockerfile.runtime --tag "$EAGLE_EYE_GATEWAY_IMAGE" "$build_dir"
"${compose[@]}" up --detach --no-build --pull never --no-deps --wait --wait-timeout 60 eagle-eye-gateway
