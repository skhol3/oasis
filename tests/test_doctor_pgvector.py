"""`oasis doctor`'s pgvector line (v0.28.0 S5): whether the database service offers the PostgreSQL extension
`vector`, which Odoo's enterprise `ai` module needs.

Odoo 19.0 and 20.0 enterprise, `ai/__init__.py:14-30`: `pgvector_is_available` runs `CREATE EXTENSION IF NOT EXISTS
vector` and raises "PostgreSQL extension 'vector' is required to enable RAG for AI agents." when the server lacks it;
`ai/__manifest__.py` runs it as the pre_init_hook, and `ai_auto_install/__init__.py:6-14` skips `ai` silently. The
line is there only when the configured enterprise source has `ai/__manifest__.py`; it is a WARN, never a FAIL (a
project may not use ai). The fixture of test_doctor: the environment's Python answers the connection probe with
FAKE_CONNECTION and the extension read (tools/db_account.py extension) with FAKE_EXTENSION, recording its arguments
outside the checkout tree.
"""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
from pathlib import Path
import shlex
import unittest

import test_doctor
import test_lifecycle as lifecycle


class DoctorPgvectorTests(unittest.TestCase):
    # test_doctor's fixture and report helpers, without inheriting (and rerunning) its tests.
    setUp_fixture = lifecycle.LifecycleTests.setUp
    doctor_fixture = test_doctor.DoctorTests.setUp
    doctor = test_doctor.DoctorTests.doctor
    tree = test_doctor.DoctorTests.tree
    expected = test_doctor.DoctorTests.expected
    not_running = test_doctor.DoctorTests.not_running
    assert_report = test_doctor.DoctorTests.assert_report

    def setUp(self):
        self.doctor_fixture()
        self.extension_log = Path(self.scratch.name) / 'extension.log'
        self.python.write_text(self.python.read_text().replace(
            '#!/bin/sh\n', '#!/bin/sh\nif [ "$4" = extension ]; then printf \'%s\\n\' "$*" >> "$FAKE_EXTENSION_LOG"; '
            'echo "${FAKE_EXTENSION:-present}"; exit 0; fi\n', 1))
        self.env['FAKE_EXTENSION_LOG'] = str(self.extension_log)
        self.enterprise = (self.root / '../../source/enterprise').resolve()
        (self.enterprise / 'ai').mkdir(parents=True)
        (self.enterprise / 'ai/__manifest__.py').write_text("{'name': 'AI', 'depends': ['mail']}\n")
        self.workspace.write_text(self.workspace.read_text().replace(
            "community = '../../source/odoo'\n", "community = '../../source/odoo'\nenterprise = '../../source/enterprise'\n"))

    def origins(self):
        return (f'PASS odoo_source_from=workspace:{self.workspace}\n'
                f'PASS enterprise_source_from=workspace:{self.workspace}\n'
                f'PASS project_environment_from=workspace:{self.workspace}\n')

    def with_pgvector(self, line, connection='ready', **changed):
        """The all-pass report with connection's postgres_connection line and line after it."""
        connection_line = {'ready': 'PASS postgres_connection', 'not_running': self.not_running(),
                           'no_driver': 'WARN postgres_connection=unchecked'}[connection]
        return self.expected(connection_line, *changed.values(), after={'postgres_connection': line})

    def missing_fix(self, major):
        compose = self.root / 'dev/compose.yml'
        start = shlex.join(['oasis', '--project', str(self.root), 'start-postgres'])
        return ('WARN pgvector=missing\n'
                f'  fix: set the image of the db service in {compose} to pgvector/pgvector:pg{major} (installing ai '
                "fails without it: \"PostgreSQL extension 'vector' is required to enable RAG for AI agents\"; "
                f'ai_auto_install skips ai without a message), then {start}')

    def test_a_service_offering_vector_passes(self):
        self.env['FAKE_CONNECTION'] = 'ready'
        self.assert_report(self.with_pgvector('PASS pgvector'))
        # The read names only the two files and the extension, through the probe's helper, never a credential.
        helper = test_doctor.ROOT / 'tools/db_account.py'
        self.assertEqual(self.extension_log.read_text(),
                         f'-I -B {helper} extension {self.conf} {self.root / "dev/.env"} vector\n')

    def test_a_service_without_vector_warns_naming_the_pgvector_image_and_start_postgres(self):
        self.env.update(FAKE_CONNECTION='ready', FAKE_EXTENSION='missing')
        # The fixture's compose image is postgres:16; doctor_failures stays 0 (a WARN).
        self.assert_report(self.with_pgvector(self.missing_fix('16')))
        compose = self.root / 'dev/compose.yml'
        for image, major in (('"docker.io/library/postgres:17.2"', '17'), ('pgvector/pgvector:pg15', '15'),
                             ('postgres', '<major>'), ('${POSTGRES_IMAGE}', '<major>')):
            with self.subTest(image=image):
                self.commands.unlink(missing_ok=True)
                compose.write_text(f'name: {test_doctor.MARKER}\nservices:\n  db:\n    image: {image}\n')
                self.assert_report(self.with_pgvector(self.missing_fix(major)))

    def test_the_major_is_read_from_the_image_of_the_database_service(self):
        # v0.28.0 L3: the major is that of the image of the database service doctor checks (DB_SERVICE, db here), not
        # of the first postgres image in the file; a db service whose image is not a postgres one keeps <major>.
        self.env.update(FAKE_CONNECTION='ready', FAKE_EXTENSION='missing')
        compose = self.root / 'dev/compose.yml'
        for services, major in (
                ('  other:\n    image: postgres:14\n  db:\n    image: postgres:17\n', '17'),
                ('  db:\n    environment:\n      IMAGE: postgres:13\n    image: pgvector/pgvector:pg16\n'
                 '  other:\n    image: postgres:14\n', '16'),
                ('  other:\n    image: postgres:14\n  db:\n    image: ${POSTGRES_IMAGE}\n', '<major>'),
                ('  other:\n    image: postgres:14\n', '<major>')):
            with self.subTest(services=services):
                self.commands.unlink(missing_ok=True)
                compose.write_text(f'name: {test_doctor.MARKER}\nservices:\n{services}')
                self.assert_report(self.with_pgvector(self.missing_fix(major)))

    def test_a_service_that_cannot_be_asked_is_unchecked(self):
        # Nothing answered, the probe could not run, or the read gave another word: not checked, never a FAIL.
        for connection, answer in (('not_running', 'present'), ('no_driver', 'present'), ('ready', 'failed'),
                                   ('ready', 'not_running'), ('ready', '')):
            with self.subTest(connection=connection, answer=answer):
                self.commands.unlink(missing_ok=True)
                self.env.update(FAKE_CONNECTION=connection, FAKE_EXTENSION=answer)
                if not answer:
                    self.python.write_text(self.python.read_text().replace('${FAKE_EXTENSION:-present}', ''))
                self.assert_report(self.with_pgvector('WARN pgvector=unchecked', connection))
        # The extension is read only when the connection is ready.
        self.extension_log.unlink()
        self.env['FAKE_CONNECTION'] = 'not_running'
        self.doctor()
        self.assertFalse(self.extension_log.exists())

    def test_without_the_connection_check_pgvector_is_unchecked(self):
        # The connection check is left out when the environment's Python failed: pgvector is not checked either.
        self.python.write_text('#!/bin/sh\nexit 1\n')
        result = self.doctor()
        self.assertNotIn('postgres_connection', result.stdout)
        self.assertIn('FAIL python=unavailable\n', result.stdout)
        self.assertIn('\nWARN pgvector=unchecked\ndoctor_failures=1\n', result.stdout)

    def test_no_line_without_the_ai_module_of_the_enterprise_source(self):
        self.env['FAKE_CONNECTION'] = 'ready'
        (self.enterprise / 'ai/__manifest__.py').unlink()
        result = self.assert_report(self.expected('PASS postgres_connection'))
        self.assertNotIn('pgvector', result.stdout)
        self.assertFalse(self.extension_log.exists())

    def test_no_line_without_an_enterprise_source(self):
        self.env['FAKE_CONNECTION'] = 'ready'
        self.workspace.write_text(self.workspace.read_text().replace("enterprise = '../../source/enterprise'\n", ''))
        self.origins = lambda: test_doctor.DoctorTests.origins(self)
        result = self.assert_report(self.expected('PASS postgres_connection'))
        self.assertNotIn('pgvector', result.stdout)
        self.assertFalse(self.extension_log.exists())


class PgvectorDocsTests(unittest.TestCase):
    def test_the_docs_describe_the_line_and_cite_the_sources(self):
        root = test_doctor.ROOT
        report = (root / 'docs/checking-environment.md').read_text()
        for text in ('`pgvector`', 'WARN pgvector=missing', 'WARN pgvector=unchecked', 'pgvector/pgvector:pg<major>',
                     "PostgreSQL extension 'vector' is required to enable RAG for AI agents", 'ai_auto_install',
                     'ai/__init__.py'):
            with self.subTest(text=text):
                self.assertTrue(text in report, text)
        self.assertTrue('pgvector/pgvector:pg<major>' in (root / 'docs/setup.md').read_text())
        self.assertTrue('pgvector' in (root / 'odoo-environment/references/project-contract.md').read_text())
        for series in ('19.0', '20.0'):
            with self.subTest(series=series):
                self.assertTrue('pgvector' in (root / f'odoo-environment/references/{series}.md').read_text())


if __name__ == '__main__':
    unittest.main()
