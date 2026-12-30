#!/usr/bin/env python3
"""Claude Code's capture: on each hook event, it writes a failure row for every tool call the harness reports failed.

Every row goes through the one writer, `write_failure.py`.

    python3 capture_claude_code.py SessionStart|PostToolUseFailure|PostToolUse|SubagentStop
        [--ledger <folder>] [--subagent-ledger <folder>] [--config <file>] [--owners <file>] [--scope <file>]

with the hook's payload on standard input. It prints nothing on standard output and exits 0 on every path, so it
never blocks or changes a call. On `SessionStart` it makes steps 1 and 2 only, reading no transcript and no ledger,
so the seen line stands before any call and a refusal before the session's first post event is read at a later one.
On each other event, in this order:

1. **The checks before it starts.** The owner table must pass the writer's check, and the scope (`hook-scope.json`
   beside this script, or `--scope`) must name every harness the table names and no other, each partial harness
   naming at least one class its hooks cannot see. A table or scope that fails writes one `error` line naming what
   failed, and the capture writes nothing else: no first-run mark and no row.
2. **The first-run mark.** On the capture's first event in a session, one `seen` line in `failure-capture.jsonl`,
   `{"line": "seen", "at", "session", "harness"}`, written under the ledger folder's lock, so two first events at
   once leave one line.
3. **A post event marks its call reported:** an empty file `.reported/<session>/<tool_use_id>` in the ledger folder,
   so a later event can tell a call no post event reported (step 5).
4. **The hook row**, on `PostToolUseFailure` only: one `source: hook`, `kind: mechanical` row with the event's
   `tool_use_id`, its `error` as the claim, and `actor` the payload's `agent_id`, or `parent` where it has none (a
   parent's tool events carry no `agent_id`). Its class: `shell_exit_nonzero` for the shell tool, `outside_call_failed`
   for a search, fetch or MCP tool, `tool_failed` for any other. No row for an excluded tool (`hook-scope.json`: the
   dispatch and stop tools subagent-ledger records), for a shell command subagent-ledger records as a model call (read
   by its own `commands.reading()`, or a call script it lists that writes its own records, `call.py`), or for the
   skill's own labeller and transcript-pass commands.
5. **Refusals before a call ran**, read from the transcript (`transcript_path`, and the subagent's own where the
   event carries `agent_id`): each `is_error` tool result joined by its `tool_use_id` to a call earlier in the same
   file, which no post event reported and no row already carries, gives one `source: hook` row of class
   `refused_before_run`, its claim the result's text, its time the result's. Only a result timestamped at or after
   the session's `seen` line is read: before the capture's first event no post event could mark a call reported, so
   an earlier failure would read as a refusal. A result with no readable time is not read.
6. **The ledger read**: each `failed` return in subagent-ledger's ledger for the session, of a class the owner table
   gives the ledger on this harness in install state `ledger_hooks_present`, gives one `source: ledger` row with the
   return's `call_id`, whether or not subagent-ledger's hooks have been seen this session. It never carries reason
   class `stopped_by_caller`, a call whose dispatch names the persona `agent-ethics-screen` (in its `persona-name`,
   or the brief it copied), or a request of the skill's own (`hook-scope.json`, `own_calls`).
   Routes `subagent` and `peer-session` are `subagent_failed`; `cli` and `script`, `model_call_failed`; no other route
   is carried (a search, fetch or MCP call is the hook's, by the harness's own report).

A row already in the session's file holding the same id, in either id field, is not offered again; two events at once
are kept to one row by the writer's own duplicate check. Every refusal and failed write leaves the writer's `error`
line; a failure of the capture itself writes one too, stage `write` (stage `malformed` for a payload that is not
JSON), falling back to standard error.

The failure ledger's folder and the config are found as `rows.py` finds them; subagent-ledger's folder as the writer
finds it (`--subagent-ledger`, then the config's `subagent_ledger_folder`, then that skill's own rule).
"""

import contextlib
import datetime
import io
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import rows  # noqa: E402
import schemas  # noqa: E402
import write_failure  # noqa: E402

HARNESS = 'claude-code'
SCOPE_FILE = HERE / 'hook-scope.json'
REPORTED = '.reported'
POST_EVENTS = ('PostToolUse', 'PostToolUseFailure')
START_EVENT = 'SessionStart'
FAILURE_EVENT = 'PostToolUseFailure'
INPUT_LIMIT = 1000
RECOVERY = 'unrecorded (a capture records the failure, not what followed it)'
CAUGHT_BY_HOOK = 'the agent-ethics capture, on %s'
CAUGHT_BY_TRANSCRIPT = 'the agent-ethics capture, from the transcript at %s'
CAUGHT_BY_LEDGER = "the agent-ethics ledger read, from subagent-ledger's return record"
UTC_TIME = re.compile(r'^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?Z$')
OWN_RECORDS_NOTE = 'script writes its own records: '


class Options(object):
    """What the command line named: the folders, the config, the owner table and the scope."""

    def __init__(self, ledger=None, subagent_ledger=None, config=None, owners=None, scope=None):
        self.ledger, self.subagent_ledger, self.config = ledger, subagent_ledger, config
        self.owners, self.scope = owners, scope


def parse(argv):
    """(event, Options) from the command line; unknown words are passed over, never fatal."""
    argv = list(argv)
    values = {}
    for name in ('ledger', 'subagent-ledger', 'config', 'owners', 'scope'):
        flag = '--' + name
        if flag in argv:
            at = argv.index(flag)
            values[name.replace('-', '_')] = argv[at + 1] if at + 1 < len(argv) else None
            del argv[at:at + 2]
    return (argv[0] if argv else None), Options(**values)


def now():
    return write_failure.now()


def held_of(session, harness, call_id=None):
    return {'session': session or 'unrecorded (the payload gave no session)', 'harness': harness,
            'id': call_id or 'none'}


class Capture(object):
    """One event's work for one harness: the folders, the ledger module, the owner table and the scope."""

    def __init__(self, harness, options):
        self.harness, self.options = harness, options
        self.module = write_failure.load_subagent_ledger()
        self.folder = rows.ledger_folder(options.ledger, options.config, make=True)
        self.table = None
        self.scope = None
        self.entry = None

    # -- the error line ------------------------------------------------------------------------------------------

    def error(self, stage, reason, session=None, call_id=None, keys=()):
        write_failure.error_line(self.folder, stage, reason, held_of(session, self.harness, call_id), list(keys),
                                 self.module)

    # -- step 1: the owner table and the scope ---------------------------------------------------------------------

    def ready(self, session):
        """True when the owner table and the scope pass; otherwise one error line, and False."""
        table, problem, code = write_failure.owner_table(self.options.owners)
        if problem:
            self.error('malformed' if code == 1 else 'write', 'the capture did not start: %s' % problem, session)
            return False
        problem = self.load_scope(table)
        if problem:
            self.error('malformed', 'the capture did not start: %s' % problem, session)
            return False
        self.table = table
        return True

    def load_scope(self, table):
        path = Path(self.options.scope) if self.options.scope else SCOPE_FILE
        try:
            scope = schemas.read_json(path.read_text(encoding='utf-8'))
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            return 'the scope %s could not be read: %s' % (path, exc.__class__.__name__)
        harnesses = scope.get('harnesses') if isinstance(scope, dict) else None
        if not isinstance(harnesses, dict):
            return 'the scope %s names no harnesses' % path
        named = sorted(set(h for h, _, _ in table))
        if sorted(harnesses) != named:
            return 'the scope %s names the harnesses %s, and the owner table %s' % (
                path, ', '.join(sorted(harnesses)) or 'none', ', '.join(named))
        classes = write_failure._classes()
        for name, entry in sorted(harnesses.items()):
            unseen = entry.get('unseen_classes') if isinstance(entry, dict) else None
            if not isinstance(unseen, list) or any(c not in classes for c in unseen):
                return 'the scope %s gives harness %s an unseen_classes that is not a list of classes' % (path, name)
            if entry.get('support') not in ('full', 'partial'):
                return 'the scope %s gives harness %s a support other than full or partial' % (path, name)
            if entry['support'] == 'partial' and not unseen:
                return 'the scope %s states harness %s as partial and names no unseen class' % (path, name)
        if self.harness not in harnesses:
            return 'the scope %s names no entry for harness %s' % (path, self.harness)
        self.scope, self.entry = scope, harnesses[self.harness]
        return None

    # -- step 2: the first-run mark ------------------------------------------------------------------------------

    def mark_seen(self, session):
        """Write the session's seen line unless one is there, under the folder's lock."""
        line = {'line': 'seen', 'at': now(), 'session': session, 'harness': self.harness}
        line = write_failure.scrubbed(line, self.module)
        self.folder.mkdir(parents=True, exist_ok=True)
        with open(self.folder / write_failure.LOCK_FILE, 'a+b') as lock:
            with self.module._lock(lock):
                if write_failure.hook_seen({'session': session, 'harness': self.harness}, self.folder):
                    return False
                problems = schemas.validate(line, write_failure._capture_schema())
                if problems:
                    raise ValueError('the seen line does not match the capture log schema: %s' % '; '.join(problems))
                with open(self.folder / rows.CAPTURE_LOG, 'ab') as handle:
                    handle.write((json.dumps(line, ensure_ascii=False) + '\n').encode('utf-8'))
                    handle.flush()
        return True

    # -- step 3: calls a post event reported ---------------------------------------------------------------------

    def reported_folder(self, session):
        return self.folder / REPORTED / rows.file_name(session)[:-len('.jsonl')]

    def mark_reported(self, session, call_id):
        if not call_id:
            return
        target = self.reported_folder(session)
        target.mkdir(parents=True, exist_ok=True)
        (target / self.module.pending_name(call_id)).touch()

    def seen_at(self, session):
        """The time of the session's earliest seen line for this harness, as a datetime, or None."""
        path = self.folder / rows.CAPTURE_LOG
        try:
            found = write_failure._parsed(path.read_bytes())
        except OSError:
            return None
        times = [utc(line.get('at')) for line in found if line.get('line') == 'seen' and
                 rows.same_session(line.get('session'), session) and line.get('harness') == self.harness]
        times = [t for t in times if t is not None]
        return min(times) if times else None

    def was_reported(self, session, call_id):
        return (self.reported_folder(session) / self.module.pending_name(call_id)).exists()

    # -- what is already carried ---------------------------------------------------------------------------------

    def carried(self, session):
        """Every id a mechanical row of the session already holds, in either id field."""
        ids = set()
        for path in rows.session_files(self.folder, session):
            try:
                found = write_failure._parsed(path.read_bytes())
            except OSError:
                continue
            for row in found:
                if row.get('kind') == 'mechanical':
                    ids.update(row.get(f) for f in write_failure.ID_FIELDS if isinstance(row.get(f), str))
        return ids

    # -- writing a row -------------------------------------------------------------------------------------------

    def offer(self, row):
        """Write one row through the writer; its refusals leave the writer's own error line."""
        return write_failure.write(row, ledger=str(self.folder), owners=self.options.owners,
                                   config=self.options.config, subagent_ledger=self.options.subagent_ledger)

    def row(self, session, actor, cls, attempted, claim, caught_by, source='hook', at=None, **ids):
        row = {'session': session, 'harness': self.harness, 'actor': actor, 'kind': 'mechanical', 'class': cls,
               'attempted': attempted, 'claim': claim, 'recovery': RECOVERY, 'caught_by': caught_by,
               'source': source}
        if isinstance(at, str) and UTC_TIME.match(at):
            row['at'] = at
        for name, value in ids.items():
            if isinstance(value, str) and value:
                row[name] = value
        return row

    # -- the scope's readings ------------------------------------------------------------------------------------

    def excluded_tool(self, tool):
        return tool in (self.entry.get('excluded_tools') or [])

    def shell_tool(self, tool):
        return tool in (self.entry.get('shell_tools') or [])

    def outside_tool(self, tool, server=None):
        outside = self.entry.get('outside_tools') or {}
        if tool in (outside.get('search') or []) + (outside.get('fetch') or []):
            return True
        prefix = outside.get('mcp_prefix')
        if isinstance(prefix, str) and prefix and isinstance(tool, str) and tool.startswith(prefix):
            return True
        return bool(server)

    def refusal_wording(self, text):
        return isinstance(text, str) and any(text.startswith(w) for w in self.entry.get('refusal_wordings') or [])

    def class_of_failed_call(self, tool, server=None):
        if self.shell_tool(tool):
            return 'shell_exit_nonzero'
        if self.outside_tool(tool, server):
            return 'outside_call_failed'
        return 'tool_failed'

    def excluded_command(self, command, cwd):
        """True for a shell command subagent-ledger records as a model call, or one running the skill's own labeller
        or transcript pass."""
        if not isinstance(command, str) or not command.strip():
            return False
        import commands
        ledger_dir = os.path.dirname(os.path.realpath(commands.__file__))
        patterns = json.loads(Path(ledger_dir, 'cli-patterns.json').read_text(encoding='utf-8'))
        found = commands.reading(command, patterns, cwd if isinstance(cwd, str) and cwd else None)
        if found.sites:
            return True
        scripts = (self.scope.get('model_call_commands') or {}).get('call_scripts') or []
        for note in found.notes:
            if note.startswith(OWN_RECORDS_NOTE):
                path = os.path.realpath(note[len(OWN_RECORDS_NOTE):])
                if os.path.dirname(path) == ledger_dir and os.path.basename(path) in scripts:
                    return True
        return self.own_command(command, cwd, commands)

    def own_command(self, command, cwd, commands):
        own = self.scope.get('own_commands') or []
        here = cwd if isinstance(cwd, str) and cwd else None
        for part in commands.parts(command):
            words = part.words
            if not words:
                continue
            if words[0] == 'cd':
                target = os.path.expanduser(words[1]) if len(words) > 1 else os.path.expanduser('~')
                here = target if os.path.isabs(target) else (os.path.join(here, target) if here else None)
                continue
            words, _ = commands.unwrap(words, [])
            if not words:
                continue
            path, _ = commands.script_of([commands.expand(w, part.assigned, os.environ) for w in words])
            if not path:
                continue
            path = os.path.expanduser(path)
            full = path if os.path.isabs(path) else (os.path.join(here, path) if here else None)
            if full and os.path.basename(full) in own and \
                    os.path.dirname(os.path.realpath(full)) == str(HERE):
                return True
        return False

    # -- step 6: the ledger read ---------------------------------------------------------------------------------

    def ledger_read(self, sessions, session_for_rows, actor_default='parent'):
        """Carry each failed return of a ledger-owned class, for each session named, once."""
        calls = write_failure.subagent_ledger_folder(self.options.subagent_ledger, self.options.config, self.module)
        read = self.scope.get('ledger_read') or {}
        owned = set(c for (h, s, c), w in self.table.items()
                    if h == self.harness and s == write_failure.PRESENT and w == 'ledger')
        for session in sessions if owned else ():
            if not session:
                continue
            dispatches, returns = {}, []
            for path in rows.session_files(calls, session, named=lambda s: s):
                try:
                    records = write_failure._parsed(self.module.read_text(path, errors='replace').encode('utf-8'))
                except (OSError, ValueError):
                    continue
                for record in records:
                    if not rows.same_session(record.get('session'), session):
                        continue
                    if record.get('record') == 'dispatch' and isinstance(record.get('call_id'), str):
                        dispatches.setdefault(record['call_id'], record)
                    elif record.get('record') == 'return' and record.get('outcome') == read.get('outcome', 'failed'):
                        returns.append(record)
            done = self.carried(session_for_rows)
            for back in returns:
                call_id = back.get('call_id')
                if not isinstance(call_id, str) or not call_id or call_id in done:
                    continue
                sent = dispatches.get(call_id, {})
                cls = self.ledger_class(back, sent, read)
                if cls is None or cls not in owned or self.never_carried(back, sent, read, calls):
                    continue
                row = self.row(session_for_rows, self.ledger_actor(sent, actor_default), cls,
                               self.ledger_attempted(back, sent), self.ledger_claim(back), CAUGHT_BY_LEDGER,
                               source='ledger', at=back.get('returned_at'), call_id=call_id)
                self.offer(row)
                done.add(call_id)

    def ledger_class(self, back, sent, read):
        route = back.get('route') if isinstance(back.get('route'), str) else sent.get('route')
        routes = read.get('routes') or {}
        if isinstance(route, str) and route in routes:
            return routes[route]
        payload = sent.get('harness_payload') if isinstance(sent.get('harness_payload'), dict) else {}
        tool = payload.get('tool_name')
        if route is None or (isinstance(route, str) and route.startswith('unrecorded (')):
            if tool in (self.entry.get('subagent_tools') or []):
                return 'subagent_failed'
            if self.shell_tool(tool) or payload.get('called_harness'):
                return 'model_call_failed'
        return None

    def never_carried(self, back, sent, read, calls):
        reason = back.get('outcome_reason')
        if isinstance(reason, dict) and reason.get('class') in (read.get('never_reason_classes') or []):
            return True
        persona = read.get('screen_persona')
        if persona and (sent.get('persona-name') == persona or self.brief_names(sent, persona, calls)):
            return True
        for own in read.get('own_calls') or []:
            route = back.get('route') if isinstance(back.get('route'), str) else sent.get('route')
            if own.get('route') and own['route'] != route:
                continue
            keys = own.get('harness_payload_keys') or []
            for record in (sent, back):
                payload = record.get('harness_payload') if isinstance(record.get('harness_payload'), dict) else {}
                if keys and all(k in payload for k in keys):
                    return True
        return False

    def brief_names(self, sent, persona, calls):
        """True when the brief copy the dispatch names opens with frontmatter holding a line whose value is the
        persona."""
        path = sent.get('brief_path')
        if not isinstance(path, str) or not path or path.startswith('unrecorded ('):
            return False
        full = Path(path) if os.path.isabs(path) else Path(calls) / path
        try:
            text = full.read_text(encoding='utf-8', errors='replace')[:20000]
        except OSError:
            return False
        if not text.startswith('---'):
            return False
        for line in text.splitlines()[1:]:
            if line.strip() == '---':
                break
            if ':' in line and line.split(':', 1)[1].strip().strip('\'"') == persona:
                return True
        return False

    @staticmethod
    def ledger_actor(sent, default):
        payload = sent.get('harness_payload') if isinstance(sent.get('harness_payload'), dict) else None
        if payload is None:
            return 'unrecorded (agent_id absent from the dispatch record)'
        agent = payload.get('agent_id')
        if isinstance(agent, str) and agent:
            return agent
        if payload.get('hook_event_name') or 'input' in payload:
            return default
        return 'unrecorded (agent_id absent from the dispatch record)'

    @staticmethod
    def ledger_attempted(back, sent):
        route = back.get('route') if isinstance(back.get('route'), str) else sent.get('route')
        payload = sent.get('harness_payload') if isinstance(sent.get('harness_payload'), dict) else {}
        given = payload.get('tool_input') if isinstance(payload.get('tool_input'), dict) else \
            payload.get('args') if isinstance(payload.get('args'), dict) else {}
        what = payload.get('tool_name') or payload.get('called_harness') or payload.get('endpoint')
        detail = given.get('description') or given.get('command') or payload.get('command')
        text = 'a %s call' % (route if isinstance(route, str) else 'unrecorded route')
        if isinstance(what, str) and what:
            text += ' (%s)' % what
        if isinstance(detail, str) and detail:
            text += ': %s' % cut(detail)
        return text

    @staticmethod
    def ledger_claim(back):
        reason = back.get('outcome_reason')
        if isinstance(reason, dict) and isinstance(reason.get('text'), str) and reason['text']:
            return reason['text']
        if isinstance(reason, (dict, list)):
            return json.dumps(reason, ensure_ascii=False)
        if isinstance(reason, str) and reason:
            return reason
        return 'unrecorded (outcome_reason absent from the return record)'


def utc(value):
    """An RFC 3339 UTC time ending `Z` as a datetime, or None."""
    if not isinstance(value, str) or not UTC_TIME.match(value):
        return None
    try:
        return datetime.datetime.strptime(value[:19], '%Y-%m-%dT%H:%M:%S').replace(
            microsecond=int((value[20:-1] + '000000')[:6]) if '.' in value else 0, tzinfo=datetime.timezone.utc)
    except ValueError:
        return None


def cut(text, limit=INPUT_LIMIT):
    """The text, scrubbed whole and then cut at `limit` characters with the cut stated: a credential that lay across
    the cut would no longer be a shape the scrub knows. Raises where the scrub cannot be loaded."""
    text = write_failure.scrubbed(text, write_failure.load_subagent_ledger())
    return text if len(text) <= limit else text[:limit] + ' (cut at %d characters)' % limit


def attempted_of(tool, given):
    """What the call tried: the shell command whole, or the tool's name and its input, scrubbed and cut."""
    if isinstance(given, dict) and isinstance(given.get('command'), str):
        return given['command']
    shown = json.dumps(given, ensure_ascii=False, sort_keys=True) if given is not None else '{}'
    return '%s %s' % (tool or 'unrecorded (tool_name absent)', cut(shown))


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return '\n'.join(part.get('text', '') for part in content if isinstance(part, dict)
                         and isinstance(part.get('text'), str))
    return ''


# ---------------------------------------------------------------------------------------------------------------
# The event
# ---------------------------------------------------------------------------------------------------------------

def handle(event, text, options):
    """One hook event's payload. Never raises: every failure is an error line or, failing that, standard error."""
    try:
        capture = Capture(HARNESS, options)
    except Exception as exc:
        print(json.dumps({'line': 'error', 'stage': 'write', 'reason': 'the capture could not start: %s: %s'
                          % (exc.__class__.__name__, exc)}), file=sys.stderr)
        return
    try:
        payload = json.loads(text)
        if not isinstance(payload, dict):
            raise ValueError('the payload is not a JSON object')
    except (TypeError, ValueError) as exc:
        capture.error('malformed', 'the payload on standard input for %s is not a JSON object: %s'
                      % (event or 'an unnamed event', exc.__class__.__name__))
        return
    session = payload.get('session_id') if isinstance(payload.get('session_id'), str) and payload.get('session_id') \
        else 'unrecorded (session_id absent from %s)' % (event or 'the event')
    try:
        run(capture, event, payload, session)
    except Exception as exc:
        capture.error('write', 'the capture failed on %s, and a failure may be unrecorded: %s: %s'
                      % (event or 'an unnamed event', exc.__class__.__name__, exc), session,
                      payload.get('tool_use_id') if isinstance(payload.get('tool_use_id'), str) else None,
                      sorted(str(k) for k in payload))


def run(capture, event, payload, session):
    if not capture.ready(session):
        return
    capture.mark_seen(session)
    if event == START_EVENT:
        return
    tool = payload.get('tool_name')
    call_id = payload.get('tool_use_id') if isinstance(payload.get('tool_use_id'), str) else None
    if event in POST_EVENTS:
        capture.mark_reported(session, call_id)
    agent = payload.get('agent_id') if isinstance(payload.get('agent_id'), str) and payload.get('agent_id') else None
    if event == FAILURE_EVENT:
        hook_row(capture, payload, session, tool, call_id, agent or 'parent')
    refusals(capture, payload, session, agent)
    capture.ledger_read([session], session)


def hook_row(capture, payload, session, tool, call_id, actor):
    given = payload.get('tool_input') if isinstance(payload.get('tool_input'), dict) else {}
    if capture.excluded_tool(tool):
        return
    if capture.shell_tool(tool) and capture.excluded_command(given.get('command'), payload.get('cwd')):
        return
    if call_id and call_id in capture.carried(session):
        return
    error = payload.get('error')
    claim = error if isinstance(error, str) and error else 'unrecorded (error absent from %s)' % FAILURE_EVENT
    capture.offer(capture.row(session, actor, capture.class_of_failed_call(tool), attempted_of(tool, given), claim,
                              CAUGHT_BY_HOOK % FAILURE_EVENT, tool_use_id=call_id))


def transcript_paths(payload, agent):
    """The parent's transcript, then the subagent's where the event names one."""
    found = []
    parent = payload.get('transcript_path')
    if isinstance(parent, str) and parent:
        found.append((parent, None))
    if agent:
        own = payload.get('agent_transcript_path')
        if not (isinstance(own, str) and own) and isinstance(parent, str) and parent.endswith('.jsonl'):
            own = os.path.join(parent[:-len('.jsonl')], 'subagents', 'agent-%s.jsonl' % agent)
        if isinstance(own, str) and own:
            found.append((own, agent))
    return found


def refusals(capture, payload, session, agent):
    """Step 5: every is_error result joined to an earlier call that no post event reported."""
    paths = transcript_paths(payload, agent)
    if not paths:
        capture.error('write', 'transcript_path absent from %s: a refusal before a call ran could not be read'
                      % payload.get('hook_event_name', 'the event'), session)
        return
    done = None
    since = capture.seen_at(session)
    if since is None:
        return
    for path, owner in paths:
        try:
            data = Path(path).read_bytes()
        except OSError:
            continue
        calls = {}
        for _number, line in rows.lines_of(data):
            if line is None or ('tool_use' not in line and 'is_error' not in line):
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            message = entry.get('message') if isinstance(entry, dict) and isinstance(entry.get('message'), dict) \
                else {}
            content = message.get('content') if isinstance(message.get('content'), list) else []
            for block in content:
                if not isinstance(block, dict):
                    continue
                if entry.get('type') == 'assistant' and block.get('type') == 'tool_use' and \
                        isinstance(block.get('id'), str):
                    calls[block['id']] = block
                    continue
                if entry.get('type') != 'user' or block.get('type') != 'tool_result' or block.get('is_error') is not True:
                    continue
                tool_use_id = block.get('tool_use_id')
                if not isinstance(tool_use_id, str) or tool_use_id not in calls:
                    continue
                at = utc(entry.get('timestamp'))
                if at is None or at < since:
                    continue
                if capture.was_reported(session, tool_use_id):
                    continue
                if done is None:
                    done = capture.carried(session)
                if tool_use_id in done:
                    continue
                call = calls[tool_use_id]
                actor = entry.get('agentId') if isinstance(entry.get('agentId'), str) and entry.get('agentId') \
                    else (owner or 'parent')
                claim = text_of(block.get('content')) or 'unrecorded (the error result holds no text)'
                capture.offer(capture.row(session, actor, 'refused_before_run',
                                          attempted_of(call.get('name'), call.get('input')), claim,
                                          CAUGHT_BY_TRANSCRIPT % payload.get('hook_event_name', 'a later event'),
                                          at=entry.get('timestamp'), tool_use_id=tool_use_id))
                done.add(tool_use_id)


def main(argv=None):
    event, options = parse(sys.argv[1:] if argv is None else argv)
    try:
        text = sys.stdin.read()
    except Exception:
        text = ''
    with contextlib.redirect_stdout(io.StringIO()):
        handle(event, text, options)
    return 0


if __name__ == '__main__':
    sys.exit(main())
