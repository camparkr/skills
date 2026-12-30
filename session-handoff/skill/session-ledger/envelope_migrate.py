#!/usr/bin/env python3
"""The envelope schema migration on the primary held task's envelope, where it is below 0.8.0. One other
script changes a `schema_version`: `envelope_sensitive.py`, which raises a lower one to 0.9.0 where it adds its block.

    python3 envelope_migrate.py [--clock <ISO 8601>]

    exit 0    migrated; or nothing to do: the envelope at 0.8.0 or above, the three marks of the
              completeness guard already present, no envelope, or no held task
    exit 1    refused, nothing written: a file changed under the script; the written file not
              parsing to the intended change (original bytes restored); or --clock without
              CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-facts.yaml or close-input.yaml, or any
              unexpected error, as one line with no traceback
    exit 3    a declared absence: no session id

The migration, three steps: `schema_version` set to 0.8.0; in every phase block (each
top-level `phase_<n>_<name>` mapping) and every item of a `phase_gates` list, a non-empty `date` gives
`flagged_uncertainties: unrecorded-pre-0.8.0` and an empty one `flagged_uncertainties: []`; one line
appended to `totals.outcome_notes`, as its own line after any text there, NOTE with the clock's date.
The completeness guard: where all three hold it
writes nothing; where any is missing it writes only what is missing. A `phase_gates` mapping is
passed over, as the migration reads list items. A block that already carries
`flagged_uncertainties` keeps it. Each write is an insertion proved by parsing.

Each run records its run time through `run_record.py`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'envelope_migrate.py'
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
    import re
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

DESCRIPTION = "The 0.7.0 to 0.8.0 schema migration on the primary held task's envelope."

TARGET = (0, 8, 0)
# The note the migration leaves in the envelope.
NOTE = '[{date}] Migration: schema_version 0.7.0 → 0.8.0 (the envelope schema migration).'
PHASE_BLOCK = re.compile(r'^phase_\d+_\w+$')
UNRECORDED_PRE = 'unrecorded-pre-0.8.0'


def version_tuple(value):
    return tuple(int(n) for n in re.findall(r'\d+', str(value))[:3])


def dated(block):
    date = block.get('date') if isinstance(block, dict) else None
    return date is not None and str(date).strip() != ''


def targets(document):
    """[(keys to the mapping, mark)] for every block the migration reads: each phase block that is
    a mapping, and each mapping item of a `phase_gates` list."""
    out = []
    for key, value in document.items():
        if isinstance(key, str) and PHASE_BLOCK.match(key) and isinstance(value, dict):
            out.append(([key], value))
    gates = document.get('phase_gates')
    if isinstance(gates, list):
        for n, item in enumerate(gates):
            if isinstance(item, dict):
                out.append((['phase_gates', n], item))
    return out


def run(args):
    clock = common.clock_now(args)
    _session, _folder, facts, data, _stamps = common.read_close()
    home = records.records_home(facts, data)
    if home is None:
        print('migration: no held task; nothing to do')
        return 0
    task = data['held-task-ids'][0]
    where = home.envelope(task)
    first = records.read_bytes(where)
    if first is None:
        print(f'migration: no envelope at {where}; nothing to do')
        return 0
    document = records.parsed(first, where)
    if not isinstance(document, dict):
        raise Refused(f'{where} is not a mapping')
    version = document.get('schema_version')
    if version is not None and version_tuple(version) >= TARGET:
        print(f'migration: {where} is at {version}; nothing to do')
        return 0
    text = first.decode('utf-8')
    expected = records.expect(document, lambda d: None)
    changed = []
    if version is None or version_tuple(version) < TARGET:
        node = records.node_at(records.compose(text), ['schema_version'])
        if node is not None:
            text = records.replace_span(text, node, '"0.8.0"')
        else:
            text = records.set_in_mapping(text, [], 'schema_version', '0.8.0')
        expected['schema_version'] = '0.8.0'
        changed.append('schema_version 0.8.0')
    for keys, block in targets(document):
        if 'flagged_uncertainties' in block:
            continue
        mark = UNRECORDED_PRE if dated(block) else []
        text = records.set_in_mapping(text, keys, 'flagged_uncertainties', mark)
        target = expected
        for key in keys:
            target = target[key]
        target['flagged_uncertainties'] = mark
        changed.append(f'{".".join(map(str, keys))}.flagged_uncertainties')
    totals = document.get('totals')
    notes = totals.get('outcome_notes') if isinstance(totals, dict) else None
    if not (isinstance(notes, str) and 'Migration: schema_version 0.7.0 → 0.8.0' in notes):
        line = NOTE.format(date=common.record_date(clock))
        # One line appended, after any text there.
        value = f'{notes}\n{line}' if isinstance(notes, str) and notes.strip() else line
        if isinstance(totals, dict):
            text = records.set_in_mapping(text, ['totals'], 'outcome_notes', value)
            expected['totals']['outcome_notes'] = value
        else:
            text = records.set_in_mapping(text, [], 'totals', {'outcome_notes': value})
            expected['totals'] = {'outcome_notes': value}
        changed.append('totals.outcome_notes')
    if not changed:
        print(f'migration: {where}: the three marks are present; nothing to do')
        return 0
    records.save_proved(where, first, text, expected, 'the 0.7.0 to 0.8.0 migration')
    WROTE.append(where)
    print(f'migration: {where}: {"; ".join(changed)}')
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
