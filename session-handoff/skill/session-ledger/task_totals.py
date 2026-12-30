#!/usr/bin/env python3
"""On completion, write the envelope's totals and the task-ledger row.

    python3 task_totals.py [--clock <ISO 8601>]

    exit 0    written; or `close-status` is not `completed`; or both writes already stand; or no
              held task
    exit 1    refused, nothing written: `totals` absent or misshapen; no envelope; a ledger row for
              the task with other cells (named); a file changed under the script, or a write not
              parsing to the intended change (every file restored); or --clock without
              CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-facts.yaml or close-input.yaml, the
              records tool not loading, or any unexpected error, as one line with no traceback
    exit 3    a declared absence: no session id

The totals. `outcome`, `shipping_status` and `outcome_notes` from the input's `totals`; the counts
are reductions of the envelope as invocation_records.py and envelope_uncertainties.py left it:
`phases_completed`, each phase block with a non-empty `date`, named by its key's last word;
`challenge_issues_found`, `phase_2_challenge.challenge_count`; `attack_issues_found` and
`attack_fatals_found`, `phase_3_attack.issue_count` and `fatal_count`; `build_rework_triggered`,
`phase_5_build.rework_triggered`. A block that is null or lacks the field gives that count's named
absence, `unrecorded (<block> holds no <field>)`, never zero: a zero would say the work was looked at and none found.

The ledger row, appended at the end of `paths.TASK_LEDGER`: `| <task-id> | <PROJECTS key of the
records home> | <envelope track> | <challenge_issues_found> | <build_rework_triggered> |
<phase_5_build.escalations> | <outcome> |`, each absence written `—`. A row for the task with the same
cells is skipped; one with other cells is refused.

Each run records its run time through `run_record.py`, `wrote` the envelope, then the ledger.
Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'task_totals.py'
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

DESCRIPTION = "On completion, write the envelope's totals and the task-ledger row."

PHASE_BLOCK = re.compile(r'^phase_\d+_(?P<name>\w+)$')
DASH = '—'
COUNTS = (('challenge_issues_found', 'phase_2_challenge', 'challenge_count'),
          ('attack_issues_found', 'phase_3_attack', 'issue_count'),
          ('attack_fatals_found', 'phase_3_attack', 'fatal_count'),
          ('build_rework_triggered', 'phase_5_build', 'rework_triggered'))


def reduced(document, block, field):
    value = document.get(block)
    if not isinstance(value, dict) or field not in value or value[field] is None:
        return f'unrecorded ({block} holds no {field})'
    return value[field]


def cell(value):
    if value is None or (isinstance(value, str) and (value.startswith('unrecorded (')
                                                     or not value.strip())):
        return DASH
    if isinstance(value, bool):
        return 'true' if value else 'false'
    return str(value)


def ledger_cells(line):
    return [c.strip() for c in line.strip().strip('|').split('|')]


def run(args):
    common.clock_now(args)
    _session, _folder, facts, data, _stamps = common.read_close()
    if data.get('close-status') != 'completed':
        print(f'totals: close-status is {data.get("close-status")}; nothing to write')
        return 0
    home = records.records_home(facts, data)
    if home is None:
        print('totals: no held task; nothing to write')
        return 0
    given = data.get('totals')
    if not isinstance(given, dict) or not all(k in given for k in
                                              ('outcome', 'shipping-status', 'outcome-notes')):
        raise Refused('totals must be {outcome, shipping-status, outcome-notes} where close-status '
                      'is completed')
    task = data['held-task-ids'][0]
    where = home.envelope(task)
    first = records.read_bytes(where)
    if first is None:
        raise Refused(f'no envelope at {where}')
    document = records.parsed(first, where)
    phases = [PHASE_BLOCK.match(k).group('name') for k, v in document.items()
              if isinstance(k, str) and PHASE_BLOCK.match(k) and isinstance(v, dict)
              and v.get('date') is not None and str(v.get('date')).strip()]
    totals = {'phases_completed': phases}
    for key, block, field in COUNTS:
        totals[key] = reduced(document, block, field)
    totals.update({'outcome': given['outcome'], 'shipping_status': given['shipping-status'],
                   'outcome_notes': given['outcome-notes']})
    writes = records.Writes()
    current = document.get('totals')
    text = first.decode('utf-8')
    expected = records.expect(document, lambda d: None)
    changed = False
    if not isinstance(current, dict):
        if current is not None:
            raise Refused(f'{where}: totals is not a mapping')
        text = records.set_in_mapping(text, [], 'totals', totals)
        expected['totals'] = dict(totals)
        changed = True
    else:
        for key, value in totals.items():
            if current.get(key) == value and key in current:
                continue
            text = records.set_in_mapping(text, ['totals'], key, value)
            expected['totals'][key] = value
            changed = True
    if changed:
        writes.write(where, first, text, expected, 'the totals')
    row = [task, home.key, cell(document.get('track')), cell(totals['challenge_issues_found']),
           cell(totals['build_rework_triggered']),
           cell(reduced(document, 'phase_5_build', 'escalations')), cell(given['outcome'])]
    line = '| ' + ' | '.join(row) + ' |'
    ledger = paths.TASK_LEDGER
    ledger_first = records.read_bytes(ledger)
    if ledger_first is None:
        writes.undo()
        raise Refused(f'no task ledger at {ledger}')
    ledger_text = ledger_first.decode('utf-8')
    found = [l for l in ledger_text.splitlines() if l.startswith('|')
             and ledger_cells(l)[:1] == [task]]
    if found:
        if any(ledger_cells(l) == row for l in found):
            print(f'totals: {ledger}: the row for {task} stands; skipped')
        else:
            writes.undo()
            raise Refused(f'{ledger}: a row for {task} stands with other cells: {found[0]!r}; '
                          f'this close would write {line!r}')
    else:
        new_text = ledger_text + ('' if ledger_text.endswith('\n') else '\n') + line + '\n'

        def check(_old, written):
            if written != new_text or written.splitlines()[-1] != line:
                raise Refused(f'{ledger} does not read as before plus the row for {task}')

        try:
            common.save_checked(ledger, ledger_first, new_text, check)
        except Refused:
            writes.undo()
            raise
        writes.done.append((ledger, ledger_first))
    for path in writes.paths():
        WROTE.append(path)
        print(f'totals: wrote {path}')
    if not writes.paths():
        print('totals: both writes stand; nothing written')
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
