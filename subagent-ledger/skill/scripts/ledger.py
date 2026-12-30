#!/usr/bin/env python3
"""The subagent ledger's one writer: every line in a ledger folder is written here.

A call to a subagent, or to another model through a command-line tool or a call script, leaves two
records: a dispatch record when it is sent and a return record when it comes back, joined by
`call_id`. A harness's subagent start and stop events may also leave witness lines, a labeller
leaves a label line beside a call it has labelled, a parent's decision on a failing check result
leaves a disposition line, a part the parent kept and did itself, which is no call, leaves a kept
record, and a capture that could not write its record leaves an error line saying why.

Use it as a module:

    import ledger
    sent = ledger.dispatch(call_id=..., session=..., route='script', brief=<text>, ...)
    sent = ledger.dispatch(..., brief=<the named file's text>, prompt=<the prompt's own words>)
    back = ledger.ret(sent, session=..., outcome='served', answer=<text>, ...)
    ledger.witness(event='SubagentStart', session=..., agent_id=...)
    ledger.label(call_id=<the labelled call>, session=..., likelihoods={...}, ...)
    ledger.disposition(call_id=<the settled call>, session=..., result_ids=[...], kind='accepted', ...)
    ledger.kept(session=..., member=..., attempt=..., recorded_at_call=..., <the part's stamped values>)
    ledger.error(stage='payload', reason=..., session=..., event=...)

or as a command, with the fields as one JSON object on standard input:

    python3 ledger.py dispatch|return|witness|label|disposition|kept|error [--ledger <folder>]

The command prints nothing on standard output and exits 0 on every path, so a harness hook that
runs it never blocks or changes a call.

Before a record is written the writer applies the field setting (a witness line, a label line, a
disposition line and a kept record take none), validates the record against
`record.schema.json`, replaces every credential it can recognise with `[withheld]`, and copies the
brief and the answer into the ledger folder, recording their paths in place of the text. A text too
long to keep whole is shortened by shorten(), or taken from a Marked text. Each searches the whole
of it for credentials before it cuts: a credential that a cut divides can no longer be recognised.
What they give is a Searched text, which the writer does not search again. A record
that fails at any of these stages, or whose write fails, is not written: one line goes to
`<ledger>/capture-errors.jsonl` naming the stage, the session and call id the caller passed, the
reason, and the names (never the values) of the fields passed. If that line cannot be written
either, it goes to standard error. The writer never raises to its caller: each function returns a
`Result`, a string holding the call id with `.ok`, `.path` and `.error` beside it.

The ledger folder is, in order: the `ledger` argument; `$SUBAGENT_LEDGER_DIR`; `.subagent-ledger` in
the git top-level folder of the working folder. One file per session, `<ledger>/<session>.jsonl`;
a record whose session cannot be read goes to `<ledger>/unattributed.jsonl`.

Validation uses no package: the validator below implements exactly the JSON Schema 2020-12 keywords
the schema uses, and refuses a schema that uses any other.
"""

import contextlib
import datetime
import errno
import hashlib
import itertools
import json
import os
import re
import socket
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCHEMA_FILE = HERE / 'record.schema.json'
REASONS_FILE = HERE / 'reasons.json'

RECORD_SCHEMA = 'subagent-ledger/1'
ERROR_SCHEMA = 'subagent-ledger-error/1'
ERRORS_FILE = 'capture-errors.jsonl'
UNATTRIBUTED = 'unattributed'
CONFIG_FILE = 'config.json'
FOLDER_VARIABLE = 'SUBAGENT_LEDGER_DIR'
# The writing session's host id (Claude Code sets it in a session's environment), kept on each call record's
# harness_payload as `host_session`, so a message between sessions can be joined from the receiving side.
HOST_VARIABLE = 'CLAUDE_CODE_HOST_SESSION_ID'
DEFAULT_FOLDER_NAME = '.subagent-ledger'
REASON_LIMIT = 400
# An environment value shorter than this is not treated as a credential: a short value such as
# `1` or `true` would otherwise be replaced wherever it appears in a record.
SHORTEST_SECRET = 8
SECRET_NAME_PARTS = ('KEY', 'TOKEN', 'SECRET', 'PASSWORD', 'PASSWD')
WITHHELD = '[withheld]'

FRAME = ('call_id', 'agent_id', 'session', 'dispatched_at', 'returned_at', 'outcome')
STRUCTURAL = ('schema', 'record', 'fields_on', 'fields_not_chosen', 'withheld')
# The selectable fields in the schema's order; a test holds this list to the schema's.
SELECTABLE = (
    'model_requested', 'model', 'tokens', 'cost', 'outcome_reason', 'route', 'harness', 'machine',
    'caller', 'project', 'effort', 'effort_assigned', 'auth_route', 'brief_path', 'brief_source',
    'answer_path', 'answer_source', 'isolation', 'harness_payload', 'spend_line', 'persona-name', 'act_kind', 'user_answer',
    'grouping', 'task', 'failure_modes', 'roster_revision', 'labeller_model', 'triage_kind',
    'member', 'attempt', 'session_effort', 'continues_call_id', 'baseline', 'effort_unaided', 'decision_records',
    'triage_persona', 'persona_facts', 'chosen_by', 'overrides', 'below_line', 'triage_failure', 'harness_assigned',
    'sender', 'custodians', 'custody_binds', 'kept_or_sent', 'kept_or_sent_by', 'plan_request',
)
# Fields no longer selectable, and gone from the schema. A record written before they were retired
# keeps them as written, and the reader prints them where a record carries them. A `fields` list
# naming one turns nothing on.
RETIRED = ('recommended_harness', 'recommended_model', 'triage_model', 'kind_paired_grouping')
DEFAULT_FIELDS = ('model_requested', 'model', 'tokens', 'cost', 'outcome_reason')
# Which record a selectable field belongs to. A field that is on and belongs to the other record
# reads `unrecorded (<reason>)` saying where it is.
DISPATCH_ONLY = {'model_requested', 'effort_assigned', 'auth_route', 'brief_path', 'brief_source',
                 'persona-name', 'act_kind', 'user_answer', 'grouping', 'task', 'triage_kind',
                 'member', 'attempt', 'session_effort', 'continues_call_id', 'baseline', 'effort_unaided',
                 'decision_records', 'triage_persona', 'persona_facts', 'chosen_by', 'overrides', 'below_line',
                 'triage_failure', 'harness_assigned', 'sender', 'custodians', 'custody_binds', 'kept_or_sent',
                 'kept_or_sent_by', 'plan_request'}
# The values a planning skill's pending triage file carries, absent where there was none.
NO_PENDING_FILE = 'unrecorded (no pending triage file for this call)'
RETURN_ONLY = {'model', 'tokens', 'cost', 'outcome_reason', 'effort', 'answer_path', 'answer_source', 'isolation',
               'spend_line', 'failure_modes', 'roster_revision', 'labeller_model'}
# Written beside a selectable field, and only when that field is on.
COMPANIONS = {'model_check': 'model'}
# A call's labels are written beside it, on a label line, and never on its own records.
ON_LABEL_LINE = 'unrecorded (labelled on the label line)'
# Why a field that is on has no value, where the capture gave none.
NOT_GIVEN = {
    'model_requested': 'unrecorded (none asked)',
    'effort_assigned': 'unrecorded (the harness lets the caller set no effort for this call)',
    'triage_kind': 'unrecorded (no triage ran)',
    'failure_modes': ON_LABEL_LINE,
    'roster_revision': ON_LABEL_LINE,
    'labeller_model': ON_LABEL_LINE,
    'brief_source': 'unrecorded (the prompt named no file)',
    'persona-name': 'unrecorded (the brief names no persona)',
    'grouping': 'unrecorded (the brief names no persona)',
    'act_kind': 'unrecorded (the brief names no kind; no triage ran)',
    'member': 'unrecorded (not a subagent dispatch)',
    'attempt': 'unrecorded (not a subagent dispatch)',
    'session_effort': 'unrecorded (not read for this route)',
    'continues_call_id': 'unrecorded (not a resumption)',
    'baseline': "unrecorded (no writer's brief for this call)",
    'effort_unaided': NO_PENDING_FILE,
    'decision_records': NO_PENDING_FILE,
    'triage_persona': NO_PENDING_FILE,
    'persona_facts': NO_PENDING_FILE,
    'chosen_by': NO_PENDING_FILE,
    'overrides': NO_PENDING_FILE,
    'below_line': NO_PENDING_FILE,
    'triage_failure': NO_PENDING_FILE,
    'harness_assigned': NO_PENDING_FILE,
    'sender': NO_PENDING_FILE,
    'custodians': NO_PENDING_FILE,
    'custody_binds': NO_PENDING_FILE,
    'kept_or_sent': NO_PENDING_FILE,
    'kept_or_sent_by': NO_PENDING_FILE,
    'plan_request': NO_PENDING_FILE,
    'task': 'unrecorded (the brief names no task)',
}
NO_VALUE = 'unrecorded (the capture supplied no value)'
NO_BRIEF = 'unrecorded (no brief was passed)'
NO_ANSWER = 'unrecorded (no answer came back)'
PENDING_FINGERPRINT = 'unrecorded (pending copy)'
FINGERPRINT_FIELDS = ('brief_fingerprint', 'prompt_fingerprint', 'answer_fingerprint')
# user_answer for any call whose kind is not user-decision.
NOT_A_DECISION = 'none (not a user decision)'
USER_DECISION = 'user-decision'
ON_DISPATCH = 'unrecorded (carried on the dispatch record)'
ON_RETURN = 'unrecorded (filled on the return record)'
NOT_PASSED = 'unrecorded (not passed to the writer)'
# Special arguments: text the writer moves to a file, and where the ledger is. Never record fields.
SPECIAL = ('brief', 'answer', 'prompt', 'ledger')
# A label line's keys in their documented order, the writer's own `schema`, `record` and `withheld` among them.
LABEL_ORDER = ('schema', 'record', 'call_id', 'session', 'labelled_at', 'labelled_because', 'failure_modes',
               'likelihoods', 'cutoff', 'roster_revision', 'question_revision', 'labeller_model', 'labeller_call_ids',
               'groups', 'not_asked', 'tree_revision', 'withheld')
DISPOSITION_ORDER = ('schema', 'record', 'session', 'call_id', 'agent_id', 'member', 'attempt', 'result_ids', 'kind',
                     'reason', 'decided_by', 'quote', 'paths', 'repository', 'decided_at', 'recorded_at_call',
                     'by_hand', 'withheld')
# A kept part's record: its keys in their documented order. The values between `attempt` and `kept` are the part's
# pending triage file's, copied with their stamps (pending.KEPT).
KEPT_ORDER = ('schema', 'record', 'session', 'member', 'attempt', 'kind', 'effort_unaided', 'decision_records',
              'triage_persona', 'persona_facts', 'chosen_by', 'overrides', 'below_line', 'triage_failure',
              'harness_assigned', 'sender', 'custodians', 'custody_binds', 'kept_or_sent', 'kept_or_sent_by',
              'plan_request', 'task', 'kept', 'recorded_at_call', 'withheld')
# The line kinds that take no field setting.
UNSET_LINES = ('witness', 'label', 'disposition', 'kept')
# The record kinds an error line may name, beside `unknown`.
LINE_KINDS = ('dispatch', 'return', 'witness', 'label', 'disposition', 'kept')


class UnknownKeyword(Exception):
    """The schema uses a keyword this validator does not implement. Raised, never ignored."""


class Result(str):
    """A writer's answer: the call id as a string, with whether the line was written."""

    def __new__(cls, value, ok, path=None, error=None):
        made = str.__new__(cls, value if isinstance(value, str) else '')
        made.ok = ok
        made.path = path
        made.error = error
        return made


# ---------------------------------------------------------------------------
# Public functions
# ---------------------------------------------------------------------------

def dispatch(ledger=None, brief=None, prompt=None, **fields):
    """Write the dispatch record of one call. Returns a Result holding the call id.

    `prompt` is a second text copied beside the brief under the same rules, for a prompt that
    named a brief file: it is scrubbed, named by its hash in the session's folder, and any string
    equal to it in harness_payload becomes `moved to <path>`. It adds no field to the record.
    """
    return _record('dispatch', ledger, fields, brief=brief, prompt=prompt)


def ret(call_id=None, ledger=None, answer=None, **fields):
    """Write the return record of the call `call_id`. Returns a Result holding the call id."""
    if call_id is not None:
        fields['call_id'] = str(call_id)
    return _record('return', ledger, fields, answer=answer)


def witness(ledger=None, **fields):
    """Write a witness line: a harness event seen for a call, which is not itself a call."""
    return _record('witness', ledger, fields)


def label(ledger=None, **fields):
    """Write a label line: one call's failure-mode labels, beside the call and never on its records.

    It takes no field setting and is always written, as a witness line is. `labelled_at` defaults to now. A tree
    labeller also passes `groups`, `not_asked` and `tree_revision`; a line without them is written as before.
    """
    return _record('label', ledger, fields)


def disposition(ledger=None, **fields):
    """Write a disposition line: the parent's decision on one call's failing check results, settling the results it
    names by id. It takes no field setting and is always written, as a witness line is."""
    return _record('disposition', ledger, fields)


def kept(ledger=None, **fields):
    """Write a kept part's record: a part the parent kept and did itself rather than send. It is no call: it has no call
    id, agent or return. It takes no field setting and is always written, as a witness line is."""
    return _record('kept', ledger, fields)


def error(ledger=None, **fields):
    """Write an error line for a capture that could not write its record."""
    held = _held(fields, 'unknown', fields.get('record'))
    keys = fields.get('payload_keys')
    if not isinstance(keys, list):
        keys = sorted(k for k in fields if k not in ('stage', 'reason', 'payload_keys'))
    try:
        folder = Path(ledger_folder(ledger))
    except Exception as exc:  # the folder cannot even be named: standard error is all that is left
        folder = None
        held['reason_extra'] = str(exc)
    return _error_line(folder, fields.get('stage', 'payload'), fields.get('reason', ''), held, keys,
                       requested=True)


def ledger_folder(explicit=None):
    """The ledger folder: the argument, then $SUBAGENT_LEDGER_DIR, then <git top>/.subagent-ledger."""
    if explicit:
        return str(explicit)
    named = os.environ.get(FOLDER_VARIABLE)
    if named:
        return named
    top = _git_top(Path(os.getcwd()))
    return str((top or Path(os.getcwd())) / DEFAULT_FOLDER_NAME)


def reason_for(harness, *texts, fallback=None, fixed=None):
    """The reason class for a call that was not served, and the text it was read from.

    `fixed` is a class the caller already knows (a 429 is `rate_limited` whatever it says); otherwise
    the harness's patterns in reasons.json, then the default patterns, are tried against each text
    in order. No match gives `fallback`, or `other`. The class is read from the whole text, before
    anything is removed; shorten() then gives the text kept.
    """
    texts = [t if isinstance(t, str) else json.dumps(t, ensure_ascii=False) for t in texts
             if t not in (None, '')]
    first = texts[0] if texts else 'no text came back with the failure'
    if fixed:
        return {'class': fixed, 'text': shorten(first, REASON_LIMIT)}
    try:
        table = json.loads(REASONS_FILE.read_text(encoding='utf-8'))['patterns']
    except (OSError, ValueError, KeyError):
        table = {}
    for entry in list(table.get(harness) or []) + list(table.get('default') or []):
        for text in texts:
            if re.search(entry['pattern'], text, re.IGNORECASE):
                return {'class': entry['class'], 'text': shorten(text, REASON_LIMIT)}
    return {'class': fallback or 'other', 'text': shorten(first, REASON_LIMIT)}


class Searched(str):
    """A text already searched whole for credentials, each of which now reads [withheld]. `withheld` is how many of them
    it still shows. The writer adds that to its count and does not search the text again.

    Only searched() makes one, so nothing a text says passes for a search. A change to one, such as joining it to other
    words, gives a plain text, which the writer searches."""

    withheld = 0


class Marked:
    """A text searched whole for credentials, so that a part can be taken from it. `text` is the text with a mark in
    place of each credential: ten characters, one for each of [withheld], that the text itself does not hold. kept()
    gives a part as the record holds it.

    Where the credential shapes cannot be read, only the environment's values are found, and kept() gives a plain
    text: the writer's own search then fails, and the record is not written."""

    def __init__(self, text):
        held = set(text)
        unheld = (chr(n) for n in range(sys.maxunicode, 0, -1) if chr(n) not in held)
        self._mark = ''.join(itertools.islice(unheld, len(WITHHELD)))
        self._secrets = _secrets()
        try:
            self._shapes = _shapes()
        except Exception:
            self._shapes = None
        self.text = self.search(text)

    def search(self, text):
        """`text`, made from this one's words, with each credential in it marked: a credential can take its shape as
        words are joined or cut."""
        return _withhold(text, self._secrets, self._shapes or [], self._mark)[0]

    def kept(self, part):
        """A part of `text`, with [withheld] for each mark. A mark the cut divided is counted, and keeps its length."""
        shown = part.translate(str.maketrans(self._mark, WITHHELD))
        if self._shapes is None:
            return shown
        first, rest = self._mark[0], self._mark[1:]
        return searched(shown, len(re.findall('%s[%s]*|^[%s]+' % (first, rest, rest), part)))


def searched(text, withheld):
    """`text` as a Searched one. Only for a text this skill has itself searched whole."""
    made = Searched(text)
    made.withheld = withheld
    return made


def within(words, *texts):
    """`words`, a fixed text of this skill's own, with each of `texts` put in for a %s. The result counts as searched
    only where every one of them does."""
    made = words % texts
    if all(isinstance(text, Searched) for text in texts):
        return searched(made, sum(text.withheld for text in texts))
    return made


def shorten(text, limit=None, last=False, one_line=False, last_line=False):
    """The first `limit` characters of a text, or with `last` its last, once the whole has been searched for
    credentials. With no `limit`, the whole of it. With `last_line`, only its last line is taken. With `one_line`, each
    run of white space becomes one space, and a text that is cut ends in `...`. A text already searched that fits comes
    back as it is.

    Every text a record holds in part is cut here, or taken from a Marked text, and nowhere else.
    """
    if isinstance(text, Searched) and (limit is None or len(text) <= limit):
        return text
    whole = Marked(text)
    text = whole.text
    if last_line:
        text = text.strip().splitlines()[-1]
    if one_line:
        text = whole.search(' '.join(text.split()))
    if last:
        text = whole.search(text[-limit:])
    if one_line and len(text) > limit:
        return within('%s...', whole.kept(text[:limit - 3]))
    return whole.kept(text[:limit])


def read_stdin_text():
    """The text on standard input, decoded as UTF-8 from the raw bytes, whatever the locale.

    Harnesses write their payloads as UTF-8. Python's text layer decodes with the locale's codec, which
    on Windows is cp1252, and that turns an em dash into three wrong characters and can leave a lone
    surrogate the UTF-8 write then refuses. A byte that is not UTF-8 becomes U+FFFD, so the record is
    kept with one damaged character instead of lost. A standard input with no byte layer (a test's
    StringIO) is read as it is.
    """
    stream = sys.stdin
    raw = getattr(stream, 'buffer', None)
    if raw is None:
        return stream.read()
    return raw.read().decode('utf-8', errors='replace')


def now():
    """The time, RFC 3339 in UTC, to the millisecond."""
    stamp = datetime.datetime.now(datetime.timezone.utc)
    return stamp.strftime('%Y-%m-%dT%H:%M:%S.') + '%03dZ' % (stamp.microsecond // 1000)


def parse_time(text):
    """The time an RFC 3339 stamp such as now()'s gives, or None where `text` is not one. A stamp with no offset is
    read as it stands, with none. The ledger's scripts and the skills beside it read every stamp here."""
    if not isinstance(text, str):
        return None
    try:
        return datetime.datetime.fromisoformat(text.replace('Z', '+00:00'))
    except ValueError:
        return None


def tool_server(tool, rule):
    """The MCP server a tool's name names, by a harness's rule from subagent-tools.json `outside_tools.mcp` (prefix,
    server, separator, tool), or None: `Claude_Browser` in `mcp__Claude_Browser__computer`. The captures and the
    reader decide here, and in server_listed(), whether config.json's `mcp_not_calls` lists a server, so the setting
    names a server in this form, not by the display name a payload's `mcp_server.name` may carry."""
    prefix = rule.get('prefix') if isinstance(rule, dict) else None
    separator = rule.get('separator') if isinstance(rule, dict) else None
    if not (isinstance(tool, str) and isinstance(prefix, str) and prefix and tool.startswith(prefix)
            and isinstance(separator, str) and separator):
        return None
    rest = tool[len(prefix):]
    if separator not in rest:
        return None
    return rest.split(separator, 1)[0] or None


def server_listed(server, names):
    """Whether `names`, config.json's `mcp_not_calls`, lists a server: by its own name, or by a name ending in `*`
    that covers each server whose name begins with what precedes it."""
    return isinstance(server, str) and bool(server) and any(
        isinstance(name, str) and name and (server.startswith(name[:-1]) if name.endswith('*') else server == name)
        for name in names)


_SHAPES = {}
_SCHEMA = {}


def load_schema():
    """The record schema, read once per process. Callers that change it work on a copy."""
    stamp = SCHEMA_FILE.stat().st_mtime_ns
    if _SCHEMA.get('stamp') != stamp:
        _SCHEMA['schema'] = json.loads(SCHEMA_FILE.read_text(encoding='utf-8'))
        _SCHEMA['stamp'] = stamp
    return _SCHEMA['schema']


# ---------------------------------------------------------------------------
# The writer's stages
# ---------------------------------------------------------------------------

_DISPATCHED = {}


def _record(kind, explicit, fields, brief=None, answer=None, prompt=None):
    held = _held(fields, kind, kind)
    keys = sorted(list(fields) + [name for name, text in (('brief', brief), ('answer', answer),
                                                          ('prompt', prompt))
                                  if text is not None])
    try:
        folder = Path(ledger_folder(explicit))
    except Exception as exc:
        return _error_line(None, 'payload', 'the ledger folder could not be named: %s' % exc, held, keys)
    stage = 'payload'
    try:
        json.dumps(fields)
        if brief is not None and not isinstance(brief, str):
            raise TypeError('the brief is not text')
        if answer is not None and not isinstance(answer, str):
            raise TypeError('the answer is not text')
        if prompt is not None and not isinstance(prompt, str):
            raise TypeError('the prompt is not text')

        stage = 'setting'
        on = None if kind in UNSET_LINES else _fields_on(folder)

        stage = 'validate'
        record = _build(kind, folder, fields, on, brief, answer)
        problems = _validate_record(record, kind)
        if problems:
            return _error_line(folder, stage, '; '.join(problems), held, keys)

        stage = 'scrub'
        secrets, shapes = _secrets(), _shapes()
        record, count = _scrub(record, secrets, shapes)
        texts = {}
        for name, text in (('brief', brief), ('answer', answer), ('prompt', prompt)):
            if text is not None and not (name == 'prompt' and text == brief):
                texts[name], more = _scrub(text, secrets, shapes)
                count += more
        record['withheld'] = count

        stage = 'copy'
        _copy(record, folder, texts)
        problems = _validate_record(record, kind)
        if problems:
            return _error_line(folder, 'scrub', 'the record no longer validates after the scrub and '
                                                'copy: ' + '; '.join(problems), held, keys)

        stage = 'write'
        target = _session_file(folder, record['session'])
        _append(target, json.dumps(record, ensure_ascii=False) + '\n')
    except UnknownKeyword as exc:
        print('subagent-ledger: %s' % exc, file=sys.stderr)
        return _error_line(folder, 'validate', str(exc), held, keys)
    except Exception as exc:
        return _error_line(folder, stage, '%s: %s' % (type(exc).__name__, exc), held, keys)
    if kind == 'dispatch' and isinstance(record.get('call_id'), str):
        _DISPATCHED[record['call_id']] = record['dispatched_at']
    return Result(record.get('call_id', ''), True, path=str(target))


def _held(fields, kind, record_kind):
    """What an error line names, read from the raw arguments before any other work."""
    def text(name):
        value = fields.get(name)
        if value is None:
            return NOT_PASSED
        return value if isinstance(value, str) else 'unrecorded (%s passed was not text)' % name
    event = fields.get('event')
    if event is None and kind in ('dispatch', 'return'):
        event = NOT_PASSED
    return {'session': text('session'), 'call_id': text('call_id'), 'agent_id': text('agent_id'),
            'harness': text('harness'), 'event': event if isinstance(event, str) else NOT_PASSED,
            'record': record_kind if record_kind in LINE_KINDS else 'unknown'}


def _fields_on(folder):
    """The selectable fields the setting turns on, in the schema's order."""
    path = folder / CONFIG_FILE
    if not path.is_file():
        return set(DEFAULT_FIELDS)
    try:
        setting = json.loads(path.read_text(encoding='utf-8')).get('fields', 'default')
    except (OSError, ValueError, AttributeError) as exc:
        raise ValueError('%s could not be read: %s' % (path, exc))
    if setting == 'default':
        return set(DEFAULT_FIELDS)
    if setting == 'frame':
        return set()
    if setting == 'all':
        return set(SELECTABLE)
    if isinstance(setting, list) and all(isinstance(name, str) for name in setting):
        unknown = [name for name in setting if name not in SELECTABLE and name not in RETIRED]
        if unknown:
            raise ValueError('%s names fields the record does not have: %s'
                             % (CONFIG_FILE, ', '.join(unknown)))
        return set(name for name in setting if name in SELECTABLE)
    raise ValueError('%s: fields must be "default", "frame", "all" or a list of field names'
                     % CONFIG_FILE)


def _build(kind, folder, fields, on, brief, answer):
    if kind == 'witness':
        record = {'schema': RECORD_SCHEMA, 'record': 'witness'}
        record.update(fields)
        record.setdefault('call_id', 'unrecorded (not carried by %s)' % fields.get('event', 'this event'))
        record.setdefault('session', 'unrecorded (no session in the payload)')
        record.setdefault('at', now())
        record['withheld'] = 0
        return record
    if kind == 'label':
        given = dict(fields, schema=RECORD_SCHEMA, record='label', withheld=0)
        given.setdefault('session', 'unrecorded (no session was passed)')
        given.setdefault('labelled_at', now())
        record = dict((name, given.pop(name)) for name in LABEL_ORDER if name in given)
        # Anything left is not a field of the line; it stays, so validation names it.
        record.update(given)
        return record
    if kind == 'disposition':
        given = dict(fields, schema=RECORD_SCHEMA, record='disposition', withheld=0)
        given.pop('event', None)
        given.setdefault('session', 'unrecorded (no session was passed)')
        record = dict((name, given.pop(name)) for name in DISPOSITION_ORDER if name in given)
        record.update(given)
        return record
    if kind == 'kept':
        given = dict(fields, schema=RECORD_SCHEMA, record='kept', withheld=0)
        given.pop('event', None)
        given.setdefault('session', 'unrecorded (no session was passed)')
        record = dict((name, given.pop(name)) for name in KEPT_ORDER if name in given)
        # Anything left, a call id among them, is not a field of the record; it stays, so validation names it.
        record.update(given)
        return record
    record = {'schema': RECORD_SCHEMA, 'record': kind}
    given = dict(fields)
    # The harness event names the call on an error line; a call record has no field for it.
    given.pop('event', None)
    if 'call_id' in given:
        record['call_id'] = given.pop('call_id')
    session = given.pop('session', None)
    record['session'] = session if session is not None else 'unrecorded (no session in the payload)'
    if kind == 'dispatch':
        record['agent_id'] = given.pop('agent_id', 'unrecorded (assigned after dispatch)')
        record['dispatched_at'] = given.pop('dispatched_at', now())
        record['returned_at'] = given.pop('returned_at', 'unrecorded (not yet returned)')
        record['outcome'] = given.pop('outcome', 'unrecorded (not yet returned)')
    else:
        record['agent_id'] = given.pop('agent_id', 'unrecorded (the capture supplied no agent id)')
        record['dispatched_at'] = given.pop('dispatched_at', None) or _dispatched_at(
            folder, record.get('call_id'), record['session'])
        record['returned_at'] = given.pop('returned_at', now())
        if 'outcome' in given:
            record['outcome'] = given.pop('outcome')
    for name in SELECTABLE:
        value = given.pop(name, None)
        if name not in on:
            continue
        if value is None and name == 'user_answer' and kind == 'dispatch':
            value = NO_VALUE if record.get('act_kind') == USER_DECISION else NOT_A_DECISION
        if value is None:
            value = _not_given(kind, name, brief, answer)
        record[name] = value
    for name, owner in COMPANIONS.items():
        value = given.pop(name, None)
        if value is not None and owner in on:
            record[name] = value
    # Anything left is not a field of the record; it stays, so validation names it.
    record.update(given)
    if isinstance(record.get('harness_payload'), dict):
        host = os.environ.get(HOST_VARIABLE)
        record['harness_payload'] = dict(record['harness_payload'], host_session=host if host else
                                         'unrecorded (%s is not set)' % HOST_VARIABLE)
    # The fingerprint of each text the ledger copies, written whatever `fields` says: the prune depends on them. The
    # copy stage replaces the placeholder with the object; where no text was passed the field says so.
    if kind == 'dispatch':
        record['brief_fingerprint'] = NO_BRIEF if brief is None else PENDING_FINGERPRINT
    else:
        record['answer_fingerprint'] = NO_ANSWER if answer is None else PENDING_FINGERPRINT
    record['fields_on'] = [name for name in SELECTABLE if name in on]
    record['fields_not_chosen'] = [name for name in SELECTABLE if name not in on]
    record['withheld'] = 0
    return record


def _not_given(kind, name, brief, answer):
    if kind == 'dispatch' and name in RETURN_ONLY:
        return ON_RETURN
    if kind == 'return' and name in DISPATCH_ONLY:
        return ON_DISPATCH
    if name == 'machine':
        return socket.gethostname().split('.')[0] or 'unrecorded (the host gave no name)'
    if name == 'project':
        top = _git_top(Path(os.getcwd()))
        return top.name if top else 'unrecorded (the working folder is in no git repository)'
    if name == 'brief_path':
        return 'unrecorded (no brief was passed)' if brief is None else 'unrecorded (pending copy)'
    if name == 'answer_path':
        return 'unrecorded (no answer came back)' if answer is None else 'unrecorded (pending copy)'
    return NOT_GIVEN.get(name, NO_VALUE)


def _dispatched_at(folder, call_id, session):
    if call_id in _DISPATCHED:
        return _DISPATCHED[call_id]
    path = _session_file(folder, session) if isinstance(session, str) else None
    if call_id and path is not None and path.is_file():
        try:
            for line in path.read_text(encoding='utf-8').splitlines():
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if row.get('record') == 'dispatch' and row.get('call_id') == call_id:
                    return row.get('dispatched_at')
        except OSError:
            pass
    return 'unrecorded (no dispatch record for this call was found)'


def _validate_record(record, kind):
    """Problems with the record against its part of the schema; an empty list if none."""
    schema = load_schema()
    return validate(record, schema, ref='#/$defs/%s' % kind)


def _secrets():
    values = set()
    for name, value in os.environ.items():
        if any(part in name.upper() for part in SECRET_NAME_PARTS) and len(value) >= SHORTEST_SECRET:
            values.add(value)
    return sorted(values, key=len, reverse=True)


def _shapes():
    """The credential shapes, read once per process for each state of their file."""
    stamp = (str(REASONS_FILE), REASONS_FILE.stat().st_mtime_ns)
    if _SHAPES.get('stamp') != stamp:
        data = json.loads(REASONS_FILE.read_text(encoding='utf-8'))
        _SHAPES['shapes'] = [re.compile(pattern) for pattern in data['credential_shapes']]
        _SHAPES['stamp'] = stamp
    return _SHAPES['shapes']


def _withhold(text, secrets, shapes, mark):
    """The text with every credential replaced by `mark`, and how many were replaced."""
    count = 0
    for secret in secrets:
        found = text.count(secret)
        if found:
            text = text.replace(secret, mark)
            count += found
    for shape in shapes:
        text, found = shape.subn(mark, text)
        count += found
    return text, count


def _scrub(value, secrets, shapes):
    """The value with every credential replaced by [withheld], and how many were replaced, those a Searched text shows
    among them."""
    if isinstance(value, Searched):
        return str(value), value.withheld
    if isinstance(value, str):
        return _withhold(value, secrets, shapes, WITHHELD)
    if isinstance(value, dict):
        out, count = {}, 0
        for key, item in value.items():
            key, a = _scrub(key, secrets, shapes)
            item, b = _scrub(item, secrets, shapes)
            out[key] = item
            count += a + b
        return out, count
    if isinstance(value, list):
        out, count = [], 0
        for item in value:
            item, found = _scrub(item, secrets, shapes)
            out.append(item)
            count += found
        return out, count
    return value, 0


def fingerprint(data):
    """A text's fingerprint from its bytes: the full SHA-256, the byte count, and the line count (each \\n, and one
    more where the text is not empty and does not end in one; an empty text has none)."""
    lines = data.count(b'\n') + (1 if data and not data.endswith(b'\n') else 0)
    return {'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data), 'lines': lines}


def _copy(record, folder, texts):
    """Write the brief, the prompt and the answer to <ledger>/<session>/<hash>.md as the bytes hashed, name them on
    the record, and write each one's fingerprint on it. A fingerprint that cannot be taken raises: the record is not
    written."""
    if not texts:
        return
    folder_out = _copy_dir(folder, record['session'])
    top = _git_top(folder)
    for name, text in texts.items():
        data = text.encode('utf-8')
        found = fingerprint(data)
        target = folder_out / ('%s.md' % found['sha256'][:16])
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_bytes(data)
        record['%s_fingerprint' % name] = found
        try:
            shown = str(target.resolve().relative_to(top.resolve())) if top else str(target)
        except ValueError:
            shown = str(target)
        field = '%s_path' % name
        if field in record:
            record[field] = shown
        payload = record.get('harness_payload')
        if isinstance(payload, dict):
            record['harness_payload'] = _moved(payload, text, 'moved to %s' % shown)


def _moved(node, text, marker):
    if isinstance(node, str):
        return marker if node == text else node
    if isinstance(node, dict):
        return dict((key, _moved(value, text, marker)) for key, value in node.items())
    if isinstance(node, list):
        return [_moved(value, text, marker) for value in node]
    return node


def _is_unrecorded(session):
    return not isinstance(session, str) or session.startswith('unrecorded (')


def _session_file(folder, session):
    if _is_unrecorded(session):
        return Path(folder) / ('%s.jsonl' % UNATTRIBUTED)
    return Path(folder) / ('%s.jsonl' % session)


def _copy_dir(folder, session):
    if _is_unrecorded(session):
        return Path(folder) / UNATTRIBUTED
    return Path(folder) / session


def lock_module():
    """The module that locks a file here: fcntl on macOS and Linux, msvcrt on Windows, which has no fcntl.

    Raises ImportError when neither imports. setup.sh calls it to check that the ledger can lock its file.
    """
    try:
        import fcntl
        return fcntl
    except ImportError:
        import msvcrt
        return msvcrt


@contextlib.contextmanager
def lock_file(handle):
    """Hold an exclusive lock on an open file for the block, waiting as long as another process holds it.

    With fcntl, the lock covers the whole file. With msvcrt, it covers the file's first byte, which every writer
    locks, so it serialises them the same way. msvcrt locks from where the file stands, so the file is moved to its
    start to lock and to unlock; a file opened to append still writes at its end. msvcrt's blocking lock gives up
    after ten tries a second apart, so it is tried again until it holds.
    """
    locker = lock_module()
    if hasattr(locker, 'flock'):
        locker.flock(handle.fileno(), locker.LOCK_EX)
        try:
            yield
        finally:
            locker.flock(handle.fileno(), locker.LOCK_UN)
        return
    handle.seek(0)
    while True:
        try:
            locker.locking(handle.fileno(), locker.LK_LOCK, 1)
            break
        except OSError as exc:
            if exc.errno not in (errno.EDEADLK, getattr(errno, 'EDEADLOCK', errno.EDEADLK)):
                raise
    try:
        yield
    finally:
        handle.flush()
        handle.seek(0)
        locker.locking(handle.fileno(), locker.LK_UNLCK, 1)


def _lock(handle):
    return lock_file(handle)


# The device names Windows keeps, which no file may take as its name, with or without an extension.
WINDOWS_DEVICE = re.compile(r'^(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\.|$)', re.IGNORECASE)


def pending_name(name):
    """A pending file's name for `name`, valid on macOS, Linux and Windows: letters, digits, '.', '_' and '-' are
    kept, anything else becomes '_', and a Windows device name gains a leading '_'. At most 200 characters."""
    safe = re.sub(r'[^A-Za-z0-9._-]', '_', name)[:200]
    return '_' + safe[:199] if WINDOWS_DEVICE.match(safe) else safe


# How a reader waits out a writer's lock on Windows: each append holds it for one write, so a second is ample.
LOCKED_READ_TRIES = 50
LOCKED_READ_WAIT = 0.02


def read_text(path, errors=None):
    """A ledger file's text, read as a writer may be appending to it.

    On Windows a lock is enforced: reading the first byte while a writer holds it raises PermissionError, so the read
    is tried again for up to a second before the error is raised. With fcntl the lock is advisory and never stops a
    read, so the file is read once, as before.
    """
    tries = 1 if hasattr(lock_module(), 'flock') else LOCKED_READ_TRIES
    for attempt in range(tries):
        try:
            with open(path, encoding='utf-8', errors=errors) as handle:
                return handle.read()
        except PermissionError:
            if attempt == tries - 1:
                raise
            time.sleep(LOCKED_READ_WAIT)


def _append(path, line):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as handle:
        with _lock(handle):
            handle.write(line)
            handle.flush()


def _error_line(folder, stage, reason, held, keys, requested=False):
    """Write the error line; failing that, print it to standard error.

    Returns a failed Result, since the record it stands for was not written; when the error line
    itself was what the caller asked for (`requested`), a written line is a success.
    """
    reason = reason if isinstance(reason, Searched) else str(reason)
    if held.get('reason_extra'):
        reason = '%s (the ledger folder could not be named: %s)' % (reason, held['reason_extra'])
    line = {'schema': ERROR_SCHEMA, 'at': now(), 'session': held['session'],
            'call_id': held['call_id'], 'agent_id': held['agent_id'], 'record': held['record'],
            'harness': held['harness'], 'event': held['event'], 'stage': stage,
            'reason': shorten(reason, REASON_LIMIT), 'payload_keys': [str(k) for k in keys]}
    try:
        line, _count = _scrub(line, _secrets(), _shapes())
    except Exception:
        line, _count = _scrub(line, _secrets(), [])
    line['reason'] = line['reason'][:REASON_LIMIT]
    text = json.dumps(line, ensure_ascii=False)
    call_id = held['call_id'] if not held['call_id'].startswith('unrecorded (') else ''
    if folder is None:
        print(text, file=sys.stderr)
        return Result(call_id, False, error=reason)
    try:
        problems = validate(line, load_schema(), ref='#/$defs/error')
        if problems:
            raise ValueError('the error line does not validate: %s' % '; '.join(problems))
        _append(Path(folder) / ERRORS_FILE, text + '\n')
        return Result(call_id, requested, path=str(Path(folder) / ERRORS_FILE),
                      error=None if requested else reason)
    except Exception as exc:
        print(text, file=sys.stderr)
        print('subagent-ledger: the error line above could not be written: %s' % exc, file=sys.stderr)
        return Result(call_id, False, error=reason)


def _git_top(start):
    for folder in [start] + list(start.parents):
        if (folder / '.git').exists():
            return folder
    return None


# ---------------------------------------------------------------------------
# The validator: JSON Schema 2020-12, the keywords record.schema.json uses and no others
# ---------------------------------------------------------------------------

IMPLEMENTED_KEYWORDS = ('$ref', '$defs', 'type', 'enum', 'const', 'pattern', 'minLength', 'maxLength',
                        'minimum', 'properties', 'required', 'additionalProperties', 'items', 'minItems',
                        'maxItems', 'uniqueItems', 'contains', 'not', 'if', 'then', 'else', 'allOf', 'anyOf',
                        'oneOf')
# Keywords that describe and never validate.
ANNOTATION_KEYWORDS = ('$schema', '$id', '$comment', 'title', 'description', 'x-opentelemetry')
DRAFT = 'https://json-schema.org/draft/2020-12/schema'
SUBSCHEMA_MAPS = ('properties', '$defs')
SUBSCHEMA_LISTS = ('allOf', 'anyOf', 'oneOf')
SUBSCHEMA_ONE = ('items', 'contains', 'not', 'if', 'then', 'else', 'additionalProperties')


def validate(instance, schema=None, ref=None):
    """Problems with `instance` against `schema` (or its part at `ref`); an empty list if none.

    Raises UnknownKeyword if the schema uses a keyword this validator does not implement.
    """
    schema = load_schema() if schema is None else schema
    _check_keywords(schema)
    if schema.get('$schema') not in (None, DRAFT):
        raise UnknownKeyword('the schema declares %s; this validator implements %s only'
                             % (schema.get('$schema'), DRAFT))
    start = _resolve(schema, ref) if ref else schema
    return _validate(instance, start, schema, '$')


def _check_keywords(schema):
    unknown = set()

    def walk(node):
        if not isinstance(node, dict):
            return
        for key, value in node.items():
            if key not in IMPLEMENTED_KEYWORDS and key not in ANNOTATION_KEYWORDS:
                unknown.add(key)
            if key in SUBSCHEMA_MAPS and isinstance(value, dict):
                for sub in value.values():
                    walk(sub)
            elif key in SUBSCHEMA_LISTS and isinstance(value, list):
                for sub in value:
                    walk(sub)
            elif key in SUBSCHEMA_ONE:
                walk(value)
    walk(schema)
    if unknown:
        raise UnknownKeyword('the schema uses %s, which this validator does not implement; it '
                             'refuses the schema rather than ignore them' % ', '.join(sorted(unknown)))


def _resolve(root, ref):
    if not ref.startswith('#'):
        raise UnknownKeyword('only references inside the schema are implemented: %s' % ref)
    node = root
    for part in [p for p in ref[1:].split('/') if p]:
        part = part.replace('~1', '/').replace('~0', '~')
        node = node[part]
    return node


def _is_type(value, kind):
    if isinstance(kind, list):
        return any(_is_type(value, k) for k in kind)
    if kind == 'object':
        return isinstance(value, dict)
    if kind == 'array':
        return isinstance(value, list)
    if kind == 'string':
        return isinstance(value, str)
    if kind == 'integer':
        return isinstance(value, int) and not isinstance(value, bool) or (
            isinstance(value, float) and value.is_integer())
    if kind == 'number':
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == 'boolean':
        return isinstance(value, bool)
    if kind == 'null':
        return value is None
    raise UnknownKeyword('type %r is not a JSON Schema type' % kind)


def _same(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    return type(a) is type(b) and a == b


def _show(schema_value):
    return json.dumps(schema_value, ensure_ascii=False)[:120]


_PATTERNS = {}


def _pattern(source):
    """`source` compiled so that `$` means what JSON Schema (ECMA-262) means by it: the end of the text.

    Python's `$` also matches just before a final newline, so a value ending in one would pass. Each `$` that is
    not escaped and not inside a character class becomes `\\Z`; every other character is left as it was.
    """
    if source not in _PATTERNS:
        out, in_class, first, n = [], False, 0, 0
        while n < len(source):
            char = source[n]
            if char == '\\':
                out.append(source[n:n + 2])
                n += 2
                continue
            if in_class:
                # Python reads a `]` first in a class, or first after `[^`, as a literal.
                if char == ']' and n != first:
                    in_class = False
            elif char == '[':
                in_class = True
                first = n + 2 if source[n + 1:n + 2] == '^' else n + 1
            elif char == '$':
                char = r'\Z'
            out.append(char)
            n += 1
        _PATTERNS[source] = re.compile(''.join(out))
    return _PATTERNS[source]


def _validate(value, schema, root, at):
    """Messages name where a value failed and what the schema wanted, never the value itself."""
    if schema is True or schema == {}:
        return []
    if schema is False:
        return ['at %s: nothing is allowed here' % at]
    problems = []
    if '$ref' in schema:
        problems += _validate(value, _resolve(root, schema['$ref']), root, at)
    if 'type' in schema and not _is_type(value, schema['type']):
        return problems + ['at %s: not of type %s' % (at, schema['type'])]
    if 'enum' in schema and not any(_same(value, option) for option in schema['enum']):
        problems.append('at %s: not one of %s' % (at, _show(schema['enum'])))
    if 'const' in schema and not _same(value, schema['const']):
        problems.append('at %s: not %s' % (at, _show(schema['const'])))
    if isinstance(value, str):
        if 'pattern' in schema and not _pattern(schema['pattern']).search(value):
            problems.append('at %s: does not match %s' % (at, schema['pattern']))
        if 'minLength' in schema and len(value) < schema['minLength']:
            problems.append('at %s: shorter than %d characters' % (at, schema['minLength']))
        if 'maxLength' in schema and len(value) > schema['maxLength']:
            problems.append('at %s: longer than %d characters' % (at, schema['maxLength']))
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if 'minimum' in schema and value < schema['minimum']:
            problems.append('at %s: less than %s' % (at, schema['minimum']))
    if isinstance(value, dict):
        for name in schema.get('required', []):
            if name not in value:
                problems.append('at %s: no %s (required)' % (at, name))
        properties = schema.get('properties', {})
        for name, sub in properties.items():
            if name in value:
                problems += _validate(value[name], sub, root, '%s.%s' % (at, name))
        if 'additionalProperties' in schema:
            extra = [name for name in value if name not in properties]
            if schema['additionalProperties'] is False:
                for name in extra:
                    problems.append('at %s: %s is not a field of this record' % (at, name))
            else:
                for name in extra:
                    problems += _validate(value[name], schema['additionalProperties'], root,
                                          '%s.%s' % (at, name))
    if isinstance(value, list):
        if 'minItems' in schema and len(value) < schema['minItems']:
            problems.append('at %s: fewer than %d items' % (at, schema['minItems']))
        if 'maxItems' in schema and len(value) > schema['maxItems']:
            problems.append('at %s: more than %d items' % (at, schema['maxItems']))
        if 'items' in schema:
            for n, item in enumerate(value):
                problems += _validate(item, schema['items'], root, '%s[%d]' % (at, n))
        if schema.get('uniqueItems'):
            for n, item in enumerate(value):
                if any(_same(item, other) for other in value[:n]):
                    problems.append('at %s[%d]: repeats an earlier item' % (at, n))
        if 'contains' in schema and not any(not _validate(item, schema['contains'], root, at)
                                            for item in value):
            problems.append('at %s: no item matches %s' % (at, _show(schema['contains'])))
    if 'not' in schema and not _validate(value, schema['not'], root, at):
        problems.append('at %s: matches %s, which is not allowed' % (at, _show(schema['not'])))
    if 'if' in schema:
        if not _validate(value, schema['if'], root, at):
            if 'then' in schema:
                problems += _validate(value, schema['then'], root, at)
        elif 'else' in schema:
            problems += _validate(value, schema['else'], root, at)
    for sub in schema.get('allOf', []):
        problems += _validate(value, sub, root, at)
    if 'anyOf' in schema:
        found = [_validate(value, sub, root, at) for sub in schema['anyOf']]
        if all(found):
            problems.append('at %s: matches none of its %d allowed forms (%s)'
                            % (at, len(found), ' | '.join(f[0] for f in found)))
    if 'oneOf' in schema:
        found = [_validate(value, sub, root, at) for sub in schema['oneOf']]
        passing = sum(1 for f in found if not f)
        if passing != 1:
            problems.append('at %s: matches %d of its %d forms, where exactly one must match%s'
                            % (at, passing, len(found),
                               '' if passing else ' (%s)' % ' | '.join(min(found, key=len))))
    return problems


# ---------------------------------------------------------------------------
# The command
# ---------------------------------------------------------------------------

COMMANDS = {'dispatch': 'dispatch', 'return': 'return', 'witness': 'witness', 'label': 'label',
            'disposition': 'disposition', 'kept': 'kept', 'error': 'error'}


def main(argv=None):
    """Read one JSON object on standard input and write it. Prints nothing; exits 0 on every path."""
    argv = list(sys.argv[1:] if argv is None else argv)
    folder = None
    if '--ledger' in argv:
        at = argv.index('--ledger')
        folder = argv[at + 1] if at + 1 < len(argv) else None
        del argv[at:at + 2]
    kind = argv[0] if argv else None
    if kind not in COMMANDS:
        print('subagent-ledger: usage: ledger.py dispatch|return|witness|label|disposition|kept|error '
              '[--ledger <folder>]', file=sys.stderr)
        return 0
    try:
        payload = json.loads(read_stdin_text())
        if not isinstance(payload, dict):
            raise ValueError('the payload is not a JSON object')
    except ValueError as exc:
        error(ledger=folder, stage='payload', record=kind if kind != 'error' else 'unknown',
              reason='the payload on standard input could not be read: %s' % exc, payload_keys=[])
        return 0
    try:
        if kind == 'dispatch':
            dispatch(ledger=folder, **payload)
        elif kind == 'return':
            ret(ledger=folder, **payload)
        elif kind == 'witness':
            witness(ledger=folder, **payload)
        elif kind == 'label':
            label(ledger=folder, **payload)
        elif kind == 'disposition':
            disposition(ledger=folder, **payload)
        elif kind == 'kept':
            kept(ledger=folder, **payload)
        else:
            error(ledger=folder, **payload)
    except Exception as exc:  # a payload key colliding with an argument name, or worse
        error(ledger=folder, stage='payload', record=kind if kind != 'error' else 'unknown',
              reason='%s: %s' % (type(exc).__name__, exc), payload_keys=sorted(payload))
    return 0


if __name__ == '__main__':
    sys.exit(main())
