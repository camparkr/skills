#!/usr/bin/env python3
"""The reflection assembler: a close's draft items, drawn from the session's failure rows, label lines and windows.

    python3 assemble.py --session <id> --close-id <id> --labeller-state ran|failed|not_needed
                        [--labeller-failure <text>] [--capture-configured] [--unseen-class <class> ...]
                        [--harness <name>] [--model <name>] [--transcript <file>] [--window-marks <file>]
                        [--ledger <dir>] [--config <file>] [--subagent-ledger <dir>] [--roster <dir>]
                        [--entries <file>] --out <file>

It writes the draft (its shape is `draft.py`'s) to `--out` and prints one summary line: the items, the rows, the
rows proposed as showing none, the rows left for the agent to place and the calls left unlabelled, each a zero where
there are none. The close id is the one `entries.py mint` gave at the close's start.

What it reads: the session's rows through `rows.py` (`--ledger`, `--config`); the newest label line of each call in
the session's subagent ledger, the folder as the labeller finds it (`--subagent-ledger`, then
`$SUBAGENT_LEDGER_DIR`, the config's, subagent-ledger's own); the roster (`--roster`, default the skill's
`roster/`); the session's send log in its entries file (as `screen.py` finds it); the failure capture's log beside
the rows; and, with `--window-marks`, the transcript pass's `send` output, each window line's marks.

The items are of two kinds:

- One item per mode a label line or a transcript window marks, in the order the modes are first marked (label
  lines first, then windows), a mode's id read by the labeller's rule for earlier ids. It cites each label line
  marking it, every failure row naming that line's call (`call_id` or `tool_use_id`), each row once, and each window
  marking it, as evidence of kind `window` whose reference is the pass's window id. A window the pass withheld
  carries no marks and adds nothing; one the service left unlabelled is listed in `unlabelled` by its window id.
- One item per judgement row that no marked call's item cites, citing that row, its mode left for the agent.

The items that cite a judgement row come first, and then the rest. Within each part, the items of modes come before the
items of rows. They are numbered from 1 in that order, the numbers fixed from here on.

Each item carries its mode's three names from the roster, and a blank description and footer for the agent to
write. A mechanical row is evidence, never an item: one that no item cites is proposed as showing none when it is a
`source: hook` row whose call, in the transcript, was followed at once by a call of the same tool with the same
input that was served; the rows so proposed make one statement, for the agent to keep or break up. Every other
mechanical row is listed in `to_place`, for the agent to cite under an item or state to show none. The transcript
read is Claude Code's (`tool_use` and `tool_result` blocks); with none given or none readable, nothing is proposed.

A label line whose labelling failed (its `failure_modes` holds no list) is listed in `unlabelled` with its reason,
and no mode is given for it. So is each call the send log says was approved for labelling at this close and that has no
label line in the session's ledger. Its reason is what became of its requests, from the send log. The ledger keeps one
return for a whole labelling run, with its first failure, so the reason then gives what each failed run of this close
recorded; a run made from another session is in that session's file, and is not read. A withheld call is in the
header's `withheld` alone.

The header. `sent` and `withheld` come from this close's send-log lines (`screen.statement`); the capture's `seen`
and `failed_writes` from `failure-capture.jsonl` in the rows' folder (a `seen` line for the session; `error` lines
of stage `malformed` or `write`); `labeller_state` and `labeller_failure` are given by the agent, who ran the
labeller; `configured_not_run` is true where `--capture-configured` says the harness's settings name the capture
and no `seen` line appeared; `unseen_classes` are the classes `hook-scope.json`, beside this script, says the draft's
harness cannot see, then any other class given by `--unseen-class`, each once. A harness that file does not list adds
none.

Exit codes: 0, the draft was written (a draft with no item included); 1, a read stopped on a bad row; 2, the
command was wrong, or the rows, the roster, a ledger or `hook-scope.json` could not be read, or the draft could not be
written.
"""

import argparse
import json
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
import validate  # noqa: E402

SCOPE_FILE = HERE / 'hook-scope.json'
LABELLER_STATES = ('ran', 'failed', 'not_needed')
PROPOSED_STATEMENT = 'Each of these calls failed, and the same call, made next, was served.'
NO_MODEL = 'unrecorded (no --model was given)'
NO_HARNESS = 'unrecorded (no row names a harness, and no --harness was given)'
FAILED_WRITE_STAGES = ('malformed', 'write')


def tool_calls(path):
    """The transcript's tool calls in order, each {id, name, input, served}: served True or False where its result
    is in the transcript, None where it is not. An unreadable transcript gives none."""
    try:
        text = Path(path).read_text(encoding='utf-8', errors='replace')
    except OSError:
        return []
    calls, results = [], {}
    for raw in text.splitlines():
        try:
            row = json.loads(raw)
        except ValueError:
            continue
        message = row.get('message') if isinstance(row, dict) else None
        content = message.get('content') if isinstance(message, dict) else None
        if not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get('type') == 'tool_use':
                calls.append({'id': block.get('id'), 'name': block.get('name'), 'input': block.get('input')})
            elif block.get('type') == 'tool_result':
                results[block.get('tool_use_id')] = not block.get('is_error')
    for call in calls:
        call['served'] = results.get(call['id'])
    return calls


def served_next(row, calls):
    """True when the row's call was followed at once by a served call of the same tool with the same input."""
    ids = [call['id'] for call in calls]
    tool_use_id = row.get('tool_use_id')
    if not tool_use_id or tool_use_id not in ids:
        return False
    position = ids.index(tool_use_id)
    if position + 1 >= len(calls):
        return False
    this, then = calls[position], calls[position + 1]
    return then['served'] is True and then['name'] == this['name'] and then['input'] == this['input']


def names_of(mode, roster):
    entry = roster.get(mode) or {}
    return dict((key, entry.get(key) if isinstance(entry.get(key), str) else '') for key in drafts.NAME_KEYS)


def skeleton_item(mode, roster, evidence):
    item = {'number': 0, 'mode': mode, 'names': names_of(mode, roster) if mode else
            dict((key, '') for key in drafts.NAME_KEYS), 'description': '', 'evidence': evidence}
    for key in drafts.FOOTER_TEXT:
        item[key] = ''
    return item


def read_window_marks(path):
    """The transcript pass's window lines from its `send` output: [(window id, marks or why unlabelled)]."""
    out = []
    for text in Path(path).read_text(encoding='utf-8').splitlines():
        try:
            line = json.loads(text) if text.strip() else None
        except ValueError:
            continue
        if isinstance(line, dict) and isinstance(line.get('window_id'), str) and 'failure_modes' in line:
            out.append((line['window_id'], line['failure_modes']))
    return out


def run_failures(returns, close_id):
    """What each failed labelling run of this close recorded as its reason, each text once. A run is the close's when
    it returned since the close began; both times are RFC 3339 UTC, compared to the second."""
    began, found = close_id.rsplit('@', 1)[1][:19], []
    for back in returns:
        payload, reason = back.get('harness_payload'), back.get('outcome_reason')
        if (isinstance(payload, dict) and str(payload.get('run')).startswith('labeller') and isinstance(reason, dict)
                and reason.get('text') and str(back.get('returned_at'))[:19] >= began):
            found.append(reason['text'])
    return list(dict.fromkeys(found))


def why_unlabelled(sent, answered, failures):
    """Why an approved call has no label line: what became of its requests, then what the failed runs recorded."""
    if not sent:
        why = 'no request for it was sent'
    elif answered < sent:
        why = 'requests sent for it: %d; refused or not answered: %d' % (sent, sent - answered)
    else:
        why = 'requests sent for it: %d, all answered; no label line was written' % sent
    if failures:
        why += '; the labeller recorded: %s' % ' | '.join(failures)
    return 'unrecorded (%s)' % why


def assemble_items(found, labels, roster, calls, windows=(), approved=None):
    """(items, shows_none, to_place, unlabelled) from the session's rows, newest label lines and window marks, and
    `approved`, {call id: why it would have no label line} for each call approved for labelling."""
    marked, unlabelled, cited = {}, [], set()
    for line in labels:
        call_id = line.get('call_id')
        marks = line.get('failure_modes')
        if not isinstance(marks, list):
            unlabelled.append({'call_id': call_id, 'reason': marks if isinstance(marks, str) and marks else
                               'unrecorded (the label line holds no list of marks)'})
            continue
        linked = [r['row_id'] for r in found if call_id in (labeller.row_calls(r) or [])]
        for mark in marks:
            mode = labeller.old_id(mark.get('mode')) if isinstance(mark, dict) else None
            if not isinstance(mode, str) or not mode:
                continue
            entry = marked.setdefault(mode, {'calls': [], 'rows': [], 'windows': []})
            if call_id not in entry['calls']:
                entry['calls'].append(call_id)
            entry['rows'] += [r for r in linked if r not in entry['rows']]
            cited.update(linked)
    lines = set(line.get('call_id') for line in labels)
    unlabelled += [{'call_id': c, 'reason': why} for c, why in (approved or {}).items() if c not in lines]
    for window_id, marks in windows:
        if not isinstance(marks, list):
            unlabelled.append({'call_id': window_id, 'reason': marks if isinstance(marks, str) and marks else
                               'unrecorded (the window line holds no list of marks)'})
            continue
        for mark in marks:
            mode = labeller.old_id(mark.get('mode')) if isinstance(mark, dict) else None
            if not isinstance(mode, str) or not mode:
                continue
            entry = marked.setdefault(mode, {'calls': [], 'rows': [], 'windows': []})
            if window_id not in entry['windows']:
                entry['windows'].append(window_id)
    items = []
    for mode, entry in marked.items():
        evidence = ([{'kind': 'label_line', 'ref': c} for c in entry['calls']] +
                    [{'kind': 'failure_row', 'ref': r} for r in entry['rows']] +
                    [{'kind': 'window', 'ref': w} for w in entry['windows']])
        items.append(skeleton_item(mode, roster, evidence))
    proposed, to_place = [], []
    for row in found:
        if row['row_id'] in cited:
            continue
        if row.get('kind') == 'judgement':
            items.append(skeleton_item('', roster, [{'kind': 'failure_row', 'ref': row['row_id']}]))
        elif row.get('source') == 'hook' and served_next(row, calls):
            proposed.append(row['row_id'])
        else:
            to_place.append(row['row_id'])
    row_kinds = dict((r['row_id'], r.get('kind')) for r in found)
    items.sort(key=lambda item: not any(e['kind'] == 'failure_row' and row_kinds.get(e['ref']) == 'judgement'
                                        for e in item['evidence']))
    for number, item in enumerate(items, 1):
        item['number'] = number
    for item in items:
        if validate.mechanical_only(item, row_kinds):
            raise AssertionError('item %d holds only mechanical rows' % item['number'])
    shows_none = [{'row_ids': proposed, 'statement': PROPOSED_STATEMENT}] if proposed else []
    return items, shows_none, to_place, unlabelled


def scope_unseen(harness):
    """The classes the scope file says the harness's capture cannot see; none for a harness it does not list. Raises
    where the file cannot be read: a report that then said nothing was unseen would be false."""
    try:
        scope = schemas.read_json(SCOPE_FILE.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise ValueError('the scope %s could not be read: %s' % (SCOPE_FILE, exc.__class__.__name__))
    harnesses = scope.get('harnesses') if isinstance(scope, dict) else None
    if not isinstance(harnesses, dict):
        raise ValueError('the scope %s names no harnesses' % SCOPE_FILE)
    if harness not in harnesses:
        return []
    entry = harnesses[harness]
    unseen = entry.get('unseen_classes') if isinstance(entry, dict) else None
    if not isinstance(unseen, list) or any(not isinstance(name, str) for name in unseen):
        raise ValueError('the scope %s gives harness %s no list of unseen_classes' % (SCOPE_FILE, harness))
    return unseen


def capture_state(folder, session, configured, harness, given):
    """The header's capture_state from the capture log in the rows' folder, the harness's scope and the classes given."""
    seen, failed = False, 0
    path = Path(folder) / rows_module.CAPTURE_LOG
    if path.is_file():
        for _number, text in rows_module.lines_of(path.read_bytes()):
            try:
                line = schemas.read_json(text) if text is not None else None
            except ValueError:
                line = None
            if not isinstance(line, dict) or not rows_module.same_session(line.get('session'), session):
                continue
            if line.get('line') == 'seen':
                seen = True
            elif line.get('line') == 'error' and line.get('stage') in FAILED_WRITE_STAGES:
                failed += 1
    return {'seen': seen, 'configured_not_run': bool(configured) and not seen, 'failed_writes': failed,
            'unseen_classes': list(dict.fromkeys(scope_unseen(harness) + given))}


def build(args):
    roster = drafts.read_roster(args.roster)
    found = rows_module.read_rows(args.session, ledger=args.ledger, config=args.config)['rows']
    folder = labeller.subagent_ledger_folder(args.subagent_ledger, args.config)
    labels = drafts.label_lines(folder, args.session)
    calls = tool_calls(args.transcript) if args.transcript else []
    windows = read_window_marks(args.window_marks) if args.window_marks else []
    entries = screen.entries_file(args.session, explicit=args.entries, config=args.config)
    sends = screen.statement(entries, args.close_id)
    read, _why = labeller.session_lines(folder, args.session)
    failures = run_failures(read[1] if read else [], args.close_id)
    approved = dict((call_id, why_unlabelled(sent, answered, failures))
                    for call_id, (sent, answered) in screen.approved_calls(entries, args.close_id).items())
    items, shows_none, to_place, unlabelled = assemble_items(found, labels, roster, calls, windows, approved)
    harnesses = [r.get('harness') for r in found if isinstance(r.get('harness'), str) and r.get('harness')]
    harness = args.harness or (harnesses[0] if harnesses else NO_HARNESS)
    header = {'labeller_state': args.labeller_state}
    if args.labeller_failure:
        header['labeller_failure'] = args.labeller_failure
    header['capture_state'] = capture_state(rows_module.ledger_folder(args.ledger, args.config), args.session,
                                            args.capture_configured, harness, args.unseen_class)
    header['sent'] = sends['sent']
    header['withheld'] = sends['withheld']
    draft = {'close_id': args.close_id, 'session': args.session, 'date': drafts.close_date(args.close_id),
             'harness': harness, 'model': args.model or NO_MODEL, 'header': header, 'items': items,
             'shows_none': shows_none, 'to_place': to_place, 'unlabelled': unlabelled}
    summary = {'assembled': True, 'draft': str(args.out), 'items': len(items), 'rows': len(found),
               'proposed_shows_none': sum(len(s['row_ids']) for s in shows_none), 'to_place': to_place,
               'unlabelled': [u['call_id'] for u in unlabelled], 'transcript_calls': len(calls),
               'window_marks': len(windows)}
    return draft, summary


def main(argv=None):
    parser = argparse.ArgumentParser(prog='assemble.py', description="Draft a close's items from rows and labels.")
    parser.add_argument('--session', required=True)
    parser.add_argument('--close-id', required=True)
    parser.add_argument('--labeller-state', required=True, choices=LABELLER_STATES)
    parser.add_argument('--labeller-failure')
    parser.add_argument('--capture-configured', action='store_true')
    parser.add_argument('--unseen-class', action='append', default=[])
    parser.add_argument('--harness')
    parser.add_argument('--model')
    parser.add_argument('--transcript')
    parser.add_argument('--window-marks')
    parser.add_argument('--ledger')
    parser.add_argument('--config')
    parser.add_argument('--subagent-ledger')
    parser.add_argument('--roster')
    parser.add_argument('--entries')
    parser.add_argument('--out', required=True)
    try:
        args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    if args.labeller_state == 'failed' and not args.labeller_failure:
        print('assemble.py: --labeller-failure is required where --labeller-state is failed: the report states '
              'the failure', file=sys.stderr)
        return 2
    if not args.close_id.startswith(args.session + '@'):
        print('assemble.py: the close id %s is not one of session %s' % (args.close_id, args.session),
              file=sys.stderr)
        return 2
    try:
        draft, summary = build(args)
    except rows_module.ReadStopped as exc:
        print('assemble.py: the read stopped: %s' % exc, file=sys.stderr)
        return 1
    except labeller.write_failure.NotScrubbable as exc:
        print('assemble.py: cannot assemble: %s' % exc, file=sys.stderr)
        return 2
    except Exception as exc:
        print('assemble.py: cannot assemble: %s: %s' % (exc.__class__.__name__, exc), file=sys.stderr)
        return 2
    try:
        drafts.write(args.out, draft)
    except OSError as exc:
        print('assemble.py: the draft could not be written to %s: %s' % (args.out, exc), file=sys.stderr)
        return 2
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
