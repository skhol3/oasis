"""The GitHub Actions workflow (v0.17.0 S4): the Odoo 15 Python job runs tests that exist and fails when one
of them skips; every job has a timeout. Read as text: no YAML parser is needed."""
import oasis_test_env  # noqa: F401  first: XDG_CONFIG_HOME is scratch (tests/oasis_test_env.py)
import importlib
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / '.github/workflows/tests.yml'


def jobs(text):
    """{job name: its lines} of the workflow's jobs: table."""
    found, name = {}, None
    for line in text.split('\n')[text.split('\n').index('jobs:') + 1:]:
        match = re.fullmatch(r'  ([A-Za-z0-9_-]+):', line)
        if match:
            name = match.group(1)
            found[name] = []
        elif name is not None:
            found[name].append(line)
    return {key: '\n'.join(lines) for key, lines in found.items()}


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.jobs = jobs(WORKFLOW.read_text())

    def test_every_job_has_a_timeout(self):
        self.assertEqual(sorted(self.jobs), ['go', 'odoo15-python', 'suite'])
        for name, body in self.jobs.items():
            with self.subTest(job=name):
                self.assertRegex(body, r'(?m)^    timeout-minutes: [1-9][0-9]*$')

    def test_the_go_job_checks_the_tui_with_the_go_version_of_its_module(self):
        # v0.38.0 S8: the Python suite never builds the program of `oasis tui`.
        body = self.jobs['go']
        self.assertRegex(body, r'(?m)^          go-version-file: tui/go\.mod$')
        self.assertRegex(body, r'(?m)^        working-directory: tui$')
        self.assertIn('gofmt -l .', body)
        self.assertRegex(body, r'(?m)^ +(run: )?go vet \./\.\.\.$')
        self.assertRegex(body, r'(?m)^ +(run: )?go test -race \./\.\.\.$')

    def test_the_odoo15_job_fails_when_a_test_skips(self):
        self.assertIn("if grep -n 'skipped' \"$RUNNER_TEMP/odoo15-python.log\"; then", self.jobs['odoo15-python'])

    def test_the_odoo15_job_runs_tests_that_exist(self):
        body = self.jobs['odoo15-python']
        names = re.findall(r'^ +(test_[a-z_0-9]+\.[A-Za-z]+Tests(?:\.test_[a-z_0-9]+)?) \\$', body, re.M)
        # v0.22.0 S5: the audit and lock comparison tests went with audit-dependencies and the locks.
        self.assertEqual(names, [
            'test_dev_users.DevelopmentUsersTests.test_the_runner_works_with_an_odoo_15_python',
            'test_dependencies.DependenciesTests.test_the_helper_runs_with_an_odoo_15_python',  # v0.22.0 S6
        ])
        for name in names:
            with self.subTest(test=name):
                module, cls, *method = name.split('.')
                case = getattr(importlib.import_module(module), cls)
                self.assertTrue(issubclass(case, unittest.TestCase))
                if method:
                    self.assertTrue(callable(getattr(case, method[0], None)), name)


if __name__ == '__main__':
    unittest.main()
