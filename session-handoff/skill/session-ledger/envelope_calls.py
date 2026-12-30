#!/usr/bin/env python3
"""Copy the session's call blocks into the primary held task's envelope as the ledger adapter prints them, and add none.

    python3 envelope_calls.py [--clock <ISO 8601>]

    exit 0    written (the adapter exited 0 or 4); the adapter's exit 3 written as unrecorded; or every entry already
              stands; or this session's run-time rows since close-started-at hold an envelope_calls.py row with exit 0,
              so the adapter is not run again; or no held task
    exit 1    refused, nothing written: the envelope absent; a block not of the adapter's shape;
              a file changed under the script, or a write not parsing to the intended change
              (original bytes restored); or --clock without CLOSE_TOOLS_TEST=1
    exit 2    cannot run: `cannot run: research_calls.py exited <n>: <its standard error on one
              line>` for the adapter's exit 1 or 2, the adapter or reader absent included; no
              git repository; output that is not JSON; or any unexpected error, as one line
              with no traceback
    exit 3    a declared absence: no session id

It runs `python3 <paths.CALLS_ADAPTER> --session <id> --until <facts close-started-at> --json`, with
`--since <facts calls-since>` unless that reads `none`, from `paths.REPO_ROOT`, with
`SUBAGENT_LEDGER_SCRIPTS` set to the folder holding `paths.CALL_READER`, and reads its exit code
from its own process. The adapter's sorter, which classes shell commands, runs too.

What it writes. `research_calls` and `agent_calls` (each a mapping of keys to lists) at the top
level, each entry copied as printed. Where a block exists, each entry goes under its key's list, the
key added where absent. Every printed entry is written, two printed alike included:
two calls with no record and one reason print the same `invoked_at`
and `ledger_line`. An entry counts as already written only where this close wrote it: per key, the
entries compared whole, the script writes the printed list less those the working file holds beyond
what the file at its base held, counted as a multiset. So an earlier close's identical entry never
suppresses this close's, and a re-run adds nothing. On the adapter's exit 4 the current
phase block's `notes` gains ` Calls (session <id>): count_check <count_check as one line of JSON>.`. On the adapter's
exit 3, a declared absence such as no ledger file for the session, each block gains under the key `unrecorded` one
entry, `{ledger_line: 'unrecorded (<reason>)', notes: 'no calls recorded for session <id> at the close started
<close-started-at>'}`, the phase block's `notes` gains ` Calls (session <id>): unrecorded (<reason>).`, the script
prints `calls: unrecorded (<reason>)` and exits 0, so the close goes on. The reason is the adapter's standard error on
one line, less a leading `calls: `. Exits 1 and 2 still stop the close. On a Codex close (the facts' `harness` is
`codex`) it gains the note on what the ledger cannot see there. `sorter`, `sorter_requests`, `not_model_calls` and
`labels_for_no_call` are printed, not written.

The `uncertain` list is not written to the envelope: it goes, as printed, to
`uncertain-calls.json` in the close's scratch folder, an output for the parent's close report and no
carrier any script reads, written as the adapter printed the list, one line of JSON, and
the script prints `uncertain: <n> shell commands the sorter could not class: <path>`. A re-run that skips the adapter
leaves the first run's file as it stands and prints the same line. The file is not in `wrote`, which names no scratch
file.

Each run records its run time through `run_record.py`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'envelope_calls.py'
WRITER = 'records_write.py'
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
    import collections
    import time
    import json
    import os
    import subprocess
    import records_common as records
    from close_stamp import child_env, child_text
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

DESCRIPTION = "Copy the session's call blocks into the envelope as research_calls.py prints them."

BLOCKS = ('research_calls', 'agent_calls')
UNCERTAIN = 'uncertain'
PRINTED_ONLY = ('sorter', 'sorter_requests', 'not_model_calls', 'labels_for_no_call')
COUNT_CHECK = ' Calls (session {session}): count_check {check}.'
# The adapter's exit 3, written as an absence.
UNRECORDED = 'unrecorded'
ABSENT_ENTRY_NOTES = 'no calls recorded for session {session} at the close started {started}'
ABSENT_NOTE = ' Calls (session {session}): unrecorded ({reason}).'
ABSENT_LINE = 'calls: unrecorded ({reason})'
CODEX = (' Calls on Codex (session {session}): the ledger cannot see Codex\'s web searches, for which '
         'no hook fires, or the return of a failed Codex MCP read.')
CODEX_HARNESS = 'codex'


def one_line(text):
    return ' '.join(str(text or '').split())


def adapter(facts, session_id):
    """(exit code, parsed output or None, standard error) of one adapter run."""
    since = facts.get('calls-since')
    started = facts.get('close-started-at')
    if not isinstance(started, str) or not started.strip():
        raise CannotRun('close-facts.yaml holds no close-started-at; run close_facts.py again')
    command = [sys.executable, str(paths.CALLS_ADAPTER), '--session', session_id,
               '--until', started, '--json']
    if isinstance(since, str) and since.strip() and since.strip() != 'none':
        command += ['--since', since.strip()]
    environment = child_env(dict(os.environ))
    if paths.named('CALL_READER'):
        environment['SUBAGENT_LEDGER_SCRIPTS'] = str(paths.CALL_READER.parent)
    try:
        done = subprocess.run(command, cwd=str(paths.REPO_ROOT), capture_output=True,
                              env=environment)
    except OSError as exc:
        raise CannotRun(f'research_calls.py could not be started: {exc}')
    said = child_text(done.stderr)
    output = None
    text = child_text(done.stdout).strip()
    if text:
        try:
            output = json.loads(text.splitlines()[-1])
        except ValueError:
            output = None
    return done.returncode, output, said


def key_of(entry):
    return (entry.get('invoked_at'), entry.get('ledger_line')) if isinstance(entry, dict) else None


def canonical(entry):
    """One entry as compared whole: its JSON with sorted keys."""
    return json.dumps(entry, sort_keys=True, ensure_ascii=False)


def this_close(current, base):
    """The entries this close wrote under one key, as a multiset: the working list less the list at
    the base."""
    counts = collections.Counter(canonical(e) for e in current or [])
    counts.subtract(canonical(e) for e in base or [])
    return +counts


def take(written, entry):
    """True, and one copy used up, where this close already wrote an entry equal to `entry`."""
    key = canonical(entry)
    if written[key] > 0:
        written[key] -= 1
        return True
    return False


class Edit:
    def __init__(self, first, document, base=None):
        self.text = first.decode('utf-8')
        self.expected = records.expect(document, lambda d: None)
        self.base = base if isinstance(base, dict) else {}
        self.added = {}

    def at_base(self, name, key):
        block = self.base.get(name)
        found = block.get(key) if isinstance(block, dict) else None
        return found if isinstance(found, list) else []

    def block(self, name, printed):
        """Copy one mapping block (`research_calls` or `agent_calls`)."""
        if not isinstance(printed, dict):
            raise Refused(f'the adapter printed {name} as {type(printed).__name__}, not a mapping')
        have = self.expected.get(name)
        if have is not None and not isinstance(have, dict):
            raise Refused(f'the envelope\'s {name} is not a mapping')
        for key, entries in printed.items():
            if not isinstance(entries, list):
                raise Refused(f'the adapter printed {name}.{key} as a non-list')
            current = (self.expected.get(name) or {}).get(key)
            if current is not None and not isinstance(current, list):
                raise Refused(f'the envelope\'s {name}.{key} is not a list')
            written = this_close(current, self.at_base(name, key))
            new = []
            for entry in entries:
                if take(written, entry):
                    continue
                new.append(entry)
            if not new:
                continue
            if self.expected.get(name) is None:
                self.text = records.set_in_mapping(self.text, [], name, {key: new})
                self.expected[name] = {key: list(new)}
            else:
                self.text = records.append_to_list(self.text, [name, key], new)
                self.expected[name][key] = list(current or []) + new
            self.added[f'{name}.{key}'] = len(new)

    def note(self, phase, line):
        block = self.expected.get(phase)
        if not isinstance(block, dict):
            raise Refused(f'the current phase block {phase} is absent or not a mapping; '
                          'invocation_records.py writes it first')
        notes = block.get('notes')
        if isinstance(notes, str) and line.strip() in notes:
            return
        value = f'{notes}{line}' if isinstance(notes, str) and notes.strip() else line.strip()
        self.text = records.set_in_mapping(self.text, [phase], 'notes', value)
        block['notes'] = value
        self.added[f'{phase}.notes'] = 1


UNCERTAIN_NAME = 'uncertain-calls.json'
UNCERTAIN_LINE = 'uncertain: {n} shell commands the sorter could not class: {path}'


def uncertain_file(session_id):
    return paths.close_folder(session_id) / UNCERTAIN_NAME


def write_uncertain(session_id, printed):
    """The adapter's `uncertain` list, as printed, to the close's scratch folder."""
    if not isinstance(printed, list):
        raise Refused('the adapter printed uncertain as a non-list')
    where = uncertain_file(session_id)
    where.parent.mkdir(parents=True, exist_ok=True)
    with open(where, 'w', encoding='utf-8', newline='') as out:
        out.write(json.dumps(printed, ensure_ascii=False) + '\n')
    print(UNCERTAIN_LINE.format(n=len(printed), path=where))


def print_uncertain(session_id):
    """On a re-run that skips the adapter: the first run's file as it stands, the same line."""
    where = uncertain_file(session_id)
    try:
        listed = json.loads(where.read_text(encoding='utf-8'))
        count = len(listed) if isinstance(listed, list) else 'unrecorded (the file holds no list)'
    except (OSError, ValueError):
        count = 'unrecorded (no uncertain-calls.json from the first run)'
    print(UNCERTAIN_LINE.format(n=count, path=where))


def absence_reason(said):
    """The adapter's reason for its exit 3: its standard error on one line, less `calls: `."""
    reason = one_line(said)
    if reason.startswith('calls: '):
        reason = reason[len('calls: '):]
    return reason or 'the adapter gave no reason'


def absence(where, first, stamps, data, facts, session_id, said):
    """The adapter's exit 3 written as unrecorded into both blocks and the phase
    notes, printed, exit 0. The duplicate rule counts what this close wrote, so nothing twice."""
    reason = absence_reason(said)
    started = str(facts.get('close-started-at') or '')
    entry = {'ledger_line': f'unrecorded ({reason})',
             'notes': ABSENT_ENTRY_NOTES.format(session=session_id, started=started)}
    document = records.parsed(first, where)
    if not isinstance(document, dict):
        raise Refused(f'{where} is not a mapping')
    edit = Edit(first, document, records.at_base(stamps, records.claim_of(where)))
    for name in BLOCKS:
        edit.block(name, {UNRECORDED: [entry]})
    figure = str(data.get('invoking-figure') or '').strip()
    phase = records.current_phase(records.register(figure, data))
    edit.note(phase, ABSENT_NOTE.format(session=session_id, reason=reason))
    print(ABSENT_LINE.format(reason=reason))
    if not edit.added:
        print(f'calls: {where}: every entry stands; nothing written')
        return 0
    records.save_proved(where, first, edit.text, edit.expected,
                        'this session\'s declared absence of calls')
    WROTE.append(where)
    for key, count in edit.added.items():
        print(f'calls: {where}: {key}: {count} added')
    return 0


def run(args):
    common.clock_now(args)
    session_id, _folder, facts, data, stamps = common.read_close()
    home = records.records_home(facts, data)
    if home is None:
        print('calls: no held task; nothing to write')
        return 0
    started = str(facts.get('close-started-at') or '')
    # This runs as a part of records_write.py, whose exit-0 row says every part, this one
    # included, ran: either row shows the calls written this close.
    done = [r for r in records.calls_rows(session_id, SCRIPT, started)
            + records.calls_rows(session_id, WRITER, started) if r.get('exit') == 0]
    if done:
        print('calls already written this close')
        print_uncertain(session_id)
        return 0
    task = data['held-task-ids'][0]
    where = home.envelope(task)
    first = records.read_bytes(where)
    if first is None:
        raise Refused(f'no envelope at {where}; the call blocks have nowhere to go')
    code, output, said = adapter(facts, session_id)
    if code == 3:
        return absence(where, first, stamps, data, facts, session_id, said)
    if code not in (0, 4):
        raise CannotRun(f'research_calls.py exited {code}: {one_line(said)}')
    if not isinstance(output, dict):
        raise CannotRun(f'research_calls.py exited {code} and printed no JSON: {one_line(said)}')
    for key in PRINTED_ONLY:
        print(f'calls: {key}: {json.dumps(output.get(key), ensure_ascii=False)}')
    document = records.parsed(first, where)
    if not isinstance(document, dict):
        raise Refused(f'{where} is not a mapping')
    edit = Edit(first, document, records.at_base(stamps, records.claim_of(where)))
    for name in BLOCKS:
        edit.block(name, output.get(name) or {})
    figure = str(data.get('invoking-figure') or '').strip()
    phase = records.current_phase(records.register(figure, data))
    if code == 4:
        check = json.dumps(output.get('count_check'), ensure_ascii=False)
        edit.note(phase, COUNT_CHECK.format(session=session_id, check=check))
    if facts.get('harness', facts.get('surface')) == CODEX_HARNESS:  # retired-name: surface, in older facts
        edit.note(phase, CODEX.format(session=session_id))
    if not edit.added:
        write_uncertain(session_id, output.get(UNCERTAIN) or [])
        print(f'calls: {where}: every entry stands; nothing written')
        return 0
    records.save_proved(where, first, edit.text, edit.expected, 'this session\'s call blocks')
    WROTE.append(where)
    write_uncertain(session_id, output.get(UNCERTAIN) or [])
    for key, count in edit.added.items():
        print(f'calls: {where}: {key}: {count} added')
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
