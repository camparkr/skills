#!/usr/bin/env python3
"""List a session's calls from its ledger, and name every call the ledger cannot show.

    python3 calls.py --session <id> [--ledger <folder>] [--since <RFC 3339>] [--until <RFC 3339>] --json
    python3 calls.py --session <id> ... --count-check --harness <name> --transcript <path> [--transcript <path> ...]
    python3 calls.py --session <id> [--ledger <folder>] --prune

It prints one JSON object on standard output:

    {"session", "ledger", "read_at", "calls": [...], "absences": [...], "count_check": ...}

With --count-check it also lists, as `received_messages` and never as calls, each message another session sent
this one, read from the transcripts given (see received_messages()).

`calls` holds one row per call, in dispatch order, but for each message to another running session (route
`peer-session`), listed in a group of its own, `peer_sessions`, in the same row shape. The rest of `calls` merging the call's dispatch and return records:
the frame from the return record where there is one, and each selectable field from the record that
carries it. Where both records carry a field and one fills it while the other reads `unrecorded
(<reason>)`, the row shows the filled value; where both fill it, the return's. A field the record names
in `fields_not_chosen` prints `not chosen`; a field on and unfilled prints as the record holds it,
`unrecorded (<reason>)`. A field neither record carries nor names, because the record was written
before the field existed, prints `unrecorded (not on this record: written before the field existed)`,
never null. Nothing is filled in. A field no longer selectable is printed only where a record
carries it, as written. A return with no dispatch record still has its row, its dispatch side reading
`unrecorded (no dispatch record)`.

Each row also carries `labels`, joined from the session's label lines by `call_id`: `labelled_because`,
`failure_modes`, `likelihoods`, `cutoff`, `roster_revision`, `question_revision`, `labeller_model`,
`labeller_call_ids` and `labelled_at` from the newest label line for the call, and `earlier`, the number of
older ones. Where that line is a tree labeller's, it also shows `groups`, `not_asked` and `tree_revision` as
written; a mode in `not_asked` was not asked, so it is never among `failure_modes`. A call with no label line reads
`unrecorded (no label line for this call)`.

`absences` names each call, or each failed capture, the rows cannot show, with the witness lines
(`SubagentStart`, `SubagentStop`) the ledger holds for its subagent:

  * `no return record`: a dispatch with no return. With a `SubagentStop` witness the return capture
    failed; without one, the subagent had not stopped when the ledger was read. A dispatch is tied to
    its subagent by its return record, or by the join a background call's PostToolUse left in
    `<ledger>/.pending/<session>/`; a foreground call whose PostToolUse never came has no such tie,
    so its absence carries no witnesses.
  * `no dispatch record`: a return whose dispatch was never written.
  * `record rejected: <reason>` and `write failed: <reason>`: an error line in capture-errors.jsonl
    naming the session. One naming a call with a row is listed beside that row, in place of the two
    above. Error lines naming the same call, stage and reason are one absence, whose `records` names
    each record that failed, such as ["dispatch", "return"].
  * `label for no call`: a label line whose `call_id` names no row.
  * `unattributed capture error`: an error line with no session, timed inside the session's span.
  * `record unattributed: <reason>`: a record in unattributed.jsonl, timed inside the session's span.
  * `<n> subagent dispatches in the transcript have no record`, or the reverse, and `<n> searches,
    fetches or MCP reads in the transcript have no record`, or the reverse, from the count check. Its call id reads
    `unrecorded (a count names no call)`.
  * `a kept part's pending file has no record: <file>`, from the count check: a part's pending triage file the keep
    script marked kept, which the capture has not written as a kept record. Its call id reads
    `unrecorded (a kept part makes no call)`.

A kept part's record (`kept`) is no call, and no row: the count check counts the session's kept records apart, as
`kept`, zero included, and compares none of them with the transcript. A dispatch that matches one is a fault (see
`a kept part was sent` below).

The session's span runs from its first ledger line to its last, or across --since and --until where
given.

Without --count-check the reader opens the ledger folder's own files only, and no transcript. With it,
it counts in each transcript given the distinct tool-call ids of the harness's subagent tools
(subagent-tools.json), and compares each caller's count with the ledger's: its subagent dispatch
records, its returns with no dispatch, and the error lines naming a call that has no row. It counts the
harness's searches, fetches and MCP reads (subagent-tools.json `outside_tools`, less the tools of a
server config.json's `mcp_not_calls` lists) the same way, as `outside_by_caller`, against the ledger's
search, fetch and mcp records; where the harness's transcript form for them is not known, that count reads
`unrecorded (<why>)`. Both sides read an MCP server's name from the tool's name, `Claude_Browser` in
`mcp__Claude_Browser__computer`, the transcript side from its tool use and the ledger side from the record's
`harness_payload.tool_name`; the display name a capture records, `Claude Browser`, is not read. In a Claude Code
transcript only an assistant row records a call: a row of another type that copies one, such as an
`api-request-blob` row copying a request the harness sent, is not counted.
`difference` sums the two. `faults` counts, by kind, each return that does not match its source: one
carrying an unrecorded check result; one whose last check result naming a text names one whose SHA-256 differs from
its answer's, where a result whose SHA-256 reads `unrecorded (<why>)` names none;
one naming an event its route never sends, or SubagentStop with no SubagentStop witness for its agent; on a call whose
subagent transcript (beside a transcript given) shows a delivered hand-back, an answer other than the last one
delivered; on a message sent to a subagent, an earlier or a later turn's report, or an answer other than the report of
the turn the message started (message_fault()); and a member's return whose counters differ from its whole
transcript's, where the member was never resumed and its wait finished. It counts too, from the check results and
dispositions (decision_faults()): each `fail` no disposition settles when the count runs, a run's end included; each
disposition naming a result its call does not carry, where a disposition made by hand (`by_hand`) may also name a
result its check's output carried, if that output was for its own call; each `repaired` disposition with no commit
after it changing its paths; each witness line whose check run differs from, or is missing on, the returns of its call
and of each resumption continuing it, in turn;
each witness line carrying a result of a call written after that call's return; and each call ended with no hand-back:
a dispatch with no return whose member's last stop reached the parent with no report. It counts too each dispatch
whose record carries the planning skill's keep-or-send answer `keep` (the decision record whose question is
`d8-keep`) and no override of that decision (keep_faults()), taking only the dispatches inside --since and --until.
It passes over a dispatch whose own record shows `custody_binds` true and its `sender` not among its `custodians`, an
unrecorded sender among none: the planning skill refuses that keep, so custody, not the parent, sent the part.
Where a dispatch in that window lists `decision_records` or `overrides` in its `fields_not_chosen`, that fault reads
`unrecorded (<n> dispatches do not carry decision_records or overrides under the field setting; turn on
decision_records and overrides in config.json's fields to read them)`, never a count, and that note never changes the
exit: the rest of the count check gives it. A dispatch answered `keep` with no override that lists `sender`,
`custodians` or `custody_binds` there reads the same note, naming those three. It counts too, as
`a kept part was sent`, each dispatch inside the window whose member and attempt match a kept record's in this
session, whichever came first, whatever the kept record's answer or override (kept_sent()); a resumption is not
counted again. The count check prints that number as `kept_sent`, zero included. Where the session holds a kept
record and a dispatch in the window lists `member` or `attempt` in its `fields_not_chosen`, both read
`unrecorded (<n> dispatches do not carry member or attempt under the field setting; turn on member and attempt in
config.json's fields to read them)`, and that note never changes the exit either. It prints as `answered` the number
of dispatches inside the window whose record carries the keep-or-send answer `keep` or `send`, zero included, as the
planning skill's close counts it (keep_answered()); a failed request's `unrecorded` answer is neither. A dispatch that
does not carry `decision_records` or `overrides` makes it the same note as the keep fault's, and that changes no
exit. These three, the keep fault, `kept_sent` and `answered`, leave out each dispatch a check or the gate refused
(its return's class is `refused_by_check`), as the planning skill's close does: it sent no part (not_refused()). `{}`
states none; any fault exits 4.
It prints counts only, never an id or a tool input. A transcript it cannot read gives its caller's count as
`unrecorded (<why>)`, and the difference as `unrecorded (<n> transcripts could not be read)`, never a
number made over a count it did not make; where a readable caller still shows a difference, that
difference is printed and the exit is 4. With --since or --until the count check, and the received messages,
take only what lies inside the window: a transcript row by its own timestamp, a ledger record by its dispatch time
(its return time where it has none), an error line by its time. A session whose capture was installed part way
through is checked from the install on.

Each row also carries `dispositions`: the disposition lines naming its call, each as written (kind, result ids,
reason, who decided and when), or `[]`.

Each row also carries `copies`: for each copy its records name (`brief`, `prompt`, `answer`), the path as recorded,
its `state` (`kept`; `removed`, with the `prune` line's `removed_at`; or `missing`, gone with no prune line dated at or
after its record) and its fingerprint: the record's own, else the prune line's for that copy, else unrecorded. The
reader hashes no file. A `prune` witness line is left out of the span, the witness pairing and every count.

--prune removes the session's copy folder, <ledger>/<session>/, where config.json's `keep_copies` is `until-close`
(`always`, or no setting, removes nothing). It refuses, deleting nothing, where the folder holds a file the writer did
not make, a record's fingerprint disagrees with its copy, or a record names a gone copy and carries no fingerprint
for it. Otherwise it appends one witness line, `event` `prune`, with the fingerprints it took from copies no record
fingerprints, and then deletes the copies and the folder. Whatever `keep_copies` says, unless it refuses or the session
has no call record, it then removes from <ledger>/.pending/<session>/ each `stop-<agent>.json` and
`check-<agent>-<n>.json` whose agent no dispatch or return record names and no pending join ties to a dispatch record,
and lists each file it removed as `pending_removed`. It prints one JSON object. It is the one mode that writes.

Exit codes: 0 listed (or pruned, or nothing to prune); 1 refused on its input; 2 cannot run (the ledger folder, the
schema or the writer missing, or config.json unreadable); 3 a declared absence, such as no ledger file for the
session, or a transcript the count check could not read; 4 the count check found a difference; 5 the prune refused;
6 the prune did not finish (the witness line could not be written, or a removal failed). No other.

The ledger folder is --ledger, then $SUBAGENT_LEDGER_DIR, then .subagent-ledger in the git top-level
folder of the working folder. Where --ledger is left out and that folder is missing or holds no ledger file for the
session, what the reader prints says to give --ledger. The reader makes no model call, and writes nothing but with
--prune.
"""

import argparse
import datetime
import hashlib
import io
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

try:
    import ledger
    MISSING_WRITER = None
except Exception as exc:  # the writer, whose names and folder rule the reader shares
    ledger = None
    MISSING_WRITER = '%s: %s' % (type(exc).__name__, exc)

SCHEMA_FILE = HERE / 'record.schema.json'
TOOLS_FILE = HERE / 'subagent-tools.json'
PENDING = '.pending'

NOT_CHOSEN = 'not chosen'
LEFT_OUT = ': --ledger was left out, so that is the folder the ledger\'s own rule gives. Give the ledger folder with ' \
           '--ledger'
NOT_ON_RECORD = 'unrecorded (not on this record: written before the field existed)'
NO_DISPATCH_SIDE = 'unrecorded (no dispatch record)'
NO_RETURN = 'no return record'
NO_DISPATCH = 'no dispatch record'
UNATTRIBUTED_ERROR = 'unattributed capture error'
NO_CALL = 'unrecorded (a count names no call)'
NO_TRANSCRIPT = 'unrecorded (no transcript was given for this caller)'
NO_AGENT_ROUTES = ('unrecorded (no agent: cli call)', 'unrecorded (no agent: script call)',
                   'unrecorded (no agent: search call)', 'unrecorded (no agent: fetch call)',
                   'unrecorded (no agent: mcp call)')
# The routes of a call that leaves the session other than to a subagent: a search, a fetch or an MCP read. Their
# agent ids read `unrecorded (no agent: <route> call)`.
OUTSIDE_ROUTES = ('search', 'fetch', 'mcp')
OUTSIDE_AGENTS = dict(('unrecorded (no agent: %s call)' % route, route) for route in OUTSIDE_ROUTES)
NOT_CALLS_SETTING = 'mcp_not_calls'
NO_LABEL = 'unrecorded (no label line for this call)'
LABEL_FOR_NO_CALL = 'label for no call'
# What a row's `labels` shows of a label line, beside `earlier`.
LABEL_FIELDS = ('labelled_because', 'failure_modes', 'likelihoods', 'cutoff', 'roster_revision', 'question_revision',
                'labeller_model', 'labeller_call_ids', 'labelled_at')
# A tree labeller's three fields, shown as written where the newest label line carries them.
TREE_FIELDS = ('groups', 'not_asked', 'tree_revision')
REJECTED_STAGES = ('payload', 'setting', 'validate', 'scrub', 'copy')
SESSION_SHAPE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.:-]*$')
FRAME = ('call_id', 'agent_id', 'session', 'dispatched_at', 'returned_at', 'outcome')
# The row's keys in the documented order; every other selectable field follows in the schema's order.
ROW_FIRST = ('call_id', 'route', 'harness', 'caller', 'agent_id', 'dispatched_at', 'returned_at',
             'model_requested', 'model', 'outcome', 'outcome_reason', 'brief_path', 'answer_path',
             'spend_line', 'auth_route')


class Refused(Exception):
    """The input cannot be read: exit 1."""


class CannotRun(Exception):
    """A file the reader needs is missing: exit 2."""


def now():
    """The time, RFC 3339 in UTC, to the millisecond."""
    stamp = datetime.datetime.now(datetime.timezone.utc)
    return stamp.strftime('%Y-%m-%dT%H:%M:%S.') + '%03dZ' % (stamp.microsecond // 1000)


def parse_time(text):
    """The time the writer's parse_time() reads from `text`, a stamp with no offset taken as UTC, or None."""
    when = ledger.parse_time(text) if ledger is not None else None
    return when if when is None or when.tzinfo else when.replace(tzinfo=datetime.timezone.utc)


def is_unrecorded(value):
    return not isinstance(value, str) or value.startswith('unrecorded (') or value == NOT_CHOSEN


def inner(reason):
    """The text inside `unrecorded (<text>)`."""
    if isinstance(reason, str) and reason.startswith('unrecorded (') and reason.endswith(')'):
        return reason[len('unrecorded ('):-1]
    return str(reason)


# ---------------------------------------------------------------------------
# Reading the ledger folder
# ---------------------------------------------------------------------------

def jsonl(path):
    """The JSON lines of a file, and the line numbers that could not be read."""
    rows, bad = [], []
    with io.StringIO(ledger.read_text(path, errors='replace')) as handle:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError:
                bad.append(number)
                continue
            if isinstance(row, dict):
                rows.append(row)
            else:
                bad.append(number)
    return rows, bad


def error_lines(folder):
    path = Path(folder) / ledger.ERRORS_FILE
    return jsonl(path)[0] if path.is_file() else []


def unattributed_lines(folder):
    path = Path(folder) / ('%s.jsonl' % ledger.UNATTRIBUTED)
    return jsonl(path)[0] if path.is_file() else []


def pending_joins(folder, session):
    """call id -> agent id, from the joins a background call's PostToolUse left pending."""
    joins = {}
    found = [Path(folder) / PENDING / where for where in sorted({ledger.pending_name(session), session})]
    for path in sorted(path for where in found if where.is_dir() for path in where.glob('join-*.json')):
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and isinstance(data.get('call_id'), str):
            joins[data['call_id']] = path.stem[len('join-'):]
    return joins


def _pending_file(folder, session, name):
    """Whether the session's pending file of this name exists, under the capture's name for it or the plain one."""
    return any((Path(folder) / PENDING / where / ('%s.json' % each)).is_file()
               for where in {ledger.pending_name(session), session} for each in {ledger.pending_name(name), name})


def pending_cli(folder, session, call_id):
    return _pending_file(folder, session, 'cli-' + call_id)


def pending_outside(folder, session, call_id):
    """Whether a search, fetch or MCP read's dispatch left its pending file for this call."""
    return _pending_file(folder, session, 'out-' + call_id)


def not_calls(folder):
    """The MCP server names config.json's `mcp_not_calls` lists; a name ending in `*` covers each server whose name
    begins with what precedes it."""
    try:
        config = json.loads((Path(folder) / 'config.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    names = config.get(NOT_CALLS_SETTING) if isinstance(config, dict) else None
    return [name for name in names if isinstance(name, str) and name] if isinstance(names, list) else []


def listed(server, names):
    """Whether config.json's `mcp_not_calls` lists a server, by the captures' rule (ledger.server_listed())."""
    return ledger.server_listed(server, names)


# ---------------------------------------------------------------------------
# Rows
# ---------------------------------------------------------------------------

def field_value(record, name):
    """A field as the record holds it, `not chosen` where the record names it so, or, where the record neither
    carries nor names it, why: it was written before the field existed."""
    if record is None:
        return None
    if name in (record.get('fields_not_chosen') or []):
        return NOT_CHOSEN
    if name not in record:
        return NOT_ON_RECORD
    return record.get(name)


def is_filled(value):
    """A value a record holds: neither absent, `not chosen`, nor `unrecorded (<reason>)`."""
    if isinstance(value, str):
        return not is_unrecorded(value)
    return value is not None


def shared_value(sent, back, name):
    """A field both records may carry: the return's, unless only the dispatch fills it."""
    if back is None:
        return field_value(sent, name)
    value = field_value(back, name)
    if not is_filled(value) and value != NOT_CHOSEN and sent is not None and is_filled(field_value(sent, name)):
        return field_value(sent, name)
    if value == NOT_ON_RECORD and sent is not None:
        return field_value(sent, name)
    return value


def newest_label(lines):
    """The newest of one call's label lines: the latest `labelled_at`, the later line among equals."""
    stamped = [(parse_time(line.get('labelled_at')) or datetime.datetime.min.replace(tzinfo=datetime.timezone.utc),
                number, line) for number, line in enumerate(lines)]
    return max(stamped, key=lambda item: (item[0], item[1]))[2]


def labels_of(lines):
    """A row's `labels`, from the call's label lines in the ledger's order."""
    if not lines:
        return NO_LABEL
    newest = newest_label(lines)
    shown = dict((name, newest.get(name)) for name in LABEL_FIELDS)
    shown.update((name, newest[name]) for name in TREE_FIELDS if name in newest)
    shown['earlier'] = len(lines) - 1
    return shown


def labels_for_no_call(labels, row_ids):
    """An absence for each label line whose call has no row, in the ledger's order."""
    return [{'call_id': call_id, 'reason': LABEL_FOR_NO_CALL, 'witnesses': []}
            for call_id, lines in labels.items() if call_id not in row_ids for _line in lines]


def row_of(sent, back):
    """One call's row from its dispatch record and its return record, either of which may be absent."""
    frame = back if back is not None else sent
    row = {}
    for name in FRAME:
        if name != 'session':
            row[name] = frame.get(name)
    for name in ledger.SELECTABLE:
        if name in ledger.DISPATCH_ONLY:
            if sent is not None:
                row[name] = field_value(sent, name)
            else:
                row[name] = NOT_CHOSEN if field_value(back, name) == NOT_CHOSEN else NO_DISPATCH_SIDE
        elif name in ledger.RETURN_ONLY:
            row[name] = field_value(back if back is not None else sent, name)
        else:
            row[name] = shared_value(sent, back, name)
    retired = getattr(ledger, 'RETIRED', ())
    for name in retired:
        for record in (sent, back):
            if record is not None and name in record:
                row[name] = record[name]
                break
    on = set()
    for record in (sent, back):
        if record is not None:
            on.update(record.get('fields_on') or [])
    row['fields_on'] = [name for name in list(ledger.SELECTABLE) + list(retired) if name in on]
    ordered = dict((name, row[name]) for name in ROW_FIRST)
    for name in list(FRAME) + list(ledger.SELECTABLE) + list(retired) + ['fields_on']:
        if name in row and name not in ordered:
            ordered[name] = row[name]
    return ordered


def missing_returns(sent, back):
    """The call ids of dispatches with no return record, in dispatch order."""
    return [call_id for call_id in sent if call_id not in back]


def orphan_returns(sent, back):
    """The return records whose dispatch record is absent, in the ledger's order."""
    return [record for call_id, record in back.items() if call_id not in sent]


def witnesses_for(witness_lines, agent):
    """The witness lines the ledger holds for one subagent, in order."""
    if not isinstance(agent, str) or is_unrecorded(agent):
        return []
    return [{'event': line.get('event'), 'at': line.get('at')} for line in witness_lines
            if line.get('agent_id') == agent]


def order_key(row):
    return parse_time(row.get('dispatched_at')) or parse_time(row.get('returned_at')) or \
        datetime.datetime.max.replace(tzinfo=datetime.timezone.utc)


# ---------------------------------------------------------------------------
# The listing
# ---------------------------------------------------------------------------

def is_prune_line(record):
    return isinstance(record, dict) and record.get('record') == 'witness' and record.get('event') == PRUNE_EVENT


def listing(session, folder, records, bad_lines, errors, unattributed, joins, since=None, until=None):
    """The output object, less the count check. A `prune` witness line is no call and no witness to one: it is left
    out of the span, the witness pairing and the counts, and read only for each row's `copies`."""
    prunes = [record for record in records if is_prune_line(record)]
    records = [record for record in records if not is_prune_line(record)]
    sent, back, witness_lines, labels, settled = {}, {}, [], {}, {}
    for record in records:
        kind = record.get('record')
        if kind == 'disposition' and isinstance(record.get('call_id'), str):
            settled.setdefault(record['call_id'], []).append(record)
        if kind == 'dispatch' and isinstance(record.get('call_id'), str):
            sent.setdefault(record['call_id'], record)
        elif kind == 'return' and isinstance(record.get('call_id'), str):
            back.setdefault(record['call_id'], record)
        elif kind == 'witness':
            witness_lines.append(record)
        elif kind == 'label' and isinstance(record.get('call_id'), str):
            labels.setdefault(record['call_id'], []).append(record)

    rows = [row_of(record, back.get(call_id)) for call_id, record in sent.items()]
    rows += [row_of(None, record) for record in orphan_returns(sent, back)]
    rows.sort(key=order_key)
    for row in rows:
        row['labels'] = labels_of(labels.get(row['call_id'], []))
        row['dispositions'] = settled.get(row['call_id'], [])
        row['copies'] = copies_of(sent.get(row['call_id']), back.get(row['call_id']), folder, session, prunes)

    def agent_of(call_id):
        record = back.get(call_id)
        if record is not None and not is_unrecorded(record.get('agent_id')):
            return record['agent_id']
        return joins.get(call_id)

    own_errors = [line for line in errors if line.get('session') == session]
    named = {}
    for line in own_errors:
        named.setdefault(line.get('call_id'), []).append(line)

    absences = []

    def error_absences(lines):
        """One absence per call, stage and reason, naming every record that failed so. Lines naming no
        call are never merged: they may be different calls."""
        grouped, order = {}, []
        for number, line in enumerate(lines):
            call_id = line.get('call_id')
            named_call = isinstance(call_id, str) and not is_unrecorded(call_id)
            key = (call_id if named_call else number, line.get('stage'), line.get('reason'))
            if key not in grouped:
                grouped[key] = []
                order.append(key)
            grouped[key].append(line)
        out = []
        for key in order:
            group = grouped[key]
            line = group[0]
            prefix = 'write failed' if line.get('stage') == 'write' else 'record rejected'
            call_id = line.get('call_id')
            agent = agent_of(call_id) if isinstance(call_id, str) else None
            if agent is None:
                for each in group:
                    if not is_unrecorded(each.get('agent_id')) and each.get('record') == 'witness':
                        agent = each.get('agent_id')
                        break
            records = []
            for each in group:
                name = each.get('record') if isinstance(each.get('record'), str) else 'unknown'
                if name not in records:
                    records.append(name)
            out.append({'call_id': call_id, 'reason': '%s: %s' % (prefix, line.get('reason')),
                        'records': records, 'witnesses': witnesses_for(witness_lines, agent)})
        return out

    row_ids = [row['call_id'] for row in rows]
    lacking_return = set(missing_returns(sent, back))
    lacking_dispatch = set(record['call_id'] for record in orphan_returns(sent, back))
    for call_id in row_ids:
        if call_id in named:
            absences.extend(error_absences(named.pop(call_id)))
        elif call_id in lacking_return:
            absences.append({'call_id': call_id, 'reason': NO_RETURN,
                             'witnesses': witnesses_for(witness_lines, agent_of(call_id))})
        elif call_id in lacking_dispatch:
            absences.append({'call_id': call_id, 'reason': NO_DISPATCH,
                             'witnesses': witnesses_for(witness_lines, agent_of(call_id))})
    absences.extend(error_absences([line for line in own_errors if line.get('call_id') in named]))
    absences.extend(labels_for_no_call(labels, set(row_ids)))

    for number in bad_lines:
        absences.append({'call_id': 'unrecorded (the line could not be read)',
                         'reason': 'record rejected: line %d of the session\'s ledger file is not a JSON '
                                   'object' % number, 'witnesses': []})

    start, end = span(records, since, until)
    for line in errors:
        if is_unrecorded(line.get('session')) and inside(line.get('at'), start, end):
            absences.append({'call_id': line.get('call_id'), 'reason': UNATTRIBUTED_ERROR, 'witnesses': []})
    for record in unattributed:
        if record.get('record') not in ('dispatch', 'return'):
            continue
        if inside(record.get('dispatched_at'), start, end) or inside(record.get('returned_at'), start, end):
            absences.append({'call_id': record.get('call_id'),
                             'reason': 'record unattributed: %s' % inner(record.get('session')),
                             'witnesses': []})

    return {'session': session, 'ledger': shown(folder), 'read_at': now(), 'calls': rows,
            'absences': absences}


PEER_ROUTE = 'peer-session'
NO_HOST_RECORD = 'unrecorded (no record from that host session)'
RECEIVED = re.compile(r'^\s*<cross-session-message\b([^>]*)>')
ATTRIBUTE = re.compile(r'([A-Za-z-]+)="([^"]*)"')


def received_messages(paths, folder, since=None, until=None):
    """The messages other sessions sent this one, from its transcripts' queue-operation rows (operation enqueue)
    whose content opens with `<cross-session-message ...>`: when, the sender's name and host id, and the sender's
    session, found through any ledger record in the folder whose harness_payload.host_session is that host id. They
    are never calls: the receiver's tokens are counted in its own session's totals. No message text is printed."""
    hosts = {}
    for path in sorted(Path(folder).glob('*.jsonl')):
        if path.name in (ledger.ERRORS_FILE, '%s.jsonl' % ledger.UNATTRIBUTED):
            continue
        try:
            text = ledger.read_text(path, errors='replace')
        except OSError:
            continue
        for line in text.splitlines():
            if 'host_session' not in line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            payload = row.get('harness_payload') if isinstance(row, dict) else None
            host = payload.get('host_session') if isinstance(payload, dict) else None
            if isinstance(host, str) and not is_unrecorded(host) and isinstance(row.get('session'), str):
                hosts.setdefault(host, row['session'])
    out = []
    for path in paths:
        try:
            rows, _ = jsonl(path)
        except OSError:
            continue
        for row in rows:
            content = row.get('content')
            if row.get('type') != 'queue-operation' or row.get('operation') != 'enqueue' or not isinstance(content, str):
                continue
            if not in_window(row.get('timestamp'), since, until):
                continue
            found = RECEIVED.match(content)
            if not found:
                continue
            attrs = dict(ATTRIBUTE.findall(found.group(1)))
            host = attrs.get('from-session')
            out.append({'at': row.get('timestamp'),
                        'from_name': attrs.get('from-name') or 'unrecorded (the row names no from-name)',
                        'from_host_session': host or 'unrecorded (the row names no from-session)',
                        'sender_session': hosts.get(host, NO_HOST_RECORD) if host else NO_HOST_RECORD})
    return out


def grouped(out):
    """The output with each message to another session (route peer-session) moved from `calls` to a group of its
    own, `peer_sessions`, in the same row shape and order."""
    out['peer_sessions'] = [row for row in out['calls'] if row.get('route') == PEER_ROUTE]
    out['calls'] = [row for row in out['calls'] if row.get('route') != PEER_ROUTE]
    return out


def span(records, since, until):
    times = []
    for record in records:
        for name in ('dispatched_at', 'returned_at', 'at'):
            when = parse_time(record.get(name))
            if when is not None:
                times.append(when)
    start = since if since is not None else (min(times) if times else None)
    end = until if until is not None else (max(times) if times else None)
    return start, end


def inside(text, start, end):
    when = parse_time(text)
    return when is not None and start is not None and end is not None and start <= when <= end


def shown(folder):
    folder = Path(folder).resolve()
    for parent in [folder] + list(folder.parents):
        if (parent / '.git').exists():
            return str(folder.relative_to(parent))
    return str(folder)


# ---------------------------------------------------------------------------
# Copies: each row's, and the prune that removes them
# ---------------------------------------------------------------------------

PRUNE_EVENT = 'prune'
COPY_NAME = re.compile(r'^[0-9a-f]{16}\.md$')
MOVED = re.compile(r'^moved to (.+)$')
NOT_FINGERPRINTED = 'unrecorded (written before fingerprints)'
KEEP_SETTING = 'keep_copies'
KEEP_VALUES = ('always', 'until-close')


def copy_name(path):
    """The copy's file name where a recorded path names one, else None."""
    if not isinstance(path, str) or is_unrecorded(path):
        return None
    name = path.replace('\\', '/').rsplit('/', 1)[-1]
    return name if COPY_NAME.match(name) else None


def moved_paths(node):
    """Every path a `moved to <path>` string under a harness_payload names."""
    out = []
    if isinstance(node, str):
        found = MOVED.match(node)
        if found:
            out.append(found.group(1))
    elif isinstance(node, dict):
        for value in node.values():
            out += moved_paths(value)
    elif isinstance(node, list):
        for value in node:
            out += moved_paths(value)
    return out


def named_copies(record):
    """{'brief' | 'prompt' | 'answer': (the path the record names, its fingerprint or None)} for one record. The
    prompt's copy is the one `moved to` names whose name its fingerprint, or no other field, gives."""
    out = {}
    if not isinstance(record, dict):
        return out
    for kind, field in (('brief', 'brief_path'), ('answer', 'answer_path')):
        if copy_name(record.get(field)):
            found = record.get('%s_fingerprint' % kind)
            out[kind] = (record[field], found if isinstance(found, dict) else None)
    prompt = record.get('prompt_fingerprint')
    if isinstance(prompt, dict):
        for path in moved_paths(record.get('harness_payload')):
            if copy_name(path) == prompt.get('sha256', '')[:16] + '.md':
                out['prompt'] = (path, prompt)
    elif record.get('record') == 'dispatch':
        # A record written before fingerprints names its prompt's copy only by `moved to`: the dispatch's one copy
        # that is not its brief's.
        named = set(copy_name(path) for path, _ in out.values())
        for path in moved_paths(record.get('harness_payload')):
            if copy_name(path) and copy_name(path) not in named:
                out['prompt'] = (path, None)
                break
    return out


def copies_of(sent, back, folder, session, prunes):
    """A row's `copies`: for each of its brief, prompt and answer copies, the path as recorded, its state (`kept`,
    `removed` with the prune line's time, or `missing`), and its fingerprint: the record's own, else the prune line's
    for that copy, else unrecorded. No file is hashed here."""
    out = {}
    for record in (sent, back):
        when = parse_time((record or {}).get('returned_at' if record is back else 'dispatched_at'))
        for kind, (path, found) in named_copies(record).items():
            name = copy_name(path)
            entry = {'path': path}
            if (Path(folder) / session / name).is_file():
                entry['state'] = 'kept'
            else:
                covering = [line for line in prunes if parse_time(line.get('at')) is not None
                            and (when is None or parse_time(line.get('at')) >= when)]
                if covering:
                    entry['state'] = 'removed'
                    entry['removed_at'] = min(covering, key=lambda line: parse_time(line.get('at'))).get('at')
                else:
                    entry['state'] = 'missing'
            if found is None:
                for line in prunes:
                    for item in line.get('fingerprints') or []:
                        if isinstance(item, dict) and copy_name(item.get('path')) == name:
                            found = item
            for key in ('sha256', 'bytes', 'lines'):
                entry[key] = found.get(key) if isinstance(found, dict) else NOT_FINGERPRINTED
            out[kind] = entry
    return out


class PruneStop(Exception):
    """The prune stops: an exit code, the output's extra keys, and a reason for standard error."""

    def __init__(self, code, reason, **extra):
        Exception.__init__(self, reason)
        self.code = code
        self.extra = extra


def file_fingerprint(path):
    """(the fingerprint taken from a copy, None) or (None, why). A copy whose hash does not begin with its own name is
    read again as text with \r\n turned into \n, as an old Windows copy was written; one that matches neither is not
    the writer's."""
    data = path.read_bytes()
    found = ledger.fingerprint(data)
    if found['sha256'].startswith(path.stem):
        return found, None
    text = ledger.fingerprint(data.replace(b'\r\n', b'\n'))
    if text['sha256'].startswith(path.stem):
        return text, None
    return None, 'the copy %s does not hash to its name' % path.name


def shown_path(path, folder):
    """A path named as the records name copies: relative to the git top level of the ledger folder, else in full."""
    top = ledger._git_top(Path(folder))
    try:
        return str(path.resolve().relative_to(top.resolve())) if top else str(path)
    except ValueError:
        return str(path)


def prunable(session):
    """Whether a session id names a session folder the prune may act on."""
    return not (is_unrecorded(session) or session == ledger.UNATTRIBUTED or '/' in session or '\\' in session)


def call_records(folder, session):
    """The session's dispatch and return records."""
    path = Path(folder) / ('%s.jsonl' % session)
    records = jsonl(path)[0] if path.is_file() else []
    return [r for r in records if r.get('record') in ('dispatch', 'return')]


# A pending file the capture keeps for a foreground call's stop, or the wrapper keeps for a check's result, and the
# agent it is kept for.
AGENT_PENDING = re.compile(r'^(?:stop-(?P<stop>.+)|check-(?P<check>.+)-[0-9]+)\.json$')


def unclaimed_pending(folder, session, calls):
    """The session's pending `stop-` and `check-` files whose agent no dispatch or return record names, and no
    pending join ties to a dispatch record. A stop the harness sends for an agent the parent never called leaves
    these; once every record is written, nothing will read them."""
    claimed = set()
    for record in calls:
        agent = record.get('agent_id')
        if isinstance(agent, str) and not is_unrecorded(agent):
            claimed.update((agent, ledger.pending_name(agent)))
    sent = set(record.get('call_id') for record in calls if record.get('record') == 'dispatch')
    claimed.update(agent for call_id, agent in pending_joins(folder, session).items() if call_id in sent)
    found = []
    for where in sorted({ledger.pending_name(session), session}):
        directory = Path(folder) / PENDING / where
        for path in (sorted(directory.iterdir()) if directory.is_dir() else []):
            named = AGENT_PENDING.match(path.name)
            if (named and path.is_file() and not path.is_symlink()
                    and (named.group('stop') or named.group('check')) not in claimed):
                found.append(path)
    return found


def sweep_pending(folder, session, calls, out):
    """Remove the session's unclaimed pending files, naming each in the output's `pending_removed`. Returns the
    prune's exit code: 0, or 6 where a removal failed."""
    removed, failed = [], []
    for path in unclaimed_pending(folder, session, calls):
        try:
            path.unlink()
        except OSError as exc:
            failed.append('%s: %s' % (path.name, exc))
            continue
        removed.append(path.name)
    out['pending_removed'] = removed
    if failed:
        out['not_removed'] = {'reason': 'removing a pending file failed: %s' % '; '.join(failed),
                              'pending': sorted(item.split(':', 1)[0] for item in failed)}
        return 6
    return 0


def prune(session, folder):
    """(exit code, output object) of `--prune` for one session. Nothing is deleted before the witness line is
    written, and nothing at all where it refuses."""
    out = {'session': session, 'ledger': shown(folder)}
    try:
        setting = json.loads((Path(folder) / ledger.CONFIG_FILE).read_text(encoding='utf-8')) \
            if (Path(folder) / ledger.CONFIG_FILE).is_file() else {}
    except (OSError, ValueError) as exc:
        out['refused'] = {'reason': '%s could not be read: %s' % (ledger.CONFIG_FILE, exc)}
        return 2, out
    keep = setting.get(KEEP_SETTING, 'always') if isinstance(setting, dict) else 'always'
    out['keep_copies'] = keep
    if keep not in KEEP_VALUES:
        out['refused'] = {'reason': '%s is %r: it must be one of %s'
                                    % (KEEP_SETTING, keep, ', '.join(KEEP_VALUES))}
        return 1, out
    if keep == 'always':
        out['removed'] = 0
        calls = call_records(folder, session) if prunable(session) else []
        return (sweep_pending(folder, session, calls, out) if calls else 0), out
    if not prunable(session):
        out['refused'] = {'reason': 'the session %r names no session folder the prune may act on' % session}
        return 1, out
    path = Path(folder) / ('%s.jsonl' % session)
    calls = call_records(folder, session)
    if not calls:
        out['refused'] = {'reason': ('no ledger file for session %s' % session if not path.is_file()
                          else 'the ledger file holds no call record')}
        return 3, out
    copy_folder = Path(folder) / session
    entries = sorted(copy_folder.iterdir()) if copy_folder.is_dir() else []
    out.update({'removed': 0, 'fingerprinted_from_copies': 0, 'already_missing': []})
    if not entries:
        return sweep_pending(folder, session, calls, out), out
    try:
        strays = [entry.name for entry in entries if not entry.is_file() or not COPY_NAME.match(entry.name)]
        if strays:
            raise PruneStop(5, 'the copy folder holds files the writer did not make: %s' % ', '.join(strays),
                            paths=strays)
        files = dict((entry.name, entry) for entry in entries)
        named = {}
        for record in calls:
            names = set()
            for kind, (recorded, found) in named_copies(record).items():
                named.setdefault(copy_name(recorded), []).append(found)
                names.add(copy_name(recorded))
            for moved in moved_paths(record.get('harness_payload')):
                if copy_name(moved) and copy_name(moved) not in names:
                    named.setdefault(copy_name(moved), []).append(None)
                    names.add(copy_name(moved))
            for key in ledger.FINGERPRINT_FIELDS:
                found = record.get(key)
                if isinstance(found, dict) and isinstance(found.get('sha256'), str):
                    name = found['sha256'][:16] + '.md'
                    if name not in names:
                        named.setdefault(name, []).append(found)
                        names.add(name)
        taken, problems = [], []
        for name, entry in files.items():
            found, why = file_fingerprint(entry)
            if found is None:
                problems.append(why)
                continue
            given = [f for f in named.get(name, []) if f is not None]
            for fingerprint in given:
                if fingerprint.get('sha256') != found['sha256']:
                    problems.append('a record\'s fingerprint for %s disagrees with the copy\'s hash' % name)
                    break
            if not given:
                taken.append(dict({'path': shown_path(entry, folder)}, **found,
                                  named_by='a record without a fingerprint' if name in named else 'no record'))
        for name, given in sorted(named.items()):
            if name in files:
                continue
            if any(f is not None for f in given):
                out['already_missing'].append(name)
            else:
                problems.append('a record names the copy %s, carries no fingerprint for it, and the copy is gone'
                                % name)
        if problems:
            raise PruneStop(5, '; '.join(problems), reasons=problems)
        at = ledger.now()
        line = {'event': PRUNE_EVENT, 'session': session, 'agent_id': 'unrecorded (no agent: the prune)',
                'call_id': 'unrecorded (not carried by prune)', 'at': at,
                'copy_folder': shown_path(copy_folder, folder), 'copies': len(files)}
        if taken:
            line['fingerprints'] = taken
        written = ledger.witness(ledger=str(folder), **line)
        if not getattr(written, 'ok', False):
            raise PruneStop(6, 'the witness line could not be written: %s' % getattr(written, 'error', 'unknown'),
                            not_removed=sorted(files))
        out['fingerprinted_from_copies'] = len(taken)
        removed = []
        for name, entry in sorted(files.items()):
            try:
                entry.unlink()
            except OSError as exc:
                out['removed'] = len(removed)
                raise PruneStop(6, 'removing %s failed: %s' % (name, exc),
                                not_removed=sorted(set(files) - set(removed)))
            removed.append(name)
        out['removed'] = len(removed)
        try:
            copy_folder.rmdir()
        except OSError:
            pass
        return sweep_pending(folder, session, calls, out), out
    except PruneStop as stop:
        out['refused' if stop.code == 5 else 'not_removed'] = dict({'reason': str(stop)}, **stop.extra)
        return stop.code, out


# ---------------------------------------------------------------------------
# The count check
# ---------------------------------------------------------------------------

def count_of(ids):
    """How many calls a list of tool-call ids holds: rows repeated while streaming count once."""
    return len(set(ids))


def caller_from_name(path, reader):
    name = Path(path).name
    if reader == 'claude-code':
        found = re.match(r'^agent-(.+)\.jsonl$', name)
        return found.group(1) if found else 'parent'
    return None


def in_window(text, since, until):
    """Whether a time is inside the window. With no window, or a time that does not parse, it is counted in."""
    if since is None and until is None:
        return True
    when = parse_time(text)
    if when is None:
        return True
    return (since is None or when >= since) and (until is None or when <= until)


def row_time(row):
    """A ledger row's time for the window: its dispatch time, else its return time."""
    at = row.get('dispatched_at')
    return at if isinstance(at, str) and not is_unrecorded(at) else row.get('returned_at')


def tool_call_ids(path, tools, reader, since=None, until=None):
    """(caller, the tool-call ids in the transcript whose tool `tools` admits, in order, repeats kept). `tools` is a
    set of names, or a function of a name. With a window, only the rows inside it, by their own timestamp."""
    if not callable(tools):
        names = tools
        tools = lambda name: name in names  # noqa: E731
    rows, _ = jsonl(path)
    ids, caller = [], None
    for row in rows:
        if reader == 'claude-code':
            if caller is None and row.get('isSidechain') is True and isinstance(row.get('agentId'), str):
                caller = row['agentId']
            # Only an assistant row records a call. Other rows may copy one: an `api-request-blob` row copies a
            # request the harness sent, the calls in it included, and carries no timestamp.
            if row.get('type') != 'assistant' or not in_window(row.get('timestamp'), since, until):
                continue
            message = row.get('message') if isinstance(row.get('message'), dict) else {}
            content = message.get('content')
            if isinstance(content, list):
                for block in content:
                    if (isinstance(block, dict) and block.get('type') == 'tool_use'
                            and tools(block.get('name')) and isinstance(block.get('id'), str)):
                        ids.append(block['id'])
        elif reader == 'codex':
            payload = row.get('payload') if isinstance(row.get('payload'), dict) else {}
            if row.get('type') == 'session_meta' and caller is None:
                caller = payload.get('id') if payload.get('parent_thread_id') else 'parent'
            if not in_window(row.get('timestamp'), since, until):
                continue
            if (row.get('type') == 'response_item' and payload.get('type') == 'function_call'
                    and tools(payload.get('name')) and isinstance(payload.get('call_id'), str)):
                ids.append(payload['call_id'])
    return caller or 'parent', ids


def is_subagent(row):
    """A call by a subagent tool: a subagent dispatch or message, or a message to another session (peer-session),
    which the harness sends by the same tool."""
    route = row.get('route')
    if isinstance(route, str) and not is_unrecorded(route):
        return route in ('subagent', PEER_ROUTE)
    return row.get('agent_id') not in NO_AGENT_ROUTES


def is_outside(row):
    """Whether a row is a search, a fetch or an MCP read."""
    route = row.get('route')
    if isinstance(route, str) and not is_unrecorded(route):
        return route in OUTSIDE_ROUTES
    return row.get('agent_id') in OUTSIDE_AGENTS


def mcp_rule(harness_entry):
    """The harness's rule for an MCP tool's name, from subagent-tools.json `outside_tools.mcp`, or {}."""
    rules = harness_entry.get('outside_tools') if isinstance(harness_entry.get('outside_tools'), dict) else {}
    return rules.get('mcp') if isinstance(rules.get('mcp'), dict) else {}


def tool_server(name, rule):
    """The server an MCP tool's name names, by the captures' rule (ledger.tool_server()), or None. Both sides of the
    count check read a server's name here, so `mcp_not_calls` lists it in the form its tool names carry,
    `Claude_Browser`, not the display name a capture records, `Claude Browser`."""
    return ledger.tool_server(name, rule)


def outside_callers(rows, errors, session, folder, harness_entry):
    """Each search, fetch or MCP read the ledger holds, as its caller, or None where the record does not say: its
    rows, and the error lines naming a call with no row whose dispatch left its pending file. An MCP read of a server
    `mcp_not_calls` lists is not counted, so a record written before the server was listed does not count. The
    server is read from the record's `harness_payload.tool_name`, as the transcript side reads it."""
    names, rule = not_calls(folder), mcp_rule(harness_entry)
    found = []
    ids = set(row['call_id'] for row in rows)
    for row in rows:
        if not is_outside(row):
            continue
        payload = row.get('harness_payload')
        if (row.get('route') == 'mcp' and isinstance(payload, dict)
                and listed(tool_server(payload.get('tool_name'), rule), names)):
            continue
        caller = row.get('caller')
        found.append(caller if isinstance(caller, str) and not is_unrecorded(caller) else None)
    seen = set()
    for line in errors:
        call_id = line.get('call_id')
        if (line.get('session') != session or is_unrecorded(call_id) or call_id in ids or call_id in seen
                or not pending_outside(folder, session, call_id)):
            continue
        seen.add(call_id)
        found.append(None)
    return found


def outside_tool(harness_entry, names):
    """A function telling whether a tool name is one of the harness's outside_tools, less a listed server's."""
    rules = harness_entry.get('outside_tools') if isinstance(harness_entry.get('outside_tools'), dict) else {}
    plain = set()
    for route in ('search', 'fetch'):
        plain.update(name for name in rules.get(route) or [] if isinstance(name, str))
    rule = mcp_rule(harness_entry)
    prefix = rule.get('prefix')

    def admits(name):
        if not isinstance(name, str):
            return False
        if name in plain:
            return True
        if isinstance(prefix, str) and prefix and name.startswith(prefix) and len(name) > len(prefix):
            return not listed(tool_server(name, rule), names)
        return False
    return admits


def compared(order, seen_ids, unreadable, held, more, fewer):
    """(by caller, absences, difference) of one count: the transcripts' ids per caller against the ledger's callers.
    `more` and `fewer` word the absence where the transcript holds more calls than the ledger, or fewer."""
    by_caller, absences, difference = [], [], 0
    if any(caller is None for caller in held):
        readable = [caller for caller in order if caller not in unreadable]
        total = (sum(count_of(seen_ids.get(c, [])) for c in readable) if not unreadable else
                 'unrecorded (a transcript could not be read: %s)' % '; '.join(sorted(set(unreadable.values()))))
        entries = [('unrecorded (not every record names its caller, so the totals are compared)', total, len(held))]
    else:
        callers = list(order) + sorted(set(held) - set(order))
        entries = []
        for caller in callers:
            if caller in unreadable:
                count = unreadable[caller]
            elif caller in order:
                count = count_of(seen_ids.get(caller, []))
            else:
                count = NO_TRANSCRIPT
            entries.append((caller, count, held.count(caller)))
    for caller, count, kept in entries:
        by_caller.append({'caller': caller, 'transcript_count': count, 'ledger_count': kept})
        if isinstance(count, int) and caller not in unreadable:
            difference += abs(count - kept)
            if count > kept:
                absences.append({'call_id': NO_CALL, 'witnesses': [], 'reason': more % (count - kept)})
            elif kept > count:
                absences.append({'call_id': NO_CALL, 'witnesses': [], 'reason': fewer % (kept - count)})
    return by_caller, absences, difference


def ledger_callers(rows, errors, session, folder):
    """Each subagent call the ledger holds, as its caller, or None where the record does not say."""
    found = []
    ids = set(row['call_id'] for row in rows)
    for row in rows:
        if is_subagent(row):
            caller = row.get('caller')
            found.append(caller if isinstance(caller, str) and not is_unrecorded(caller) else None)
    seen = set()
    for line in errors:
        call_id = line.get('call_id')
        if (line.get('session') != session or line.get('record') not in ('dispatch', 'return')
                or is_unrecorded(call_id) or call_id in ids or call_id in seen
                or pending_cli(folder, session, call_id) or pending_outside(folder, session, call_id)):
            continue
        seen.add(call_id)
        agent = line.get('agent_id')
        if line.get('record') == 'dispatch':
            found.append(agent if not is_unrecorded(agent) else 'parent')
        else:
            found.append(None)
    return found


def count_check(harness, paths, rows, errors, session, folder, since=None, until=None):
    """The count_check object, and the absences it adds. Subagent dispatches are counted as `by_caller`; searches,
    fetches and MCP reads (the harness's outside_tools, less a server mcp_not_calls lists) as `outside_by_caller`,
    where the harness's transcript form for them is known. `difference` is the two counts' differences summed. With
    --since or --until, only the transcript rows and the ledger records and error lines inside the window count."""
    rows = [row for row in rows if in_window(row_time(row), since, until)]
    errors = [line for line in errors if in_window(line.get('at'), since, until)]
    try:
        table = json.loads(TOOLS_FILE.read_text(encoding='utf-8'))['harnesses']
    except (OSError, ValueError, KeyError) as exc:
        raise CannotRun('%s could not be read: %s' % (TOOLS_FILE.name, exc))
    if harness not in table:
        raise Refused('%s names no harness %r' % (TOOLS_FILE.name, harness))
    reader = table[harness].get('transcript')
    if not reader:
        return 'unrecorded (no declaration for %s)' % harness, []
    tools = set(table[harness].get('tools') or [])
    # Only Claude Code's transcript form of a search, fetch or MCP read has been observed: a tool_use block under the
    # same name and id as its hook payload. Codex's rollout form of an MCP call is not.
    outside = outside_tool(table[harness], not_calls(folder)) if reader == 'claude-code' else None

    seen_ids, seen_outside, unreadable, order, unread_paths = {}, {}, {}, [], 0
    for path in paths:
        try:
            caller, ids = tool_call_ids(path, tools, reader, since, until)
            more = tool_call_ids(path, outside, reader, since, until)[1] if outside is not None else []
        except OSError as exc:
            caller = caller_from_name(path, reader) or 'unrecorded (%s could not be read)' % Path(path).name
            unreadable[caller] = 'unrecorded (the transcript could not be read: %s)' % (exc.strerror or exc)
            unread_paths += 1
            ids = more = None
        if caller not in order:
            order.append(caller)
        if ids is not None:
            seen_ids.setdefault(caller, []).extend(ids)
            seen_outside.setdefault(caller, []).extend(more)

    by_caller, absences, difference = compared(
        order, seen_ids, unreadable, ledger_callers(rows, errors, session, folder),
        '%d subagent dispatches in the transcript have no record',
        '%d subagent dispatch records have no dispatch in the transcript')
    if outside is not None:
        outside_by_caller, more_absences, more_difference = compared(
            order, seen_outside, unreadable, outside_callers(rows, errors, session, folder, table[harness]),
            '%d searches, fetches or MCP reads in the transcript have no record',
            '%d search, fetch or MCP read records have no call in the transcript')
        absences.extend(more_absences)
        difference += more_difference
    else:
        outside_by_caller = 'unrecorded (no observed rollout form for an MCP call on %s)' % harness
    if unread_paths and not difference:
        # A difference is never made over a count the reader did not make.
        difference = 'unrecorded (%d transcripts could not be read)' % unread_paths
    return {'harness': harness, 'transcripts': [str(p) for p in paths], 'by_caller': by_caller,
            'outside_by_caller': outside_by_caller, 'difference': difference}, absences


# ---------------------------------------------------------------------------
# The count check's faults: a return that does not match its source
# ---------------------------------------------------------------------------

FAULT_UNRECORDED = 'a return carries an unrecorded check result'
FAULT_LAST_TEXT = "a return's last check result names a text whose SHA-256 differs from its answer's"
FAULT_EVENT = 'a return names an event the harness never sent'
FAULT_HANDBACK = 'a return on a call with a delivered hand-back has another answer'
FAULT_EARLIER = "a return on a message stores an earlier turn's report"
FAULT_LATER = "a return on a message stores a later turn's report"
FAULT_TOKENS = "a member's return counts tokens other than its transcript's"
FAULT_UNDECIDED = 'a fail no disposition settles'
FAULT_UNKNOWN_RESULT = 'a disposition names a result its call does not carry'
FAULT_UNREPAIRED = 'a repaired disposition with no later commit changing its paths'
FAULT_WITNESS_DIFFERS = "a witness line's check run differs from its call's return"
FAULT_LATE_WITNESS = "a witness line carries a result written after its call's return"
FAULT_NO_HANDBACK = 'a call ended with no hand-back'
FAULT_SENT_AGAINST_KEEP = 'a part answered keep was sent with no override of the answer'
KEEP_FIELDS = ('decision_records', 'overrides')
# The custody values a dispatch record copies from the part's pending triage file, which the keep check reads to pass
# over a part custody sent.
CUSTODY_FIELDS = ('sender', 'custodians', 'custody_binds')
KEEP_UNREAD = ('unrecorded (%d dispatches do not carry %s under the field setting; '
               "turn on %s in config.json's fields to read them)")
# The planning skill's keep-or-send decision, as its decision records and its overrides name it.
KEEP_QUESTION = 'd8-keep'
KEEP_ANSWER = 'keep'
# The keep-or-send decision's two answers; a failed request reads `unrecorded (<reason>)`, which is neither.
KEEP_ANSWERS = (KEEP_ANSWER, 'send')
KEPT_RECORD = 'kept'
# The class of a refused dispatch's return, as the capture writes it.
REFUSED_CLASS = 'refused_by_check'
FAULT_KEPT_SENT = 'a kept part was sent'
KEPT_SENT_FIELDS = ('member', 'attempt')
KEPT_SENT_UNREAD = ('unrecorded (%d dispatches do not carry member or attempt under the field setting; '
                    "turn on member and attempt in config.json's fields to read them)")
# Faults whose `unrecorded (<why>)` note names the fields to turn on and leaves the exit to the rest of the check.
NOTE_ONLY = (FAULT_SENT_AGAINST_KEEP, FAULT_KEPT_SENT)
KEPT_PART_NO_CALL = 'unrecorded (a kept part makes no call)'
KEPT_UNWRITTEN = "a kept part's pending file has no record: %s"
GIT_SECONDS = 20
RETURN_EVENTS = ('SubagentStop', 'PostToolUse', 'PostToolUseFailure', 'PreToolUse')


def _answer_sha(record):
    found = record.get('answer_fingerprint')
    return found.get('sha256') if isinstance(found, dict) else None


def _event_of(record):
    payload = record.get('harness_payload')
    return payload.get('hook_event_name') if isinstance(payload, dict) else None


def _lane(paths, session, agent):
    """The subagent's own transcript beside a parent transcript given: <folder>/<session>/subagents/agent-<id>.jsonl."""
    for path in paths:
        candidate = Path(path).parent / session / 'subagents' / ('agent-%s.jsonl' % agent)
        if candidate.is_file():
            return candidate
    return None


def handback_tools(harness):
    """{tool: the input key of its message} for the harness's hand-back tools, from subagent-tools.json."""
    try:
        entry = json.loads(TOOLS_FILE.read_text(encoding='utf-8'))['harnesses'].get(harness) or {}
    except (OSError, ValueError, KeyError):
        return {}
    return dict((item['tool'], item['answer_key']) for item in entry.get('handback') or []
                if isinstance(item, dict) and isinstance(item.get('tool'), str)
                and isinstance(item.get('answer_key'), str))


def by_return(lane, returned_at):
    """The rows of a subagent transcript that record a call or its result by the time a return was recorded: the
    assistant and user rows, less those timed after `returned_at`. A row of another type, such as an
    `api-request-blob` row, may copy a later hand-back with no time of its own. With no readable `returned_at`, every
    assistant and user row."""
    import transcripts
    until = parse_time(returned_at)
    rows = [row for row in transcripts.rows_of(lane) if row.get('type') in ('assistant', 'user')]
    if until is None:
        return rows
    return [row for row in rows if parse_time(row.get('timestamp')) is None or parse_time(row['timestamp']) <= until]


def delivery_forms(harness):
    """The row forms in which the harness's transcript shows a message delivered to a subagent, from
    subagent-tools.json."""
    import transcripts
    try:
        return transcripts.delivery_forms(json.loads(TOOLS_FILE.read_text(encoding='utf-8'))['harnesses'].get(harness)
                                          or {})
    except (OSError, ValueError, KeyError):
        return []


def message_text(record, folder):
    """The text of the message a dispatch record sent, read from the copy the ledger keeps of it under its fingerprint,
    or None where the copy is gone or the record names none."""
    sha = (record.get('brief_fingerprint') or {}).get('sha256') if isinstance(
        record.get('brief_fingerprint'), dict) else None
    if folder is None or not isinstance(sha, str):
        return None
    try:
        return (Path(folder) / record['session'] / ('%s.md' % sha[:16])).read_bytes().decode('utf-8')
    except (OSError, ValueError, KeyError, TypeError):
        return None


def message_fault(rows, sent, others, returned_at, answer, handbacks, forms):
    """The fault in the answer a message's return stores, or None. `rows` are the subagent's transcript's, `sent` is the
    message's text and when it was sent, `others` the same for each message sent to the subagent, and `answer` is the
    stored SHA-256.

    The message's turn is the one the capture finds (transcripts.own_turn()). Its report is the last hand-back called
    in it by the time the return was recorded, and not refused. The call is timed, not its result, which may reach the
    transcript after the return. An answer that is not the report is a fault, and so is another turn's report where the
    turn gave none. Where no row delivers the message, as when its copy is gone, the turn is not known, and only a
    report handed back before the message was sent is a fault."""
    import transcripts
    # As in by_return(), a row of another type may copy a hand-back with no time of its own.
    rows = [row for row in rows if row.get('type') in ('assistant', 'user')
            or transcripts.delivered_text(row, forms) is not None]
    calls = [(hashlib.sha256(call['message'].encode('utf-8')).hexdigest(), call['row'], call['at'])
             for call in transcripts.handbacks(rows, handbacks) if call['result'] != 'refused']
    turn = transcripts.own_turn(rows, sent, others, forms, handbacks)
    if turn is None:
        since = parse_time(sent[1])
        after = [sha for sha, _, at in calls if in_window(at, since, None)]
        return FAULT_EARLIER if answer in [sha for sha, _, _ in calls] and answer not in after else None
    own = [sha for sha, row, at in calls if turn[0] <= row < turn[1] and in_window(at, None, parse_time(returned_at))]
    if own and own[-1] == answer:
        return None
    if answer in [sha for sha, row, _ in calls if row < turn[0]]:
        return FAULT_EARLIER
    if answer in [sha for sha, row, _ in calls if row >= turn[1]]:
        return FAULT_LATER
    return FAULT_HANDBACK if own else None


def return_faults(records, session, paths, handbacks, forms=(), folder=None):
    """{fault: count} over the session's call records, for each fault found; {} when none.

    A return carrying `unrecorded` for a check result; a return whose last check result naming a text names one other
    than its answer, where a result whose SHA-256 reads `unrecorded (<why>)` names none;
    a return naming an event its route never sends, or SubagentStop with no SubagentStop witness for its agent;
    on a call whose subagent transcript shows a hand-back delivered by the time the return was recorded, an answer
    other than the last one so delivered; and a member's return whose counters differ from its whole transcript's,
    where no message resumed the member and its wait finished. A hand-back delivered after the return answers a later
    call, such as a message sent to the member, and is not compared with it. A return on a message is compared with
    the report of the turn the message started (message_fault()), found by `forms`, the harness's delivery_forms().
    It reads the subagent transcripts beside the transcripts given, the copies of the messages sent in the ledger
    folder `folder`, and no other file.
    """
    import transcripts
    faults = {}

    def fault(name):
        faults[name] = faults.get(name, 0) + 1
    dispatches = dict((r.get('call_id'), r) for r in records if r.get('record') == 'dispatch')
    stopped = set(r.get('agent_id') for r in records if r.get('record') == 'witness'
                  and r.get('event') == 'SubagentStop')
    continued = set(r.get('continues_call_id') for r in records if r.get('record') == 'dispatch')
    messaged = set(r.get('agent_id') for r in records if r.get('record') in ('dispatch', 'return')
                   and isinstance(r.get('harness_payload'), dict) and r['harness_payload'].get('tool_name')
                   == 'SendMessage')
    messages = {}
    for r in records:
        if r.get('record') == 'dispatch' and isinstance(r.get('harness_payload'), dict) \
                and r['harness_payload'].get('tool_name') == 'SendMessage' and isinstance(r.get('agent_id'), str):
            messages.setdefault(r['agent_id'], {})[r.get('call_id')] = (message_text(r, folder), r.get('dispatched_at'))
    for back in (r for r in records if r.get('record') == 'return' and r.get('route', 'subagent') == 'subagent'):
        results = back.get('check_results') if isinstance(back.get('check_results'), list) else []
        if any(isinstance(item, str) and is_unrecorded(item) for item in results):
            fault(FAULT_UNRECORDED)
        answer = _answer_sha(back)
        # A result whose SHA-256 reads `unrecorded (<why>)` names no text, so the last result naming one is compared.
        named = [item['sha256'] for item in results if isinstance(item, dict)
                 and isinstance(item.get('sha256'), str) and not is_unrecorded(item['sha256'])]
        if named and answer and named[-1] != answer:
            fault(FAULT_LAST_TEXT)
        event, agent = _event_of(back), back.get('agent_id')
        sent = dispatches.get(back.get('call_id')) or {}
        given = (sent.get('harness_payload') or {}).get('tool_input') if isinstance(
            sent.get('harness_payload'), dict) else None
        background = isinstance(given, dict) and given.get('run_in_background') is True
        if event is not None and (event not in RETURN_EVENTS or (event == 'SubagentStop' and agent not in stopped)
                                  or (event == 'PostToolUse' and background
                                      and (sent.get('harness_payload') or {}).get('tool_name') in ('Agent', 'Task'))):
            fault(FAULT_EVENT)
        lane = _lane(paths, session, agent) if isinstance(agent, str) and not is_unrecorded(agent) else None
        if lane is None:
            continue
        tool = (sent.get('harness_payload') or {}).get('tool_name')
        if answer and tool == 'SendMessage':
            told = messages.get(sent.get('agent_id'), {})
            found = message_fault(transcripts.rows_of(lane), told.get(back.get('call_id'), (None, None)),
                                  list(told.values()), back.get('returned_at'), answer, handbacks, forms)
            if found:
                fault(found)
        if tool not in ('Agent', 'Task'):
            continue
        delivered = transcripts.delivered_handbacks(lane, handbacks, by_return(lane, back.get('returned_at')))
        if delivered and answer and hashlib.sha256(delivered[-1].encode('utf-8')).hexdigest() != answer:
            fault(FAULT_HANDBACK)
        resumed = back.get('call_id') in continued or agent in messaged
        unfinished = isinstance(back.get('harness_payload'), dict) and 'wait' in back['harness_payload']
        if not resumed and not unfinished and isinstance(back.get('tokens'), dict):
            whole = transcripts.read(lane).get('tokens')
            if isinstance(whole, dict) and any(whole.get(k) != back['tokens'].get(k)
                                               for k in ('input', 'cache_write', 'cache_read', 'output')):
                fault(FAULT_TOKENS)
    return faults


def _runs(record):
    """The check runs a witness line or a return carries: (its call id, its result ids, the run)."""
    out = []
    found = record.get('check_results')
    for run in found if isinstance(found, list) else []:
        if not isinstance(run, dict) or not isinstance(run.get('checks'), list):
            continue
        key = run.get('key') if isinstance(run.get('key'), dict) else {}
        call = key.get('call_id')
        if not isinstance(call, str) or is_unrecorded(call):
            # A run whose key names no call is known by its agent, as the return check's own reader knows it.
            agent = key.get('agent_id')
            agent = agent if isinstance(agent, str) and agent and not is_unrecorded(agent) else record.get('agent_id')
            call = record.get('call_id') if record.get('record') == 'return' else 'agent:%s' % agent
        ids = tuple(c.get('id') for c in run['checks'] if isinstance(c, dict))
        out.append((call, ids, run))
    return out


def _committed_after(repository, path, since):
    """Whether git shows a commit after `since` that changes `path`; None where git cannot say."""
    import subprocess
    try:
        done = subprocess.run(['git', '-C', str(repository), 'log', '--format=%cI', '--', str(path)],
                              capture_output=True, text=True, timeout=GIT_SECONDS)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    for line in done.stdout.split():
        when = parse_time(line)
        if when is not None and since is not None and when > since:
            return True
    return False


def by_hand_ids(record):
    """The result ids a disposition made by hand may name: those its `by_hand` says the check's output carried, where
    that output was for the disposition's own call. An empty set for a hooked disposition, and for one whose output was
    for another call, so each id it names counts as one its call does not carry."""
    found = record.get('by_hand')
    if not isinstance(found, dict) or found.get('call_id') != record.get('call_id'):
        return set()
    return set(i for i in found.get('result_ids') or [] if isinstance(i, str))


def decision_faults(records):
    """{fault: count} from the check results the witness lines and returns carry and the disposition lines; {} when
    none. A `fail` stands until a disposition on its own call names its id; a check run that could not finish carries
    no result to settle."""
    faults = {}

    def fault(name, count=1):
        if count:
            faults[name] = faults.get(name, 0) + count
    returns = dict((r.get('call_id'), r) for r in records if r.get('record') == 'return')
    resumed = set(r.get('continues_call_id') for r in records if r.get('record') == 'dispatch')
    carried, fails = {}, {}
    for record in records:
        if record.get('record') not in ('witness', 'return'):
            continue
        for call, ids, run in _runs(record):
            for found in run['checks']:
                if isinstance(found, dict) and isinstance(found.get('id'), str):
                    carried.setdefault(call, set()).add(found['id'])
                    if found.get('result') == 'fail':
                        fails.setdefault((call, found['id']), True)
    settled = set()
    for record in records:
        if record.get('record') != 'disposition':
            continue
        call = record.get('call_id')
        named = [i for i in record.get('result_ids') or [] if isinstance(i, str)]
        known = carried.get(call, set()) | by_hand_ids(record)
        fault(FAULT_UNKNOWN_RESULT, sum(1 for i in named if i not in known))
        settled.update((call, i) for i in named)
        if record.get('kind') == 'repaired':
            repository = record.get('repository')
            since = parse_time(record.get('decided_at'))
            for path in record.get('paths') or []:
                if not isinstance(repository, str) or is_unrecorded(repository) \
                        or not _committed_after(repository, path, since):
                    fault(FAULT_UNREPAIRED)
    fault(FAULT_UNDECIDED, sum(1 for key in fails if key not in settled))
    # A resumption is written as a dispatch and a return of its own, continuing the call it resumes, while its runs
    # stay keyed to the member's first call. A witness run is looked for on the return of the call it names and on
    # the return of each call continuing that one, in turn.
    continuing = {}
    for record in records:
        if record.get('record') == 'dispatch' and not is_unrecorded(record.get('continues_call_id')):
            continuing.setdefault(record['continues_call_id'], []).append(record.get('call_id'))

    def chain(call):
        out, todo = [], [call]
        while todo:
            found = todo.pop(0)
            if found not in out:
                out.append(found)
                todo.extend(continuing.get(found, []))
        return out
    for record in records:
        if record.get('record') != 'witness':
            continue
        for call, ids, run in _runs(record):
            backs = [returns[c] for c in chain(call) if c in returns]
            if not backs:
                continue
            on_return = [r for back in backs for c, i, r in _runs(back) if i == ids]
            if not on_return or [c.get('result') for c in on_return[0]['checks']] != \
                    [c.get('result') for c in run['checks']] or on_return[0].get('sha256') != run.get('sha256'):
                fault(FAULT_WITNESS_DIFFERS)
            back = returns.get(call)
            if back is None:
                continue
            written, returned = parse_time(record.get('at')), parse_time(back.get('returned_at'))
            if written and returned and written > returned and call not in resumed:
                fault(FAULT_LATE_WITNESS)
    stops = {}
    for record in records:
        if record.get('record') == 'witness' and record.get('event') == 'SubagentStop':
            for call, ids, run in _runs(record):
                stops[call] = run
    for record in records:
        if record.get('record') != 'dispatch' or record.get('call_id') in returns:
            continue
        last = stops.get(record.get('call_id'))
        if isinstance(last, dict) and last.get('report_reached_parent') is False:
            fault(FAULT_NO_HANDBACK)
    return faults


def _stamped_list(record, name):
    """The list a record's stamped value holds at `name`, or [] where it holds none."""
    held = record.get(name)
    value = held.get('value') if isinstance(held, dict) else None
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _names(names, last):
    """`a`, `a <last> b`, or `a, b <last> c`."""
    return names[0] if len(names) == 1 else '%s %s %s' % (', '.join(names[:-1]), last, names[-1])


def _custody_sent(record):
    """True where the dispatch record's own values show that custody, not the parent, sent the part: `custody_binds`
    stamped true, `custodians` a stamped list, and `sender` not among them. An unrecorded sender is no custodian, as
    the planning skill's keep script reads it, so the keep was refused there too."""
    binds, custodians, sender = (record.get(name) for name in ('custody_binds', 'custodians', 'sender'))
    if not (isinstance(binds, dict) and binds.get('value') is True):
        return False
    if not (isinstance(custodians, dict) and isinstance(custodians.get('value'), list)):
        return False
    sender = sender.get('value') if isinstance(sender, dict) else None
    return not (isinstance(sender, str) and not is_unrecorded(sender) and sender in custodians['value'])


def not_refused(records):
    """`records` less each dispatch whose return's class is REFUSED_CLASS: a check or the gate refused the call before
    it ran, so it sent no part. Every other record stays."""
    refused = set(record.get('call_id') for record in records if record.get('record') == 'return'
                  and isinstance(record.get('outcome_reason'), dict)
                  and record['outcome_reason'].get('class') == REFUSED_CLASS)
    return [record for record in records
            if record.get('record') != 'dispatch' or record.get('call_id') not in refused]


def keep_faults(records, since=None, until=None):
    """{fault: count}: each dispatch inside the window whose record carries the keep-or-send answer `keep` and no
    override of that decision, unless its record shows that custody sent the part (_custody_sent()): the planning
    skill's keep script refuses that keep and no override reaches it. A part answered `send`, or
    `unrecorded (<why>)`, is sent as it would be; an override of another decision does not answer a keep. Where a
    dispatch in the window does not carry `decision_records` or `overrides` under the field setting, or one answered
    `keep` with no override does not carry `sender`, `custodians` or `custody_binds`, the fault reads KEEP_UNREAD,
    never a count: a clean result over dispatches it could not read would be an error. The note names the fields to
    turn on; main() does not let it change the exit."""
    count = unread = 0
    missing = set()
    for record in records:
        if record.get('record') != 'dispatch' or not in_window(row_time(record), since, until):
            continue
        not_chosen = record.get('fields_not_chosen') or []
        if any(name in not_chosen for name in KEEP_FIELDS):
            unread += 1
            missing.update(KEEP_FIELDS)
            continue
        answers = [found.get('answer') for found in _stamped_list(record, 'decision_records')
                   if found.get('question') == KEEP_QUESTION]
        overridden = any(found.get('decision') == KEEP_QUESTION for found in _stamped_list(record, 'overrides'))
        if KEEP_ANSWER not in answers or overridden:
            continue
        if any(name in not_chosen for name in CUSTODY_FIELDS):
            unread += 1
            missing.update(CUSTODY_FIELDS)
            continue
        if not _custody_sent(record):
            count += 1
    if unread:
        names = [name for name in KEEP_FIELDS + CUSTODY_FIELDS if name in missing]
        return {FAULT_SENT_AGAINST_KEEP: KEEP_UNREAD % (unread, _names(names, 'or'), _names(names, 'and'))}
    return {FAULT_SENT_AGAINST_KEEP: count} if count else {}


def keep_answered(records, since=None, until=None):
    """The number of dispatches inside the window whose record carries the keep-or-send answer `keep` or `send` (a
    decision record whose question is `d8-keep`; a failed request's `unrecorded` answer is neither), zero included,
    as the planning skill's close counts `answered`; or KEEP_UNREAD where a dispatch in the window does not carry
    `decision_records` or `overrides` under the field setting."""
    count = unread = 0
    for record in records:
        if record.get('record') != 'dispatch' or not in_window(row_time(record), since, until):
            continue
        if any(name in (record.get('fields_not_chosen') or []) for name in KEEP_FIELDS):
            unread += 1
            continue
        if any(found.get('question') == KEEP_QUESTION and found.get('answer') in KEEP_ANSWERS
               for found in _stamped_list(record, 'decision_records')):
            count += 1
    if unread:
        return KEEP_UNREAD % (unread, _names(list(KEEP_FIELDS), 'or'), _names(list(KEEP_FIELDS), 'and'))
    return count


def kept_sent(records, since=None, until=None):
    """The number of dispatches inside the window whose member and attempt match a kept record's in this session's
    ledger, whichever came first, zero included; or KEPT_SENT_UNREAD where the session holds a kept record and a
    dispatch in the window does not carry `member` or `attempt` under the field setting. A resumption carries the
    member and attempt of the dispatch it continues, so it is not counted again. With no kept record nothing can
    match, and the count is 0."""
    kept = set((record.get('member'), record.get('attempt')) for record in records
               if record.get('record') == KEPT_RECORD)
    if not kept:
        return 0
    count = unread = 0
    for record in records:
        if record.get('record') != 'dispatch' or not in_window(row_time(record), since, until):
            continue
        if not is_unrecorded(record.get('continues_call_id', 'unrecorded (not a resumption)')):
            continue
        if any(name in (record.get('fields_not_chosen') or []) for name in KEPT_SENT_FIELDS):
            unread += 1
            continue
        if (record.get('member'), record.get('attempt')) in kept:
            count += 1
    return KEPT_SENT_UNREAD % unread if unread else count


def unmade(faults):
    """The checks the count check could not make that change its exit: each fault reading `unrecorded (<why>)`, less
    the NOTE_ONLY notes, which say which fields to turn on and leave the exit to the rest."""
    return dict((name, count) for name, count in faults.items()
                if not isinstance(count, int) and name not in NOTE_ONLY)


def kept_count(records, since=None, until=None):
    """The number of kept records, timed by their kept mark, inside the window. A kept record is no call."""
    count = 0
    for record in records:
        if record.get('record') != KEPT_RECORD:
            continue
        mark = record.get('kept')
        if in_window(mark.get('stamped_at') if isinstance(mark, dict) else None, since, until):
            count += 1
    return count


def kept_unwritten(folder, session):
    """An absence for each kept part's pending file the capture has not written as a kept record."""
    import pending
    found = []
    for where in sorted({ledger.pending_name(session), session}):
        for path in pending.kept_files(Path(folder) / PENDING / where):
            found.append({'call_id': KEPT_PART_NO_CALL, 'reason': KEPT_UNWRITTEN % path.name, 'witnesses': []})
    return found


# ---------------------------------------------------------------------------
# The command
# ---------------------------------------------------------------------------

def arguments(argv):
    parser = argparse.ArgumentParser(description='List a session\'s calls from its ledger.', add_help=True)
    parser.add_argument('--session', required=True)
    parser.add_argument('--ledger')
    parser.add_argument('--since')
    parser.add_argument('--until')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--count-check', action='store_true')
    parser.add_argument('--harness')
    parser.add_argument('--transcript', action='append', default=[])
    parser.add_argument('--prune', action='store_true')
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        raise Refused('the arguments could not be read') if exc.code else exc
    if not SESSION_SHAPE.match(args.session):
        raise Refused('%r is not a session id' % args.session)
    for name in ('since', 'until'):
        value = getattr(args, name)
        if value is not None and parse_time(value) is None:
            raise Refused('--%s is not an RFC 3339 time: %r' % (name, value))
    if args.since and args.until and parse_time(args.since) > parse_time(args.until):
        raise Refused('--until precedes --since')
    if args.count_check and (not args.harness or not args.transcript):
        raise Refused('--count-check needs --harness and at least one --transcript')
    if not args.count_check and (args.harness or args.transcript):
        raise Refused('--harness and --transcript belong to --count-check')
    if args.prune and (args.count_check or args.since or args.until or args.harness or args.transcript):
        raise Refused('--prune takes no --count-check, --since, --until, --harness or --transcript')
    return args


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        args = arguments(argv)
    except Refused as exc:
        print('calls: refused: %s' % exc, file=sys.stderr)
        return 1
    except SystemExit:
        return 0  # --help, printed by argparse
    try:
        if ledger is None:
            raise CannotRun('the writer, ledger.py, could not be imported: %s' % MISSING_WRITER)
        if not SCHEMA_FILE.is_file():
            raise CannotRun('the record schema is missing: %s' % SCHEMA_FILE)
        folder = Path(ledger.ledger_folder(args.ledger))
        if not folder.is_dir():
            raise CannotRun('the ledger folder is missing: %s%s' % (folder, '' if args.ledger else LEFT_OUT))
    except CannotRun as exc:
        print('calls: cannot run: %s' % exc, file=sys.stderr)
        return 2

    session = args.session
    if args.prune:
        code, out = prune(session, folder)
        print(json.dumps(out, ensure_ascii=False))
        if code:
            print('calls: prune: exit %d' % code, file=sys.stderr)
        return code
    path = folder / ('%s.jsonl' % session)
    declared = None
    if path.is_file():
        records, bad = jsonl(path)
    else:
        records, bad = [], []
        declared = 'no ledger file for session %s under %s%s' % (session, folder, '' if args.ledger else LEFT_OUT)
    out = listing(session, folder, records, bad, error_lines(folder), unattributed_lines(folder),
                  pending_joins(folder, session), parse_time(args.since), parse_time(args.until))
    code = 3 if declared else 0
    if args.count_check:
        try:
            check, more = count_check(args.harness, args.transcript, out['calls'], error_lines(folder), session,
                                      folder, parse_time(args.since), parse_time(args.until))
        except Refused as exc:
            print('calls: refused: %s' % exc, file=sys.stderr)
            return 1
        except CannotRun as exc:
            print('calls: cannot run: %s' % exc, file=sys.stderr)
            return 2
        if isinstance(check, dict):
            check['faults'] = return_faults(records, session, args.transcript, handback_tools(args.harness),
                                            delivery_forms(args.harness), folder)
            for name, count in decision_faults(records).items():
                check['faults'][name] = check['faults'].get(name, 0) + count
            sent = not_refused(records)
            check['faults'].update(keep_faults(sent, parse_time(args.since), parse_time(args.until)))
            check['answered'] = keep_answered(sent, parse_time(args.since), parse_time(args.until))
            check['kept'] = kept_count(records, parse_time(args.since), parse_time(args.until))
            check['kept_sent'] = kept_sent(sent, parse_time(args.since), parse_time(args.until))
            if check['kept_sent']:
                check['faults'][FAULT_KEPT_SENT] = check['kept_sent']
            more = more + kept_unwritten(folder, session)
        out['count_check'] = check
        out['absences'].extend(more)
        out['received_messages'] = received_messages(args.transcript, folder, parse_time(args.since),
                                                     parse_time(args.until))
    out = grouped(out)
    if args.count_check:
        if code == 0 and isinstance(check, dict) and isinstance(check['difference'], int) and check['difference']:
            code = 4
        elif code == 0 and isinstance(check, dict) and any(isinstance(count, int) for count in
                                                           check.get('faults', {}).values()):
            code = 4
        elif code == 0 and isinstance(check, dict) and unmade(check.get('faults', {})):
            code = 3
            declared = 'the count check could not make every check: %s' % '; '.join(
                '%s: %s' % (name, count) for name, count in sorted(unmade(check['faults']).items()))
        elif code == 0 and isinstance(check, dict) and isinstance(check['difference'], str):
            code = 3
            declared = 'the count check could not read every transcript: %s' % check['difference']
    print(json.dumps(out, ensure_ascii=False))
    if declared:
        print('calls: %s' % declared, file=sys.stderr)
    return code


if __name__ == '__main__':
    sys.exit(main())
