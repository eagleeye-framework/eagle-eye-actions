"""Verify the Gateway deploy contract without a Docker daemon."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "deploy/eagle-eye-gateway.sh"


class GatewayDeployTest(unittest.TestCase):
    def run_deploy(self, *, include_jar):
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
""")
            docker.chmod(0o755)
            env = dict(os.environ, PATH=str(root) + os.pathsep + os.environ["PATH"],
                       GITHUB_SHA="a" * 40, DOCKER_LOG=str(log))
            result = subprocess.run(["bash", str(SCRIPT)], cwd=root, env=env, text=True, capture_output=True)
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
