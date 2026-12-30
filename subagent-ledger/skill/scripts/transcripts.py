#!/usr/bin/env python3
"""Read a Claude Code transcript: the model that ran, its four counters, its folder and its tool calls.

A Claude Code transcript is a JSON Lines file. Each assistant row carries `message.model` and a
`message.usage` block, but a row is not an API message: one message is written across several rows
while it streams, each holding the counters as they stood at that moment (output 1, then 1, then
206). Summing every row over-counts and taking the first under-counts. So the rows are grouped by
`message.id` (or the row's `uuid` where a row has no message id), each counter's maximum is kept
for the group, and the groups are summed.

The rules, in order:

  * a row counts when its `message.usage` holds at least one of `input_tokens`,
    `cache_creation_input_tokens`, `cache_read_input_tokens` and `output_tokens`;
  * the group key is `message.id`, then `uuid`, then the row's position;
  * each counter's maximum within a group, then the sum over groups;
  * the models are the distinct `message.model` values of each group's first row, in order;
  * `input` is the transcript's own `input_tokens`, which already excludes the cache counters.

The last request is the last group in the file; a harness hook that reports one request's usage is
compared with it.

`cwd` is read from the first row that carries one, and every `tool_use` block's `name` and `input`
is kept, so `isolation()` can list what the run touched outside its folder.

A Codex rollout is read by the rules its own record keeps (the reader tells it by its first row,
`session_meta`). Each `token_count` event carries a cumulative `total_token_usage`, so the last clean
one is the run's total; summing them over-counts. Its `input_tokens` includes the cache, so `input`
is that less `cached_input_tokens` (the cache read) and less `cache_write_input_tokens` where the
rollout writes one; where it does not, the cache-write counter is unrecorded. A row whose total is
non-zero while every counter it breaks into is zero is passed over. The models are the distinct
`payload.model` values, the effort is `turn_context.effort`, the folder is `turn_context.cwd`, and
each `exec_command`'s text is kept for `isolation()`. A rollout that Codex continued in a second file
after compaction is not read short: its counters are unrecorded, saying so.

`delivered_handbacks(path, tools)` lists the messages of the hand-back calls the transcript shows delivered:
each hand-back `tool_use` whose `tool_result` stands later and is not an error. `handbacks(rows, tools)` lists every
hand-back call, with where it stands and what became of it, so that a caller can take one turn's. `delivered_text(row,
forms)` gives the text of a row that delivers a message to the subagent. `own_turn(...)` gives the rows of the turn a
message started: the one rule the capture, the reader's count check and a check at a stop find it by.

`question_calls(path, tool)` lists the answered calls of the harness's tool for putting a question to
the user (Claude Code's `AskUserQuestion`): each `tool_use` of that name whose `tool_result` stands
later in the transcript and is not an error, with the time of each row.

Use it as a module (`read(path)`, `isolation(reading)`, `lane_path(...)`, `question_calls(...)`) or as a
command:

    python3 transcripts.py <transcript.jsonl>

which prints the reading as JSON. It changes nothing.
"""

import glob
import json
import ntpath
import os
import posixpath
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import ledger  # noqa: E402

COUNTERS = (
    ('input', 'input_tokens'),
    ('cache_write', 'cache_creation_input_tokens'),
    ('cache_read', 'cache_read_input_tokens'),
    ('output', 'output_tokens'),
)
PATH_KEYS = ('file_path', 'path', 'notebook_path', 'filePath', 'dir_path')
COMMAND_KEYS = ('command',)
COMMAND_CUT = 200
CUT_NOTE = ('a command longer than 200 characters is cut to its first 200, with its full length in '
            'command_chars; its paths are listed whole, and the file named by read_from holds it in full')
ISOLATION_LIMIT = ('none known for tool inputs; a shell command is listed when it names an absolute '
                   'path outside the folder, and a path a command reaches by other means is not seen; ' + CUT_NOTE)
CODEX_LIMIT = ('each command is listed as the model wrote it, when it names an absolute path outside '
               'the folder; a read inside a script it ran is not seen; ' + CUT_NOTE)
CODEX_COUNTERS = ('input_tokens', 'cached_input_tokens', 'cache_write_input_tokens', 'output_tokens')
CODEX_NO_CACHE_WRITE = 'unrecorded (the rollout records no cache-write counter)'
CODEX_CONTINUED = 'unrecorded (the session continues in another rollout)'
CODEX_ENDS = ('task_complete', 'turn_aborted')


def config_folder():
    """The Claude Code configuration folder: $CLAUDE_CONFIG_DIR, or ~/.claude."""
    named = os.environ.get('CLAUDE_CONFIG_DIR')
    return Path(named).expanduser() if named else Path.home() / '.claude'


def lane_path(session, agent_id, folder=None):
    """The subagent's transcript, <config>/projects/*/<session>/subagents/agent-<id>.jsonl, or None."""
    if not session or not agent_id:
        return None
    root = Path(folder) if folder else config_folder()
    found = sorted(glob.glob(str(root / 'projects' / '*' / glob.escape(session) / 'subagents'
                                 / ('agent-%s.jsonl' % glob.escape(agent_id)))))
    return Path(found[0]) if found else None


def rows_of(path):
    """Every JSON object in the file, one per line; a line that does not parse is skipped."""
    out = []
    with open(path, encoding='utf-8', errors='ignore') as handle:
        for line in handle:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                out.append(row)
    return out


def _usage(row):
    message = row.get('message')
    usage = message.get('usage') if isinstance(message, dict) else None
    if not isinstance(usage, dict):
        return None
    if not any(native in usage for _, native in COUNTERS):
        return None
    return usage


def _group_key(row, position):
    message = row.get('message')
    key = message.get('id') if isinstance(message, dict) else None
    if isinstance(key, str):
        return key
    key = row.get('uuid')
    if isinstance(key, str):
        return key
    return 'row-%d' % position


def read(path, span=None, rows=None):
    """The reading of one transcript, as a dict. A file that cannot be read gives `error`.

    With `span`, (first row, last row) counted from 0, only those rows of a Claude Code transcript are read: one
    turn of a subagent that was resumed later in the same file. With `rows`, those rows are read in place of the
    file's, which is not opened."""
    reading = {'path': str(path), 'rows': 0, 'requests': 0, 'model': None, 'models': [],
               'tokens': None, 'last_request': None, 'cwd': None, 'tool_uses': [], 'error': None,
               'harness': 'claude-code'}
    try:
        rows = rows_of(path) if rows is None else rows
    except OSError as exc:
        reading['error'] = 'the transcript could not be read: %s' % exc
        return reading
    if span is not None and not is_codex(rows):
        rows = rows[span[0]:span[1] + 1]
        reading['span'] = list(span)
    reading['rows'] = len(rows)
    if is_codex(rows):
        return read_codex(path, rows, reading)
    groups, order = {}, []
    usage_rows = [row for row in rows if _usage(row) is not None]
    for position, row in enumerate(usage_rows):
        key = _group_key(row, position)
        if key not in groups:
            groups[key] = [row, dict((label, 0) for label, _ in COUNTERS)]
            order.append(key)
        usage = _usage(row)
        held = groups[key][1]
        for label, native in COUNTERS:
            value = usage.get(native)
            if isinstance(value, int) and not isinstance(value, bool):
                held[label] = max(held[label], value)
    for row in rows:
        if reading['cwd'] is None and isinstance(row.get('cwd'), str):
            reading['cwd'] = row['cwd']
        message = row.get('message')
        content = message.get('content') if isinstance(message, dict) else None
        if isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get('type') == 'tool_use':
                    reading['tool_uses'].append({'name': part.get('name'), 'input': part.get('input')})
    if not order:
        reading['error'] = 'no row of the transcript carries usage'
        return reading
    for key in order:
        message = groups[key][0].get('message') or {}
        model = message.get('model')
        if isinstance(model, str) and model not in reading['models']:
            reading['models'].append(model)
    reading['model'] = ', '.join(reading['models']) or None
    reading['requests'] = len(order)
    reading['tokens'] = dict((label, sum(groups[key][1][label] for key in order))
                             for label, _ in COUNTERS)
    reading['last_request'] = dict(groups[order[-1]][1])
    return reading


# ---------------------------------------------------------------------------
# Codex rollouts
# ---------------------------------------------------------------------------

def is_codex(rows):
    """A Codex rollout opens with a `session_meta` row."""
    return bool(rows) and rows[0].get('type') == 'session_meta'


def _payload(row):
    payload = row.get('payload')
    return payload if isinstance(payload, dict) else {}


def _count(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _clean_usages(rows):
    """Each counter row's cumulative usage, less the rows whose counters are all zero under a total."""
    found = []
    for row in rows:
        payload = _payload(row)
        if row.get('type') != 'event_msg' or payload.get('type') != 'token_count':
            continue
        info = payload.get('info')
        usage = info.get('total_token_usage') if isinstance(info, dict) else None
        if not isinstance(usage, dict) or not any(key in usage for key in CODEX_COUNTERS):
            continue
        parts = [usage.get(key) for key in CODEX_COUNTERS if key in usage]
        if _count(usage.get('total_tokens')) and usage['total_tokens'] > 0 and all(
                _count(value) and value == 0 for value in parts):
            continue
        found.append(usage)
    return found


def codex_usage(usages):
    """The run's total: the last cumulative value. Never a sum of them, which over-counts."""
    return usages[-1]


def codex_turn(rows, turn=None):
    """(the row that starts the stop's turn, the row after its end), counted from 0, in a rollout's rows.

    The turn is the one whose `task_started` row carries `turn`, the stop's `turn_id`, up to the next
    `task_started`; where no row carries it, or none is given, the rollout's last turn. With no `task_started`
    row the start is -1."""
    starts = [position for position, row in enumerate(rows)
              if row.get('type') == 'event_msg' and _payload(row).get('type') == 'task_started']
    started, ends = (starts[-1] if starts else -1), len(rows)
    own = [position for position in starts if turn and _payload(rows[position]).get('turn_id') == turn]
    if own:
        started = own[0]
        ends = next((position for position in starts if position > started), len(rows))
    return started, ends


def codex_answer_text(row):
    """The answer text a rollout row holds, or None. Codex 0.142.5 writes the answer as an `agent_message` event;
    0.162.x as an `item_completed` event whose item is an AgentMessage, and as a `message` response item whose
    phase is `final_answer`."""
    payload = _payload(row)
    kind = payload.get('type')
    if row.get('type') == 'event_msg' and kind == 'agent_message' and isinstance(payload.get('message'), str):
        return payload['message']
    parts = None
    if row.get('type') == 'event_msg' and kind == 'item_completed':
        item = payload.get('item') if isinstance(payload.get('item'), dict) else {}
        if item.get('type') == 'AgentMessage':
            parts = item.get('content')
    elif row.get('type') == 'response_item' and kind == 'message' and payload.get('phase') == 'final_answer':
        parts = payload.get('content')
    if not isinstance(parts, list):
        return None
    texts = [part.get('text') for part in parts if isinstance(part, dict) and isinstance(part.get('text'), str)]
    return '\n'.join(texts) if texts else None


def codex_complete(path, answer=None, turn=None, rows=None):
    """True when the rollout already holds the stop's turn's answer and the counter row after it, or the turn's end.

    It reads once and never waits. Codex writes `task_complete` only after its SubagentStop hook has returned, so
    the capture reads what the rollout holds when the hook runs: the turn is complete when it holds `answer` in
    any answer form codex_answer_text() reads, followed by a `token_count`, or when it has ended (`task_complete`
    or `turn_aborted`). With no answer to look for, a `token_count` after the last answer will do. The turn is
    codex_turn()'s. `rows`, where given, are the rollout's rows already read, and `path` is not read again.
    """
    if rows is None:
        try:
            rows = rows_of(path)
        except OSError:
            return False
    started, ends = codex_turn(rows, turn)
    wanted = (answer or '').strip()
    said = -1
    for position in range(started + 1, ends):
        row = rows[position]
        kind = _payload(row).get('type')
        if row.get('type') == 'event_msg' and kind in CODEX_ENDS:
            return True
        text = codex_answer_text(row)
        if text is not None and (not wanted or wanted in text):
            said = position
        if row.get('type') == 'event_msg' and kind == 'token_count' and said >= 0 and position > said:
            return True
    return False


def codex_continues(path, rows):
    """True when Codex continued this session in another rollout after compaction."""
    own = _payload(rows[0]).get('id') if rows else None
    path = Path(path)
    if not isinstance(own, str) or not own:
        return False
    if '_' in path.name:
        return True
    store = next((parent for parent in path.parents if parent.name == 'sessions'), None)
    if store is None:
        return False
    return bool(glob.glob(str(store / '*' / '*' / '*' / ('rollout-*-%s_*.jsonl' % glob.escape(own)))))


def read_codex(path, rows, reading):
    reading['harness'] = 'codex'
    reading['isolation_limit'] = CODEX_LIMIT
    reading['complete'] = any(_payload(row).get('type') in CODEX_ENDS for row in rows
                              if row.get('type') == 'event_msg')
    for row in rows:
        payload = _payload(row)
        model = payload.get('model')
        if isinstance(model, str) and model and model not in reading['models']:
            reading['models'].append(model)
        if row.get('type') == 'turn_context':
            if isinstance(payload.get('cwd'), str) and reading['cwd'] is None:
                reading['cwd'] = payload['cwd']
            if isinstance(payload.get('effort'), str) and payload['effort']:
                reading['effort'] = payload['effort']
        if row.get('type') == 'response_item' and payload.get('type') == 'function_call':
            given = payload.get('arguments')
            try:
                given = json.loads(given) if isinstance(given, str) else given
            except ValueError:
                given = {'command': given}
            if not isinstance(given, dict):
                continue
            command = given.get('cmd', given.get('command'))
            if isinstance(command, list):
                command = ' '.join(str(word) for word in command)
            kept = {}
            if isinstance(command, str):
                kept['command'] = command
            if isinstance(given.get('workdir'), str):
                kept['workdir'] = given['workdir']
            reading['tool_uses'].append({'name': payload.get('name'), 'input': kept})
    if reading['cwd'] is None and isinstance(_payload(rows[0]).get('cwd'), str):
        reading['cwd'] = _payload(rows[0])['cwd']
    reading['model'] = ', '.join(reading['models']) or None
    if codex_continues(path, rows):
        reading['tokens'] = CODEX_CONTINUED
        return reading
    usages = _clean_usages(rows)
    if not usages:
        reading['error'] = 'no row of the rollout carries a clean counter'
        return reading
    reading['requests'] = len(usages)
    reading['tokens'] = codex_tokens(codex_usage(usages))
    return reading


def codex_tokens(usage):
    """The four counters from one Codex usage object, its input less the cached part."""
    cache_read = usage.get('cached_input_tokens', 0)
    cache_write = usage.get('cache_write_input_tokens')
    fresh = usage.get('input_tokens', 0) - cache_read - (cache_write if _count(cache_write) else 0)
    return {'input': fresh, 'cache_write': cache_write if _count(cache_write) else CODEX_NO_CACHE_WRITE,
            'cache_read': cache_read, 'output': usage.get('output_tokens', 0)}


def codex_turn_usage(rows, turn=None):
    """The stop's turn's own usage: the cumulative counters at the turn's last counter row, less those at the last
    counter row before the turn began. None where the turn holds no counter row."""
    started, ends = codex_turn(rows, turn)
    at_end = _clean_usages(rows[:ends])
    before = _clean_usages(rows[:started]) if started > 0 else []
    if len(at_end) <= len(before):
        return None
    last, first = at_end[-1], (before[-1] if before else {})
    out = {}
    for key, value in last.items():
        if _count(value):
            earlier = first.get(key, 0)
            out[key] = value - (earlier if _count(earlier) else 0)
    return out


# A Windows working folder: a drive letter, or a network path written with backslashes. A folder written any other
# way is a macOS or Linux folder, and its paths are judged by the POSIX rules.
WINDOWS_FOLDER = re.compile(r'^(?:[A-Za-z]:(?:[\\/]|$)|\\\\)')


def _windows(folder):
    return bool(WINDOWS_FOLDER.match(folder))


def _inside(path, folder):
    if _windows(folder):
        # Windows paths take either slash and ignore case: normcase makes both backslashes and lower case.
        path = ntpath.normcase(ntpath.normpath(path))
        folder = ntpath.normcase(ntpath.normpath(folder))
        return path == folder or path.startswith(folder.rstrip('\\') + '\\')
    path = posixpath.normpath(path)
    folder = posixpath.normpath(folder)
    return path == folder or path.startswith(folder.rstrip('/') + '/')


def _absolute(value, folder):
    if value.startswith('~'):
        value = os.path.expanduser(value)
    if _windows(folder):
        # ntpath.join keeps a path with its own drive or server, and puts a path from the root on the folder's drive.
        return ntpath.join(folder, value)
    if value.startswith('/'):
        return value
    return posixpath.join(folder, value)


ABSOLUTE = re.compile(r'''(?:^|[\s'"=:(])((?:~|/)[^\s'";|&<>()]*)''')


def _shown(paths, command, whole):
    """The paths a command names, each as the record shows it: `whole` is the command as a Marked text. A path the
    marked command no longer holds is part of a credential, and is withheld."""
    if whole.text == command:
        return paths
    left = set(ABSOLUTE.findall(whole.text))
    marked = [path if path in left else whole.search(path) for path in paths]
    return [whole.kept(path) if path in left else ledger.searched(ledger.WITHHELD, 1) for path in marked]


def isolation(reading):
    """What the run touched outside its folder, read from its own transcript.

    A listed command is cut to its first COMMAND_CUT characters; where it was cut, `command_chars` gives its full
    length. `paths` lists every outside path the whole command names, wherever it stands in it. A path that is part
    of a credential, such as an address's user and password, is withheld: the path alone no longer shows what it is."""
    folder = reading.get('cwd')
    if not folder:
        return 'unrecorded (the transcript records no working folder)'
    outside = []
    for use in reading.get('tool_uses') or []:
        given = use.get('input')
        if not isinstance(given, dict):
            continue
        for key in PATH_KEYS:
            value = given.get(key)
            if isinstance(value, str) and value and not _inside(_absolute(value, folder), folder):
                outside.append({'tool': use.get('name'), key: value})
        workdir = given.get('workdir')
        if isinstance(workdir, str) and workdir and not _inside(_absolute(workdir, folder), folder):
            outside.append({'tool': use.get('name'), 'workdir': workdir})
        for key in COMMAND_KEYS:
            value = given.get(key)
            if not isinstance(value, str):
                continue
            named = [found for found in ABSOLUTE.findall(value)
                     if not _inside(_absolute(found, folder), folder)]
            if named:
                whole = ledger.Marked(value)
                entry = {'tool': use.get('name'), key: whole.kept(whole.text[:COMMAND_CUT]),
                         'paths': _shown(named, value, whole)}
                if max(len(value), len(whole.text)) > COMMAND_CUT:  # a mark can be longer than what it replaced
                    entry['command_chars'] = len(value)
                outside.append(entry)
    return {'folder': folder, 'outside': outside, 'read_from': reading.get('path'),
            'limit': reading.get('isolation_limit') or ISOLATION_LIMIT}


def question_calls(path, tool):
    """[{id, asked_at, answered_at}] for each answered call of `tool` in the transcript, in order.

    A call counts when its `tool_result` is in the file and is not marked `is_error`. Raises OSError
    when the file cannot be read.
    """
    asked, answered = {}, {}
    for row in rows_of(path):
        message = row.get('message') if isinstance(row.get('message'), dict) else {}
        content = message.get('content')
        if not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get('type') == 'tool_use' and block.get('name') == tool and isinstance(block.get('id'), str):
                asked.setdefault(block['id'], row.get('timestamp'))
            elif (block.get('type') == 'tool_result' and block.get('tool_use_id') in asked
                  and not block.get('is_error')):
                answered.setdefault(block['tool_use_id'], row.get('timestamp'))
    return [{'id': call_id, 'asked_at': at, 'answered_at': answered[call_id]}
            for call_id, at in asked.items() if call_id in answered]


def delivery_forms(entry):
    """[(the values a row must hold, by dotted key; the dotted key of its text)] for the row forms in which a
    harness's transcript shows a message delivered to a subagent, from its entry in subagent-tools.json
    (`delivery`)."""
    out = []
    for item in entry.get('delivery') or []:
        if isinstance(item, dict) and isinstance(item.get('match'), dict) and isinstance(item.get('text_at'), str):
            out.append((item['match'], item['text_at']))
    return out


def value_at(row, dotted):
    """The value at a dotted key of a transcript row, or None."""
    value = row
    for key in dotted.split('.'):
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


def delivered_text(row, forms):
    """The text a row holds as a delivered message, where it is of one of `forms`, else None. The text is a
    string, or a list of parts whose `text` parts are joined."""
    for match, text_at in forms:
        if all(value_at(row, key) == wanted for key, wanted in match.items()):
            content = value_at(row, text_at)
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                return '\n'.join(part.get('text', '') for part in content
                                 if isinstance(part, dict) and part.get('type') == 'text'
                                 and isinstance(part.get('text'), str))
    return None


def handbacks(rows, tools):
    """Every call in `rows` to a tool in `tools` ({name: the input key holding the message}), in order: {'message',
    'row' (its position, counted from 0), 'at' (its row's timestamp), 'result'}, where `result` is `delivered`,
    `refused` (each result it has is an error) or None (it has none yet). Each call id counts once."""
    calls, order, delivered, refused = {}, [], set(), set()
    for position, row in enumerate(rows):
        content = (row.get('message') or {}).get('content') if isinstance(row.get('message'), dict) else None
        for part in content if isinstance(content, list) else []:
            if not isinstance(part, dict):
                continue
            if part.get('type') == 'tool_use' and part.get('name') in tools and part.get('id') not in calls:
                given = part.get('input') if isinstance(part.get('input'), dict) else {}
                value = given.get(tools[part['name']])
                calls[part.get('id')] = {
                    'message': value if isinstance(value, str) else json.dumps(value, ensure_ascii=False),
                    'row': position, 'at': row.get('timestamp')}
                order.append(part.get('id'))
            elif part.get('type') == 'tool_result':
                (refused if part.get('is_error') is True else delivered).add(part.get('tool_use_id'))
    return [dict(calls[call], result='delivered' if call in delivered else 'refused' if call in refused else None)
            for call in order]


def timed_before(row, moment):
    """Whether a transcript row's timestamp is before `moment`; False where either gives no time to compare."""
    at, moment = ledger.parse_time(row.get('timestamp')), ledger.parse_time(moment)
    return bool(at and moment and at.tzinfo and moment.tzinfo and at < moment)


def delivery_row(rows, message, sent, forms):
    """The row that delivers `message`, counted from 0: the first row of one of `forms` whose text holds it and that is
    not timed before it was sent. None where there is none, or the message holds no text."""
    wanted = message.strip() if isinstance(message, str) else ''
    if not wanted:
        return None
    for position, row in enumerate(rows):
        if wanted in (delivered_text(row, forms) or '') and not timed_before(row, sent):
            return position
    return None


def turn_begun(rows, position, tools=None):
    """The first row of the turn that row `position` falls in: the row after the last request before it that
    ended a turn, or 0. A request ends a turn when it stopped for a reason other than tool_use, or when it calls
    one of `tools`, the harness's hand-back tools, and the call was not refused: a subagent that hands its answer back
    by a tool call ends its turn with that call, and its requests may carry no stop reason at all."""
    handed = set(call['row'] for call in handbacks(rows, tools or {}) if call['result'] != 'refused')
    groups, order = {}, []
    for at, row in enumerate(rows[:position]):
        if _usage(row) is None:
            continue
        key = _group_key(row, at)
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(at)
    begun = 0
    for key in order:
        reasons = [(rows[at].get('message') or {}).get('stop_reason') for at in groups[key]]
        stopped = [reason for reason in reasons if reason is not None]
        if (stopped and 'tool_use' not in stopped) or handed.intersection(groups[key]):
            begun = groups[key][-1] + 1
    return begun


def own_turn(rows, message, others, forms, tools):
    """(the row that delivers a message, the row after its turn's last) or None where no row delivers it.

    `message` is (its text, when it was sent), and `others` the same for each message sent to the subagent. The turn
    ends where another message is delivered after the subagent stopped or handed back in it, or else with the
    transcript. One delivered while the subagent still runs joins the turn, and one report answers both. A row that
    delivers no message sent, such as a finished command's, ends no turn."""
    start = delivery_row(rows, message[0], message[1], forms)
    if start is None:
        return None
    later = [delivery_row(rows, text, sent, forms) for text, sent in others]
    return start, min((row for row in later if row is not None and row > start
                       and turn_begun(rows, row, tools) > start), default=len(rows))


def delivered_handbacks(path, tools, rows=None):
    """The messages of the hand-back calls the transcript shows delivered, in order: each `tool_use` of a tool in
    `tools` ({name: the input key holding the message}) whose `tool_result` stands later and is not an error. A
    refused hand-back's result is an error, and a hand-back with no result yet was not delivered. Each call id counts
    once."""
    rows = rows_of(path) if rows is None else rows
    return [call['message'] for call in handbacks(rows, tools) if call['result'] == 'delivered']


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 1:
        print('usage: transcripts.py <transcript.jsonl>', file=sys.stderr)
        return 1
    reading = read(argv[0])
    reading['isolation'] = isolation(reading)
    reading.pop('tool_uses', None)
    print(json.dumps(reading, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
