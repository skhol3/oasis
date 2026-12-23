"""The machine file `$XDG_CONFIG_HOME/oasis/config.toml` (else `~/.config/oasis/config.toml`) of earlier releases: only
the conversion of a workspace_version 1 or 2 file reads it (v0.22.0 L3, T8), copying its per-series Odoo source into
each section the file does not set (tests/test_setup_convert.py has the whole conversion). Every other reader refuses
a version 1 or 2 file (tests/test_workspace_v2.py), and a version 3 file never reads it (tests/test_workspace_v3.py).

Every machine file, home and project lives in a fresh system temp directory: XDG_CONFIG_HOME, XDG_DATA_HOME and HOME
point there, so the real ~/.config is never read. git is kept out with a ceiling at the scratch directory.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

# Machine and workspace files must not be group-writable (trust rule); keep results independent of the umask.
os.umask(0o022)

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'oasis'
# A version 1 workspace that does not repeat the source paths: the machine file gave them.
WORKSPACE = '''workspace_version = 1
odoo_version = '19.0'

[tooling]
environment = 'environments/acme'
config = 'config/odoo.conf'
env_file = 'config/.env'
compose = 'config/compose.yml'
requirements = 'config/requirements'
addons_paths = ['.']
db_service = 'db'
dev_prefix = 'acme_dev_'
test_prefix = 'acme_test_'
'''


class MachineFileConversionTests(unittest.TestCase):
    def setUp(self):
        self.scratch = Path(tempfile.mkdtemp(prefix='oasis-machine-')).resolve()
        self.addCleanup(shutil.rmtree, self.scratch, ignore_errors=True)
        self.config_home = self.scratch / 'xdg'
        self.machine = self.config_home / 'oasis' / 'config.toml'
        self.home = self.scratch / 'home'
        self.home.mkdir()
        self.project = self.scratch / 'acme'
        self.project.mkdir()
        self.workspace = self.project / 'oasis-workspace.toml'
        self.workspace.write_text(WORKSPACE)
        self.env = {key: value for key, value in os.environ.items() if not key.startswith(('GIT_', 'OASIS_'))}
        self.env.update({'GIT_CEILING_DIRECTORIES': str(self.scratch), 'PYTHONDONTWRITEBYTECODE': '1',
                         'XDG_CONFIG_HOME': str(self.config_home), 'HOME': str(self.home),
                         'XDG_DATA_HOME': str(self.scratch / 'share')})

    def write_machine(self, text, path=None):
        path = path or self.machine
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def plan(self, env=None):
        return subprocess.run([sys.executable, '-B', str(CLI), '--project', str(self.project), 'setup', '--plan'],
                              capture_output=True, text=True, env=env or self.env, stdin=subprocess.DEVNULL)

    def assert_planned(self, *lines, env=None):
        result = self.plan(env)
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        for line in lines:
            self.assertIn(line + '\n', result.stdout)
        return result.stdout

    def assert_refused(self, message, env=None):
        result = self.plan(env)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', f'ERROR: {message}\n'))

    def test_the_conversion_copies_the_series_source_relative_to_the_machine_file_or_absolute(self):
        community = self.scratch / 'odoo' / '19.0' / 'source' / 'odoo'
        enterprise = self.scratch / 'shared' / 'enterprise'
        self.write_machine("[series.\"19.0\"]\ncommunity = '../../odoo/19.0/source/odoo'\n"
                           f"enterprise = '{enterprise}'\nenvironments = 'environments'\n")
        self.assert_planned(f"  community = '{community}'", f"  enterprise = '{enterprise}'",
                            f'series."19.0".community: {community} (from the machine file {self.machine})',
                            f'series."19.0".enterprise: {enterprise} (from the machine file {self.machine})')

    def test_a_workspace_value_wins_over_the_machine_file(self):
        self.write_machine("[series.\"19.0\"]\ncommunity = '/machine/odoo'\nenterprise = '/machine/enterprise'\n")
        self.workspace.write_text(WORKSPACE.replace('[tooling]\n', "[tooling]\ncommunity = '/mine/odoo'\n"))
        stdout = self.assert_planned("  community = '/mine/odoo'", "  enterprise = '/machine/enterprise'")
        self.assertNotIn('series."19.0".community:', stdout)
        # enterprise = false: no Enterprise for this project, whatever the machine file says.
        self.workspace.write_text(WORKSPACE.replace('[tooling]\n', "[tooling]\ncommunity = '/mine/odoo'\n"
                                                    'enterprise = false\n'))
        stdout = self.assert_planned("  enterprise = false")
        self.assertNotIn('/machine/enterprise', stdout)

    def test_without_any_source_the_conversion_names_the_machine_file_and_the_series_key(self):
        self.assert_refused(f'No Odoo source for 19.0: create the machine file {self.machine} with community '
                            f'under [series."19.0"], or set [tooling].community in {self.workspace}.')
        for text in ("[series.\"19.0\"]\nenterprise = '/machine/enterprise'\n", ''):
            with self.subTest(text=text):
                self.write_machine(text)
                self.assert_refused(f'No Odoo source for 19.0: set community under [series."19.0"] in the machine '
                                    f'file {self.machine}, or [tooling].community in {self.workspace}.')

    def test_without_an_absolute_xdg_config_home_the_file_is_under_the_home_config(self):
        fallback = self.home / '.config' / 'oasis' / 'config.toml'
        self.write_machine("[series.\"19.0\"]\ncommunity = '/home-config/odoo'\n", fallback)
        for xdg in (None, '', 'relative/xdg'):
            with self.subTest(xdg=xdg):
                env = {key: value for key, value in self.env.items() if key != 'XDG_CONFIG_HOME'}
                if xdg is not None:
                    env['XDG_CONFIG_HOME'] = xdg
                self.assert_planned("  community = '/home-config/odoo'", env=env)
        self.write_machine("[series.\"19.0\"]\ncommunity = '/xdg-config/odoo'\n")
        self.assert_planned("  community = '/xdg-config/odoo'")

    def test_invalid_toml_and_unknown_keys_are_refused_naming_the_file(self):
        file = self.machine
        for text, message in (
                ('[series\n', f'Invalid TOML in {file}.'),
                ("community = '/x'\n", f'Unknown key community in {file}; the machine file holds only '
                                       '[series."<version>"] tables.'),
                ('series = 1\n', f'Invalid [series] in {file}.'),
                ("[series.\"18.0\"]\ncommunity = '/x'\n", f'Unknown series "18.0" in {file}; supported: {oasis_test_env.SUPPORTED_TEXT}.'),
                ("[series]\n\"19.0\" = '/x'\n", f'Invalid [series."19.0"] in {file}.'),
                ("[series.\"19.0\"]\npython = '3.12'\n",
                 f'Unknown key series."19.0".python in {file}; use community, enterprise or environments.'),
                ("[series.\"19.0\"]\ncommunity = ''\n", f'Invalid machine path series."19.0".community in {file}.'),
                ("[series.\"19.0\"]\nenterprise = 7\n", f'Invalid machine path series."19.0".enterprise in {file}.')):
            with self.subTest(text=text):
                self.write_machine(text)
                self.assert_refused(message)

    # Ownership by another user cannot be created without root, so only the mode bits are
    # exercised here; the owner rule shares the workspace file's check.
    def test_a_group_or_other_writable_machine_file_or_directory_is_refused(self):
        self.write_machine("[series.\"19.0\"]\ncommunity = '/machine/odoo'\n")
        for target in (self.machine, self.machine.parent):
            for bit, name in ((stat.S_IWGRP, 'g+w'), (stat.S_IWOTH, 'o+w')):
                with self.subTest(target=str(target), bit=name):
                    mode = stat.S_IMODE(target.stat().st_mode)
                    target.chmod(mode | bit)
                    try:
                        self.assert_refused(f'Refusing untrusted machine file {self.machine}: '
                                            f'{target} is writable by group or others.')
                    finally:
                        target.chmod(mode)
        self.assert_planned("  community = '/machine/odoo'")


if __name__ == '__main__':
    unittest.main()
