#!/usr/bin/env python3
"""Delete every close brief carrying a held task id.

    python3 remove_briefs.py [--clock <ISO 8601>]

    exit 0    every matching brief deleted, each printed; or none to delete
    exit 1    a delete was refused: each refusal reported after every delete was tried, never
              retried; or --clock without CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-input.yaml, or any unexpected error, as
              one line with no traceback
    exit 3    a declared absence: no session id

Where: the reviewer's delegation folder, `<ROLES_DIR>/<group>/<reviewer>/delegation/`, where `stamp-close-briefs.sh`
writes the briefs whichever role invokes the close, since a delegation goes to the receiving role's folder. Which: each
file named `*-<held task id>-close-brief.md`, or a leftover of the older
`*-<held task id>-close-brief-<suffix>.md`; at a close holding no task, the invoking
role's `<date>-<reviewer>-none-close-brief.md`, or such a leftover,
of this close's date, another date's kept. A brief is
never a claimed path, so the run writes no record and its `wrote` is empty.

Each run records its run time through `run_record.py`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'remove_briefs.py'
NO_TASK = 'none'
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
    import os
    import re
    import time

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

# The brief's folder: the receiving role's delegation folder.
BRIEF_FOLDER = 'delegation'

DESCRIPTION = 'Delete every close brief carrying a held task id.'


def brief_of(name, task):
    """Whether a file name is a close brief for the task: `-<task>-close-brief.md`, as the stamper names it,
    or a leftover of the older `-<task>-close-brief-<suffix>.md`."""
    return re.search(rf'-{re.escape(task)}-close-brief(?:-[^/\\]*)?\.md$', name) is not None


def run(args):
    common.clock_now(args)
    _session, _folder, _facts, data, stamps = common.read_close(need_facts=False)
    figure = str(data.get('invoking-figure') or '').strip()
    held = [t for t in data.get('held-task-ids') or [] if isinstance(t, str) and t]
    # The brief is a delegation to the reviewer, in the reviewer's delegation folder whichever role invokes the close.
    reviewer = paths.reviewer_word()
    folder = paths.figure_folder(reviewer) / BRIEF_FOLDER
    if held:
        found = sorted(p for p in folder.glob('*-close-brief*.md')
                       if any(brief_of(p.name, task) for task in held)) if figure else []
    else:
        # A close holding no task stamps `<date>-<reviewer>-none-close-brief.md`;
        # this close's date is its start's day, the session-date the stamper names the brief by.
        started = stamps.get('close-started')
        date = common.record_date(started) if started else ''
        found = sorted(p for p in folder.glob(f'{date}-{reviewer}-{NO_TASK}-close-brief*.md')
                       if brief_of(p.name, NO_TASK)) if figure and date else []
    if not found:
        print(f'briefs: none to delete in {folder}')
        return 0
    refused = []
    for brief in found:
        try:
            brief.unlink()
        except OSError as exc:
            refused.append(f'{brief}: {exc}')
            print(f'briefs: could not delete {brief}: {exc}', file=sys.stderr)
            continue
        print(f'briefs: deleted {brief}')
    if refused:
        raise Refused(f'{len(refused)} brief(s) not deleted, not retried: ' + '; '.join(refused))
    return 0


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
        run_record.record(SCRIPT, started, code, WROTE)
    return code


if __name__ == '__main__':
    sys.exit(main())
