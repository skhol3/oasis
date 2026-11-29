"""setup's PostgreSQL port and docker's containers (v0.22.0 S7, T9; v0.21.0 L12).

A port that only probes free on 127.0.0.1 may belong to a stopped container, or to one docker starts later: setup asks
docker for the ports every container publishes, running or not, and never starts docker. When docker is down (its
socket would start it on demand) or does not answer, the port is unchecked: the plan says so and asks it (the question
db_port). The fixture is tests/test_setup.py's, with its fake docker and systemctl.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import json
import socket
import unittest

import test_setup
from test_setup import CREATE, DRY_RUN, OPEN_PLAN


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


if __name__ == '__main__':
    unittest.main()
