#!/usr/bin/env bash
set -euo pipefail

[[ "$RELEASE_TAG" =~ ^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]] || {
  echo 'Expected a stable vMAJOR.MINOR.PATCH tag' >&2
  exit 1
}

# Preserve spaces in matching filenames.
mapfile -d '' -t assets < <(python3 - <<'PY'
import glob
import os
import sys

for path in glob.glob(os.path.join(os.environ['RELEASE_ASSET_DIR'], os.environ['RELEASE_ASSET_PATTERN'])):
    if os.path.isfile(path):
        sys.stdout.buffer.write(os.fsencode(path) + b'\0')
PY
)
if [[ -n "${RELEASE_ARCHIVE:-}" ]]; then
  [[ "$RELEASE_ARCHIVE" =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]*\.tar\.gz$ ]] || {
    echo 'Expected a .tar.gz archive filename without directories' >&2
    exit 1
  }
  if ! find "$RELEASE_ASSET_DIR" -type f -print -quit | grep -q .; then
    echo 'Cannot release an empty artifact directory' >&2
    exit 1
  fi
  archive_directory="${RELEASE_ASSET_DIR%/}-assets"
  mkdir -p "$archive_directory"
  archive_path="$archive_directory/$RELEASE_ARCHIVE"
  tar -czf "$archive_path" -C "$RELEASE_ASSET_DIR" .
  assets=("$archive_path")
elif [[ "${#assets[@]}" -ne 1 ]]; then
  echo 'Expected exactly one verified release asset' >&2
  exit 1
fi

notes=(--generate-notes)
notes_file="$RELEASE_NOTES_DIR/$RELEASE_TAG.md"
if [[ -s "$notes_file" ]]; then
  notes=(--notes-file "$notes_file")
fi
tag_options=(--target "$GITHUB_SHA")
if [[ "$GITHUB_REF_TYPE" == tag ]]; then
  tag_options=(--verify-tag)
fi
if gh release view "$RELEASE_TAG" > /dev/null 2>&1; then
  echo "Release $RELEASE_TAG already exists"
  exit 0
fi
gh release create "$RELEASE_TAG" "${assets[@]}" \
  "${tag_options[@]}" "${notes[@]}" --title "$RELEASE_TITLE $RELEASE_TAG"
