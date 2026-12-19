# Eagle Eye Actions

Shared deployment and startup smoke-check composite actions for Eagle Eye and its
collector and gateway. Use `deploy` and `smoke` with `service: eagle-eye`, `collector`, `eagle-eye-gateway`, or `eagle-eye-frontend`, pinned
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

Frontend uses a verified Vite `dist/` artifact and the caller's `nginx.conf` and
`.github/docker/Dockerfile.runtime`. Smoke serves the build on loopback and stops
the owned process. Deployment updates only `eagle-eye-frontend` on `backbone`.
