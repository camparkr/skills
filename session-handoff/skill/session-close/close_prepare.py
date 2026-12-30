#!/usr/bin/env python3
"""Run the half of a scripted close that comes before the dispatches: stamp the close's start, derive the
facts, write the memory delta, and stamp the memory brief where the reviewer dispatch still runs.

    python3 close_prepare.py [--clock <ISO 8601>]

    exit 0    every step ran and exited 0
    exit 1    refused before any step: close-input.yaml is missing (its path named); no
              procedure-read stamp, or one naming another version of session-close/session-close.md
              (both sha256 values named); a reflection in the close and no `reflection-at-close finished`
              stamp, or one taken on another text; the folder of a close that has ended; or --clock without
              CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, a close-input.yaml that does not read as YAML, a step that
              could not be started, or any
              unexpected error, as one line with no traceback
    exit 3    a declared absence: no session id
    otherwise the exit code of the step that stopped the run, printed as `stopped at <script>:
              exit <code>`

Before any step it checks the procedure-read stamp: close-stamps.yaml's
`procedure-read-sha256`, which `close_stamp.py procedure-read` records as the parent opens
`session-close/session-close.md`, must equal the file's sha256 now. Run again, it needs no fresh
stamp unless the file has changed.

Then it checks the reflection. A close that carries one, in the input's
`reflection` or `reflection-entries` or in an agent-ethics entries file, must hold the
`reflection-at-close-finished` stamp, which `close_stamp.py` refuses while the reviewer's review of the authored
prose is not on file. A close with no reflection needs no stamp. The stamp must be of the reflection as it is now,
by the digest taken with it. close_finish.py makes the same
check.

Before either, and before the input is looked for, the folder of a close that has ended is refused: it holds
`close-finished`, and that close's base, facts and run-time rows.

The steps, in order, each `python3 <paths.script(script)>`, its exit code read from its own
process: `close_stamp.py close started` (which records the close base), `close_derive.py`, `close_facts.py`,
`memory_write.py`, and `stamp_memory_brief.py` only where memory_write.py exits 3 (no agent-ethics entries file) or the
input's m7-discovered is true (the reviewer then does the hollow-pass correction alone). Where memory_write.py exits 0
and m7-discovered is not true, no brief is stamped: the script has written the memory delta and its manifest. The first
other non-zero exit stops the run. A `close_stamp.py` step whose key is
already in close-stamps.yaml prints `close started already stamped at <clock>; not stamped again`
and the run goes on, since close_stamp.py refuses a second stamp; every other step's re-entry is
its own. So a run stopped at a step that asks the parent something is run again whole once the
parent has answered. Given `--clock`, each step is passed the same `--clock`.

Where a brief is stamped, the parent then dispatches the reviewer with it, re-dispatches it with its same
brief where it fails, adds `reviewer-manifest` and `commit-message` to close-input.yaml, and runs
close_finish.py; where none is, it adds `commit-message` where close_derive.py could not read it, and
runs close_finish.py.

Each run records its run time through `run_record.py`, `wrote` empty: the steps record their
own writes. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'close_prepare.py'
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
    import subprocess
    import time

    import close_common as common
    import memory_common
    import paths
    import run_record
    import close_stamp
    from close_stamp import Absent, CannotRun, Refused, child_env, read_session_id
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote: none of its own.
WROTE = []

DESCRIPTION = "Run the scripted close's steps before the reviewer dispatch."
# The order: close_prepare.py's half; close_derive.py reads the input fields a script can read.
STEPS = (
    ('close_stamp.py', ('close', 'started')),
    # The input fields a script can read, before the facts that check them.
    ('close_derive.py', ()),
    ('close_facts.py', ()),
)
# The memory delta, written by a script from the agent-ethics entries file. Exit 3 is its
# declared absence of that file; the brief is then stamped and the reviewer dispatched.
MEMORY_WRITE = 'memory_write.py'
BRIEF = (('stamp_memory_brief.py', ()),)


def check_procedure_read(session_id):
    """The procedure-read stamp: refused where it is missing or its
    sha256 differs from the parent procedure's now, naming both."""
    rel = close_stamp.procedure_rel()
    _raw, stamps = close_stamp.read_stamps(paths.stamps_file(session_id))
    recorded = stamps.get(close_stamp.PROCEDURE_DIGEST)
    if not recorded:
        raise Refused(f'close-stamps.yaml holds no procedure-read stamp for {rel}; the parent runs '
                      f'`close_stamp.py procedure-read` as it opens {rel}, before close_prepare.py')
    now = close_stamp.procedure_digest()
    if recorded != now:
        raise Refused(f'{rel} has changed since the parent read it: the stamp records sha256 '
                      f'{recorded}, the file is now {now}; re-read it and run `close_stamp.py '
                      'procedure-read` again')
    print(f'procedure-read: {rel} matches its stamp ({now})')


FINISHED = close_stamp.REFLECTION_FINISHED


def check_reflection_finished(session_id, data):
    """Refused where the close carries a reflection and holds no FINISHED stamp, or
    one taken on another text than the reflection's now, naming where the reflection is. close_stamp.py gives that
    stamp only once the review is on file, so this makes the review a condition of every close that reflects.
    close_finish.py calls it too, so a reflection changed or first added after Prepare is refused there."""
    _raw, stamps = close_stamp.read_stamps(paths.stamps_file(session_id))
    finished = stamps.get(FINISHED)
    if finished and stamps.get(close_stamp.REFLECTION_DIGEST) == memory_common.reflection_digest(session_id, data):
        return
    entries = memory_common.entries_file(session_id)
    held = [f"the input's {name}" for name in ('reflection', memory_common.INPUT_ENTRIES)
            if (data.get(name).strip() if isinstance(data.get(name), str) else data.get(name))]
    held += [str(entries)] if entries.is_file() else []
    if held and finished:
        review = stamps.get(close_stamp.REFLECTION_REVIEW)
        raise Refused(f'the reflection ({", ".join(held)}) is not the text stamped {FINISHED} at {finished} '
                      + (f'on the review at {review}' if review else 'with no review recorded')
                      + '. Where the change stands, stamp the review brief again, have the changed prose reviewed '
                        '(session-review/session-review.md) and confirmed, and run `close_stamp.py '
                        'reflection-at-close finished` again. Where it does not, put the confirmed text back')
    if held:
        raise Refused(f'this close carries a reflection ({", ".join(held)}) and close-stamps.yaml holds no '
                      f'{FINISHED} stamp; have the authored prose reviewed (session-review/session-review.md), '
                      'then run `close_stamp.py reflection-at-close finished`, and run this script again')


def run(args):
    clock = common.clock_now(args) if args.clock is not None else None
    session_id = read_session_id()
    close_stamp.refuse_ended(session_id, close_stamp.read_stamps(paths.stamps_file(session_id))[1])
    where = paths.close_folder(session_id) / common.INPUT_NAME
    if not where.is_file():
        raise Refused(f'{where} is missing; the parent writes close-input.yaml before the close '
                      'scripts run')
    check_procedure_read(session_id)
    check_reflection_finished(session_id, common.read_yaml(where, 'the parent writes it'))
    common.say_skipped(('costs', MEMORY_WRITE))
    code = common.run_steps(STEPS, clock, session_id, 'close_prepare')
    if code != 0 or not common.keeps_memory():
        return code
    # Read before the memory write, which adds reviewer-manifest to the input.
    m7 = common.read_yaml(where, 'the parent writes it').get('m7-discovered') is True
    name = paths.reviewer()
    code = memory_write(clock)
    if code == EXIT_ABSENT:
        print(f'close_prepare: no agent-ethics entries file and no reflection-entries in the input; the {name} '
              f'brief is stamped and {name} dispatched as before', flush=True)
    elif code != 0:
        print(f'stopped at {MEMORY_WRITE}: exit {code}', file=sys.stderr, flush=True)
        return code
    elif m7:
        print(f'close_prepare: {MEMORY_WRITE} wrote the memory delta; m7-discovered is true, so the '
              f'{name} brief is stamped and {name} dispatched for the hollow-pass correction alone',
              flush=True)
    else:
        print(f'close_prepare: {MEMORY_WRITE} wrote the memory delta and its manifest into '
              f'reviewer-manifest; no brief is stamped and {name} is not dispatched', flush=True)
        return 0
    return common.run_steps(BRIEF, clock, session_id, 'close_prepare')


def memory_write(clock):
    """memory_write.py's exit code, read from its own process."""
    command = common.step_command(MEMORY_WRITE, (), clock)
    print(f'close_prepare: running {MEMORY_WRITE}', flush=True)
    sys.stderr.flush()
    try:
        done = subprocess.run(command, cwd=str(paths.REPO_ROOT), env=child_env())
    except OSError as exc:
        raise CannotRun(f'{MEMORY_WRITE} could not be started: {exc}')
    return done.returncode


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
    parser.add_argument('--clock', help='pin the time; tests only, needs CLOSE_TOOLS_TEST=1; '
                        'passed to every step that reads a clock')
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
        run_record.record(SCRIPT, started, code, WROTE)
    return code


if __name__ == '__main__':
    sys.exit(main())
