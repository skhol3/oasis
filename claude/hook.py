#!/usr/bin/env python3
"""The Claude Code adapter of oasis (v0.35.0 S3): a PreToolUse hook with no guard rules of its own.

Claude Code runs it from the oasis plugin (hooks/hooks.json, `python3 -I -B ${CLAUDE_PLUGIN_ROOT}/claude/hook.py`, no
shell) before a Bash call (and a Monitor command, which the Bash matcher also sends) and before an Edit, Write,
MultiEdit or NotebookEdit call. It reads the hook's JSON input on standard input and asks the core of the plugin's own
copy of the bundle, without a shell, as the Gentle Shell adapter does:

    python3 -B <plugin root>/oasis guard check --cwd <cwd> -                 (the command on standard input)
    python3 -B <plugin root>/oasis guard check --cwd <cwd> --edit <path>     (a file tool's absolute path)

and passes the core's decision (docs/agent-contract.md "oasis guard check") to Claude Code:

- deny: `permissionDecision` "deny" with the core's reason, which Claude reads; the call does not run.
- ask: `permissionDecision` "ask" with what the Tier B confirmation asks (the core's `operation` and `asks`), in every
  permission mode: Claude Code's mode decides who answers it (odd/tasks/v0.35.0.md L5).
- allow: nothing printed, exit 0. Claude Code's own permission flow applies: a hook's "allow" would skip Claude
  Code's permission prompt, and the guard grants nothing Claude Code would not.

Every failure (an input it cannot read, a tool it does not check, a core that exits non-zero, prints anything but a
decision, prints more than 1 MiB or does not answer within GUARD_TIMEOUT seconds) is exit 2 with the reason on
standard error, which blocks the call; the hook entry also sets "onFailure": "block" for a hook that cannot start or
times out. Standard library only; it runs from the plugin's directory with -I, so nothing beside it is imported.
"""
import json
import os
import subprocess
import sys
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENTRY = os.path.join(ROOT, 'oasis')
# How long the core may take, in seconds: it answers in about 65 ms; the rest is room for a loaded machine or git in a
# large checkout. The hook entry's timeout is above it.
GUARD_TIMEOUT = 10
# The most standard output the core may print: a decision is one short line; more fails closed.
STDOUT_MAX = 1024 * 1024
# The most of the core's standard error kept, and of it the most a failure repeats.
STDERR_MAX = 64 * 1024
STDERR_TAIL = 400
# The most hook input read: a Write call carries the whole file; more fails closed.
STDIN_MAX = 64 * 1024 * 1024
# The tools the hook entry's matchers send: a shell command, or a file tool and the key of its path.
SHELL_TOOLS = ('Bash', 'Monitor')
EDIT_TOOLS = {'Edit': 'file_path', 'Write': 'file_path', 'MultiEdit': 'file_path', 'NotebookEdit': 'notebook_path'}
DECISIONS = ('allow', 'ask', 'deny')
ASK_TEXT = ('command', 'label', 'answer', 'why', 'nothing', 'user')


class Failure(Exception):
    """Why the call cannot be checked: the hook exits 2 with it."""


def absolute(value) -> bool:
    return isinstance(value, str) and value.startswith('/') and '\0' not in value


def read_event(stream) -> dict:
    data = stream.read(STDIN_MAX + 1)
    if len(data) > STDIN_MAX:
        raise Failure('its input is not a PreToolUse event (more than 64 MiB)')
    try:
        event = json.loads(data.decode('utf-8'))
    except ValueError:
        raise Failure('its input is not a PreToolUse event (not JSON)') from None
    if not isinstance(event, dict):
        raise Failure('its input is not a PreToolUse event (not a JSON object)')
    if event.get('hook_event_name', 'PreToolUse') != 'PreToolUse':
        raise Failure('its input is not a PreToolUse event (hook_event_name)')
    if not absolute(event.get('cwd')):
        raise Failure('its input is not a PreToolUse event (cwd is not an absolute path)')
    if not isinstance(event.get('tool_name'), str):
        raise Failure('its input is not a PreToolUse event (tool_name)')
    if not isinstance(event.get('tool_input'), dict):
        raise Failure('its input is not a PreToolUse event (tool_input)')
    return event


def request(event: dict) -> tuple:
    """(arguments after `guard check --cwd <cwd>`, standard input) of the core's check of this call."""
    tool, tool_input = event['tool_name'], event['tool_input']
    if tool in SHELL_TOOLS:
        command = tool_input.get('command')
        try:
            data = command.encode('utf-8') if isinstance(command, str) else None
        except UnicodeEncodeError:
            data = None
        if data is None:
            raise Failure(f'{tool} has no command')
        return ['-'], data
    key = EDIT_TOOLS.get(tool)
    if key is None:
        raise Failure(f'the tool {tool} is not one the oasis guard checks')
    path = tool_input.get(key)
    if not absolute(path):
        raise Failure(f'{tool} has no absolute {key}')
    return ['--edit', path], b''


def run_core(cwd: str, arguments: list, data: bytes) -> bytes:
    """The core's standard output; raises Failure when it cannot answer."""
    try:
        child = subprocess.Popen([sys.executable, '-B', ENTRY, 'guard', 'check', '--cwd', cwd, *arguments],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd='/')
    except (OSError, ValueError) as error:
        raise Failure(f'`oasis guard check` could not start ({error})') from None
    out, err, failure = [], [b''], []

    def write():
        try:
            child.stdin.write(data)
            child.stdin.close()
        except OSError:  # a core that exits before it reads its input: its exit decides
            pass

    def read_stdout():
        size = 0
        while chunk := child.stdout.read(65536):
            size += len(chunk)
            if size > STDOUT_MAX:
                failure.append('`oasis guard check` printed more than 1 MiB on standard output')
                child.kill()
                return
            out.append(chunk)

    def read_stderr():
        while chunk := child.stderr.read(65536):
            err[0] = (err[0] + chunk)[-STDERR_MAX:]
    threads = [threading.Thread(target=target, daemon=True) for target in (write, read_stdout, read_stderr)]
    for thread in threads:
        thread.start()
    try:
        code = child.wait(timeout=GUARD_TIMEOUT)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait()
        failure.append(f'`oasis guard check` did not answer within {GUARD_TIMEOUT} s')
        code = None
    for thread in threads:
        thread.join(timeout=5)
    if failure:
        raise Failure(failure[0])
    if code != 0:
        tail = err[0].decode('utf-8', 'replace').strip()[-STDERR_TAIL:]
        raise Failure(f'`oasis guard check` exited with {code}' + (f': {tail}' if tail else ''))
    return b''.join(out)


def parse_decision(stdout: bytes) -> dict:
    """The decision the core printed (one JSON object); raises Failure when it is not one it documents."""
    try:
        decision = json.loads(stdout.decode('utf-8'))
    except ValueError:
        raise Failure('`oasis guard check` printed no JSON decision') from None

    def text(value):
        return isinstance(value, str)

    def text_or_null(value):
        return value is None or text(value)
    valid = (isinstance(decision, dict) and decision.get('decision') in DECISIONS and text(decision.get('reason'))
             and text_or_null(decision.get('operation')) and text_or_null(decision.get('program'))
             and isinstance(decision.get('programs'), list) and all(map(text, decision['programs']))
             and text_or_null(decision.get('note')) and isinstance(decision.get('asks'), list)
             and all(isinstance(ask, dict) and all(text(ask.get(key)) for key in ASK_TEXT)
                     for ask in decision['asks'])
             and (decision['decision'] != 'ask' or (decision['asks'] and text(decision.get('operation')))))
    if not valid:
        raise Failure('`oasis guard check` printed a decision it does not document')
    return decision


def answer(decision: dict):
    """The hook output of a decision; None for allow (Claude Code's own permission flow decides)."""
    if decision['decision'] == 'allow':
        return None
    if decision['decision'] == 'deny':
        reason = decision['reason']
    else:
        asks = '; '.join(f"{ask['label']}{ask['why']}" for ask in decision['asks'])
        reason = f"oasis policy, Tier B ({decision['operation']}): a person confirms it first: {asks}"
    return {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': decision['decision'],
                                   'permissionDecisionReason': reason}}


def main() -> int:
    try:
        event = read_event(sys.stdin.buffer)
        arguments, data = request(event)
        output = answer(parse_decision(run_core(event['cwd'], arguments, data)))
        if output is not None:
            sys.stdout.write(json.dumps(output) + '\n')
            sys.stdout.flush()
        return 0
    except Failure as failure:
        why = str(failure)
    except BaseException as error:  # noqa: BLE001  anything else blocks the call too
        why = f'the hook failed ({type(error).__name__}: {error})'
    sys.stderr.write(f"oasis guard: Claude Code's call was not checked: {why}. Nothing ran: the oasis guard blocks "
                     'what it cannot decide. Tell the user the guard failed; do not run it another way.\n')
    return 2


if __name__ == '__main__':
    sys.exit(main())
