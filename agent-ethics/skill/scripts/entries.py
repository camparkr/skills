#!/usr/bin/env python3
"""The entries writer: a close's id minted at its start, and each confirmed item kept as one entry, appended whole.

    python3 entries.py mint --session <id> [--entries <file> | --config <file>]
    python3 entries.py confirm --draft <file> --session <id> --verdicts <json> [--roster <dir>]
                               [--entries <file> | --config <file>]
    python3 entries.py status --close-id <id> [--entries <file> | --config <file>]
    python3 entries.py rebuild --close-id <id> --draft <file> [--entries <file> | --config <file>]
    python3 entries.py amend --close-id <id> --entry-id <id> --fields <json> [--roster <dir>]
                             [--entries <file> | --config <file>]

The records' shapes are `entries.schema.json`'s; the draft's is `draft.py`'s; the file is the session's entries file,
found as `screen.py` finds it (`--entries`, else the config's `entries_folder`, else `.agent-ethics/` in the git
top-level folder of the working folder, kept out of git by a `.gitignore` holding `*`). Every record is checked
against the schema and by the validator's prefix check before it is written, and nothing is written outside that
file.

`mint` writes the close's `draft` record and prints the close id, `<session>@<minted_at>`, the time read from the
clock in RFC 3339 UTC to the second. It is run when the close starts, before the labeller's first send, so every
send-log line carries it.

`confirm` takes the draft as the user was shown it and the user's verdicts, a JSON list of `{number, verdict}`
answering every item once (`[]` for a draft with no item). It refuses a draft the validator's item checks refuse, those
against the roster (`--roster`, default the skill's `roster/`) included, a close with no draft record, and a session
other than the one that minted the close: a draft is never completed by a later session. Then, under one lock on the
file:

1. the `confirmation` record, holding every verdict, is appended on its own, so the file alone holds them;
2. the `header`, one `entry` per item (rejected items included, so no number moves), a `close_entry` for each of
   the draft's `close_entries`, and the `closing` record with the count of entries, are appended in one write.

A re-run finds the close's records: for a close already closed it writes nothing; for one with a confirmation and
no closing (a write killed part way) it appends only the records missing, taking the verdicts already written, so
no entry is written twice. Verdicts other than those written are refused. After writing, the rebuild check compares
each entry with its draft item as answered, verdict included, and names every item that differs. What `confirm` and
`rebuild` print says in `matches_draft` whether none does.

A line with no final newline is a write cut off: readers read it as absent, and the next write under the lock
removes it before appending, so a record is whole or absent.

`status` prints the close's state: `absent`, `drafted` (a draft record and no confirmation; never read as
confirmed), `incomplete` (a confirmation and no closing; never read as confirmed) or `confirmed`.

`amend` appends one `amendment` record to a confirmed close, naming the entry it changes and the changed fields, after
the validator's checks on the entry as amended; the original entry stands.

Exit codes: 0, written, or found already written, or the check passed; 1, refused, or the rebuild check failed, each
reason printed; 2, the command was wrong, or a file could not be read or written.
"""

import argparse
import contextlib
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import draft as drafts  # noqa: E402
import rows  # noqa: E402
import schemas  # noqa: E402
import screen  # noqa: E402
import validate  # noqa: E402

DRAFTED, INCOMPLETE, CONFIRMED, ABSENT = 'drafted', 'incomplete', 'confirmed', 'absent'
MINT_TRIES = 3


class EntriesError(Exception):
    """The entries file could not be read: a whole line that is not a record."""


class Refused(Exception):
    """The write is refused; the message names why. Nothing was written by the step refused."""


def now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def line_of(record):
    return (json.dumps(record, ensure_ascii=False) + '\n').encode('utf-8')


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

def parse(data, where):
    """([(line number, record)], whether a cut-off last line was left out) from the file's bytes."""
    torn = bool(data) and not data.endswith(b'\n')
    whole = data[:data.rfind(b'\n') + 1] if torn else data
    found = []
    for number, text in rows.lines_of(whole):
        if text is None:
            raise EntriesError('%s line %d: not a UTF-8 line with at most one carriage return, at its end'
                               % (where, number))
        try:
            found.append((number, schemas.read_json(text)))
        except ValueError as exc:
            raise EntriesError('%s line %d: not RFC 8259 JSON (%s)' % (where, number, exc.__class__.__name__))
    return found, torn


def whole_records(path):
    path = Path(path)
    if not path.is_file():
        return [], False
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise EntriesError('%s could not be read: %s' % (path, exc))
    return parse(data, path)


def read_records(path):
    """The entries file's whole records, in order; a cut-off last line is absent."""
    return [record for _number, record in whole_records(path)[0]]


def of_close(records, close_id):
    return [r for r in records if isinstance(r, dict) and r.get('close_id') == close_id]


def state(records, close_id):
    kinds = [r.get('record') for r in of_close(records, close_id)]
    if 'confirmation' in kinds:
        return CONFIRMED if 'closing' in kinds else INCOMPLETE
    if 'closing' in kinds:
        return INCOMPLETE
    return DRAFTED if 'draft' in kinds else ABSENT


# ---------------------------------------------------------------------------
# Writing: one lock, a cut-off last line removed, each append one write
# ---------------------------------------------------------------------------

def _append(handle, data):
    """One write of whole records to the end of the file."""
    handle.seek(0, os.SEEK_END)
    handle.write(data)
    handle.flush()
    os.fsync(handle.fileno())


@contextlib.contextmanager
def locked(path):
    """The entries file opened under its lock, with a cut-off last line removed; yields (handle, records)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(str(path), 'a+b') as handle:
        release = screen._lock(handle)
        try:
            handle.seek(0)
            data = handle.read()
            found, torn = parse(data, path)
            if torn:
                handle.truncate(data.rfind(b'\n') + 1)
            yield handle, [record for _number, record in found]
        finally:
            release()


def checked(records):
    """The records, or Refused naming every record the schema or the prefix check refuses."""
    schema = schemas.load('entries')
    problems = []
    for record in records:
        problems += ['%s record: %s' % (record.get('record'), p) for p in validate.record_problems(record, schema)]
    if problems:
        raise Refused('; '.join(problems))
    return records


def entries_path(session, explicit=None, config=None):
    try:
        return screen.entries_file(session, explicit=explicit, config=config)
    except screen.ScreenRefused as exc:
        raise Refused(str(exc))


# ---------------------------------------------------------------------------
# The records a close writes
# ---------------------------------------------------------------------------

def mint(session, path):
    """Write the close's draft record and return its close id."""
    if validate.blank(session):
        raise Refused('no session was given')
    for _try in range(MINT_TRIES):
        minted_at = now()
        close_id = '%s@%s' % (session, minted_at)
        with locked(path) as (handle, records):
            if not of_close(records, close_id):
                record = checked([{'record': 'draft', 'close_id': close_id, 'session': session,
                                   'minted_at': minted_at}])[0]
                _append(handle, line_of(record))
                return close_id
        time.sleep(1)
    raise Refused('a close id minted at this second already exists for session %s' % session)


def entry_record(draft, answered, verdict):
    """The entry one answered draft item becomes."""
    record = {'record': 'entry', 'close_id': draft['close_id'],
              'entry_id': '%s/%d' % (draft['close_id'], answered['number'])}
    for key in drafts.entry_keys():
        if key in drafts.DRAFT_LEVEL:
            record[key] = draft[key]
        elif key == 'verdict':
            record[key] = verdict
        elif key not in drafts.RECORD_KEYS and key in answered:
            record[key] = answered[key]
    return record


def header_record(draft):
    return dict(draft.get('header') or {}, record='header', close_id=draft['close_id'],
                shows_none=draft.get('shows_none') or [])


def read_verdicts(draft, verdicts):
    """{number: verdict}, or Refused: every item answered once, with `confirmed` or `rejected`."""
    if not isinstance(verdicts, list):
        raise Refused('the verdicts are not a JSON list of {number, verdict}')
    numbers = [i.get('number') for i in draft['items']]
    given = {}
    for answer in verdicts:
        if not isinstance(answer, dict) or set(answer) != {'number', 'verdict'}:
            raise Refused('a verdict is not an object of exactly number and verdict')
        if answer['verdict'] not in validate.VERDICTS:
            raise Refused('item %s: verdict: not one of %s' % (answer['number'], ', '.join(validate.VERDICTS)))
        if answer['number'] in given:
            raise Refused('item %s: answered more than once' % answer['number'])
        if answer['number'] not in numbers:
            raise Refused('item %s: no such item in the draft' % answer['number'])
        given[answer['number']] = answer['verdict']
    missing = [n for n in numbers if n not in given]
    if missing:
        raise Refused('no verdict for item %s; every item is answered before anything is kept'
                      % ', '.join(str(n) for n in missing))
    return given


def draft_problems(draft, roster):
    """The validator's checks that need no rows, on the draft as answered."""
    problems = []
    numbers = [i.get('number') if isinstance(i, dict) else None for i in draft['items']]
    if numbers != list(range(1, len(numbers) + 1)):
        problems.append('draft: items: their numbers run %s, not 1 to %d in order' % (numbers, len(numbers)))
    for item in draft['items']:
        problems += validate.item_problems(item, 'item %s' % item.get('number'), roster)
    for key in ('close_id',) + drafts.DRAFT_LEVEL:
        if validate.blank(draft.get(key)):
            problems.append('draft: %s: blank' % key)
    return problems


def confirm(draft, verdicts, session, path, roster):
    """Write the close; returns {'state', 'written', 'matches_draft', 'problems'}. Raises Refused."""
    problems = draft_problems(draft, roster)
    if problems:
        raise Refused('the draft fails the validator: %s' % '; '.join(problems))
    close_id = draft['close_id']
    given = read_verdicts(draft, verdicts)
    written = []
    with locked(path) as (handle, records):
        mine = of_close(records, close_id)
        minted = [r for r in mine if r.get('record') == 'draft']
        if not minted:
            raise Refused('close %s has no draft record in %s; a close starts only from a minted draft'
                          % (close_id, path))
        if minted[0].get('session') != session:
            raise Refused('close %s was minted by session %s; a draft is never completed by a later session'
                          % (close_id, minted[0].get('session')))
        if draft.get('session') != session:
            raise Refused('the draft names session %s, not %s' % (draft.get('session'), session))
        confirmations = [r for r in mine if r.get('record') == 'confirmation']
        if confirmations:
            held = dict((v['number'], v['verdict']) for v in confirmations[0]['verdicts'])
            if held != given:
                raise Refused('close %s is already confirmed with other verdicts; a written close is never '
                              'changed, and an amendment changes an entry' % close_id)
        if any(r.get('record') == 'closing' for r in mine):
            return {'state': CONFIRMED, 'written': [], **rebuild_result(read_records(path), close_id, draft)}
        present = set(r.get('number') for r in mine if r.get('record') == 'entry')
        closes = [r.get('workspace') for r in mine if r.get('record') == 'close_entry']
        rest = []
        if not any(r.get('record') == 'header' for r in mine):
            rest.append(header_record(draft))
        for answered in draft['items']:
            if answered['number'] not in present:
                rest.append(entry_record(draft, answered, given[answered['number']]))
        for extra in draft.get('close_entries') or []:
            if extra.get('workspace') not in closes:
                rest.append({'record': 'close_entry', 'close_id': close_id, 'workspace': extra.get('workspace')})
        rest.append({'record': 'closing', 'close_id': close_id, 'entries': len(draft['items'])})
        checked(rest)
        if not confirmations:
            confirmation = checked([{'record': 'confirmation', 'close_id': close_id, 'confirmed_at': now(),
                                     'verdicts': [{'number': n, 'verdict': given[n]} for n in
                                                  [i['number'] for i in draft['items']]]}])[0]
            _append(handle, line_of(confirmation))
            written.append('confirmation')
        _append(handle, b''.join(line_of(r) for r in rest))
        written += [r['record'] for r in rest]
    return {'state': CONFIRMED, 'written': written, **rebuild_result(read_records(path), close_id, draft)}


# ---------------------------------------------------------------------------
# The rebuild check (R-19): each entry against its draft item as the user answered it
# ---------------------------------------------------------------------------

def rebuild_items(records, close_id):
    """The items as the close's entries hold them, in number order, each with its verdict."""
    found = [r for r in of_close(records, close_id) if r.get('record') == 'entry']
    return [dict((k, v) for k, v in r.items() if k not in drafts.RECORD_KEYS)
            for r in sorted(found, key=lambda r: r.get('number', 0))]


def rebuild_problems(records, close_id, draft):
    mine = of_close(records, close_id)
    confirmations = [r for r in mine if r.get('record') == 'confirmation']
    if not confirmations:
        return ['close %s has no confirmation record, so no entry can match its draft' % close_id]
    verdicts = dict((v['number'], v['verdict']) for v in confirmations[0]['verdicts'])
    entries = [r for r in mine if r.get('record') == 'entry']
    problems = []
    for answered in draft['items']:
        number = answered.get('number')
        held = [r for r in entries if r.get('number') == number]
        if len(held) != 1:
            problems.append('item %s: %d entries for it, not one' % (number, len(held)))
            continue
        expected = {'entry_id': '%s/%s' % (close_id, number), 'verdict': verdicts.get(number)}
        for key in drafts.DRAFT_LEVEL:
            expected[key] = draft.get(key)
        for key in drafts.item_keys():
            if key != 'verdict' and key in answered:
                expected[key] = answered[key]
        got = dict((k, v) for k, v in held[0].items() if k not in ('record', 'close_id'))
        for key in sorted(set(expected) | set(got)):
            if expected.get(key) != got.get(key):
                problems.append('item %s: %s differs between the draft as answered and its entry' % (number, key))
    numbers = set(i.get('number') for i in draft['items'])
    for record in entries:
        if record.get('number') not in numbers:
            problems.append('entry %s: no draft item answers it' % record.get('entry_id'))
    return problems


def rebuild_result(records, close_id, draft):
    problems = rebuild_problems(records, close_id, draft)
    return {'matches_draft': not problems, 'problems': problems}


# ---------------------------------------------------------------------------
# Amendments
# ---------------------------------------------------------------------------

def amend(close_id, entry_id, fields, path, roster):
    """Append one amendment record; returns it. Raises Refused naming the entry id and each field refused."""
    record = {'record': 'amendment', 'close_id': close_id, 'amends': entry_id, 'amended_at': now(),
              'fields': fields}
    with locked(path) as (handle, records):
        current = state(records, close_id)
        if current != CONFIRMED:
            raise Refused('close %s is %s; only a confirmed close takes an amendment' % (close_id, current))
        problems = ['amendment: %s' % p for p in validate.record_problems(record)]
        if isinstance(fields, dict) and not fields:
            problems.append('amendment: fields: empty; an amendment changes at least one field')
        mine = of_close(records, close_id)
        found = [r for r in mine if r.get('record') == 'entry' and r.get('entry_id') == entry_id]
        if not found:
            problems.append('amendment: amends: %s names no entry of close %s' % (entry_id, close_id))
        elif isinstance(fields, dict):
            amended = dict(found[0])
            for earlier in mine:
                if earlier.get('record') == 'amendment' and earlier.get('amends') == entry_id:
                    amended.update(earlier.get('fields') or {})
            amended.update(fields)
            problems += validate.item_problems(amended, 'entry %s' % entry_id, roster=roster, names=False)
        if problems:
            raise Refused('; '.join(problems))
        _append(handle, line_of(record))
    return record


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def read_draft(path):
    try:
        return drafts.read(path)
    except drafts.DraftError as exc:
        raise Refused(str(exc))


def read_json_argument(text, what):
    try:
        return schemas.read_json(text)
    except ValueError as exc:
        raise Refused('--%s is not JSON: %s' % (what, exc))


def emit(value):
    print(json.dumps(value, ensure_ascii=False))


def run(args):
    if args.command == 'mint':
        path = entries_path(args.session, args.entries, args.config)
        emit({'close_id': mint(args.session, path), 'entries': str(path)})
        return 0
    if args.command == 'confirm':
        draft = read_draft(args.draft)
        path = entries_path(args.session, args.entries, args.config)
        verdicts = read_json_argument(args.verdicts, 'verdicts')
        try:
            roster = drafts.read_roster(args.roster)
        except drafts.DraftError as exc:
            print('entries.py: cannot check the draft: %s' % exc, file=sys.stderr)
            return 2
        result = confirm(draft, verdicts, args.session, path, roster)
        for problem in result['problems']:
            print(problem)
        emit(dict(result, close_id=draft['close_id'], entries=str(path)))
        return 0 if result['matches_draft'] else 1
    session = drafts.close_session(args.close_id)
    path = entries_path(session, args.entries, args.config)
    if args.command == 'status':
        emit({'close_id': args.close_id, 'state': state(read_records(path), args.close_id)})
        return 0
    if args.command == 'rebuild':
        result = rebuild_result(read_records(path), args.close_id, read_draft(args.draft))
        for problem in result['problems']:
            print(problem)
        emit(dict(result, close_id=args.close_id))
        return 0 if result['matches_draft'] else 1
    if args.command == 'amend':
        fields = read_json_argument(args.fields, 'fields')
        try:
            roster = drafts.read_roster(args.roster)
        except drafts.DraftError as exc:
            print('entries.py: cannot check the amendment: %s' % exc, file=sys.stderr)
            return 2
        emit(amend(args.close_id, args.entry_id, fields, path, roster))
        return 0
    return 2


def main(argv=None):
    parser = argparse.ArgumentParser(prog='entries.py', description="Keep a close's confirmed items as entries.")
    sub = parser.add_subparsers(dest='command')
    for name in ('mint', 'confirm', 'status', 'rebuild', 'amend'):
        command = sub.add_parser(name)
        command.add_argument('--entries')
        command.add_argument('--config')
        if name in ('mint', 'confirm'):
            command.add_argument('--session', required=True)
        else:
            command.add_argument('--close-id', required=True)
        if name in ('confirm', 'rebuild'):
            command.add_argument('--draft', required=True)
        if name == 'confirm':
            command.add_argument('--verdicts', required=True)
            command.add_argument('--roster')
        if name == 'amend':
            command.add_argument('--entry-id', required=True)
            command.add_argument('--fields', required=True)
            command.add_argument('--roster')
    try:
        args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    if not args.command:
        parser.print_usage(sys.stderr)
        return 2
    try:
        return run(args)
    except Refused as exc:
        print('entries.py: refused: %s' % exc)
        return 1
    except (EntriesError, OSError) as exc:
        print('entries.py: cannot run: %s' % exc, file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
