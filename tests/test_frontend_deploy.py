"""Frontend deployment boundaries using a recording Docker executable."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'deploy/eagle-eye-frontend.sh'


class FrontendDeploymentTest(unittest.TestCase):
    def run_deploy(self, *, include_dist=True, fail_command=''):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            if include_dist:
                (root / 'dist/assets').mkdir(parents=True)
                (root / 'dist/index.html').write_text('<html>verified frontend</html>')
                (root / 'dist/assets/app.js').write_text('verified-javascript')
            (root / 'nginx.conf').write_text('verified-nginx-config')
            log = root / 'docker.jsonl'
            docker = root / 'docker'
            docker.write_text('''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
context = Path(args[-1])
entry = {'args': args, 'image': os.environ['EAGLE_EYE_FRONTEND_IMAGE']}
if args[0] == 'build':
    entry['index'] = (context / 'dist/index.html').read_text()
    entry['asset'] = (context / 'dist/assets/app.js').read_text()
    entry['config'] = (context / 'nginx.conf').read_text()
with open(os.environ['DOCKER_LOG'], 'a') as output:
    print(json.dumps(entry), file=output)
if args[0] == os.environ.get('FAIL_COMMAND') or ('up' in args and os.environ.get('FAIL_COMMAND') == 'up'):
    sys.exit(9)
''')
            docker.chmod(0o755)
            env = dict(os.environ, PATH=str(root) + os.pathsep + os.environ['PATH'],
                       DOCKER_LOG=str(log), TMPDIR=str(root), GITHUB_SHA='a' * 40,
                       FAIL_COMMAND=fail_command)
            result = subprocess.run(['bash', str(SCRIPT)], cwd=root, env=env,
                                    capture_output=True, text=True)
            calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
            self.assertEqual([], list(root.glob('eagle-eye-frontend-image.*')))
            return result, calls

    def test_builds_verified_artifact_and_updates_only_frontend(self):
        result, calls = self.run_deploy()
        self.assertEqual(0, result.returncode, result.stderr)
        config, network, build, update = calls
        self.assertEqual(['config', '--quiet'], config['args'][-2:])
        self.assertEqual(['network', 'inspect', 'backbone'], network['args'])
        self.assertEqual('<html>verified frontend</html>', build['index'])
        self.assertEqual('verified-javascript', build['asset'])
        self.assertEqual('verified-nginx-config', build['config'])
        self.assertEqual('eagle-eye-frontend:' + 'a' * 40, build['image'])
        self.assertEqual(['compose', '--file', 'compose.eagle-eye-frontend.yaml',
                          '--project-name', 'eagle-eye-frontend', 'up', '--detach',
                          '--no-build', '--pull', 'never', '--no-deps', '--wait',
                          '--wait-timeout', '60', 'eagle-eye-frontend'], update['args'])

    def test_missing_artifact_prevents_docker_commands(self):
        result, calls = self.run_deploy(include_dist=False)
        self.assertNotEqual(0, result.returncode)
        self.assertEqual([], calls)

    def test_failures_stop_updates_and_clean_build_context(self):
        for command in ['compose', 'network', 'build', 'up']:
            with self.subTest(command=command):
                result, calls = self.run_deploy(fail_command=command)
                self.assertEqual(9, result.returncode)
                if command != 'up':
                    self.assertFalse(any('up' in call['args'] for call in calls))
