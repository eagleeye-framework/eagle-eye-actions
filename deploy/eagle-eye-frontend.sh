#!/usr/bin/env bash
set -euo pipefail

if [[ ! "${GITHUB_SHA:-}" =~ ^[0-9a-f]{40}$ ]]; then
  echo 'A verified commit SHA is required' >&2
  exit 1
fi
[[ -s dist/index.html ]] || { echo 'Expected verified frontend dist/index.html' >&2; exit 1; }
export EAGLE_EYE_FRONTEND_IMAGE="eagle-eye-frontend:$GITHUB_SHA"
compose=(docker compose --file compose.eagle-eye-frontend.yaml --project-name eagle-eye-frontend)
"${compose[@]}" config --quiet
docker network inspect backbone > /dev/null
build_dir=$(mktemp -d "${TMPDIR:-/tmp}/eagle-eye-frontend-image.XXXXXXXX")
trap 'rm -rf -- "$build_dir"' EXIT
cp -a -- dist "$build_dir/dist"
cp -- nginx.conf "$build_dir/nginx.conf"
docker build --file .github/docker/Dockerfile.runtime --tag "$EAGLE_EYE_FRONTEND_IMAGE" "$build_dir"
"${compose[@]}" up --detach --no-build --pull never --no-deps --wait --wait-timeout 60 eagle-eye-frontend
