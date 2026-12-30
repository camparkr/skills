#!/usr/bin/env python3
"""The validator: the draft checks on a reflection, and the close-id prefix check on an entries file.

    python3 validate.py draft --draft <file> [--ledger <dir>] [--config <file>] [--subagent-ledger <dir>]
                              [--roster <dir>] [--entries <file>]
    python3 validate.py entries --entries <file>

The draft's shape is `draft.py`'s; the entry each item becomes is `entries.schema.json`'s. On a draft it reads the
session's rows through `rows.py`, its label lines from the subagent ledger (the folder as the labeller finds it), the
roster and the close's records in the entries file (as `screen.py` finds it), and refuses, naming each failure it finds
and not only the first:

1. A failure mode that cites no failure row, label line, turn, artefact or transcript window; a cited failure row that is not one of
   the session's rows; a cited label line that is not one of the session's label lines.
2. A row of the session neither named under an item nor stated to show none; a statement with no row, a row that is
   not the session's, or a blank statement.
3. A virtue that cites no inspection surface.
4. An item without its three names (`plain_name`, `greek_name`, `computing_term`): each is the roster's text for the
   item's mode, or, where the roster holds none, a non-empty string, which may state the lack. A mode that is not an
   entry of the roster.
5. A footer line left blank: no evidence, or a blank `rule_that_should_have_fired`, `counterweight` or
   `destination` (the literal `none` is filled), or a verdict other than `confirmed` or `rejected`.
6. A blank description, or one of more than 30 words, words being what whitespace separates.
7. A call approved for labelling at this close that has no label line and is not in `unlabelled` with a reason.
8. An entries file that holds no `draft` record for this close, which `entries.py mint` writes there when the close
   starts. With no `--entries`, the file is found from the working folder, so from another repository it is not this
   close's: check 7 would find no call there and, with no `--ledger`, check 2 no row.
9. A header whose `sent` or `withheld` is not what the send log in that file gives for this close. Where check 8
   refuses, this one is not printed.

It also refuses an item whose only evidence is mechanical rows (a mechanical row is evidence, never an item), item
numbers that do not run 1 to n in order, and any item or header field the entries schema would refuse. Each problem
names the item by its number, or the row or the call by its id, and the field.

On an entries file it checks every whole line against `entries.schema.json`, and that an entry's `entry_id` and an
amendment's `amends` begin with the record's own `close_id` followed by `/`, which no schema keyword can state. A
last line with no final newline is a write cut off, read as absent, and reported, not refused.

Exit codes: 0, every check passes (the counts printed, a zero included); 1, refused, each problem on its own line;
2, the command was wrong, or the draft, the rows, the roster, the send log or the file could not be read.
"""

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import draft as drafts  # noqa: E402
import labeller  # noqa: E402
import rows as rows_module  # noqa: E402
import schemas  # noqa: E402
import screen  # noqa: E402

WORD_LIMIT = 30
MODE_CITES = ('failure_row', 'label_line', 'turn', 'artefact', 'window')
VERDICTS = ('confirmed', 'rejected')
# The entry fields set by the writer, used only to build the entry an item would become for the schema check.
PLACEHOLDER = {'record': 'entry', 'close_id': 'placeholder@2000-01-01T00:00:00Z',
               'entry_id': 'placeholder@2000-01-01T00:00:00Z/1', 'verdict': 'confirmed'}
# The schema's paths the checks below do not name themselves.
SCHEMA_PATHS = ('at $.evidence[', 'at $.number', 'at $.workspace')


def blank(value):
    return not isinstance(value, str) or not value.strip()


def words(text):
    return len(text.split())


def mechanical_only(item, row_kinds):
    """True when every citation is a failure row and every one of them is a known mechanical row."""
    evidence = item.get('evidence')
    if not isinstance(evidence, list) or not evidence:
        return False
    if any(not isinstance(e, dict) or e.get('kind') != 'failure_row' for e in evidence):
        return False
    return all(row_kinds.get(e.get('ref')) == 'mechanical' for e in evidence)


def item_problems(item, label, roster=None, row_kinds=None, label_calls=None, names=True):
    """The problems with one item, or with an entry an amendment changes, each starting with `label`.

    `roster` ({id: entry}) decides whether the mode is a failure mode or a virtue, and holds its names;
    `row_kinds` ({row_id: kind}) and `label_calls` (a set of call ids) are the session's, where they were read. A
    missing one skips its checks."""
    if not isinstance(item, dict):
        return ['%s: not a JSON object' % label]
    problems = []
    mode = item.get('mode')
    if names:
        held = item.get('names') if isinstance(item.get('names'), dict) else {}
        listed = (roster or {}).get(mode) if isinstance(mode, str) else None
        for key in drafts.NAME_KEYS:
            name = (listed or {}).get(key)
            if not blank(name):
                if held.get(key) != name:
                    problems.append('%s: names.%s: not the roster\'s name for %s, which is: %s'
                                    % (label, key, mode, name))
            elif blank(held.get(key)):
                problems.append('%s: names.%s: blank or absent; give the name, or state that it has none'
                                % (label, key))
    kind = None
    if blank(mode):
        problems.append('%s: mode: blank; give the roster id of the failure mode or virtue' % label)
    elif roster is not None:
        if mode not in roster:
            problems.append('%s: mode: %s is not an entry of the roster, so its three names cannot be stated'
                            % (label, mode))
        else:
            kind = roster[mode]['kind']
    description = item.get('description')
    if blank(description):
        problems.append('%s: description: blank' % label)
    elif words(description) > WORD_LIMIT:
        problems.append('%s: description: %d words, over the limit of %d' % (label, words(description), WORD_LIMIT))
    evidence = item.get('evidence')
    if not isinstance(evidence, list) or not evidence:
        problems.append('%s: evidence: no citation; the footer\'s evidence line is empty' % label)
        evidence = []
    for key in drafts.FOOTER_TEXT:
        if blank(item.get(key)):
            problems.append('%s: %s: blank; fill it, or state none' % (label, key))
    if 'verdict' in item and item['verdict'] not in VERDICTS:
        problems.append('%s: verdict: not one of %s' % (label, ', '.join(VERDICTS)))
    cited = [e for e in evidence if isinstance(e, dict)]
    if kind == drafts.FAILURE_MODE and evidence and not [e for e in cited if e.get('kind') in MODE_CITES]:
        problems.append('%s: evidence: the failure mode cites no failure row, label line, turn, artefact or window' % label)
    if kind == drafts.VIRTUE and not [e for e in cited if e.get('kind') == 'inspection_surface']:
        problems.append('%s: evidence: the virtue cites no inspection surface' % label)
    for citation in cited:
        ref = citation.get('ref')
        if citation.get('kind') == 'failure_row' and row_kinds is not None and ref not in row_kinds:
            problems.append('%s: evidence: failure row %s is not a row of this session' % (label, ref))
        if citation.get('kind') == 'label_line' and label_calls is not None and ref not in label_calls:
            problems.append('%s: evidence: label line %s is not a label line of this session' % (label, ref))
    if row_kinds is not None and mechanical_only(item, row_kinds):
        problems.append('%s: evidence: its only evidence is mechanical rows; cite the act or response as well (a '
                        'turn, a dispatch, a label line on another call, an artefact or a judgement row)' % label)
    problems += schema_problems(item, label)
    return problems


def schema_problems(item, label):
    """What the entries schema refuses in the entry this item would become, at the fields the checks above do not
    name: each citation's shape, the number and the workspace object."""
    schema = schemas.load('entries')
    entry = dict(PLACEHOLDER, date='2000-01-01', **dict((key, 'placeholder') for key in drafts.DRAFT_LEVEL
                                                         if key != 'date'))
    for key in drafts.item_keys():
        if key in item and key != 'verdict':
            entry[key] = item[key]
    return ['%s: %s' % (label, problem) for problem in schemas._validate(entry, schema['$defs']['entry'], schema, '$')
            if problem.startswith(SCHEMA_PATHS) or problem == 'at $: no number (required)']


def check_draft(draft, rows, label_calls, roster, approved):
    """Every problem with a draft, given the session's rows, its label lines' call ids, the roster and the ids of the
    calls approved for labelling at its close."""
    problems = []
    schema = schemas.load('entries')
    for key in ('close_id',) + drafts.DRAFT_LEVEL:
        sub = schema['$defs']['draft']['properties'].get(key) if key in ('close_id', 'session') else \
            schema['$defs']['entry']['properties'][key]
        for problem in schemas._validate(draft.get(key), sub, schema, key):
            problems.append('draft: %s' % problem)
    items = draft.get('items') if isinstance(draft.get('items'), list) else []
    numbers = [i.get('number') if isinstance(i, dict) else None for i in items]
    if numbers != list(range(1, len(items) + 1)):
        problems.append('draft: items: their numbers run %s, not 1 to %d in order' % (numbers, len(items)))
    row_kinds = dict((r.get('row_id'), r.get('kind')) for r in rows)
    placed = set()
    for position, item in enumerate(items, 1):
        number = item.get('number') if isinstance(item, dict) else position
        problems += item_problems(item, 'item %s' % number, roster, row_kinds, label_calls)
        for citation in (item.get('evidence') or []) if isinstance(item, dict) else []:
            if isinstance(citation, dict) and citation.get('kind') == 'failure_row':
                placed.add(citation.get('ref'))
    statements = draft.get('shows_none') if isinstance(draft.get('shows_none'), list) else None
    if statements is None:
        problems.append('draft: shows_none: not a list')
        statements = []
    for number, statement in enumerate(statements, 1):
        ids = statement.get('row_ids') if isinstance(statement, dict) else None
        if not isinstance(ids, list) or not ids:
            problems.append('shows_none %d: row_ids: no row' % number)
            ids = []
        if blank(statement.get('statement') if isinstance(statement, dict) else None):
            problems.append('shows_none %d: statement: blank' % number)
        for row_id in ids:
            if row_id not in row_kinds:
                problems.append('shows_none %d: row %s is not a row of this session' % (number, row_id))
            placed.add(row_id)
    for row in rows:
        if row.get('row_id') not in placed:
            problems.append('row %s: neither named under an item nor stated to show none' % row.get('row_id'))
    listed = draft.get('unlabelled') if isinstance(draft.get('unlabelled'), list) else []
    reasoned = [u.get('call_id') for u in listed if isinstance(u, dict) and not blank(u.get('reason'))]
    for call_id in approved:
        if call_id not in label_calls and call_id not in reasoned:
            problems.append('call %s: approved for labelling, with no label line, and not in unlabelled with a reason; '
                            'put back the entry assemble.py wrote' % call_id)
    header = dict(draft.get('header') or {}, record='header', close_id=draft.get('close_id'),
                  shows_none=statements)
    problems += ['header: %s' % p for p in schemas.validate(header, schema)]
    return problems


def prefix_problems(record):
    """An entry's `entry_id` or an amendment's `amends` that does not begin with the record's own close id."""
    if not isinstance(record, dict):
        return []
    close_id = record.get('close_id')
    for kind, key in (('entry', 'entry_id'), ('amendment', 'amends')):
        if record.get('record') == kind:
            value = record.get(key)
            if not isinstance(close_id, str) or not isinstance(value, str) or \
                    not value.startswith(close_id + '/'):
                return ['%s: does not begin with the record\'s own close_id and /' % key]
    return []


def record_problems(record, schema=None):
    """The entries schema's problems with one record, then the prefix check's."""
    return schemas.validate(record, schema or schemas.load('entries')) + prefix_problems(record)


def entries_file_problems(draft, entries, minted, sends):
    """The draft against the file `entries`: whether the close was `minted` there, or else its header against `sends`,
    what the send log there says this close sent and withheld."""
    header = draft.get('header') or {}
    if minted and header.get('sent') == sends['sent'] and header.get('withheld') == sends['withheld']:
        return []
    missing = '' if Path(entries).is_file() else ' (no such file)'
    advice = ('The file read was %s%s. If that is not this close\'s, give the right one by --entries, or run this from '
              'the repository the close was made in' % (Path(entries).resolve(), missing))
    if not minted:
        return ['close %s: the entries file holds no draft record for it. %s' % (draft.get('close_id'), advice)]
    return ['header: sent and withheld are not what the send log gives for this close. %s. If it is, the header was '
            'changed or is out of date: run assemble.py again, to a new file, and take its header' % advice]


def session_reads(draft, args):
    import entries as writer
    session = draft.get('session')
    if blank(session):
        raise drafts.DraftError('the draft names no session')
    found = rows_module.read_rows(session, ledger=args.ledger, config=args.config)
    folder = labeller.subagent_ledger_folder(args.subagent_ledger, args.config)
    calls = set(line.get('call_id') for line in drafts.label_lines(folder, session))
    entries = screen.entries_file(session, explicit=args.entries, config=args.config, make=False)
    close_id = draft.get('close_id')
    approved, sends = list(screen.approved_calls(entries, close_id)), screen.statement(entries, close_id)
    minted = any(record.get('record') == 'draft' for record in writer.of_close(writer.read_records(entries), close_id))
    return found['rows'], calls, approved, entries, minted, sends


def main_draft(args):
    try:
        draft = drafts.read(args.draft)
        roster = drafts.read_roster(args.roster)
        rows, calls, approved, entries, minted, sends = session_reads(draft, args)
    except Exception as exc:
        print('validate.py: cannot check: %s' % exc, file=sys.stderr)
        return 2
    problems = (check_draft(draft, rows, calls, roster, approved)
                + entries_file_problems(draft, entries, minted, sends))
    for problem in problems:
        print(problem)
    counts = '%d items checked, %d rows, %d calls approved for labelling' % (len(draft['items']), len(rows),
                                                                              len(approved))
    if problems:
        print('%s; refused: %d problems' % (counts, len(problems)))
        return 1
    print('%s; all pass' % counts)
    return 0


def main_entries(args):
    import entries
    try:
        found, torn = entries.whole_records(Path(args.entries))
    except entries.EntriesError as exc:
        print('validate.py: %s' % exc, file=sys.stderr)
        return 2
    schema = schemas.load('entries')
    problems = []
    for number, record in found:
        kind = record.get('record') if isinstance(record, dict) else None
        problems += ['line %d (%s): %s' % (number, kind or 'no record kind', p) for p in record_problems(record, schema)]
    if torn:
        print('line %d: no final newline: a write cut off, read as absent' % (len(found) + 1))
    for problem in problems:
        print(problem)
    if problems:
        print('%d records checked; refused: %d problems' % (len(found), len(problems)))
        return 1
    print('%d records checked, all pass' % len(found))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog='validate.py', description="Check a draft reflection or an entries file.")
    sub = parser.add_subparsers(dest='command')
    one = sub.add_parser('draft')
    one.add_argument('--draft', required=True)
    one.add_argument('--ledger')
    one.add_argument('--config')
    one.add_argument('--subagent-ledger')
    one.add_argument('--roster')
    one.add_argument('--entries')
    two = sub.add_parser('entries')
    two.add_argument('--entries', required=True)
    try:
        args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    if args.command == 'draft':
        return main_draft(args)
    if args.command == 'entries':
        return main_entries(args)
    parser.print_usage(sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main())
