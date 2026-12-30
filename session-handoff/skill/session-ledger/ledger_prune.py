#!/usr/bin/env python3
"""Run the subagent ledger's prune of this session's copies, and record what it did.

    python3 ledger_prune.py [--clock <ISO 8601>]

    exit 0    the reader pruned, or had nothing to prune (its exit 0); or it found no ledger file or
              no call record for the session (its exit 3), recorded and printed as not run, so the
              close goes on
    exit 1    the reader refused its input (its exit 1; an older reader, which does not
              know --prune, among them) or refused the prune, deleting nothing (its exit 5); or an
              argument refused, or --clock without CLOSE_TOOLS_TEST=1
    exit 2    cannot run: the reader could not run (its exit 2) or did not finish (its exit 6), or
              exited with a code it does not have; `paths.CALL_READER` absent; no git
              repository; or any unexpected error, as one line with no traceback
    exit 3    a declared absence: no session id

The call: `python3 <paths.CALL_READER> --session <id> --ledger <the folder of
paths.ledger_file(<id>)> --prune`, from `paths.REPO_ROOT`, its exit code read from its own process. `--ledger` names the
folder backfill_sha.py commits from, so the prune and the commit act on one
ledger. It runs after session_log_entry.py and before backfill_sha.py, so the witness line the prune
writes rides the backfill commit with the ledger.

What it prints: on the reader's 0, `ledger prune: removed <n>, fingerprinted <n>, already missing <n>`;
on its 3, `ledger prune: not run: <its reason> (calls.py exit 3)`; on 1, 2, 5 or 6, `ledger prune:
halted: calls.py --prune exited <n>: <its reason, or its standard error on one line>`. Its run-time
row carries the reader's outcome as `counts`: `{removed, fingerprinted_from_copies, already_missing,
exit}`, `exit` the reader's code, each count `unrecorded (<why>)` where the output gave none. `wrote`:
the ledger file where its bytes changed during the run and it lies inside this repository;
otherwise `[]`. A re-run finds the copy folder gone; the reader exits 0, removing nothing.

Each run records its run time through `run_record.py`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'ledger_prune.py'
EXIT_REFUSED = 1
EXIT_CANNOT_RUN = 2
EXIT_ABSENT = 3


def _unexpected(exc):
    """An exception this script does not raise on purpose is 'cannot run'. One line
    on standard error naming its type, message, file and line, never a traceback; returns 2."""
    last = exc.__traceback__
    while last is not None and last.tb_next is not None:
        last = last.tb_next
    where = (f'{last.tb_frame.f_code.co_filename}:{last.tb_lineno}' if last is not None
             else 'unknown')
    message = ' '.join(str(exc).split())
    print(f'{SCRIPT}: cannot run: unexpected {type(exc).__name__}: {message} ({where})',
          file=sys.stderr)
    return EXIT_CANNOT_RUN


def _import_failed(exc):
    """A failed import is an unexpected error too: its one line, then the run-time row where
    `run_record.py` itself imports, then exit 2."""
    import time as clock
    started = clock.perf_counter()
    code = _unexpected(exc)
    try:
        import run_record as recorder
    except Exception:
        sys.exit(code)
    recorder.record(SCRIPT, started, code, [])
    sys.exit(code)


try:
    import argparse
    import time
    import json
    import subprocess
    from close_stamp import child_env, child_text, read_session_id
    import close_common as common
    import paths
    import run_record
    from close_stamp import Absent, CannotRun, Refused
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote, in the order written, for its run-time row.
WROTE = []
# Further fields of this run's row, where the script has one.
ROW_EXTRA = {}

DESCRIPTION = "Run the subagent ledger's prune of this session's copies, and record what it did."

HALT_TO = {1: 1, 5: 1, 2: 2, 6: 2}


def one_line(text):
    return ' '.join(str(text or '').split())


def counted(output, key):
    value = output.get(key) if isinstance(output, dict) else None
    if isinstance(value, list):
        return len(value)
    if isinstance(value, int):
        return value
    return 'unrecorded (calls.py --prune printed no ' + key + ')'


def reason_of(output, said):
    for key in ('refused', 'not_removed'):
        item = output.get(key) if isinstance(output, dict) else None
        if isinstance(item, dict) and item.get('reason'):
            return one_line(item['reason'])
    return one_line(said) or 'no reason printed'


def run(args):
    common.clock_now(args)
    session_id = read_session_id()
    reader = paths.CALL_READER
    if not reader.is_file():
        raise CannotRun(f'the subagent ledger reader is not at {reader}')
    ledger = paths.ledger_file(session_id)
    before = ledger.read_bytes() if ledger.is_file() else None
    command = [sys.executable, str(reader), '--session', session_id, '--ledger', str(ledger.parent),
               '--prune']
    try:
        done = subprocess.run(command, cwd=str(paths.REPO_ROOT), capture_output=True,
                              env=child_env())
    except OSError as exc:
        raise CannotRun(f'calls.py could not be started: {exc}')
    code = done.returncode
    said = child_text(done.stderr)
    output = None
    text = child_text(done.stdout).strip()
    if text:
        try:
            output = json.loads(text.splitlines()[-1])
        except ValueError:
            output = None
    ROW_EXTRA['counts'] = {'removed': counted(output, 'removed'),
                           'fingerprinted_from_copies': counted(output, 'fingerprinted_from_copies'),
                           'already_missing': counted(output, 'already_missing'), 'exit': code}
    after = ledger.read_bytes() if ledger.is_file() else None
    if after != before and paths.is_inside(ledger, paths.REPO_ROOT):
        WROTE.append(ledger)
    if code == 0:
        counts = ROW_EXTRA['counts']
        print(f'ledger prune: removed {counts["removed"]}, fingerprinted '
              f'{counts["fingerprinted_from_copies"]}, already missing {counts["already_missing"]}')
        return 0
    if code == 3:
        print(f'ledger prune: not run: {reason_of(output, said)} (calls.py exit 3)')
        return 0
    if code in HALT_TO:
        print(f'ledger prune: halted: calls.py --prune exited {code}: {reason_of(output, said)}')
        if HALT_TO[code] == 1:
            raise Refused(f'calls.py --prune exited {code}: {reason_of(output, said)}')
        raise CannotRun(f'calls.py --prune exited {code}: {reason_of(output, said)}')
    raise CannotRun(f'calls.py --prune exited {code}, a code it does not have: {one_line(said)}')


class _Parser(argparse.ArgumentParser):
    """An argument error is a refusal on input, exit 1, not argparse's exit 2."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print(f'{self.prog}: refused: {message}', file=sys.stderr)
        sys.exit(EXIT_REFUSED)


def _exit_code(exc):
    """The code a SystemExit carries, as the process would report it."""
    if exc.code is None:
        return 0
    return exc.code if isinstance(exc.code, int) else 1


def _run(argv):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except (AttributeError, ValueError):
        pass
    parser = _Parser(prog=SCRIPT, description=DESCRIPTION)
    parser.add_argument('--clock', help='pin the time; tests only, needs CLOSE_TOOLS_TEST=1')
    args = parser.parse_args(argv)
    try:
        return run(args)
    except Refused as exc:
        print(f'{SCRIPT}: refused: {exc}', file=sys.stderr)
        return EXIT_REFUSED
    except CannotRun as exc:
        print(f'{SCRIPT}: cannot run: {exc}', file=sys.stderr)
        return EXIT_CANNOT_RUN
    except Absent as exc:
        print(f'{SCRIPT}: absent: {exc}', file=sys.stderr)
        return EXIT_ABSENT


def main(argv=None):
    started = time.perf_counter()
    code = 1
    try:
        code = _run(argv)
    except SystemExit as exc:
        code = _exit_code(exc)
    except Exception as exc:  # an unexpected error is 'cannot run'
        code = _unexpected(exc)
    finally:
        run_record.record(SCRIPT, started, code, WROTE, **ROW_EXTRA)
    return code


if __name__ == '__main__':
    sys.exit(main())
