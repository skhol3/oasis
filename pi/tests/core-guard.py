"""The core guard for the Gentle Shell tests (v0.34.0 S3; pi/tests/core-guard.ts runs it): one JSON request per line on
stdin, one JSON answer per line on stdout ({"result": ...} or {"error": ...}).

{"classify": command}: tools/guard_bash.py classify_bash, without a session context.
{"reason": [program, root]}: tools/guard_bash.py block_reason, the core's words.
{"check": command, "cwd", "scratchDir", "home", "environment", "realpath": bool}:
  tools/guard.py check, the decision `oasis guard check` prints, with the test's facts: each effect the decision reads
  (exists, projectRoot, agentDestructive, and realpath when the test gives it) is asked of the test as
  {"call": name, "args": [...]} and answered {"value": ...} or {"error": message} (raised as OSError); no workspace
  file is found through git.
{"edit": path, "cwd", "home", "environment", "realpath": bool}: tools/guard.py check_edit, the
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
        workspace_file=lambda cwd: None,
        environment=request.get('environment') or {}, scratch_allow=None if scratch is None else '1', tmpdir=scratch)
    return effects


def check(request: dict) -> dict:
    return guard.check(request['check'], request['cwd'], effects_of(request))


def answer(request: dict):
    if 'classify' in request:
        return bash.classify_bash(request['classify'])
    if 'reason' in request:
        return bash.block_reason(*request['reason'])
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
