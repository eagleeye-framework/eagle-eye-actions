import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('release_version', ROOT / 'release/version.py')
VERSION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VERSION)


class ReleaseTests(unittest.TestCase):
    def test_patch_uses_highest_stable_ancestor(self):
        self.assertEqual('v1.10.1', VERSION.select_tag(
            'branch', 'main', ['v1.9.9', 'v1.10.0', 'v2.0.0-rc.1'], []))

    def test_rerun_reuses_current_commit_tag(self):
        self.assertEqual('v0.1.1', VERSION.select_tag(
            'branch', 'main', ['v0.1.0', 'v0.1.1'], ['v0.1.1']))

    def test_first_release_and_explicit_version(self):
        self.assertEqual('v0.1.0', VERSION.select_tag('branch', 'main', [], []))
        self.assertEqual('v2.0.0', VERSION.select_tag('tag', 'v2.0.0', [], []))
        for invalid in ['v2.0.0-rc.1', 'v01.0.0', 'latest']:
            with self.assertRaises(ValueError):
                VERSION.select_tag('tag', invalid, [], [])

    def publish(self, *, curated=False, archive=False, existing=False, files=1):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            artifact = root / 'artifact'
            artifact.mkdir()
            for index in range(files):
                (artifact / f'app-{index}.jar').write_text('verified artifact')
            notes = root / 'docs/releases'
            notes.mkdir(parents=True)
            if curated:
                (notes / 'v0.1.1.md').write_text('Reviewed notes')
            gh = root / 'gh'
            gh.write_text('''#!/usr/bin/env python3
import json, os, sys
if sys.argv[1:3] == ['release', 'view']:
    sys.exit(0 if os.environ['EXISTING'] == '1' else 1)
with open(os.environ['COMMAND_LOG'], 'w') as stream:
    json.dump(sys.argv[1:], stream)
''')
            gh.chmod(0o755)
            log = root / 'command.json'
            environment = dict(os.environ, PATH=f'{root}:{os.environ["PATH"]}',
                RELEASE_TAG='v0.1.1', RELEASE_TITLE='Eagle Eye',
                RELEASE_ASSET_DIR=str(artifact), RELEASE_ASSET_PATTERN='*.jar',
                RELEASE_NOTES_DIR=str(notes), GITHUB_SHA='abc123', GITHUB_REF_TYPE='branch',
                RELEASE_ARCHIVE='eagle-eye-frontend.tar.gz' if archive else '',
                COMMAND_LOG=str(log), EXISTING='1' if existing else '0')
            result = subprocess.run(['bash', str(ROOT / 'release/publish.sh')],
                env=environment, capture_output=True, text=True)
            command = json.loads(log.read_text()) if log.exists() else []
            return result, command

    def test_curated_notes_target_verified_commit(self):
        result, command = self.publish(curated=True)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn('--notes-file', command)
        self.assertIn('--target', command)
        self.assertIn('abc123', command)
        self.assertNotIn('--generate-notes', command)

    def test_generated_notes_and_frontend_archive(self):
        result, command = self.publish(archive=True, files=2)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn('--generate-notes', command)
        self.assertEqual('eagle-eye-frontend.tar.gz', Path(command[3]).name)

    def test_existing_release_is_preserved(self):
        result, command = self.publish(existing=True)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], command)

    def test_missing_or_ambiguous_jars_fail(self):
        for count in [0, 2]:
            result, command = self.publish(files=count)
            self.assertNotEqual(0, result.returncode)
            self.assertEqual([], command)
