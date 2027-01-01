import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / 'install.sh'
REPO_ONLY = {'AGENTS.md', '.gitignore', 'install.sh'}
# v0.21.0 S1/S8: the plans (odd/) and the test suites stay in the repository; nothing installed reads them.
# v0.25.0 S4: nor the CI workflow (.github/). v0.38.0 S8: nor the designs, nor the sources of `oasis tui`.
REPO_ONLY_DIRS = ('odd/', 'tests/', 'pi/tests/', '.github/', 'design/', 'tui/')
# A fake `go build -o <program> .`: the program holds the source it was built from; go.log tells how it ran.
GO_BUILDS = '''echo "noise on stdout"; echo "noise on stderr" >&2
{ pwd; echo "$CGO_ENABLED $GOTOOLCHAIN"; echo "$1 $2 $4"; } > "$(dirname "$0")/go.log"
{ echo '#!/bin/sh'; cat main.go; } > "$3"; chmod 755 "$3"
'''


def fake_go(scratch, body=GO_BUILDS):
    """A PATH whose `go` is this shell script: no install test runs the real one (it is slow and writes ~/go)."""
    directory = scratch / 'go-bin'
    directory.mkdir(exist_ok=True)
    (directory / 'go').write_text('#!/bin/sh\n' + body)
    (directory / 'go').chmod(0o755)
    return f'{directory}{os.pathsep}{os.environ["PATH"]}'


def committed_files():
    output = subprocess.run(['git', '-C', str(ROOT), 'ls-tree', '-r', '--name-only', 'HEAD'], check=True,
                            capture_output=True, text=True).stdout
    return {line for line in output.splitlines() if line}


def head_version():
    package = subprocess.run(['git', '-C', str(ROOT), 'show', 'HEAD:package.json'],
                             capture_output=True, text=True, check=True).stdout
    return json.loads(package)['version']


def head_commit():
    return subprocess.run(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], check=True,
                          capture_output=True, text=True).stdout.strip()


@unittest.skipUnless((ROOT / '.git').exists() and INSTALL.is_file(),
                     'install.sh runs only from the source repository')
class InstallTest(unittest.TestCase):

    def setUp(self):
        self.scratch = Path(tempfile.mkdtemp(prefix='oasis-install-'))
        self.target = self.scratch / 'skills' / 'oasis'
        self.target.parent.mkdir()
        self.state = self.scratch / 'state'
        self.env = dict(os.environ, OASIS_STATE_DIR=str(self.state), PATH=fake_go(self.scratch))

    def tearDown(self):
        subprocess.run(['rm', '-rf', str(self.scratch)], check=True)

    def run_install(self, *args):
        return subprocess.run(['bash', str(INSTALL), *args], capture_output=True, text=True,
                              env=self.env, cwd=self.scratch)

    def installed_files(self):
        return {str(path.relative_to(self.target)) for path in self.target.rglob('*')
                if path.is_file()}

    def test_installs_committed_bundle_without_repo_only_files(self):
        result = self.run_install('--target', str(self.target))
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = {path for path in committed_files()
                    if path not in REPO_ONLY and not path.startswith(REPO_ONLY_DIRS)} | {'tui/oasis-tui'}
        # v0.33.0 S2: the odoo-* skills install beside the bundle, not inside it.
        skills = sorted({path.split('/')[0] for path in expected if path.startswith('odoo-')})
        bundle = {path for path in expected if not path.startswith('odoo-')}
        self.assertEqual(self.installed_files() - {'.oasis-install.json'}, bundle)
        beside = {f'{name}/{path.relative_to(self.target.parent / name)}' for name in skills
                  for path in (self.target.parent / name).rglob('*') if path.is_file()}
        self.assertEqual(beside, expected - bundle)
        for name in set(REPO_ONLY_DIRS) - {'tui/'}:
            self.assertFalse((self.target / name).exists(), name)
        self.assertTrue(os.access(self.target / 'oasis', os.X_OK))
        self.assertTrue(os.access(self.target / 'tools' / 'test-module', os.X_OK))
        record = json.loads((self.target / '.oasis-install.json').read_text())
        self.assertEqual(record['commit'], head_commit())
        version = head_version()
        self.assertEqual(record['version'], version)
        self.assertEqual(record['skills'], skills)
        self.assertEqual(result.stdout, f'oasis {version} ({head_commit()[:12]}) installed in {self.target}\n'
                                        f'skills installed in {self.target.parent}: {" ".join(skills)}\n')

    def test_replaces_previous_install_and_keeps_backup_outside_target(self):
        self.target.mkdir()
        (self.target / 'stale.txt').write_text('old')
        result = self.run_install('--target', str(self.target))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.target / 'stale.txt').exists())
        backups = list((self.state / 'backups').iterdir())
        self.assertEqual(len(backups), 1)
        self.assertEqual((backups[0] / 'stale.txt').read_text(), 'old')
        self.assertNotIn(self.target, backups[0].parents)
        self.assertEqual(sorted(p.name for p in self.target.parent.iterdir() if not p.name.startswith('odoo-')),
                         ['oasis'])

    def test_refuses_package_without_semver_version_and_keeps_target(self):
        repo = self.scratch / 'repo'
        repo.mkdir()
        (repo / 'install.sh').write_bytes(INSTALL.read_bytes())
        (repo / 'install.sh').chmod(0o755)
        (repo / 'package.json').write_text('{"version": "first"}\n')
        git = ['git', '-C', str(repo), '-c', 'user.name=t', '-c', 'user.email=t@example.invalid']
        subprocess.run([*git, 'init', '-q'], check=True)
        subprocess.run([*git, 'add', '.'], check=True)
        subprocess.run([*git, 'commit', '-qm', 'fixture'], check=True)
        self.target.mkdir()
        (self.target / 'keep.txt').write_text('old')
        result = subprocess.run([str(repo / 'install.sh'), '--target', str(self.target)],
                                capture_output=True, text=True, env=self.env, cwd=self.scratch)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('package.json has no valid SemVer version', result.stderr)
        self.assertEqual(result.stdout, '')
        self.assertEqual((self.target / 'keep.txt').read_text(), 'old')

    def test_installs_the_one_entry_point_executable(self):
        # A fixture repository committing the working-tree entry point: `oasis` alone (v0.17.0 S3).
        repo = self.scratch / 'repo'
        repo.mkdir()
        for name in ('install.sh', 'package.json', 'oasis'):
            (repo / name).write_bytes((ROOT / name).read_bytes())
            (repo / name).chmod(0o755 if name != 'package.json' else 0o644)
        self.commit_fixture(repo)
        result = subprocess.run([str(repo / 'install.sh'), '--target', str(self.target)],
                                capture_output=True, text=True, env=self.env, cwd=self.scratch)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(os.access(self.target / 'oasis', os.X_OK))
        shown = subprocess.run([str(self.target / 'oasis'), '--help'], capture_output=True, text=True,
                               env=dict(self.env, PYTHONDONTWRITEBYTECODE='1'), cwd=self.scratch)
        self.assertEqual((shown.returncode, shown.stderr), (0, ''))
        self.assertTrue(shown.stdout.startswith('usage: oasis '), shown.stdout)
        self.assertEqual(sorted(p.name for p in self.target.iterdir()),
                         ['.oasis-install.json', 'oasis', 'package.json'])

    def test_the_repository_has_no_odoo19_entry_point(self):
        self.assertFalse((ROOT / 'odoo19').exists())

    def test_the_install_ships_no_project_wrapper_templates(self):
        # v0.21.0 S11: a fixture repository committing the working tree's files installs the tools and no
        # project-wrappers/ (the one door is the `oasis` entry point).
        repo = self.scratch / 'repo'
        listed = subprocess.run(['git', '-C', str(ROOT), 'ls-files', '-z', '--cached', '--others',
                                 '--exclude-standard'], check=True, capture_output=True, text=True).stdout
        for name in sorted(set(filter(None, listed.split('\0')))):
            source = ROOT / name
            if source.is_file() and not source.is_symlink():
                (repo / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, repo / name)
        self.commit_fixture(repo)
        result = subprocess.run([str(repo / 'install.sh'), '--target', str(self.target)],
                                capture_output=True, text=True, env=self.env, cwd=self.scratch)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(os.access(self.target / 'tools/start', os.X_OK))
        self.assertFalse((self.target / 'project-wrappers').exists())
        self.assertEqual([name for name in self.installed_files() if name.startswith('project-wrappers')], [])

    def commit_fixture(self, repo):
        git = ['git', '-C', str(repo), '-c', 'user.name=t', '-c', 'user.email=t@example.invalid']
        subprocess.run([*git, 'init', '-q'], check=True)
        subprocess.run([*git, 'add', '.'], check=True)
        subprocess.run([*git, 'commit', '-qm', 'fixture'], check=True)

    def fixture_repo(self):
        """A committed fixture repository with this install.sh and a valid package.json."""
        repo = self.scratch / 'repo'
        repo.mkdir()
        (repo / 'install.sh').write_bytes(INSTALL.read_bytes())
        (repo / 'install.sh').chmod(0o755)
        (repo / 'package.json').write_text('{"version": "1.2.3"}\n')
        self.commit_fixture(repo)
        return repo

    def install_home(self, repo, *args):
        """install.sh of repo with HOME at a scratch home that has ~/.agents/skills."""
        home = self.scratch / 'home'
        (home / '.agents/skills').mkdir(parents=True, exist_ok=True)
        result = subprocess.run([str(repo / 'install.sh'), *args], capture_output=True, text=True,
                                env=dict(self.env, HOME=str(home)), cwd=self.scratch)
        return home / '.agents/skills', result

    def test_the_default_target_is_the_oasis_skill_directory(self):
        repo = self.fixture_repo()
        skills, result = self.install_home(repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        commit = subprocess.run(['git', '-C', str(repo), 'rev-parse', 'HEAD'], check=True, capture_output=True,
                                text=True).stdout.strip()
        self.assertEqual((result.stdout, result.stderr),
                         (f'oasis 1.2.3 ({commit[:12]}) installed in {skills / "oasis"}\n', ''))
        self.assertEqual(sorted(p.name for p in skills.iterdir()), ['oasis'])
        self.assertEqual(json.loads((skills / 'oasis/.oasis-install.json').read_text())['version'], '1.2.3')
        usage = subprocess.run([str(repo / 'install.sh'), '--help'], capture_output=True, text=True, env=self.env)
        self.assertEqual((usage.returncode, usage.stdout, usage.stderr),
                         (0, '', 'usage: install.sh [--target /absolute/path] [--claude]\n'
                                 'default target: $HOME/.agents/skills/oasis; the odoo-* skills install beside the '
                                 'target\n'
                                 'the default target also links $HOME/.local/bin/oasis to its oasis entry point\n'
                                 '--claude also copies the skills to $HOME/.claude/skills (or '
                                 '$OASIS_CLAUDE_SKILLS_DIR)\n'))

    def test_the_default_install_leaves_an_odoo19_directory_alone(self):
        # v0.21.0 S6: the pre-0.17.0 install directory is no longer moved; it is never read either.
        repo = self.fixture_repo()
        home = self.scratch / 'home'
        old = home / '.agents/skills/odoo19'
        old.mkdir(parents=True)
        (old / '.oasis-install.json').write_text('{"version": "0.16.0"}\n')
        skills, result = self.install_home(repo)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(len(result.stdout.splitlines()), 1, result.stdout)
        self.assertEqual(sorted(p.name for p in skills.iterdir()), ['oasis', 'odoo19'])
        self.assertEqual((old / '.oasis-install.json').read_text(), '{"version": "0.16.0"}\n')
        self.assertFalse((self.state / 'backups').exists() and any((self.state / 'backups').iterdir()))

    # -- the oasis link on the PATH (v0.22.1 S2) ---------------------------------------------------

    def entry_repo(self):
        """A committed fixture repository with this install.sh, a valid package.json and an oasis entry point."""
        repo = self.scratch / 'repo'
        repo.mkdir()
        (repo / 'install.sh').write_bytes(INSTALL.read_bytes())
        (repo / 'install.sh').chmod(0o755)
        (repo / 'package.json').write_text('{"version": "1.2.3"}\n')
        (repo / 'oasis').write_text('#!/bin/sh\necho "oasis $*"\n')
        (repo / 'oasis').chmod(0o755)
        self.commit_fixture(repo)
        return repo

    def install_linked(self, repo, *args, on_path=True):
        """install.sh of repo with HOME at a scratch home (never the real one), its ~/.local/bin on PATH or not;
        (the result, the link path, the entry point of the default target)."""
        home = self.scratch / 'home'
        (home / '.agents/skills').mkdir(parents=True, exist_ok=True)
        bin_dir = home / '.local/bin'
        path = os.pathsep.join([str(bin_dir) + '/', self.env['PATH']] if on_path else [self.env['PATH']])
        result = subprocess.run([str(repo / 'install.sh'), *args], capture_output=True, text=True,
                                env=dict(self.env, HOME=str(home), PATH=path), cwd=self.scratch)
        entry = Path(os.path.realpath(home / '.agents/skills')) / 'oasis' / 'oasis'
        return result, bin_dir / 'oasis', entry

    def installed_line(self, repo, target):
        commit = subprocess.run(['git', '-C', str(repo), 'rev-parse', 'HEAD'], check=True, capture_output=True,
                                text=True).stdout.strip()
        return f'oasis 1.2.3 ({commit[:12]}) installed in {target}\n'

    def test_the_default_install_links_oasis_into_local_bin(self):
        repo = self.entry_repo()
        result, link, entry = self.install_linked(repo)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(result.stdout, self.installed_line(repo, entry.parent) + f'linked {link} -> {entry}\n')
        self.assertEqual(os.readlink(link), str(entry))
        shown = subprocess.run([str(link), 'doctor'], capture_output=True, text=True)
        self.assertEqual((shown.returncode, shown.stdout), (0, 'oasis doctor\n'))
        # A link already pointing there is left, with no line.
        result, link, entry = self.install_linked(repo)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(result.stdout.splitlines()[0] + '\n', self.installed_line(repo, entry.parent))
        self.assertEqual(len(result.stdout.splitlines()), 2, result.stdout)
        self.assertTrue(result.stdout.splitlines()[1].startswith('previous install kept in '), result.stdout)
        self.assertEqual(os.readlink(link), str(entry))

    def test_another_file_or_link_at_local_bin_oasis_is_left_and_reported(self):
        repo = self.entry_repo()
        link = self.scratch / 'home/.local/bin/oasis'
        link.parent.mkdir(parents=True)
        elsewhere = self.scratch / 'elsewhere'
        for case in ('file', 'link', 'dangling'):
            with self.subTest(case=case):
                if os.path.lexists(link):
                    link.unlink()
                # No backup: two of the same target within one second would share their name.
                shutil.rmtree(self.scratch / 'home/.agents/skills/oasis', ignore_errors=True)
                if case == 'file':
                    link.write_text('#!/bin/sh\necho mine\n')
                else:
                    link.symlink_to(elsewhere if case == 'dangling' else INSTALL)
                before = link.read_text() if case == 'file' else os.readlink(link)
                result, link, entry = self.install_linked(repo)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.splitlines()[0] + '\n', self.installed_line(repo, entry.parent))
                self.assertNotIn('linked', result.stdout)
                self.assertEqual(result.stderr, f'install.sh: warning: {link} exists and is not a link to {entry}: left '
                                                f'as it is; run {entry}, or replace it: ln -sfn {entry} {link}\n')
                self.assertEqual(link.read_text() if case == 'file' else os.readlink(link), before)

    def test_local_bin_not_on_path_is_reported_and_the_link_still_created(self):
        repo = self.entry_repo()
        result, link, entry = self.install_linked(repo, on_path=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, self.installed_line(repo, entry.parent) + f'linked {link} -> {entry}\n')
        self.assertEqual(result.stderr, f'install.sh: warning: {link.parent} is not on PATH: add it to your shell '
                                        'profile (for example ~/.bashrc): export PATH="$HOME/.local/bin:$PATH", or '
                                        f'run {entry}\n')
        self.assertEqual(os.readlink(link), str(entry))

    def test_another_target_never_touches_local_bin(self):
        repo = self.entry_repo()
        for on_path in (True, False):
            with self.subTest(on_path=on_path):
                result, link, _entry = self.install_linked(repo, '--target', str(self.target), on_path=on_path)
                self.assertEqual((result.returncode, result.stderr), (0, ''))
                self.assertEqual(result.stdout.splitlines()[0] + '\n',
                                 self.installed_line(repo, Path(os.path.realpath(self.target))))
                self.assertNotIn('linked', result.stdout)
                self.assertFalse(os.path.lexists(self.scratch / 'home/.local'))

    def test_a_link_that_cannot_be_created_is_reported_and_the_install_kept(self):
        # ~/.local/bin is a regular file: the link cannot be made; the install is complete and the file untouched.
        repo = self.entry_repo()
        bin_file = self.scratch / 'home/.local/bin'
        bin_file.parent.mkdir(parents=True)
        bin_file.write_text('not a directory\n')
        result, link, entry = self.install_linked(repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, self.installed_line(repo, entry.parent))
        self.assertEqual(result.stderr, f'install.sh: warning: could not create the link {link} -> {entry}; '
                                        f'run {entry}\n')
        self.assertEqual(bin_file.read_text(), 'not a directory\n')
        self.assertEqual(sorted(path.name for path in bin_file.parent.iterdir()), ['bin'])
        record = json.loads((entry.parent / '.oasis-install.json').read_text())
        self.assertEqual(record['version'], '1.2.3')
        shown = subprocess.run([str(entry), 'doctor'], capture_output=True, text=True)
        self.assertEqual((shown.returncode, shown.stdout), (0, 'oasis doctor\n'))

    # -- a machine without ~/.agents/skills, and the state directory (v0.22.2 S4) ------------------------------------

    def test_the_default_target_creates_its_missing_parent(self):
        # v0.22.2 S4 (field: "install.sh: target parent does not exist: <HOME>/.agents/skills" on a new machine).
        repo = self.fixture_repo()
        home = self.scratch / 'home'
        home.mkdir()
        result = subprocess.run([str(repo / 'install.sh')], capture_output=True, text=True,
                                env=dict(self.env, HOME=str(home)), cwd=self.scratch)
        skills = home / '.agents/skills'
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (0, self.installed_line(repo, skills / 'oasis'), ''))
        self.assertEqual(sorted(p.name for p in skills.iterdir()), ['oasis'])
        self.assertEqual(json.loads((skills / 'oasis/.oasis-install.json').read_text())['version'], '1.2.3')

    def test_an_explicit_target_keeps_requiring_its_parent(self):
        # v0.22.2 S4: only the default target gets its parent created; --target naming the same path does not.
        repo = self.fixture_repo()
        home = self.scratch / 'home'
        home.mkdir()
        skills = home / '.agents/skills'
        result = subprocess.run([str(repo / 'install.sh'), '--target', str(skills / 'oasis')], capture_output=True,
                                text=True, env=dict(self.env, HOME=str(home)), cwd=self.scratch)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (1, '', f'install.sh: target parent does not exist: {skills}\n'))
        self.assertFalse((home / '.agents').exists())

    def test_a_refused_default_install_creates_no_parent(self):
        # v0.22.2 L2: the default target's parent is created only after every check that can refuse the install.
        unborn = self.scratch / 'unborn'
        unborn.mkdir()
        (unborn / 'install.sh').write_bytes(INSTALL.read_bytes())
        subprocess.run(['git', '-C', str(unborn), 'init', '-q'], check=True)
        home = self.scratch / 'home'
        home.mkdir()
        repo = self.fixture_repo()
        cases = ((unborn, home, 'install.sh: repository has no commit to install\n'),
                 (repo, repo, 'install.sh: target overlaps the repository: '
                              f'{os.path.realpath(repo)}/.agents/skills/oasis\n'))
        for source, home, error in cases:
            with self.subTest(home=home):
                result = subprocess.run(['bash', str(source / 'install.sh')], capture_output=True, text=True,
                                        env=dict(self.env, HOME=str(home)), cwd=self.scratch)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', error))
                self.assertFalse((home / '.agents').exists())
                self.assertFalse(self.state.exists())

    def test_a_target_parent_that_cannot_be_created_is_refused_and_nothing_changes(self):
        # v0.22.2 L2: ~/.agents is a regular file: the default target's parent cannot be created.
        repo = self.fixture_repo()
        home = self.scratch / 'home'
        home.mkdir()
        (home / '.agents').write_text('not a directory\n')
        result = subprocess.run([str(repo / 'install.sh')], capture_output=True, text=True,
                                env=dict(self.env, HOME=str(home)), cwd=self.scratch)
        self.assertEqual((result.returncode, result.stdout), (1, ''))
        self.assertTrue(result.stderr.endswith(f'install.sh: could not create the target parent: '
                                               f'{home}/.agents/skills\n'), result.stderr)
        self.assertEqual((home / '.agents').read_text(), 'not a directory\n')
        self.assertEqual(sorted(path.name for path in home.iterdir()), ['.agents'])
        self.assertFalse(self.state.exists())

    def test_the_default_install_keeps_staging_and_backups_in_the_state_directory(self):
        # v0.22.2 S4 (docs/install.md): OASIS_STATE_DIR, else $XDG_STATE_HOME/oasis, else ~/.local/state/oasis; a
        # scratch HOME alone does not move them when XDG_STATE_HOME is set. Every one is scratch here.
        repo = self.fixture_repo()
        base = {key: value for key, value in self.env.items() if key not in ('OASIS_STATE_DIR', 'XDG_STATE_HOME')}
        cases = (('xdg', {'XDG_STATE_HOME': str(self.scratch / 'xdg-state')}, Path('xdg-state/oasis')),
                 ('oasis', {'XDG_STATE_HOME': str(self.scratch / 'xdg-state'),
                            'OASIS_STATE_DIR': str(self.scratch / 'oasis-state')}, Path('oasis-state')),
                 ('home', {}, None))
        for name, extra, relative in cases:
            with self.subTest(state=name):
                home = self.scratch / name / 'home'
                state = self.scratch / relative if relative else home / '.local/state/oasis'
                target = home / '.agents/skills/oasis'
                target.mkdir(parents=True)
                (target / 'stale.txt').write_text(name)
                result = subprocess.run([str(repo / 'install.sh')], capture_output=True,
                                        text=True, env=dict(base, HOME=str(home), **extra), cwd=self.scratch)
                self.assertEqual((result.returncode, result.stderr), (0, ''))
                backups = list((state / 'backups').iterdir())
                self.assertEqual([path.name.startswith('oasis-') for path in backups], [True])
                self.assertEqual((backups[0] / 'stale.txt').read_text(), name)
                self.assertEqual(result.stdout.splitlines()[1], f'previous install kept in {backups[0]}')
                self.assertEqual(list((state / 'staging').iterdir()), [])
                self.assertFalse((home / '.agents/.oasis-state').exists())
                shutil.rmtree(state)

    def test_another_target_keeps_staging_and_backups_beside_its_skills_directory(self):
        # v0.34.0 S4: --target <dir>/skills/oasis keeps them in <dir>/.oasis-state, outside the skills directory (a
        # discovery directory) and out of HOME and XDG_STATE_HOME, so a scratch install leaves nothing there;
        # OASIS_STATE_DIR still names them.
        repo = self.fixture_repo()
        base = {key: value for key, value in self.env.items() if key not in ('OASIS_STATE_DIR', 'XDG_STATE_HOME')}
        xdg = self.scratch / 'xdg-state'
        cases = (('beside', {'XDG_STATE_HOME': str(xdg)}, Path('beside/.oasis-state')),
                 ('oasis', {'XDG_STATE_HOME': str(xdg), 'OASIS_STATE_DIR': str(self.scratch / 'oasis-state')},
                  Path('oasis-state')))
        for name, extra, relative in cases:
            with self.subTest(state=name):
                home = self.scratch / name / 'home'
                home.mkdir(parents=True)
                state = self.scratch / relative
                target = self.scratch / name / 'skills/oasis'
                target.mkdir(parents=True)
                (target / 'stale.txt').write_text(name)
                result = subprocess.run([str(repo / 'install.sh'), '--target', str(target)], capture_output=True,
                                        text=True, env=dict(base, HOME=str(home), **extra), cwd=self.scratch)
                self.assertEqual((result.returncode, result.stderr), (0, ''))
                backups = list((state / 'backups').iterdir())
                self.assertEqual([path.name.startswith('oasis-') for path in backups], [True])
                self.assertEqual((backups[0] / 'stale.txt').read_text(), name)
                self.assertEqual(result.stdout.splitlines()[1], f'previous install kept in {backups[0]}')
                self.assertEqual(list((state / 'staging').iterdir()), [])
                self.assertEqual(sorted(path.name for path in target.parent.iterdir()), ['oasis'])
                self.assertEqual(list(home.iterdir()), [])
                self.assertFalse(xdg.exists())
                self.assertEqual((self.scratch / name / '.oasis-state').exists(), name == 'beside')

    # -- the program of `oasis tui` (v0.38.0 S8) ------------------------------------------------------------------

    def tui_repo(self):
        """A committed fixture repository with a tui/ and a design/; tui/main.go has an uncommitted edit."""
        repo = self.scratch / 'repo'
        (repo / 'tui').mkdir(parents=True)
        (repo / 'design').mkdir()
        (repo / 'design/one.html').write_text('one\n')
        (repo / 'install.sh').write_bytes(INSTALL.read_bytes())
        (repo / 'package.json').write_text('{"version": "1.2.3"}\n')
        (repo / 'tui/go.mod').write_text('module example\n')
        (repo / 'tui/main.go').write_text('echo committed\n')
        self.commit_fixture(repo)
        (repo / 'tui/main.go').write_text('echo uncommitted\n')
        return repo

    def install_tui(self, repo, path):
        """(stderr without the warning about the uncommitted edit, the installed files) of a successful install."""
        shutil.rmtree(self.state, ignore_errors=True)  # so that only this install's backup is in the output
        result = subprocess.run([shutil.which('bash'), str(repo / 'install.sh'), '--target', str(self.target)],
                                capture_output=True, text=True, env=dict(self.env, PATH=path), cwd=self.scratch)
        self.assertEqual(result.returncode, 0, result.stderr)
        backups = ''.join(f'previous install kept in {path}\n' for path in (self.state / 'backups').iterdir())
        self.assertEqual(result.stdout, self.installed_line(repo, self.target) + backups)
        self.assertEqual(list((self.state / 'staging').iterdir()), [])
        dirty = 'install.sh: warning: uncommitted changes are not installed\n'
        self.assertTrue(result.stderr.startswith(dirty), result.stderr)
        return result.stderr[len(dirty):], self.installed_files()

    def path_without_go(self):
        directory = self.scratch / 'no-go'
        directory.mkdir()
        for tool in ('basename', 'bash', 'cat', 'date', 'dirname', 'git', 'ln', 'mkdir', 'mktemp', 'mv', 'python3', 'rm',
                     'tar'):
            (directory / tool).symlink_to(shutil.which(tool))
        return str(directory)

    def test_the_install_builds_the_tui_from_the_staged_copy_of_head(self):
        repo = self.tui_repo()
        errors, files = self.install_tui(repo, self.env['PATH'])
        self.assertEqual((errors, files), ('', {'.oasis-install.json', 'package.json', 'tui/oasis-tui'}))
        self.assertFalse((self.target / 'design').exists())
        shown = subprocess.run([str(self.target / 'tui/oasis-tui')], capture_output=True, text=True)
        self.assertEqual((shown.returncode, shown.stdout), (0, 'committed\n'))
        where, environment, command = (self.scratch / 'go-bin/go.log').read_text().splitlines()
        self.assertEqual(Path(where).relative_to(self.state / 'staging').parts[1:], ('bundle', 'tui'))
        self.assertEqual((environment, command), ('0 local', 'build -o .'))
        self.assertEqual(sorted(path.name for path in (repo / 'tui').iterdir()), ['go.mod', 'main.go'])

    def test_without_go_or_when_the_build_fails_the_rest_is_installed_and_a_warning_says_why(self):
        # Each one installs over an install that has the program: an older program is never carried over.
        repo = self.tui_repo()
        useless = 'echo "go: downloading example v1"; echo "# example" >&2; echo >&2; '
        cases = (
            ('no Go', self.path_without_go(), 'Go is not installed'),
            ('a partial file', useless + 'echo half > "$3"; echo half > half.o; echo "./main.go:1:1: broken" >&2; '
                               'echo more >&2; exit 1', 'go build: ./main.go:1:1: broken'),
            ('no reason', useless + 'exit 3', 'go build: exit code 3'),
            ('no program', 'exit 0', 'go build: it left no program'),
        )
        for name, go, reason in cases:
            with self.subTest(case=name):
                self.assertIn('tui/oasis-tui', self.install_tui(repo, fake_go(self.scratch))[1])
                errors, files = self.install_tui(repo, go if name == 'no Go' else fake_go(self.scratch, go))
                self.assertEqual(errors, f'install.sh: warning: oasis tui is not built ({reason}); every other command '
                                         'works without it\n')
                self.assertEqual(files, {'.oasis-install.json', 'package.json'})
                self.assertFalse((self.target / 'tui').exists())

    def test_refuses_target_inside_repository(self):
        inside = ROOT / 'tmp-install-target'
        result = self.run_install('--target', str(inside))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('target overlaps the repository', result.stderr)
        self.assertFalse(inside.exists())

    def test_refuses_relative_target_and_missing_parent(self):
        result = self.run_install('--target', 'relative/oasis')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('target must be an absolute path', result.stderr)
        missing = self.scratch / 'missing' / 'oasis'
        result = self.run_install('--target', str(missing))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('target parent does not exist', result.stderr)
        self.assertFalse(missing.parent.exists())

    def test_rejects_unknown_option(self):
        result = self.run_install('--bogus')
        self.assertEqual(result.returncode, 2)
        self.assertIn('usage: install.sh', result.stderr)


if __name__ == '__main__':
    unittest.main()
