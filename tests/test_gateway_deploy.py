"""Verify the Gateway deploy contract without a Docker daemon."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "deploy/eagle-eye-gateway.sh"


class GatewayDeployTest(unittest.TestCase):
    def run_deploy(self, *, include_jar, server_env=None, fail_command=None):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            if include_jar:
                jar = root / "build/libs/eagle-eye-gateway.jar"
                jar.parent.mkdir(parents=True)
                jar.write_text("verified gateway jar")
            docker = root / "docker"
            log = root / "docker.jsonl"
            docker.write_text("""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
jar = (Path(args[-1]) / "eagle-eye-gateway.jar").read_text() if args[0] == "build" else None
with open(os.environ["DOCKER_LOG"], "a") as out:
    print(json.dumps([args, os.environ["EAGLE_EYE_GATEWAY_IMAGE"], jar]), file=out)
if args[0] == os.environ.get("FAIL_COMMAND") or ("up" in args and os.environ.get("FAIL_COMMAND") == "up"):
    sys.exit(9)
if args[0] == "run":
    print("TEST_SECRET=private-value")
if args[0] == "compose" and "--env-file" in args:
    env_file = Path(args[args.index("--env-file") + 1])
    assert env_file.read_text() == "TEST_SECRET=private-value\\n"
    assert env_file.stat().st_mode & 0o077 == 0
""")
            docker.chmod(0o755)
            env = dict(os.environ, PATH=str(root) + os.pathsep + os.environ["PATH"],
                       GITHUB_SHA="a" * 40, DOCKER_LOG=str(log), TMPDIR=str(root))
            env.pop("EAGLE_EYE_GATEWAY_ENV_FILE", None)
            if server_env == "readable":
                env_path = root / "server settings.env"
                env_path.write_text("TEST_SECRET=private-value\n")
                env_path.chmod(0o600)
                env["EAGLE_EYE_GATEWAY_ENV_FILE"] = str(env_path)
            elif server_env == "host":
                env["EAGLE_EYE_GATEWAY_ENV_FILE"] = "/etc/eagle-eye-gateway/.env"
            if fail_command:
                env["FAIL_COMMAND"] = fail_command
            result = subprocess.run(["bash", str(SCRIPT)], cwd=root, env=env, text=True, capture_output=True)
            self.assertNotIn("private-value", result.stdout + result.stderr)
            self.assertEqual([], list(root.glob("eagle-eye-gateway-env.*")))
            self.assertEqual([], list(root.glob("eagle-eye-gateway-image.*")))
            calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
            return result, calls

    def test_builds_the_verified_jar_and_updates_only_gateway(self):
        result, calls = self.run_deploy(include_jar=True)
        self.assertEqual(0, result.returncode, result.stderr)
        config, network, build, deploy = calls
        self.assertEqual(["network", "inspect", "backbone"], network[0])
        self.assertEqual(["config", "--quiet"], config[0][-2:])
        self.assertEqual("eagle-eye-gateway:" + "a" * 40, build[1])
        self.assertEqual("verified gateway jar", build[2])
        self.assertFalse(Path(build[0][-1]).exists())
        self.assertEqual(
            ["compose", "--file", "compose.eagle-eye-gateway.yaml", "--project-name", "eagle-eye-gateway",
             "up", "--detach", "--no-build", "--pull", "never", "--no-deps",
             "--wait", "--wait-timeout", "60", "eagle-eye-gateway"],
            deploy[0],
        )

    def test_missing_jar_stops_before_contacting_docker(self):
        result, calls = self.run_deploy(include_jar=False)
        self.assertNotEqual(0, result.returncode)
        self.assertIn("Expected verified Gateway JAR", result.stderr)
        self.assertEqual([], calls)

    def test_readable_server_file_is_used_directly(self):
        result, calls = self.run_deploy(include_jar=True, server_env="readable")
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertFalse(any(call[0][0] == "run" for call in calls))
        self.assertTrue(all("--env-file" in call[0] for call in calls if call[0][0] == "compose"))

    def test_host_file_is_copied_privately_for_containerized_runner(self):
        result, calls = self.run_deploy(include_jar=True, server_env="host")
        self.assertEqual(0, result.returncode, result.stderr)
        reader = next(call[0] for call in calls if call[0][0] == "run")
        self.assertIn("type=bind,src=/etc/eagle-eye-gateway/.env,dst=/run/gateway.env,readonly", reader)
        for flag, value in [("--network", "none"), ("--log-driver", "none"), ("--user", "0:0")]:
            self.assertEqual(value, reader[reader.index(flag) + 1])
        self.assertIn("--read-only", reader)
        for call in calls:
            if call[0][0] == "compose":
                self.assertIn("--env-file", call[0])
                self.assertFalse(Path(call[0][call[0].index("--env-file") + 1]).exists())

    def test_failed_host_read_prevents_build_and_deployment(self):
        result, calls = self.run_deploy(include_jar=True, server_env="host", fail_command="run")
        self.assertNotEqual(0, result.returncode)
        self.assertFalse(any(call[0][0] == "build" or "up" in call[0] for call in calls))

    def test_failed_build_cleans_temporary_environment(self):
        result, calls = self.run_deploy(include_jar=True, server_env="host", fail_command="build")
        self.assertEqual(9, result.returncode)
        self.assertFalse(any("up" in call[0] for call in calls))

    def test_failed_update_cleans_temporary_environment(self):
        result, _ = self.run_deploy(include_jar=True, server_env="host", fail_command="up")
        self.assertEqual(9, result.returncode)
