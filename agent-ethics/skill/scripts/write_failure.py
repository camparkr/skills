#!/usr/bin/env python3
"""The one writer of failure rows: every row in a failure ledger is written here.

Use it as a command, with the row as one JSON object on standard input:

    python3 write_failure.py [--ledger <folder>] [--owners <file>] [--config <file>]

or, from a capture, as a module:

    import write_failure
    outcome = write_failure.write(row, ledger=None, owners=None)   # .code, .row_id, .message; never exits

The writer sets `row_id` (a UUID version 4, replacing any the row carried) and, where the row has none, `at`. Then,
in this order:

1. It checks the owner table (`owners.json` beside this script, or `--owners`): a table with no rows is refused
   naming `rows`. Every harness the table names must give each class exactly one owner in both install states; a
   class with two owners, or none, a whole install state missing included, is refused naming the harness, the
   install state and the class. A table that cannot be opened is a failed write, exit 2, naming its path; one that
   is not UTF-8, or decodes but is not RFC 8259 JSON (a byte-order mark included), is refused as malformed, exit 1,
   naming `owners` and its path.
2. It checks the row against `failure-row.schema.json`, and refuses a `harness` the table does not name, or a
   `class` the table does not name for that harness.
3. It replaces every credential it can recognise with `[withheld]`, using subagent-ledger's own scrub, its secret
   names and its credential shapes.
4. A session matches by the reader's rule: one id a prefix of the other, the shorter eight characters or more. The
   row goes to the first session file in name order whose name matches, or to `<session>.jsonl` where none does.
   Under one lock on the folder's `failure-ledger.lock`, held across listing the matching files, reading them, the
   checks of steps 4 and 5 and the append, so two forms of one id writing at once leave one row, it refuses a
   `kind: mechanical` row whose `call_id` or `tool_use_id` equals either field of a `kind: mechanical` row already
   in any of them. The value `unrecorded (not listed)` is never matched as an id, so two such rows are both written.
5. It refuses a `source: agent`, `kind: mechanical` row whose class the table gives to another writer. The hook's
   class is refused once the hook is seen this session: `failure-capture.jsonl` holds a `seen` line whose `session`
   matches the row's and whose `harness` equals it. The ledger's class is settled for each call: a row that gives
   its `call_id` is written, unless step 4 found it a duplicate; a row that gives none is refused
   where a subagent-ledger file whose name matches the session holds a failed return, naming each one's `call_id`.
   The refusal also offers `unrecorded (not listed)`, the `call_id` to give for a call that is not one of them.
   That folder is, in order: `--subagent-ledger`; the config's `subagent_ledger_folder`, relative to the config
   file's folder; subagent-ledger's own rule (`ledger_folder()`).
6. It appends the row and prints its `row_id`.

A `judgement` row is never refused for its `follows`, and the writer does not check that `follows` names a row.

Exit codes: 0, written, the `row_id` on standard output; 1, refused as malformed, the row or the owner table, naming
the field, or the harness, install state and class; 2, the command was wrong, no folder could be named, or the write
failed, naming the path and the error; 3, refused as a duplicate, naming the id field and the existing row's
`row_id`; 4, refused as another writer's, naming that writer, the class and why.

Every refusal and every failed write appends one `error` line to `failure-capture.jsonl` in the ledger folder, as
`capture-log.schema.json` gives it: the stage, the row's `session`, `harness` and `call_id` or `tool_use_id`, the
reason, and the row's keys, never their values; the line is scrubbed too. If it cannot be written, it goes to
standard error, and the exit code is unchanged. The ledger folder is found as `rows.py` finds it. subagent-ledger's
scripts are found at `$SUBAGENT_LEDGER_SCRIPTS`, then beside this skill in its repository, then beside it among
installed skills; without them no row is written, since none could be scrubbed.
"""

import argparse
import datetime
import json
import os
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import rows  # noqa: E402
import schemas  # noqa: E402

OWNERS_FILE = HERE / 'owners.json'
CAPTURE_SCHEMA_FILE = HERE / 'capture-log.schema.json'
SCRIPTS_VARIABLE = 'SUBAGENT_LEDGER_SCRIPTS'
LEDGER_SCRIPTS = (HERE.parents[2] / 'subagent-ledger' / 'skill' / 'scripts',
                  HERE.parents[1] / 'subagent-ledger' / 'scripts')
REASON_LIMIT = 400
SEEN_WRITERS = ('hook', 'ledger')
PRESENT, ABSENT = 'ledger_hooks_present', 'ledger_hooks_absent'
ID_FIELDS = ('call_id', 'tool_use_id')
# The `call_id` of a row whose call subagent-ledger does not list. It names no call, so it never makes a duplicate.
UNLISTED = 'unrecorded (not listed)'
# The ledger folder's lock file: every write holds it across listing the session's files, the checks and the append.
LOCK_FILE = 'failure-ledger.lock'


class Outcome(object):
    """What a write came to: `code` (the command's exit code), `row_id` where written, and `message`."""

    def __init__(self, code, row_id=None, message=''):
        self.code, self.row_id, self.message = code, row_id, message

    def __repr__(self):
        return 'Outcome(%d, %r, %r)' % (self.code, self.row_id, self.message)


class NotScrubbable(Exception):
    """subagent-ledger's scripts, which hold the scrub, could not be loaded."""


def now():
    """The time, RFC 3339 in UTC, to the millisecond."""
    stamp = datetime.datetime.now(datetime.timezone.utc)
    return stamp.strftime('%Y-%m-%dT%H:%M:%S.') + '%03dZ' % (stamp.microsecond // 1000)


def load_subagent_ledger():
    """subagent-ledger's `ledger` module, which this writer uses for its scrub, its lock and its folder rule."""
    if 'ledger' in sys.modules and hasattr(sys.modules['ledger'], '_scrub'):
        return sys.modules['ledger']
    named = os.environ.get(SCRIPTS_VARIABLE)
    tried = ([Path(named).expanduser()] if named else []) + list(LEDGER_SCRIPTS)
    for folder in tried:
        if (folder / 'ledger.py').is_file():
            if str(folder) not in sys.path:
                sys.path.insert(0, str(folder))
            try:
                import ledger
            except Exception as exc:
                raise NotScrubbable('subagent-ledger\'s ledger.py at %s could not be loaded: %s' % (folder, exc))
            return ledger
    raise NotScrubbable('subagent-ledger\'s ledger.py was not found at %s; this skill needs its scrub and its ledger '
                        'folder' % ', '.join(str(p) for p in tried))


def scrubbed(value, ledger):
    secrets, shapes = ledger._secrets(), ledger._shapes()
    return ledger._scrub(value, secrets, shapes)[0]


def _classes():
    schema = json.loads((HERE / 'owners.schema.json').read_text(encoding='utf-8'))
    return list(schema['$defs']['row']['properties']['class']['enum'])


def owner_table(path):
    """({(harness, install state, class): writer}, None, 0), or (None, the problem, its exit code)."""
    path = Path(path) if path else OWNERS_FILE
    try:
        data = path.read_bytes()
    except OSError as exc:
        return None, 'the owner table %s could not be read: %s' % (path, exc.__class__.__name__), 2
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        return None, 'refused as malformed: owners: the owner table %s is not UTF-8 text' % path, 1
    try:
        table = schemas.read_json(text)
    except ValueError:
        return None, 'refused as malformed: owners: the owner table %s is not RFC 8259 JSON' % path, 1
    problems = schemas.validate(table, schemas.load('owners'))
    if problems:
        return None, 'refused as malformed: the owner table: %s' % '; '.join(problems), 1
    owners, counts = {}, {}
    for row in table['rows']:
        key = (row['harness'], row['install_state'], row['class'])
        counts[key] = counts.get(key, 0) + 1
        owners[key] = row['writer']
    pairs = [(h, s) for h in sorted(set(h for h, _, _ in counts)) for s in (PRESENT, ABSENT)]
    problems = []
    for harness, state in pairs:
        for name in _classes():
            found = counts.get((harness, state, name), 0)
            if found != 1:
                problems.append('harness %s, install state %s, class %s has %s' % (
                    harness, state, name, 'no owner' if found == 0 else '%d owners' % found))
    if problems:
        return None, 'refused as malformed: the owner table: %s' % '; '.join(problems), 1
    return owners, None, 0


def _held(row):
    """The session, harness and id an error line carries for the row, whatever shape it came in."""
    row = row if isinstance(row, dict) else {}

    def text(name):
        value = row.get(name)
        return value if isinstance(value, str) and value else None
    return {'session': text('session') or 'unrecorded (the row gave no session)',
            'harness': text('harness') or 'unrecorded (the row gave no harness)',
            'id': text('call_id') or text('tool_use_id') or 'none'}


def _capture_schema():
    return schemas.load(str(CAPTURE_SCHEMA_FILE))


def error_line(folder, stage, reason, held, keys, ledger):
    """Append one error line to the capture log, scrubbed whole and its reason then cut; failing that, print it to
    standard error. With no `ledger` there is no scrub, so the line goes to standard error alone, unscrubbed. Where
    the scrub fails, the line keeps its time and its stage, and no text of the row's."""
    line = {'line': 'error', 'at': now(), 'session': held['session'], 'harness': held['harness'], 'stage': stage,
            'id': held['id'], 'reason': str(reason), 'field_names': [str(k) for k in keys]}
    try:
        line = scrubbed(line, ledger) if ledger else line
    except Exception:
        line = dict(line, session='unrecorded (withheld: the scrub failed)',
                    harness='unrecorded (withheld: the scrub failed)', id='none', reason='the scrub failed',
                    field_names=[])
    line['reason'] = line['reason'][:REASON_LIMIT]
    text = json.dumps(line, ensure_ascii=False)
    if folder is None or ledger is None:
        print(text, file=sys.stderr)
        return
    try:
        problems = schemas.validate(line, _capture_schema())
        if problems:
            raise ValueError('the error line does not match the capture log schema: %s' % '; '.join(problems))
        _append(Path(folder) / rows.CAPTURE_LOG, (text + '\n').encode('utf-8'), ledger)
    except Exception as exc:
        print(text, file=sys.stderr)
        print('write_failure.py: the error line above could not be written: %s' % exc, file=sys.stderr)


def _append(path, data, ledger):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'ab') as handle:
        with ledger._lock(handle):
            handle.write(data)
            handle.flush()


def _parsed(data):
    """The rows a file's bytes hold, each a dict; a line that cannot be read is passed over."""
    out = []
    for _number, text in rows.lines_of(data):
        if text is None:
            continue
        try:
            value = json.loads(text)
        except ValueError:
            continue
        if isinstance(value, dict):
            out.append(value)
    return out


def duplicate(row, existing):
    """(the row's id field, the existing row's row_id) where a mechanical row already holds one of its ids."""
    if row.get('kind') != 'mechanical':
        return None
    for old in existing:
        if old.get('kind') != 'mechanical':
            continue
        ids = set(old.get(f) for f in ID_FIELDS if isinstance(old.get(f), str) and old.get(f) and old[f] != UNLISTED)
        for field in ID_FIELDS:
            if row.get(field) and row[field] in ids:
                return field, old.get('row_id', 'unrecorded (the existing row has no row_id)')
    return None


def hook_seen(row, folder):
    """True when the capture log holds a valid seen line whose session matches the row's by the prefix rule and whose
    harness equals the row's."""
    path = Path(folder) / rows.CAPTURE_LOG
    try:
        data = path.read_bytes()
    except OSError:
        return False
    schema = _capture_schema()
    for line in _parsed(data):
        if line.get('line') == 'seen' and rows.same_session(line.get('session'), row['session']) and \
                line.get('harness') == row['harness'] and not schemas.validate(line, schema):
            return True
    return False


def failed_calls(row, calls_folder, ledger):
    """The call ids of the session's failed returns in subagent-ledger's files, in the order they were written."""
    ids = []
    for path in rows.session_files(calls_folder, row['session'], named=lambda s: s):
        try:
            records = _parsed(ledger.read_text(path, errors='replace').encode('utf-8'))
        except (OSError, ValueError):
            continue
        for record in records:
            call_id = record.get('call_id')
            if record.get('record') == 'return' and record.get('outcome') == 'failed' and \
                    rows.same_session(record.get('session'), row['session']) and \
                    isinstance(call_id, str) and call_id and call_id not in ids:
                ids.append(call_id)
    return ids


def owned(row, owners, folder, calls_folder, ledger):
    """(the writer the row's class belongs to, why the row is refused), or None.

    A class the call ledger carries is settled for each call, never for the session. A row that gives its call_id
    is accepted, or found a duplicate before this. One without cannot be told from a call the ledger holds: a
    tool_use_id can be the shell call's, which the ledger does not hold."""
    if row.get('source') != 'agent' or row.get('kind') != 'mechanical':
        return None
    writer = owners.get((row['harness'], PRESENT, row['class']))
    if writer == 'hook' and hook_seen(row, folder):
        return 'hook', 'the hook has run this session'
    if writer == 'ledger' and not row.get('call_id'):
        held = failed_calls(row, calls_folder, ledger)
        if held:
            return 'ledger', 'the ledger holds these failed calls: %s. Write the row again with the call_id of yours, ' \
                             'or with "%s" if yours is not one of them' % (', '.join(held), UNLISTED)
    return None


def subagent_ledger_folder(explicit, config, ledger):
    """subagent-ledger's folder: the argument, then the config's subagent_ledger_folder, then that skill's rule."""
    if explicit:
        return Path(explicit).expanduser()
    data, path = rows.load_config(config)
    named = data.get('subagent_ledger_folder')
    if named is not None:
        if not isinstance(named, str) or not named:
            raise ValueError('the config %s gives subagent_ledger_folder as something other than a path' % path)
        return rows.relative_to_config(named, path)
    return Path(ledger.ledger_folder())


def write(row, ledger=None, owners=None, config=None, subagent_ledger=None, _unreadable=None):
    """Write one failure row, returning the Outcome the command would exit with; never exits or raises.

    `config` is a config path (default `$AGENT_ETHICS_CONFIG`); `subagent_ledger` names subagent-ledger's folder
    in place of the config's and its own rule. An error nothing below expects is a failed write, exit 2, with its
    error line.
    """
    try:
        return _write(row, ledger, owners, config, subagent_ledger, _unreadable)
    except Exception as exc:
        message = 'the row was not written: the writer failed with %s: %s' % (exc.__class__.__name__, exc)
        try:
            folder = rows.ledger_folder(ledger, config)
        except Exception:
            folder = None
        try:
            module = load_subagent_ledger()
        except Exception:
            module = None
        try:
            error_line(folder, 'write', message, _held(row), sorted(row) if isinstance(row, dict) else [], module)
        except Exception:
            print(message, file=sys.stderr)
        return Outcome(2, message=message)


def _write(row, ledger, owners, config, subagent_ledger, _unreadable):
    keys = sorted(row) if isinstance(row, dict) else []
    held = _held(row)
    try:
        module = load_subagent_ledger()
    except NotScrubbable as exc:
        return Outcome(2, message='%s, so no row is written' % exc)
    try:
        folder = rows.ledger_folder(ledger, config, make=True)
    except (rows.ReadFailed, OSError) as exc:
        error_line(None, 'write', str(exc), held, keys, module)
        return Outcome(2, message=str(exc))

    def refuse(code, stage, message):
        error_line(folder, stage, message, held, keys, module)
        return Outcome(code, message=message)

    if _unreadable:
        return refuse(1, 'malformed', 'refused as malformed: %s' % _unreadable)
    if not isinstance(row, dict):
        return refuse(1, 'malformed', 'refused as malformed: the row is not a JSON object')
    row = dict(row)
    row['row_id'] = str(uuid.uuid4())
    row.setdefault('at', now())

    table, problem, code = owner_table(owners)
    if problem:
        return refuse(code, 'malformed' if code == 1 else 'write', problem)

    problems = schemas.validate(row, schemas.load('failure-row'))
    if problems:
        return refuse(1, 'malformed', 'refused as malformed: %s' % '; '.join(problems))
    if not any(h == row['harness'] for h, _, _ in table):
        return refuse(1, 'malformed', 'refused as malformed: the owner table names no row for the row\'s harness '
                                      '(field harness)')
    if not any(h == row['harness'] and c == row['class'] for h, _, c in table):
        return refuse(1, 'malformed', 'refused as malformed: the owner table names no row for the row\'s class on '
                                      'its harness (field class)')

    try:
        row = scrubbed(row, module)
    except Exception as exc:
        return refuse(2, 'write', 'the row could not be scrubbed, so it was not written: %s' % exc.__class__.__name__)
    held = _held(row)
    try:
        calls_folder = subagent_ledger_folder(subagent_ledger, config, module)
    except Exception as exc:
        return refuse(2, 'write', 'subagent-ledger\'s folder could not be named: %s' % exc)

    path = folder / LOCK_FILE
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with open(path, 'a+b') as lock:
            with module._lock(lock):
                matching = rows.session_files(folder, row['session'])
                path = matching[0] if matching else folder / rows.file_name(row['session'])
                existing = []
                for each in matching:
                    existing += _parsed(each.read_bytes())
                found = duplicate(row, existing)
                if found:
                    return refuse(3, 'duplicate', 'refused as a duplicate: its %s equals an id of the mechanical row '
                                                  '%s' % found)
                taken = owned(row, table, folder, calls_folder, module)
                if taken:
                    return refuse(4, 'owned', 'refused: class %s belongs to the %s on this harness, and %s'
                                  % (row['class'], taken[0], taken[1]))
                with open(path, 'ab') as handle:
                    handle.write((json.dumps(row, ensure_ascii=False) + '\n').encode('utf-8'))
                    handle.flush()
    except OSError as exc:
        return refuse(2, 'write', 'the row could not be written to %s: %s' % (path, exc.strerror or exc))
    return Outcome(0, row_id=row['row_id'])


def main(argv=None):
    parser = argparse.ArgumentParser(prog='write_failure.py', description='Write one failure row, read as JSON '
                                                                          'from standard input.')
    parser.add_argument('--ledger')
    parser.add_argument('--owners')
    parser.add_argument('--config')
    parser.add_argument('--subagent-ledger')
    try:
        args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    text = sys.stdin.buffer.read()
    row, unreadable = None, None
    try:
        row = schemas.read_json(text.decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        unreadable = 'the row on standard input is not RFC 8259 JSON in UTF-8'
    outcome = write(row, ledger=args.ledger, owners=args.owners, config=args.config,
                    subagent_ledger=args.subagent_ledger, _unreadable=unreadable)
    if outcome.code == 0:
        print(outcome.row_id)
    else:
        print('write_failure.py: %s' % outcome.message, file=sys.stderr)
    return outcome.code


if __name__ == '__main__':
    sys.exit(main())
