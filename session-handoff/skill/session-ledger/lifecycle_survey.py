#!/usr/bin/env python3
"""Write the input's survey answers into this close's own lifecycle entry.

    python3 lifecycle_survey.py [--clock <ISO 8601>]

    exit 0    written; or the input carries no `survey-answers`; or the entry already holds the
              same answers; or no held task, the session-log entry carrying the survey
    exit 1    refused, nothing written: no lifecycle, or no entry of this close in it (the records
              tool or invocation_records.py writes it first); the entry holding other answers (the
              file named); a file changed under the script, or a write not parsing to the intended
              change (original bytes restored); or --clock without CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-facts.yaml, close-input.yaml or
              close-stamps.yaml, or any unexpected error, as one line with no traceback
    exit 3    a declared absence: no session id

The write: `survey:`, the answers verbatim by `yaml.safe_dump`, in this close's own lifecycle entry
(an entry of this session the file at its base does not hold), the last such entry.

Each run records its run time through `run_record.py`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'lifecycle_survey.py'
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
    import records_common as records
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

DESCRIPTION = "Write the input's survey answers into this close's own lifecycle entry."

def run(args):
    common.clock_now(args)
    session_id, _folder, facts, data, stamps = common.read_close()
    answers = data.get('survey-answers')
    if answers is None:
        print('survey: the input carries no survey-answers; nothing to write')
        return 0
    home = records.records_home(facts, data)
    if home is None:
        print('survey: no task: the session-log entry carries the survey (session_log_entry.py)')
        return 0
    where = home.lifecycle(data['held-task-ids'][0])
    first = records.read_bytes(where)
    if first is None:
        raise Refused(f'no lifecycle at {where}; the records tool or invocation_records.py writes '
                      'this close\'s entry first')
    document = records.parsed(first, where)
    base = records.at_base(stamps, records.claim_of(where))
    mine = records.own_indexes(document, base, session_id)
    if not mine:
        raise Refused(f'{where} holds no entry of this close; invocation_records.py writes it first')
    key, entries = records.list_of(document)
    index = mine[-1]
    entry = entries[index]
    if 'survey' in entry:
        if entry['survey'] == answers:
            print(f'survey: {where}: this close\'s entry already holds the answers; skipped')
            return 0
        raise Refused(f'{where}: this close\'s entry holds other survey answers; one close writes '
                      'one survey')
    text = records.set_in_mapping(first.decode('utf-8'), [key, index], 'survey', answers)
    expected = records.expect(document, lambda d: d[key][index].__setitem__('survey', answers))
    records.save_proved(where, first, text, expected, 'the survey block')
    WROTE.append(where)
    print(f'survey: {where}: written')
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
        run_record.record(SCRIPT, started, code, WROTE, **ROW_EXTRA)
    return code


if __name__ == '__main__':
    sys.exit(main())
