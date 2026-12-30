#!/usr/bin/env python3
"""Land the session's flagged uncertainties and their dispositions in the envelope, keyed on `u_id`.

    python3 envelope_uncertainties.py [--clock <ISO 8601>]

    exit 0    written; or every item and disposition already stands (a re-entry); or no items and
              no dispositions; or no held task
    exit 1    refused, nothing written: the current phase block's list reading
              `unrecorded-pre-0.8.0`, or the block absent; no envelope where there is something to
              write; a file changed under the script, or a write not parsing to the intended
              change (original bytes restored); or --clock without CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-facts.yaml or close-input.yaml, or any
              unexpected error, as one line with no traceback
    exit 3    a declared absence: no session id

The items are `close_common.numbered_uncertainties`, the one numbering the kickoff and the session
log also take. The current phase block is the one invocation_records.py writes: the register's
envelope phase for the invoking role, or the input's `envelope-phase`.

Write 1. For each item, a phase block (or a `phase_gates` list item) whose `flagged_uncertainties`
holds its `u_id` takes the item's `claim`, `why_unverifiable` and `resolution_path` in place of its
own, the `u_id` unchanged and no entry added; otherwise the item is appended to the current block as
`{u_id, claim, why_unverifiable, resolution_path, flagged_by, disposition: null, disposition_by:
null}`.

Write 2. For each `{u-id, disposition, basis}` of `uncertainty-dispositions`: a matching
entry with `disposition` null takes `disposition` and `disposition_by` (the invoking role); one
already holding the same value is skipped; one holding another value is left and gains a
`disposition_note`, the earlier session written as an absence. Where it already holds a note, the new
one is appended as its own line and the earlier text kept; a note
already holding the line is skipped. A `u-id` in no block is appended to
the current block with a note that it is another task's. `basis` is not written to the envelope.
A `phase_gates` mapping is passed over.

Each run records its run time through `run_record.py`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'envelope_uncertainties.py'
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

DESCRIPTION = "Land the session's flagged uncertainties and dispositions in the envelope by u_id."

UNRECORDED_PRE = 'unrecorded-pre-0.8.0'
CONFLICT = ('Conflicting disposition: unrecorded (the entry names no session) disposed as {old}; '
            '{session} disposed as {new}. Named consumer: next phase_gates actor ({user}).')
FOREIGN = 'Foreign-task u_id: {task} [disposition: {disposition}] (carried from {kickoff}).'
TASK_OF = re.compile(r'^(?P<task>.+)-U\d+$')


def find(document, u_id):
    for keys, listed in records.holders(document):
        for n, entry in enumerate(listed):
            if isinstance(entry, dict) and entry.get('u_id') == u_id:
                return keys + [n], entry
    return None, None


def target(document, keys):
    node = document
    for key in keys:
        node = node[key]
    return node


class Edit:
    def __init__(self, first, document):
        self.text = first.decode('utf-8')
        self.expected = records.expect(document, lambda d: None)
        self.changed = []

    def set(self, keys, key, value):
        mapping = target(self.expected, keys)
        if key in mapping and mapping[key] == value:
            return
        self.text = records.set_in_mapping(self.text, keys, key, value)
        mapping[key] = value
        self.changed.append(f'{".".join(map(str, keys))}.{key}')

    def append(self, phase, entry):
        block = self.expected[phase]
        listed = block.get('flagged_uncertainties')
        if isinstance(listed, str):
            raise Refused(f'{phase}.flagged_uncertainties reads {listed!r}; only an open phase is '
                          'written')
        if listed is not None and not isinstance(listed, list):
            raise Refused(f'{phase}.flagged_uncertainties is not a list')
        self.text = records.append_to_list(self.text, [phase, 'flagged_uncertainties'], [entry])
        block['flagged_uncertainties'] = list(listed or []) + [entry]
        self.changed.append(f'{phase}.flagged_uncertainties + {entry["u_id"]}')


def run(args):
    common.clock_now(args)
    session_id, _folder, facts, data, _stamps = common.read_close()
    home = records.records_home(facts, data)
    if home is None:
        print('uncertainties: no held task; nothing to write')
        return 0
    items = common.numbered_uncertainties(facts, data)
    dispositions = [d for d in data.get('uncertainty-dispositions') or [] if isinstance(d, dict)]
    if not items and not dispositions:
        print('uncertainties: no items and no dispositions; nothing to write')
        return 0
    task = data['held-task-ids'][0]
    figure = str(data.get('invoking-figure') or '').strip()
    phase = records.current_phase(records.register(figure, data))
    where = home.envelope(task)
    first = records.read_bytes(where)
    if first is None:
        raise Refused(f'no envelope at {where}; the items have nowhere to land')
    document = records.parsed(first, where)
    if not isinstance(document, dict) or not isinstance(document.get(phase), dict):
        raise Refused(f'{where}: the current phase block {phase} is absent or not a mapping; '
                      'invocation_records.py writes it first')
    edit = Edit(first, document)
    for item in items:
        keys, entry = find(edit.expected, item['u_id'])
        if entry is not None:
            for key in ('claim', 'why_unverifiable', 'resolution_path'):
                edit.set(keys, key, item[key])
            continue
        edit.append(phase, dict(item, disposition=None, disposition_by=None))
    primary = (facts.get('held') or [{}])[0]
    for given in dispositions:
        u_id, value = given.get('u-id'), given.get('disposition')
        keys, entry = find(edit.expected, u_id)
        if entry is None:
            match = TASK_OF.match(str(u_id))
            note = FOREIGN.format(task=match.group('task') if match else u_id, disposition=value,
                                  kickoff=primary.get('kickoff'))
            edit.append(phase, {'u_id': u_id, 'disposition': value, 'disposition_by': figure,
                                'disposition_note': note})
            continue
        if entry.get('disposition') is None:
            edit.set(keys, 'disposition', value)
            edit.set(keys, 'disposition_by', figure)
        elif entry.get('disposition') != value:
            note = CONFLICT.format(old=entry.get('disposition'), session=session_id, new=value,
                                   user=paths.user())
            # An earlier
            # note is kept, this one appended as its own line; a line already there is skipped.
            have = entry.get('disposition_note')
            if isinstance(have, str) and have.strip():
                if note in have.split('\n'):
                    continue
                note = f'{have}\n{note}'
            edit.set(keys, 'disposition_note', note)
    if not edit.changed:
        print(f'uncertainties: {where}: every item and disposition stands; nothing written')
        return 0
    records.save_proved(where, first, edit.text, edit.expected,
                        'this session\'s uncertainties and dispositions')
    WROTE.append(where)
    print(f'uncertainties: {where}: {"; ".join(edit.changed)}')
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
