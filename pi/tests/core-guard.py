"""The core guard for the Gentle Shell tests (v0.34.0 S3; pi/tests/core-guard.ts runs it): one JSON request per line on
stdin, one JSON answer per line on stdout ({"result": ...} or {"error": ...}).

{"classify": command, "context": null | spec}: tools/guard_bash.py classify_bash, with a session context given as
  data: {"cwd", "home", "files": [path, ...] or true (every path exists), "settingFiles"?: [path, ...],
  "settingNames"?: [name, ...]} (a bash write reaches a setting file when its path is listed, or, when the text does
  not tell the path, when its name is).
{"reason": [program, root]}: tools/guard_bash.py block_reason, the core's words.
{"everywhere": program}: tools/guard_bash.py blocked_everywhere.
{"check": command, "cwd", "scratchDir", "home", "environment", "realpath": bool, "workspaceFile": bool}:
  tools/guard.py check, the decision `oasis guard check` prints, with the test's facts: each effect the decision reads
  (exists, projectRoot, agentDestructive, realpath and workspaceFile when the test gives them) is asked of the test as
  {"call": name, "args": [...]} and answered {"value": ...} or {"error": message} (raised as OSError).
{"edit": path, "cwd", "home", "environment", "realpath": bool, "workspaceFile": bool}: tools/guard.py check_edit, the
  decision `oasis guard check --edit` prints (v0.35.0 S1), with the test's facts asked the same way.
"""
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location('oasis_guard', ROOT / 'tools/guard.py')
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)
bash = guard.bash


def send(answer: dict) -> None:
    sys.stdout.write(json.dumps(answer) + '\n')
    sys.stdout.flush()


def context(spec):
    if spec is None:
        return None
    files = spec.get('files') or ()
    exists = (lambda path: True) if files is True else (lambda path, known=frozenset(files): path in known)
    setting_file = None
    if 'settingFiles' in spec:
        paths, names = frozenset(spec['settingFiles']), frozenset(spec.get('settingNames') or ())

        def setting_file(path, word):
            if path is None:
                return word if word[word.rfind('/') + 1:] in names else None
            return path if path in paths else None
    return bash.GuardContext(cwd=spec['cwd'], home=spec['home'], exists=exists, setting_file=setting_file)


def asked(name: str):
    def call(*args):
        send({'call': name, 'args': list(args)})
        answer = json.loads(sys.stdin.readline())
        if 'error' in answer:
            raise OSError(answer['error'])
        return answer.get('value')
    return call


def effects_of(request: dict):
    scratch = request.get('scratchDir')
    effects = guard.Effects(
        home=request['home'], exists=asked('exists'), project_root=asked('projectRoot'),
        agent_destructive=asked('agentDestructive'), realpath=asked('realpath') if request.get('realpath') else None,
        workspace_file=asked('workspaceFile') if request.get('workspaceFile') else None,
        environment=request.get('environment') or {}, scratch_allow=None if scratch is None else '1', tmpdir=scratch)
    return effects


def check(request: dict) -> dict:
    return guard.check(request['check'], request['cwd'], effects_of(request))


def answer(request: dict):
    if 'classify' in request:
        return bash.classify_bash(request['classify'], context(request.get('context')))
    if 'reason' in request:
        return bash.block_reason(*request['reason'])
    if 'everywhere' in request:
        return bash.blocked_everywhere(request['everywhere'])
    if 'edit' in request:
        return guard.check_edit(request['edit'], request['cwd'], effects_of(request))
    return check(request)


def main() -> None:
    while True:
        line = sys.stdin.readline()
        if not line:
            return
        if not line.strip():
            continue
        try:
            send({'result': answer(json.loads(line))})
        except Exception as error:  # reported to the test, which fails on it
            send({'error': f'{type(error).__name__}: {error}'})


if __name__ == '__main__':
    main()
