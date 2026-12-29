"""v0.36.0 S6: `oasis --project <relative path>` stays a refusal; it names the absolute path to use when the relative one
is an existing directory.

The entry point runs as a subprocess from a fresh system temp directory (git stops below it; HOME and XDG_CONFIG_HOME
are scratch), so nothing reads this repository's workspace, the user's configuration or a database. `doctor` runs
without a workspace file, so an accepted --project reaches its tool, whose usage line shows it ran.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'oasis'
REFUSAL = 'ERROR: --project requires an absolute existing project directory.\n'


class RelativeProjectTest(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix='oasis-entrypoint-')).resolve()
        self.addCleanup(shutil.rmtree, self.base, ignore_errors=True)
        (self.base / 'plain/sub dir').mkdir(parents=True)
        (self.base / 'plain/file').write_text('', encoding='utf-8')
        self.env = {**{key: value for key, value in os.environ.items() if not key.startswith(('GIT_', 'OASIS_'))},
                    'HOME': str(self.base), 'XDG_CONFIG_HOME': str(self.base / 'config'),
                    'GIT_CEILING_DIRECTORIES': str(self.base.parent), 'PYTHONDONTWRITEBYTECODE': '1'}

    def run_cli(self, *args):
        result = subprocess.run([sys.executable, '-B', str(CLI), *args], capture_output=True, text=True,
                                env=self.env, cwd=self.base / 'plain', timeout=60)
        return result.returncode, result.stdout, result.stderr

    def test_an_existing_relative_directory_is_refused_naming_the_absolute_path(self):
        plain = self.base / 'plain'
        for args, fix in (
                (('--project', '.', 'doctor'), f'oasis --project {plain} doctor'),
                (('--project', './', 'doctor', '--environment', '--quick'),
                 f'oasis --project {plain} doctor --environment --quick'),
                (('--project', 'sub dir', 'guard', 'check', 'a b'), f"oasis --project '{plain}/sub dir' guard check 'a b'"),
                (('--project', 'sub dir/..', 'doctor'), f'oasis --project {plain} doctor')):
            with self.subTest(args=args):
                self.assertEqual(self.run_cli(*args), (2, '', f'{REFUSAL}fix: {fix}\n'))

    def test_an_empty_missing_or_non_directory_relative_path_keeps_the_refusal_alone(self):
        for value in ('', 'absent', 'absent/..', 'file'):
            with self.subTest(value=value):
                self.assertEqual(self.run_cli('--project', value, 'doctor'), (2, '', REFUSAL))
        self.assertEqual(self.run_cli('--project', str(self.base / 'absent'), 'doctor'), (2, '', REFUSAL))

    def test_an_absolute_existing_directory_still_reaches_the_command(self):
        code, out, err = self.run_cli('--project', str(self.base / 'plain'), 'doctor', '--bogus')
        self.assertEqual((code, out, err), (2, '', f'Usage: {CLI} doctor [--environment [--quick|--full]]\n'))


if __name__ == '__main__':
    unittest.main()
