# Eagle Eye Actions

Shared deployment and startup smoke-check composite actions for Eagle Eye and its
collector. Use `deploy` and `smoke` with `service: eagle-eye` or `collector`, pinned
to an immutable commit SHA. Organization access to this private repository must
be enabled in its Actions settings. The caller must grant contents: read.

Deploy runs the selected service's verified-JAR packaging, host environment read,
country validation, Compose update and scoped post-success image cleanup. It requires
the caller's checkout, downloaded verified artifact, Docker/Compose and its existing
nation/environment variables. It never logs or sources host secrets. Smoke checks
use the selected service's existing default-disabled startup criteria and stop the process.

Run `python3 -m unittest discover -s tests -v` to test mocked deployment flows; the tests
never deploy or touch a real Docker daemon. Action code and tests change together.
