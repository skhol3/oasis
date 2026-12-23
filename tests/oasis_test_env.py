"""Keep the suite away from the user's machine configuration (AGENTS.md: tests never touch a real
configuration; v0.14.0 S2, S10).

Every test module imports this module before anything else (test_bundle checks it). On import it
points XDG_CONFIG_HOME at a fresh, empty system temp directory, whatever the inherited value was, so
the machine file `$XDG_CONFIG_HOME/oasis/config.toml` resolves to scratch and is absent in the test
process and in every subprocess that inherits its environment. A test that needs a machine file sets
its own XDG_CONFIG_HOME (and HOME when it removes XDG_CONFIG_HOME). XDG_STATE_HOME gets its own scratch
directory the same way (OASIS_STATE_DIR removed). The directories are removed when the process exits. Python imports a module once per process, so the whole suite shares one directory,
and a single module run alone gets its own.

It also gives the supported Odoo series from the table (tools/odoo_versions.py), so adding a series needs no test
edit (v0.33.0 S6): SUPPORTED_SERIES in table order and SUPPORTED_TEXT, the join the tools' messages use.
"""
import atexit
import importlib.util
import os
from pathlib import Path
import shutil
import tempfile

CONFIG_HOME = Path(tempfile.mkdtemp(prefix='oasis-test-config-')).resolve()
os.environ['XDG_CONFIG_HOME'] = str(CONFIG_HOME)
atexit.register(shutil.rmtree, CONFIG_HOME, ignore_errors=True)
# The machine's oasis state directory (install.sh's backups, setup's ports.json, v0.24.0 S8 F1): XDG_STATE_HOME points
# at its own scratch directory and an inherited OASIS_STATE_DIR is dropped, so no test reads or writes the real one.
STATE_HOME = Path(tempfile.mkdtemp(prefix='oasis-test-state-')).resolve()
os.environ.pop('OASIS_STATE_DIR', None)
os.environ['XDG_STATE_HOME'] = str(STATE_HOME)
atexit.register(shutil.rmtree, STATE_HOME, ignore_errors=True)

_VERSIONS_SPEC = importlib.util.spec_from_file_location(
    'oasis_test_env_odoo_versions', Path(__file__).resolve().parents[1] / 'tools' / 'odoo_versions.py')
_versions = importlib.util.module_from_spec(_VERSIONS_SPEC)
_VERSIONS_SPEC.loader.exec_module(_versions)
SUPPORTED_SERIES = tuple(_versions.supported())
SUPPORTED_TEXT = ', '.join(SUPPORTED_SERIES)
