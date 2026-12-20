# Eagle Eye Actions

Shared deployment and startup smoke-check composite actions for Eagle Eye and its
collector and gateway. Use `deploy` and `smoke` with `service: eagle-eye`, `collector`, or `eagle-eye-gateway`, pinned
to an immutable commit SHA. The caller must grant contents: read.

Deploy runs the selected service's verified-JAR packaging, host environment read,
country validation, Compose update and scoped post-success image cleanup. It requires
the caller's checkout, downloaded verified artifact, Docker/Compose and its existing
nation/environment variables. It never logs or sources host secrets. Smoke checks
use the selected service's existing default-disabled startup criteria and stop the process.

Gateway uses the verified Gradle JAR at `build/libs/eagle-eye-gateway.jar`. Its
smoke check calls the health endpoint on loopback. The deploy action packages the
JAR with the caller's `.github/docker/Dockerfile.runtime` and updates the single
Gateway Compose service on `backbone`. Set `EAGLE_EYE_GATEWAY_ENV_FILE` to a
server environment file such as `/etc/eagle-eye-gateway/.env`. If the runner
cannot read that path, deployment reads it through the host Docker daemon into a
private temporary file and removes it on success or failure.

Run `python3 -m unittest discover -s tests -v` to test mocked deployment flows; the tests
never deploy or touch a real Docker daemon. Action code and tests change together.

## Shared releases

`release` publishes verified artifacts for Eagle Eye, Collector, Gateway and Frontend.
Callers keep their `main`/`v*` triggers, CI verification and repository-wide release
concurrency (`release-${{ github.repository }}`, `cancel-in-progress: false`). The
publish job requires `contents: write`, Ubuntu with Python, Git, tar and GitHub CLI,
and a checkout of `github.sha` with `fetch-depth: 0` and `persist-credentials: false`.
The action never builds application code or deploys services.

```yaml
- uses: eagleeye-framework/eagle-eye-actions/release@<immutable-commit-SHA>
  with:
    artifact-name: eagle-eye-${{ github.sha }}
    title: Eagle Eye
```

`artifact-name` must identify the verified artifact from the same workflow run.
`asset-pattern` defaults to `*.jar` and must match exactly one file. For Frontend,
set `archive-name: eagle-eye-frontend.tar.gz` to package the downloaded static
artifact directory; empty directories fail. The `tag` output exposes the version.

A main commit advances the highest stable ancestor tag by one patch, starting at
`v0.1.0`. Reruns reuse stable tags already on that commit. Explicit stable
`vMAJOR.MINOR.PATCH` tag pushes select that version; prereleases are rejected.
Existing releases are preserved. Callers must serialize all publication paths in
the same repository-wide concurrency group to prevent version races.

Nonempty `docs/releases/<tag>.md` supplies reviewed release notes. Otherwise GitHub
generates notes from merged PRs using the caller's `.github/release.yml`, when
present. Override `notes-directory` if needed. Project-specific notes and changelog
categories stay with their owning repository. Publishing tags with the workflow
GITHUB_TOKEN does not recursively trigger another release workflow.
