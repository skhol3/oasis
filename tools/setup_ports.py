"""The PostgreSQL ports setup gave other workspaces of this machine (v0.24.0 S8 F1).

A port is free on 127.0.0.1 and no container publishes it until a workspace's database service exists: two
workspaces planned before either `setup-postgres` both got the same port. setup --apply records the port of each
compose file it creates in ports.json of the machine's oasis state directory (the one of install.sh:
$OASIS_STATE_DIR, else $XDG_STATE_HOME/oasis, else ~/.local/state/oasis; a relative value is ignored), and a later
setup skips a recorded port. A record is never trusted blindly: it counts only while its compose file exists and
still publishes that port to 5432 (read as setup reads a kept compose file); otherwise it is stale, ignored, and
dropped when the next port is recorded. An unreadable ports.json is ignored and replaced by the next record.

    {"format": "oasis-ports", "version": 1, "ports": [{"port": 5434, "compose": "/abs/compose.yml"}]}
"""
import fcntl
import json
import os
from pathlib import Path
import tempfile

FORMAT = {'format': 'oasis-ports', 'version': 1}
NAME = 'ports.json'


def state_dir() -> Path:
    """The machine's oasis state directory, as install.sh resolves it (docs/install.md)."""
    own = os.environ.get('OASIS_STATE_DIR', '')
    if os.path.isabs(own):
        return Path(own)
    base = os.environ.get('XDG_STATE_HOME', '')
    if not os.path.isabs(base):
        base = os.path.join(os.path.expanduser('~'), '.local', 'state')
    return Path(base) / 'oasis'


def registry() -> Path:
    return state_dir() / NAME


def entries(path: Path) -> list[dict]:
    """The well-formed records of path; [] when it is missing or unreadable (never trusted, only checked)."""
    try:
        document = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError, ValueError):
        return []
    if not isinstance(document, dict) or not isinstance(document.get('ports'), list):
        return []
    return [entry for entry in document['ports']
            if isinstance(entry, dict) and isinstance(entry.get('port'), int) and not isinstance(entry['port'], bool)
            and 1 <= entry['port'] <= 65535 and isinstance(entry.get('compose'), str)
            and os.path.isabs(entry['compose'])]


def live(entry: dict, published_port) -> bool:
    """True while the record's compose file exists and still publishes its port (published_port reads it)."""
    compose = Path(entry['compose'])
    return compose.is_file() and published_port(compose) == entry['port']


def reserved(published_port) -> set[int]:
    """The ports other workspaces' compose files, recorded by setup, still publish."""
    return {entry['port'] for entry in entries(registry()) if live(entry, published_port)}


def reserve(port: int, compose: Path, published_port):
    """Record that compose publishes port: under a lock of the state directory, the live records of other compose
    files are kept, then the file is replaced whole (mode 0600). Raises OSError when it cannot be written."""
    directory = state_dir()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    compose = str(Path(compose).absolute())
    descriptor = os.open(directory, os.O_RDONLY)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        path = directory / NAME
        kept = [entry for entry in entries(path) if entry['compose'] != compose and live(entry, published_port)]
        data = json.dumps({**FORMAT, 'ports': [*kept, {'port': port, 'compose': compose}]}, indent=2) + '\n'
        handle, temporary = tempfile.mkstemp(prefix='.ports-', dir=directory)
        try:
            with os.fdopen(handle, 'w', encoding='utf-8') as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
        except BaseException:
            if os.path.lexists(temporary):
                os.unlink(temporary)
            raise
    finally:
        os.close(descriptor)
