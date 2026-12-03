"""setup's PostgreSQL port and docker's containers (v0.22.0 S7, T9; v0.21.0 L12).

A port that only probes free on 127.0.0.1 may belong to a stopped container, or to one docker starts later: setup asks
docker for the ports every container publishes, running or not, and never starts docker. When docker is down (its
socket would start it on demand) or does not answer, the port is unchecked: the plan says so and asks it (the question
db_port). The fixture is tests/test_setup.py's, with its fake docker and systemctl.

v0.24.0 S8 F1: a port docker does not publish yet may be another workspace's, set up before its database service
exists. setup --apply records the port of each compose file it creates in the machine's oasis state directory
(ports.json), and a later setup skips a recorded port while that compose file still publishes it.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import json
from pathlib import Path
import shutil
import socket
import tempfile
import unittest

import test_setup
from test_setup import CREATE, DRY_RUN, MANIFEST, OPEN_PLAN


def container(name, port, running=False, project=None):
    """One line of the fake `docker inspect --format` (test_setup.DOCKER): name, running, labels, port bindings."""
    labels = {'com.docker.compose.project': project} if project else None
    return '\t'.join(json.dumps(value) for value in (
        f'/{name}', running, labels, {'5432/tcp': [{'HostIp': '127.0.0.1', 'HostPort': str(port)}]}))


def free_ports(count):
    """The first count ports from 5432 that bind on 127.0.0.1, as setup probes them."""
    found = []
    for port in range(5432, 5532):
        with socket.socket() as probe:
            try:
                probe.bind(('127.0.0.1', port))
            except OSError:
                continue
        found.append(port)
        if len(found) == count:
            return found
    raise AssertionError('no free port to run the test with')


def unchecked(port, why, checkout):
    return (f'unchecked: PostgreSQL port {port} is free on 127.0.0.1, but {why}: a stopped container, or one docker '
            f'starts later, may publish it; setup does not start docker: start it and run oasis --project {checkout} '
            'setup --plan again, or answer --answer db_port=<port>')


class DockerPortTests(unittest.TestCase):
    setUp = test_setup.SetupTests.setUp
    git = test_setup.SetupTests.git
    odoo_source = test_setup.SetupTests.odoo_source
    module = test_setup.SetupTests.module
    setup_cmd = test_setup.SetupTests.setup_cmd
    tree = test_setup.SetupTests.tree
    compose_name = test_setup.SetupTests.compose_name
    plan = test_setup.SetupTests.plan
    port_of = test_setup.SetupTests.port_of

    def arguments(self):
        return ('--community', str(self.source), '--no-enterprise', *CREATE)

    def test_a_port_a_stopped_container_publishes_is_not_taken(self):
        first, second = free_ports(2)
        self.env['FAKE_CONTAINERS'] = container('zuma_db_dev', first, project='zuma')
        before = self.tree()
        result = self.setup_cmd(*self.arguments())
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, self.plan(second) + DRY_RUN, ''))
        self.assertEqual(self.tree(), before)
        plan = json.loads(self.setup_cmd('--plan', '--json', *self.arguments()).stdout)
        self.assertEqual(plan['inferred']['db_port'], {'value': second, 'origin': 'a free port'})
        self.assertNotIn('db_port', plan['open'])

    def assert_unchecked(self, why, docker_called):
        first = free_ports(1)[0]
        checkout = self.checkout
        log = self.scratch.parent / f'{self.scratch.name}-docker.log'
        self.addCleanup(log.unlink, missing_ok=True)
        self.env['FAKE_DOCKER_LOG'] = str(log)
        before = self.tree()
        result = self.setup_cmd(*self.arguments())
        lines = self.plan(first).splitlines()
        lines.insert(lines.index(next(line for line in lines if line.startswith('create ') and 'odoo.conf' in line)),
                     unchecked(first, why, checkout))
        question = (f'open question db_port: The PostgreSQL port of Odoo 19.0 (unchecked: {why}). Answer with '
                    f'--answer db_port=<port> (recommended: {first}).')
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (0, '\n'.join(lines) + '\n' + question + '\n' + OPEN_PLAN, ''))
        self.assertEqual(log.exists(), docker_called)
        plan = json.loads(self.setup_cmd('--plan', '--json', *self.arguments()).stdout)
        self.assertEqual(plan['open'], ['db_port'])
        self.assertEqual(plan['inferred']['db_port'], {'value': first, 'origin': 'open'})
        # --apply refuses the open question and changes nothing.
        result = self.setup_cmd('--apply', *self.arguments())
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, '', f'ERROR: {question}\nERROR: nothing changed: answer the open questions, then run '
                                 'oasis setup --apply again.\n'))
        self.assertEqual(self.tree(), before)
        # An invalid answer is refused; a port answered is written to both files.
        for answer in ('x', '0', '65536', '5432 '):
            with self.subTest(answer=answer):
                result = self.setup_cmd('--apply', *self.arguments(), '--answer', f'db_port={answer}')
                self.assertEqual((result.returncode, result.stdout, result.stderr),
                                 (2, '', f'ERROR: Invalid answer {answer} for db_port: answer a port number from 1 to '
                                         '65535.\n'))
                self.assertEqual(self.tree(), before)
        result = self.setup_cmd('--apply', *self.arguments(), '--answer', 'db_port=6123')
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        config = checkout / '.oasis/config/19.0'
        self.assertIn('\ndb_port = 6123\n', (config / 'odoo.conf').read_text())
        self.assertIn("- '127.0.0.1:6123:5432'\n", (config / 'compose.yml').read_text())

    def test_docker_down_with_its_socket_waiting_is_never_started_and_the_port_is_asked(self):
        # The field run's case (v0.21.0 L12): dockerd socket-activated, not running.
        self.env.update(FAKE_DOCKER_SOCKET='active', FAKE_DOCKER_SERVICE='inactive')
        self.assert_unchecked('docker is not running (its socket would start it on demand)', docker_called=False)

    def test_docker_that_does_not_answer_leaves_the_port_unchecked(self):
        self.env['FAKE_DOCKER_FAIL'] = '1'
        self.assert_unchecked('docker did not answer', docker_called=True)

    def test_a_port_answer_is_refused_when_docker_checked_the_port(self):
        # PRESERVE: db_port is asked only when the port is unchecked.
        result = self.setup_cmd(*self.arguments(), '--answer', 'db_port=6123')
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (2, '', 'ERROR: --answer: setup does not ask db_port for this checkout; nothing changed: '
                                 'drop it.\n'))


class ReservedPortTests(unittest.TestCase):
    """v0.24.0 S8 F1 (L13): two workspaces planned before either database service exists both got 5434."""
    setUp_fixture = test_setup.SetupTests.setUp
    git = test_setup.SetupTests.git
    odoo_source = test_setup.SetupTests.odoo_source
    module = test_setup.SetupTests.module
    setup_cmd = test_setup.SetupTests.setup_cmd
    tree = test_setup.SetupTests.tree
    compose_name = test_setup.SetupTests.compose_name
    plan = test_setup.SetupTests.plan
    arguments = DockerPortTests.arguments

    def setUp(self):
        self.setUp_fixture()
        # The machine's oasis state directory, outside the checkouts' scratch tree (tree() compares that one).
        self.state = Path(tempfile.mkdtemp(prefix='oasis-setup-state-')).resolve()
        self.addCleanup(shutil.rmtree, self.state, ignore_errors=True)
        self.env.pop('OASIS_STATE_DIR', None)
        self.env['XDG_STATE_HOME'] = str(self.state)
        self.registry = self.state / 'oasis' / 'ports.json'

    def config(self):
        return self.checkout / '.oasis/config/19.0'

    def apply(self, *extra):
        result = self.setup_cmd('--apply', *self.arguments(), *extra)
        self.assertEqual((result.returncode, result.stderr), (0, ''), result.stdout)
        return self.config() / 'compose.yml'

    def another_workspace(self):
        """A second clone of the fixture (same name, its own workspace in the clone), set up from scratch."""
        self.checkout = self.scratch / 'other' / 'shop'
        self.module('shop_sale', MANIFEST)
        self.git(self.checkout, 'init', '-q')
        self.git(self.checkout, 'add', '.')
        self.git(self.checkout, 'commit', '-q', '-m', 'init')

    def assert_proposes(self, port):
        before = self.tree()
        result = self.setup_cmd(*self.arguments())
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, self.plan(port) + DRY_RUN, ''))
        plan = json.loads(self.setup_cmd('--plan', '--json', *self.arguments()).stdout)
        self.assertEqual(plan['inferred']['db_port'], {'value': port, 'origin': 'a free port'})
        self.assertNotIn('db_port', plan['open'])
        self.assertEqual(self.tree(), before)

    def registered(self):
        return json.loads(self.registry.read_text())

    def test_two_workspaces_set_up_one_after_the_other_get_different_ports(self):
        first, second = free_ports(2)
        compose = self.apply()
        self.assertIn(f'\ndb_port = {first}\n', (self.config() / 'odoo.conf').read_text())
        self.assertIn(f"- '127.0.0.1:{first}:5432'\n", compose.read_text())
        self.assertEqual(self.registered(), {'format': 'oasis-ports', 'version': 1,
                                             'ports': [{'port': first, 'compose': str(compose)}]})
        self.assertEqual(self.registry.stat().st_mode & 0o777, 0o600)
        # No database service exists (no container publishes first) and first still binds: the record skips it.
        self.another_workspace()
        self.assert_proposes(second)
        other = self.apply()
        self.assertIn(f'\ndb_port = {second}\n', (self.config() / 'odoo.conf').read_text())
        self.assertIn(f"- '127.0.0.1:{second}:5432'\n", other.read_text())
        self.assertEqual(self.registered()['ports'], [{'port': first, 'compose': str(compose)},
                                                      {'port': second, 'compose': str(other)}])

    def test_a_reservation_whose_compose_file_is_gone_is_ignored(self):
        first = free_ports(1)[0]
        compose = self.apply()
        compose.unlink()
        self.another_workspace()
        self.assert_proposes(first)
        # The stale entry is dropped when the next one is recorded.
        other = self.apply()
        self.assertEqual(self.registered()['ports'], [{'port': first, 'compose': str(other)}])

    def test_a_reservation_whose_compose_file_publishes_another_port_is_ignored(self):
        first = free_ports(1)[0]
        compose = self.apply()
        compose.write_text(compose.read_text().replace(f"'127.0.0.1:{first}:5432'", "'127.0.0.1:6123:5432'"))
        self.another_workspace()
        self.assert_proposes(first)

    def test_an_unreadable_registry_is_ignored_and_replaced(self):
        first = free_ports(1)[0]
        self.registry.parent.mkdir(parents=True)
        for text in ('not json', '{"format": "oasis-ports", "version": 1, "ports": [{"port": "x"}]}', '[]'):
            with self.subTest(text=text):
                self.registry.write_text(text)
                self.assert_proposes(first)
        compose = self.apply()
        self.assertEqual(self.registered()['ports'], [{'port': first, 'compose': str(compose)}])

    def test_a_registry_that_cannot_be_written_warns_and_setup_still_applies(self):
        first = free_ports(1)[0]
        (self.state / 'oasis').write_text('a file, not the state directory')
        result = self.setup_cmd('--apply', *self.arguments())
        compose = self.config() / 'compose.yml'
        self.assertEqual((result.returncode, result.stderr),
                         (0, f'WARN: could not record port {first} of {compose} in {self.registry} (File exists): a '
                             'later setup of another workspace may propose it\n'), result.stdout)
        self.assertIn(f"- '127.0.0.1:{first}:5432'\n", compose.read_text())
        self.assertEqual((self.state / 'oasis').read_text(), 'a file, not the state directory')

    def test_a_port_the_user_answers_is_never_changed(self):
        # Docker down: the port is the question db_port, recommended past the reserved one; an answer is written as
        # given, even a reserved port.
        first, second = free_ports(2)
        self.apply()
        self.another_workspace()
        self.env.update(FAKE_DOCKER_SOCKET='active', FAKE_DOCKER_SERVICE='inactive')
        plan = json.loads(self.setup_cmd('--plan', '--json', *self.arguments()).stdout)
        self.assertEqual(plan['inferred']['db_port'], {'value': second, 'origin': 'open'})
        self.apply('--answer', f'db_port={first}')
        self.assertIn(f'\ndb_port = {first}\n', (self.config() / 'odoo.conf').read_text())

    def test_oasis_state_dir_holds_the_registry_when_set(self):
        # The state directory of install.sh (docs/install.md): OASIS_STATE_DIR, else $XDG_STATE_HOME/oasis.
        first, second = free_ports(2)
        self.env['OASIS_STATE_DIR'] = str(self.state / 'own')
        compose = self.apply()
        self.assertFalse(self.registry.exists())
        self.assertEqual(json.loads((self.state / 'own/ports.json').read_text())['ports'],
                         [{'port': first, 'compose': str(compose)}])
        self.another_workspace()
        self.assert_proposes(second)


if __name__ == '__main__':
    unittest.main()
