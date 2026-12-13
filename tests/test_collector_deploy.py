"""Deployment orchestration checks; no Docker daemon or server secrets required."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'deploy/collector.sh'


class DeploymentTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = self.root / 'server settings' / 'pl.env'
        self.config.parent.mkdir()
        self.config.write_text('UNRELATED_SECRET=private-value\n')
        (self.root / 'target').mkdir()
        (self.root / 'target/eagle-eye-collector-0.1.0.jar').write_bytes(b'verified-jar')
        self.log = self.root / 'docker.jsonl'
        docker = self.root / 'docker'
        docker.write_text('''#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ['DOCKER_LOG'], 'a') as out:
    out.write(json.dumps({'args': args, 'image': os.environ.get('EAGLE_EYE_COLLECTOR_IMAGE'), 'jar': open(os.path.join(args[-1], 'eagle-eye-collector.jar')).read() if args[0] == 'build' else None}) + '\\n')
if 'up' in args and os.environ.get('FAIL_UP'):
    sys.exit(9)
if args[0] == os.environ.get('FAIL_COMMAND'):
    sys.exit(9)
if '--format' in args and 'json' in args:
    print(json.dumps({'services': {'collector': {'environment': {
        'EAGLE_EYE_COLLECTOR_NATION_ID': os.environ.get('CONFIG_NATION', os.environ.get('EAGLE_EYE_DEPLOY_NATION', 'pl')),
        'EAGLE_EYE_COLLECTOR_TOPIC': os.environ.get('CONFIG_TOPIC', 'eagle-eye.raw-reports.' + os.environ.get('EAGLE_EYE_DEPLOY_NATION', 'pl')),
        'SPRING_APPLICATION_JSON': os.environ.get('CONFIG_JSON', '')}}}}))
if args[:2] == ['image', 'ls']:
    print('eagle-eye-collector:' + 'b' * 40)
    print('eagle-eye-collector:' + 'c' * 40)
    print('eagle-eye-collector:' + 'a' * 40)
    print('eagle-eye-collector:manual')
    print('unrelated:' + 'd' * 40)
if args[:2] == ['ps', '-a'] and args[-1].endswith('c' * 40):
    print('other-country-container')
if args[0] == 'run':
    print('UNRELATED_SECRET=private-value')
''')
        docker.chmod(0o755)
        self.env = dict(os.environ, PATH=str(self.root) + ':' + os.environ['PATH'],
                        DOCKER_LOG=str(self.log), GITHUB_SHA='a' * 40,
                        EAGLE_EYE_COLLECTOR_ENV_DIR=str(self.config.parent), EAGLE_EYE_DEPLOY_NATION='pl', TMPDIR=str(self.root))

    def run_deploy(self, **changes):
        result = subprocess.run(['bash', str(SCRIPT)], env=self.env | changes,
                                capture_output=True, text=True, cwd=self.root)
        self.assertNotIn('private-value', result.stdout + result.stderr)
        calls = [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []
        return result, calls

    def test_readable_file_updates_only_country_collector_with_commit_image(self):
        result, calls = self.run_deploy()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(any(c['args'][0] == 'run' for c in calls))
        up = next(c for c in calls if 'up' in c['args'])
        self.assertEqual(up['args'], ['compose', '--env-file', str(self.config),
                         '--file', 'compose.collector.yaml', '--project-name', 'eagle-eye-collector-pl', 'up', '--detach',
                         '--no-build', '--pull', 'never', '--no-deps', '--wait',
                         '--wait-timeout', '60', 'collector'])
        self.assertEqual(up['image'], 'eagle-eye-collector:' + 'a' * 40)
        build = next(c for c in calls if c['args'][0] == 'build')
        self.assertEqual(build['jar'], 'verified-jar')
        self.assertFalse(Path(build['args'][-1]).exists())
        self.assertFalse(any('down' in c['args'] for c in calls))
        self.assertFalse(any('compose.yaml' in c['args'] for c in calls))

    def test_host_file_can_be_read_without_runner_mount(self):
        host_path = '/etc/eagle-eye-collector/not-mounted-in-test/pl.env'
        result, calls = self.run_deploy(EAGLE_EYE_COLLECTOR_ENV_DIR=str(Path(host_path).parent))
        self.assertEqual(result.returncode, 0, result.stderr)
        reader = next(c['args'] for c in calls if c['args'][0] == 'run')
        self.assertIn('type=bind,src=' + host_path + ',dst=/run/collector.env,readonly', reader)
        self.assertIn('--rm', reader)
        self.assertIn('--read-only', reader)
        self.assertIn('--log-driver', reader)
        self.assertEqual(reader[reader.index('--log-driver') + 1], 'none')
        self.assertEqual(reader[reader.index('--network') + 1], 'none')
        compose = next(c['args'] for c in calls if c['args'][0] == 'compose')
        temporary_env = Path(compose[compose.index('--env-file') + 1])
        self.assertFalse(temporary_env.exists(), 'temporary secrets must be removed')

    def test_failed_host_read_prevents_build_and_deployment(self):
        result, calls = self.run_deploy(EAGLE_EYE_COLLECTOR_ENV_DIR='/etc/eagle-eye-collector/not-mounted-in-test', FAIL_COMMAND='run')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any(c['args'][0] == 'build' or 'up' in c['args'] for c in calls))
        self.assertEqual(list(self.root.glob('eagle-eye-collector-deploy.*')), [])

    def test_cleanup_removes_only_unused_prior_commit_after_success(self):
        result, calls = self.run_deploy()
        self.assertEqual(result.returncode, 0, result.stderr)
        removal = [c['args'] for c in calls if c['args'][:2] == ['image', 'rm']]
        self.assertEqual(removal, [['image', 'rm', 'eagle-eye-collector:' + 'b' * 40]])
        self.assertGreater(next(i for i, c in enumerate(calls) if c['args'][:2] == ['image', 'rm']),
                           next(i for i, c in enumerate(calls) if 'up' in c['args']))

    def test_failed_deployment_never_cleans_images(self):
        result, calls = self.run_deploy(FAIL_UP='1')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any(c['args'][:2] == ['image', 'rm'] for c in calls))

    def test_failed_build_prevents_replacing_service(self):
        result, calls = self.run_deploy(FAIL_COMMAND='build')
        self.assertEqual(result.returncode, 9)
        self.assertFalse(any('up' in c['args'] for c in calls))

    def test_invalid_compose_prevents_build(self):
        result, calls = self.run_deploy(FAIL_COMMAND='compose')
        self.assertEqual(result.returncode, 9)
        self.assertFalse(any(c['args'][0] == 'build' for c in calls))

    def test_missing_verified_jar_prevents_build(self):
        (self.root / 'target/eagle-eye-collector-0.1.0.jar').unlink()
        result, calls = self.run_deploy()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any(c['args'][0] == 'build' or 'up' in c['args'] for c in calls))

    def test_missing_backbone_prevents_build(self):
        result, calls = self.run_deploy(FAIL_COMMAND='network')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any(c['args'][0] == 'build' or 'up' in c['args'] for c in calls))


    def test_country_mismatch_prevents_build_or_service_update(self):
        for changes in ({'CONFIG_NATION': 'it'}, {'CONFIG_TOPIC': 'eagle-eye.raw-reports.it'},
                        {'CONFIG_JSON': '{"eagle-eye":{"collector":{"nation-id":"it"}}}'}):
            with self.subTest(changes=changes):
                self.log.unlink(missing_ok=True)
                result, calls = self.run_deploy(**changes)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(any(c['args'][0] == 'build' or 'up' in c['args'] for c in calls))

    def test_italy_uses_an_independent_project(self):
        (self.config.parent / 'it.env').write_text('UNRELATED_SECRET=private-value\n')
        result, calls = self.run_deploy(EAGLE_EYE_DEPLOY_NATION='it')
        self.assertEqual(result.returncode, 0, result.stderr)
        up = next(c['args'] for c in calls if 'up' in c['args'])
        self.assertEqual(up[up.index('--project-name') + 1], 'eagle-eye-collector-it')

if __name__ == '__main__':
    unittest.main()
