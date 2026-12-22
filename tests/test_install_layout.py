"""v0.33.0 S2-S3: the skills install beside the bundle, recorded, and --claude copies them to a Claude Code root.

Every install here goes to a scratch --target (and a scratch HOME / OASIS_CLAUDE_SKILLS_DIR): never the real
~/.agents/skills or ~/.claude/skills.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / 'install.sh'
LINK = re.compile(r'\]\(([^)\s]+)\)')


def head_skills():
    output = subprocess.run(['git', '-C', str(ROOT), 'ls-tree', '--name-only', 'HEAD'], check=True,
                            capture_output=True, text=True).stdout
    return sorted(name for name in output.split() if name.startswith('odoo-')
                  and subprocess.run(['git', '-C', str(ROOT), 'cat-file', '-e', f'HEAD:{name}/SKILL.md']).returncode == 0)


def head_paths():
    """Every file and directory of HEAD, relative to the repository (the install copies HEAD, not the work tree)."""
    output = subprocess.run(['git', '-C', str(ROOT), 'ls-tree', '-r', '--name-only', 'HEAD'], check=True,
                            capture_output=True, text=True).stdout
    paths = set()
    for line in output.splitlines():
        parts = Path(line).parts
        paths.update(Path(*parts[:end]).as_posix() for end in range(1, len(parts) + 1))
    return paths


def head_text(path):
    return subprocess.run(['git', '-C', str(ROOT), 'show', f'HEAD:{path}'], check=True, capture_output=True,
                          text=True).stdout


def relative_links(text):
    """(link, path part) of every relative Markdown link of a text."""
    for link in LINK.findall(text):
        if re.match(r'[A-Za-z][A-Za-z0-9+.-]*:', link) or link.startswith(('#', '<')):
            continue
        yield link, link.partition('#')[0]


@unittest.skipUnless((ROOT / '.git').exists() and INSTALL.is_file(),
                     'install.sh runs only from the source repository')
class InstallLayoutTest(unittest.TestCase):

    def setUp(self):
        self.scratch = Path(tempfile.mkdtemp(prefix='oasis-layout-'))
        self.skills = self.scratch / 'skills'
        self.skills.mkdir()
        self.target = self.skills / 'oasis'
        self.state = self.scratch / 'state'
        self.home = self.scratch / 'home'
        self.home.mkdir()
        self.env = dict(os.environ, OASIS_STATE_DIR=str(self.state), HOME=str(self.home))
        self.env.pop('OASIS_CLAUDE_SKILLS_DIR', None)

    def tearDown(self):
        subprocess.run(['rm', '-rf', str(self.scratch)], check=True)

    def run_install(self, *args, repo=ROOT, env=None):
        return subprocess.run(['bash', str(repo / 'install.sh'), *args], capture_output=True, text=True,
                              env=env or self.env, cwd=self.scratch)

    def record(self):
        return json.loads((self.target / '.oasis-install.json').read_text())

    def fixture_repo(self, skills):
        repo = self.scratch / 'repo'
        repo.mkdir(exist_ok=True)
        (repo / 'install.sh').write_bytes(INSTALL.read_bytes())
        (repo / 'package.json').write_text('{"version": "1.2.3"}\n')
        for name in skills:
            (repo / name).mkdir(exist_ok=True)
            (repo / name / 'SKILL.md').write_text(f'# {name}\n')
        self.commit(repo)
        return repo

    def commit(self, repo):
        git = ['git', '-C', str(repo), '-c', 'user.name=t', '-c', 'user.email=t@example.invalid']
        if not (repo / '.git').exists():
            subprocess.run([*git, 'init', '-q'], check=True)
        subprocess.run([*git, 'add', '-A', '.'], check=True)
        subprocess.run([*git, 'commit', '-qm', 'fixture'], check=True)

    # -- layout (b) ---------------------------------------------------------------------------------------------

    def test_the_skills_install_beside_the_target_and_are_recorded(self):
        names = head_skills()
        self.assertEqual(len(names), 6, names)
        result = self.run_install('--target', str(self.target))
        self.assertEqual(result.returncode, 0, result.stderr)  # the repository may be dirty: a warning
        self.assertEqual(sorted(p.name for p in self.skills.iterdir()), sorted(['oasis', *names]))
        for name in names:
            self.assertTrue((self.skills / name / 'SKILL.md').is_file(), name)
            self.assertFalse((self.skills / name).is_symlink(), name)
            self.assertFalse((self.target / name).exists(), name)
        for kept in ('oasis', 'tools', 'docs', 'pi', 'README.md', 'package.json'):
            self.assertTrue((self.target / kept).exists(), kept)
        self.assertEqual(self.record()['skills'], names)
        self.assertNotIn('claude', self.record())
        self.assertEqual(result.stdout.splitlines()[1], f'skills installed in {self.skills}: {" ".join(names)}')
        self.assertFalse((self.home / '.claude').exists())
        # The recipe route the Pi layer names (pi/lib/project.ts: ~/.agents/skills/odoo-*/references/<series>/).
        route = re.search(r'recipes: ~/\.agents/skills/(odoo-\*/references/)\$\{version\}/',
                          (ROOT / 'pi/lib/project.ts').read_text(encoding='utf-8'))
        self.assertIsNotNone(route)
        self.assertTrue(list(self.skills.glob(route.group(1) + '19.0')))

    def test_every_relative_link_of_the_install_resolves_where_it_does_in_the_repository(self):
        names = set(head_skills())
        in_head = head_paths()
        claude = self.scratch / 'claude-skills'
        result = self.run_install('--target', str(self.target), '--claude',
                                  env=dict(self.env, OASIS_CLAUDE_SKILLS_DIR=str(claude)))
        self.assertEqual(result.returncode, 0, result.stderr)

        def installed(repo_path, skills_root):
            relative = repo_path.relative_to(ROOT)
            if relative.parts and relative.parts[0] in names:
                return skills_root / relative
            return self.target / relative

        checked = 0
        for skills_root, roots in ((self.skills, [self.target, *(self.skills / n for n in names)]),
                                   (claude, [claude / n for n in names])):
            for root in roots:
                for path in sorted(root.rglob('*.md')):
                    base = self.target if root == self.target else skills_root
                    source = ROOT / path.relative_to(base)
                    repo_links = list(relative_links(head_text(source.relative_to(ROOT).as_posix())))
                    links = list(relative_links(path.read_text(encoding='utf-8')))
                    self.assertEqual(len(links), len(repo_links), path)
                    for (link, name), (repo_link, repo_name) in zip(links, repo_links):
                        self.assertEqual(link.partition('#')[2], repo_link.partition('#')[2], path)
                        repo_target = Path(os.path.normpath(source.parent / repo_name))
                        if ROOT not in repo_target.parents or \
                                repo_target.relative_to(ROOT).as_posix() not in in_head:
                            continue
                        if not (self.target / repo_target.relative_to(ROOT)).exists() and \
                                repo_target.relative_to(ROOT).parts[0] not in names:
                            continue  # repository-only (tests/, odd/ ...): not installed
                        landed = Path(os.path.normpath(path.parent / name)) if not name.startswith('/') \
                            else Path(name)
                        expected = installed(repo_target, skills_root)
                        self.assertEqual(landed, expected, f'{path}: {link}')
                        self.assertTrue(landed.exists(), f'{path}: {link}')
                        checked += 1
        self.assertGreater(checked, 50)
        # The docs links of the skills go to the bundle: ../oasis/docs beside it, the absolute bundle from Claude's.
        lifecycle = (self.skills / 'odoo-module-lifecycle/SKILL.md').read_text()
        self.assertIn('](../oasis/docs/agent-contract.md', lifecycle)
        self.assertIn(f']({self.target}/docs/agent-contract.md',
                      (claude / 'odoo-module-lifecycle/SKILL.md').read_text())
        self.assertIn('](../../oasis/docs/agent-contract.md',
                      (self.skills / 'odoo-testing/references/test-targets.md').read_text())

    # -- upgrade ------------------------------------------------------------------------------------------------

    def test_an_upgrade_moves_out_the_recorded_skills_no_longer_shipped_and_nothing_else(self):
        repo = self.fixture_repo(['odoo-a', 'odoo-b'])
        first = self.run_install('--target', str(self.target), repo=repo)
        self.assertEqual((first.returncode, first.stderr), (0, ''))
        self.assertEqual(self.record()['skills'], ['odoo-a', 'odoo-b'])
        mine = self.skills / 'odoo-mine'
        mine.mkdir()
        (mine / 'SKILL.md').write_text('mine\n')
        subprocess.run(['git', '-C', str(repo), 'rm', '-rq', 'odoo-b'], check=True)
        (repo / 'odoo-c').mkdir()
        (repo / 'odoo-c/SKILL.md').write_text('# c\n')
        self.commit(repo)
        result = self.run_install('--target', str(self.target), repo=repo)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(sorted(p.name for p in self.skills.iterdir()), ['oasis', 'odoo-a', 'odoo-c', 'odoo-mine'])
        self.assertEqual((mine / 'SKILL.md').read_text(), 'mine\n')
        self.assertEqual(self.record()['skills'], ['odoo-a', 'odoo-c'])
        kept = [line for line in result.stdout.splitlines() if line.startswith('previous skills kept in ')]
        self.assertEqual(len(kept), 1, result.stdout)
        backup = Path(kept[0].removeprefix('previous skills kept in '))
        self.assertEqual(sorted(p.name for p in backup.iterdir()), ['odoo-a', 'odoo-b'])
        self.assertEqual((backup / 'odoo-b/SKILL.md').read_text(), '# odoo-b\n')
        self.assertIn(f'skill no longer shipped: {self.skills / "odoo-b"} moved to {backup / "odoo-b"}',
                      result.stdout)
        self.assertNotIn(self.skills, backup.parents)

    def test_a_recorded_name_that_is_no_skill_name_is_never_moved(self):
        repo = self.fixture_repo(['odoo-a'])
        self.assertEqual(self.run_install('--target', str(self.target), repo=repo).returncode, 0)
        record = self.record()
        record['skills'] = ['odoo-a', '../victim', 'oasis', 'odoo-x/..', 'docs']
        (self.target / '.oasis-install.json').write_text(json.dumps(record))
        victim = self.scratch / 'victim'
        victim.mkdir()
        (self.skills / 'docs').mkdir()
        result = self.run_install('--target', str(self.target), repo=repo)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertTrue(victim.is_dir())
        self.assertTrue((self.skills / 'docs').is_dir())
        self.assertNotIn('no longer shipped', result.stdout)

    def test_three_installs_in_a_row_keep_three_separate_backups(self):
        repo = self.fixture_repo(['odoo-a'])
        for _ in range(3):
            result = self.run_install('--target', str(self.target), repo=repo)
            self.assertEqual((result.returncode, result.stderr), (0, ''))
        backups = sorted((self.state / 'backups').iterdir())
        bundles = [path for path in backups if (path / '.oasis-install.json').is_file()]
        self.assertEqual(len(bundles), 2, backups)
        self.assertEqual(sorted(p.name for p in self.target.iterdir()), ['.oasis-install.json', 'package.json'])
        self.assertEqual(sorted(p.name for p in self.skills.iterdir()), ['oasis', 'odoo-a'])

    # -- --claude (S3) ------------------------------------------------------------------------------------------

    def test_claude_copies_the_skills_to_the_claude_root_and_records_them(self):
        repo = self.fixture_repo(['odoo-a', 'odoo-b'])
        claude = self.scratch / 'claude/skills'
        env = dict(self.env, OASIS_CLAUDE_SKILLS_DIR=str(claude))
        result = self.run_install('--target', str(self.target), '--claude', repo=repo, env=env)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(sorted(p.name for p in claude.iterdir()), ['odoo-a', 'odoo-b'])
        self.assertFalse((claude / 'odoo-a').is_symlink())
        self.assertEqual((claude / 'odoo-a/SKILL.md').read_text(), '# odoo-a\n')
        self.assertEqual(self.record()['claude'], {'dir': str(claude), 'skills': ['odoo-a', 'odoo-b']})
        self.assertIn(f'skills copied to {claude}: odoo-a odoo-b', result.stdout)
        self.assertFalse((self.home / '.claude').exists())
        # An upgrade drops the recorded copy no longer shipped and leaves the user's own skill there.
        (claude / 'own').mkdir()
        subprocess.run(['git', '-C', str(repo), 'rm', '-rq', 'odoo-b'], check=True)
        self.commit(repo)
        result = self.run_install('--target', str(self.target), '--claude', repo=repo, env=env)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(sorted(p.name for p in claude.iterdir()), ['odoo-a', 'own'])
        self.assertEqual(self.record()['claude'], {'dir': str(claude), 'skills': ['odoo-a']})

    def test_without_claude_nothing_is_written_there_and_the_record_is_kept(self):
        repo = self.fixture_repo(['odoo-a'])
        claude = self.scratch / 'claude/skills'
        env = dict(self.env, OASIS_CLAUDE_SKILLS_DIR=str(claude))
        result = self.run_install('--target', str(self.target), repo=repo, env=env)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertFalse(claude.parent.exists())
        self.assertNotIn('claude', self.record())
        self.assertEqual(self.run_install('--target', str(self.target), '--claude', repo=repo, env=env).returncode, 0)
        result = self.run_install('--target', str(self.target), repo=repo, env=env)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertEqual(self.record()['claude'], {'dir': str(claude), 'skills': ['odoo-a']})
        self.assertNotIn('copied', result.stdout)

    def test_claude_defaults_to_home_claude_skills(self):
        repo = self.fixture_repo(['odoo-a'])
        result = self.run_install('--target', str(self.target), '--claude', repo=repo)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.assertTrue((self.home / '.claude/skills/odoo-a/SKILL.md').is_file())

    def test_claude_refuses_a_relative_root_or_the_skills_directory_and_changes_nothing(self):
        repo = self.fixture_repo(['odoo-a'])
        for root, error in (('relative/skills', 'the Claude Code skills directory must be an absolute path: '
                                                'relative/skills'),
                            (str(self.skills), 'the Claude Code skills directory is the skills directory of the '
                                               f'target: {self.skills}')):
            with self.subTest(root=root):
                result = self.run_install('--target', str(self.target), '--claude', repo=repo,
                                          env=dict(self.env, OASIS_CLAUDE_SKILLS_DIR=root))
                self.assertEqual((result.returncode, result.stdout, result.stderr), (1, '', f'install.sh: {error}\n'))
                self.assertEqual(list(self.skills.iterdir()), [])
                self.assertFalse(self.state.exists())


if __name__ == '__main__':
    unittest.main()
