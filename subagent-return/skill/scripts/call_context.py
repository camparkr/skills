#!/usr/bin/env python3
"""Gather, once per hook run, what the four checks read about one member's call.

return_check.py builds a Call from the hook's payload (a hand-back's PreToolUse, or a SubagentStop), or by hand from
a call id and a report file where no hook runs (Call.by_hand()), and hands it to each check. Nothing here judges the
member; it only reads:

  * the key: the agent id from the payload, the dispatch's call id from the agent's meta file beside its transcript
    (`toolUseId`), and the member and attempt from the brief, found by the ledger capture's own rule (the first
    readable file the prompt names) and read with the capture's own reader;
  * the report the parent receives: at a hand-back, its message; at a stop, the text the ledger's capture stores for
    the return that carries this stop's result, found by the capture's own rule (stop_report()): a hand-back's message
    or the final message, on a message to the member its own turn's and never another's. A hand-back member (the
    payload's `permission_mode` is `auto`) that stops with no delivered hand-back has no report at that stop, and on a
    message one made before the message was delivered does not count: the result names the final message and its
    SHA-256, and check 1 does not apply there;
  * the member's transcript: every Write, Edit and NotebookEdit call, each tool-use id once, with whether its result
    is an error, and whether the member is shell-using (a call to Bash, Agent or Task);
  * the ledger: the session's records, whether a session-start witness line is among them, and the dispatch record
    that carries this member and attempt (or, for a call with no member brief, the dispatch's call id);
  * for a writer, its worktree's root and its changes against the baseline on the dispatch record, committed or not;
  * the settings: config.json's `return_check` object in the ledger folder.

It also reads, for the merge plan, the disposition script and the triage skill's worktree check, the setting
commit_without_asking in the ledger folder's config.json (commit_without_asking()).

Each reading that fails is kept as a problem with its reason, never raised, so each check can say why it could not run.

The ledger skill's scripts are found at $SUBAGENT_LEDGER_SCRIPTS, which the wrapper sets, or beside this skill in any
layout the skills ship in, by ledger_lookup.py. Where they are found nowhere, a script importing this module stops
with exit 2, naming every place tried. Standard library only, besides those scripts.
"""

import glob
import hashlib
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

import ledger_lookup  # noqa: E402  Beside this module, on the import path of any script that imports it.

SETTINGS_KEY = 'return_check'
COMMIT_WITHOUT_ASKING = 'commit_without_asking'
COMMIT_ON = 'by path, without asking'  # how a commit is made where commit_without_asking is on
HANDBACK_MODE = 'auto'
WRITE_TOOLS = {'Write': 'file_path', 'Edit': 'file_path', 'NotebookEdit': 'notebook_path'}
SHELL_USING_TOOLS = ('Bash', 'Agent', 'Task')
SESSION_START = 'SessionStart'
HANDBACK_REPORT = 'hand-back message'
FINAL_REPORT = 'final message'
REPORT_FILE = 'report file'  # the report given by hand, as a file
BY_HAND = 'by hand'          # the event a call read by hand stands under: no hook ran
GIT_SECONDS = 20


LEDGER_MODULES = ('capture_claude_code', 'ledger', 'transcripts')


ledger_lookup.ledger_scripts(HERE.parent)
try:
    import capture_claude_code as capture  # noqa: E402
    import ledger  # noqa: E402
    import transcripts  # noqa: E402
except ModuleNotFoundError as exc:
    # Found nowhere, and not put on the import path by the caller either: the script cannot run.
    if exc.name not in LEDGER_MODULES:
        raise
    sys.stderr.write('call_context: cannot run: ledger.py and kinds.json not found at %s\n'
                     % ', '.join(str(p) for p in ledger_lookup.ledger_places(HERE.parent)))
    raise SystemExit(2)


def validator_command(command, folder):
    """(the front-matter validator's command, the script path in it that was resolved or None). A relative path at
    the start of its script argument is resolved against the ledger folder `folder`, by the rule the capture resolves
    triage_command with (capture.triage_command_resolved), so the command runs from any folder. An absolute path, or
    anything else, is left as written."""
    if not folder:
        return command, None
    resolved = capture.triage_command_resolved(command, os.path.join(os.path.abspath(str(folder)),
                                                                     ledger.CONFIG_FILE))
    if resolved == command:
        return command, None
    try:
        changed = [new for old, new in zip(shlex.split(command), shlex.split(resolved)) if old != new]
    except ValueError:
        return resolved, None
    return resolved, (changed[0] if changed else None)


def commit_without_asking(folder):
    """Whether the setting commit_without_asking, in the ledger folder `folder`'s config.json, is on. It is on only
    where it holds true; any other value, none, or a config.json that cannot be read is off, the public default. On,
    the parent commits a writer's changed write-set files before its dispatch, merges and commits a passed worktree
    and commits a repaired decision's change, each by path and without asking; off, it asks the user before each. No
    setting covers a push."""
    try:
        config, _ = capture.read_config(str(folder))
    except (OSError, ValueError):
        return False
    return config.get(COMMIT_WITHOUT_ASKING) is True


def real(value):
    """Whether `value` is a filled value: text that is not `unrecorded (...)`."""
    return isinstance(value, str) and bool(value) and not value.startswith('unrecorded (')


def sha256(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest() if isinstance(text, str) else None


def one_line(text, limit=200):
    text = ' '.join(str(text).split())
    return text if len(text) <= limit else text[:limit - 3] + '...'


def canonical(path, base=None):
    """The path with links and `..` resolved; a relative path is read against `base`."""
    path = Path(os.path.expanduser(str(path)))
    if not path.is_absolute() and base:
        path = Path(base) / path
    return os.path.realpath(str(path))


def inside(path, folder):
    """Whether the canonical `path` is `folder` or under it (both canonical)."""
    if not path or not folder:
        return False
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def git(root, *args):
    """(stdout, problem): a git command run in `root`, bounded."""
    try:
        done = subprocess.run(['git', '-C', str(root)] + list(args), capture_output=True, text=True,
                              timeout=GIT_SECONDS)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, one_line(exc)
    if done.returncode != 0:
        return None, one_line(done.stderr or 'git exited %d' % done.returncode)
    return done.stdout, None


PASS, FAIL, NOT_APPLICABLE, NOT_CHECKABLE, LEDGER_ABSENT = (
    'pass', 'fail', 'not_applicable', 'not_checkable', 'ledger_absent')
RESULTS = (PASS, FAIL, NOT_APPLICABLE, NOT_CHECKABLE, LEDGER_ABSENT)


def result(check, name, value, reason=None, paths=None, repair=None):
    """One check's result: `result` is one of the closed set, `reason` the text in its brackets where it has one,
    `paths` the paths a fail names, `repair` the recommended repair a fail carries. return_check.py adds the id."""
    out = {'check': check, 'name': name, 'result': value, 'reason': reason}
    if paths:
        out['paths'] = list(paths)
    if value == FAIL:
        out['repair'] = repair
    return out


def agent_of(folder, session, call_id):
    """The agent id of the call `call_id`, or None: the last filled one the session's records give it, on the record
    itself or in a check run's key; else the one whose meta file beside its transcript names the call (`toolUseId`)."""
    found = None
    try:
        text = (Path(folder) / ('%s.jsonl' % session)).read_text(encoding='utf-8', errors='replace') \
            if folder is not None and session else ''
    except OSError:
        text = ''
    for line in text.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not isinstance(row, dict):
            continue
        if row.get('call_id') == call_id and real(row.get('agent_id')):
            found = row['agent_id']
        runs = row.get('check_results')
        for run in runs if isinstance(runs, list) else []:
            key = run.get('key') if isinstance(run, dict) and isinstance(run.get('key'), dict) else {}
            if key.get('call_id') == call_id and real(key.get('agent_id')):
                found = key['agent_id']
    if found or not session:
        return found
    root = transcripts.config_folder()
    for meta in sorted(glob.glob(str(root / 'projects' / '*' / glob.escape(session) / 'subagents'
                                     / 'agent-*.meta.json'))):
        try:
            named = json.loads(Path(meta).read_text(encoding='utf-8')).get('toolUseId')
        except (OSError, ValueError, AttributeError):
            continue
        if named == call_id:
            return Path(meta).name[len('agent-'):-len('.meta.json')]
    return None


def text_of(content):
    """The text of a transcript message's content: a string, or the text parts of a list."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return '\n'.join(part.get('text') for part in content
                         if isinstance(part, dict) and part.get('type') == 'text' and isinstance(part.get('text'), str))
    return None


class Write(object):
    """One write call in the member's transcript."""

    def __init__(self, call_id, tool, path):
        self.call_id = call_id
        self.tool = tool
        self.path = path
        self.state = 'no result'  # `ok`, `error`, `no result` or `unreadable`


class Call(object):
    """One member's call, as the hook at `event` sees it. Build with Call.read(payload, folder)."""

    def __init__(self, event, payload, folder):
        self.event = event
        self.payload = payload
        self.folder = Path(folder) if folder else None
        self.session = payload.get('session_id') if isinstance(payload.get('session_id'), str) else None
        self.agent_id = payload.get('agent_id') if isinstance(payload.get('agent_id'), str) else None
        self.cwd = payload.get('cwd') if isinstance(payload.get('cwd'), str) else None
        self.settings = {}
        self.lane = None
        self.rows = None
        self.lane_problem = None
        self.dispatch_call_id = None
        self.prompt = None
        self.brief = None
        self.brief_source = None
        self.member = None
        self.attempt = None
        self.member_brief = False
        self.write_set = None
        self.writer = False
        self.report_name = None
        self.report_text = None
        self.report_applies = True
        self.report_problem = None
        self.writes = []
        self.shell_using = False
        self.records = None
        self.records_problem = None
        self.session_started = False
        self.dispatch = None
        self.root = None
        self.root_problem = None
        self._changes = None

    # -- building --------------------------------------------------------------------------------------------------

    @classmethod
    def read(cls, payload, folder):
        event = payload.get('hook_event_name')
        call = cls(event, payload, folder)
        call._read_settings()
        call._read_lane()
        call._read_brief()
        call._read_report()
        call._read_writes()
        call._read_ledger()
        call._read_root()
        return call

    @classmethod
    def by_hand(cls, call_id, report_text, folder, session, cwd=None, scratchpad=None):
        """The call `call_id`, read by hand where no hook runs: the report is `report_text`, the text the parent
        received, and what a hook's payload gives is read from the ledger and the transcripts instead. The agent id is
        the one the session's records give the call; the member's transcript is found by it, as at a stop, and the
        parent's sits three folders above it. The member's working folder is `cwd`, or else the last the member's
        transcript records; the scratch folder is `scratchpad`, where given. The call id given is the dispatch's."""
        payload = {'hook_event_name': BY_HAND, 'session_id': session}
        call = cls(BY_HAND, payload, folder)
        call.agent_id = agent_of(call.folder, session, call_id)
        payload['agent_id'] = call.agent_id
        if scratchpad:
            payload['scratchpad_dir'] = scratchpad
        call._read_settings()
        call._read_lane()
        if call.agent_id is None:
            call.lane_problem = "neither the session's records nor a meta file give the call %s an agent id" % call_id
        call.dispatch_call_id = call_id
        if call.lane is not None:
            above = call.lane.parent.parent.parent / ('%s.jsonl' % session)
            if above.is_file():
                payload['transcript_path'] = str(above)
        given = cwd or next((row['cwd'] for row in reversed(call.rows or [])
                             if isinstance(row.get('cwd'), str) and row['cwd']), None)
        if given:
            payload['cwd'] = call.cwd = given
        call._read_brief()
        call.report_name, call.report_text = REPORT_FILE, report_text
        call._read_writes()
        call._read_ledger()
        call._read_root()
        return call

    def _read_settings(self):
        try:
            data = json.loads((self.folder / ledger.CONFIG_FILE).read_text(encoding='utf-8'))
            found = data.get(SETTINGS_KEY) if isinstance(data, dict) else None
            self.settings = found if isinstance(found, dict) else {}
        except (OSError, ValueError, TypeError, AttributeError):
            self.settings = {}

    def _lane_path(self):
        named = self.payload.get('agent_transcript_path')
        if isinstance(named, str) and named:
            return Path(named)
        parent = self.payload.get('transcript_path')
        if isinstance(parent, str) and parent and self.session and self.agent_id:
            candidate = Path(parent).parent / self.session / 'subagents' / ('agent-%s.jsonl' % self.agent_id)
            if candidate.is_file():
                return candidate
        return transcripts.lane_path(self.session, self.agent_id)

    def _read_lane(self):
        if not self.agent_id:
            self.lane_problem = 'agent_id absent from %s' % self.event
            return
        path = self._lane_path()
        if path is None or not Path(path).is_file():
            self.lane_problem = "the member's transcript could not be found"
            return
        self.lane = Path(path)
        try:
            self.rows = transcripts.rows_of(self.lane)
        except OSError as exc:
            self.rows, self.lane_problem = None, "the member's transcript could not be read: %s" % one_line(exc)
            return
        meta = self.lane.with_name(self.lane.name[:-len('.jsonl')] + '.meta.json')
        try:
            found = json.loads(meta.read_text(encoding='utf-8')).get('toolUseId')
            self.dispatch_call_id = found if isinstance(found, str) and found else None
        except (OSError, ValueError, AttributeError):
            self.dispatch_call_id = None
        for row in self.rows:
            if row.get('type') == 'user' and isinstance(row.get('message'), dict):
                self.prompt = text_of(row['message'].get('content'))
                break

    def _read_brief(self):
        if self.prompt is None:
            return
        brief, source = capture.brief_of(self.prompt, self.cwd)
        self.brief, self.brief_source = (brief, source) if source else (None, None)
        read, _not_a_brief = capture.brief_read(str(self.folder), self.brief, self.brief_source)
        member, attempt = read.get('member'), read.get('attempt')
        if isinstance(member, str) and not member.startswith('unrecorded ('):
            self.member, self.attempt, self.member_brief = member, attempt, True
        if self.brief is not None:
            self.write_set = capture.write_set_of(self.brief)
            self.writer = capture.is_writer(self.brief)

    def handback_member(self):
        return self.payload.get('permission_mode') == HANDBACK_MODE

    def _read_report(self):
        if self.event == 'PreToolUse':
            key = capture.handback_tools(capture.HARNESS).get(self.payload.get('tool_name'))
            given = self.payload.get('tool_input') if isinstance(self.payload.get('tool_input'), dict) else {}
            self.report_name = HANDBACK_REPORT
            value = given.get(key) if key else None
            if isinstance(value, str):
                self.report_text = value
            else:
                self.report_problem = 'tool_input.%s absent from PreToolUse' % (key or 'message')
            return
        self.report_name = FINAL_REPORT
        if self.rows is None and self.handback_member():
            # Whether a hand-back was delivered is unknown, so so is the text the parent received.
            self.report_problem = '%s: no delivered hand-back can be read' % (
                self.lane_problem or "the member's transcript could not be read")
            return
        stored = capture.stop_report(self.payload, self.folder) if self.rows is not None else None
        if stored is not None and stored[1] == capture.HANDBACK_ANSWER:
            self.report_name, self.report_text = HANDBACK_REPORT, stored[0]
            return
        final = self.payload.get('last_assistant_message')
        if isinstance(final, str):
            self.report_text = stored[0] if stored is not None else final
        else:
            self.report_problem = 'last_assistant_message absent from SubagentStop'
        if self.handback_member() and stored is None:
            # The member has yet to hand back: no report reaches the parent at this stop.
            self.report_applies = False

    def _read_writes(self):
        if self.rows is None:
            return
        found, order, results = {}, [], {}
        for row in self.rows:
            message = row.get('message') if isinstance(row.get('message'), dict) else {}
            content = message.get('content')
            for part in content if isinstance(content, list) else []:
                if not isinstance(part, dict):
                    continue
                if part.get('type') == 'tool_use':
                    name = part.get('name')
                    if name in SHELL_USING_TOOLS:
                        self.shell_using = True
                    if name in WRITE_TOOLS and isinstance(part.get('id'), str) and part['id'] not in found:
                        given = part.get('input') if isinstance(part.get('input'), dict) else {}
                        path = given.get(WRITE_TOOLS[name])
                        found[part['id']] = Write(part['id'], name, path if isinstance(path, str) else None)
                        order.append(part['id'])
                elif part.get('type') == 'tool_result' and isinstance(part.get('tool_use_id'), str):
                    results.setdefault(part['tool_use_id'], part.get('is_error', False))
        for call_id in order:
            write = found[call_id]
            if call_id in results:
                flag = results[call_id]
                write.state = 'error' if flag is True else 'ok' if flag in (False, None) else 'unreadable'
            self.writes.append(write)

    def _read_ledger(self):
        if self.folder is None or not self.session:
            self.records_problem = 'no ledger folder or session to read'
            return
        path = self.folder / ('%s.jsonl' % self.session)
        try:
            text = path.read_text(encoding='utf-8', errors='replace') if path.exists() else ''
        except OSError as exc:
            self.records_problem = 'the ledger file could not be read: %s' % one_line(exc)
            return
        self.records = []
        for line in text.splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                self.records.append(row)
        self.session_started = any(row.get('record') == 'witness' and row.get('event') == SESSION_START
                                   for row in self.records)
        # A resumption's dispatch record continues another call; the member's own dispatch is the one it continues.
        dispatches = [row for row in self.records if row.get('record') == 'dispatch'
                      and not real(row.get('continues_call_id'))]
        if self.member_brief:
            matched = [row for row in dispatches if row.get('member') == self.member
                       and str(row.get('attempt')) == str(self.attempt)]
            if self.dispatch_call_id:
                exact = [row for row in matched if row.get('call_id') == self.dispatch_call_id]
                matched = exact or matched
        elif self.dispatch_call_id:
            matched = [row for row in dispatches if row.get('call_id') == self.dispatch_call_id]
        else:
            matched = []
        self.dispatch = matched[-1] if matched else None

    def _read_root(self):
        if not self.cwd:
            self.root_problem = 'cwd absent from %s' % self.event
            return
        out, problem = git(self.cwd, 'rev-parse', '--show-toplevel')
        if problem:
            self.root_problem = 'git could not read the working folder: %s' % problem
            return
        self.root = canonical(out.strip())

    # -- readings the checks share ---------------------------------------------------------------------------------

    def key(self):
        return {'agent_id': self.agent_id or 'unrecorded (agent_id absent from %s)' % self.event,
                'call_id': (self.dispatch or {}).get('call_id') or self.dispatch_call_id
                or 'unrecorded (no dispatch record or meta file names the call)',
                'member': self.member if self.member_brief else 'unrecorded (no member brief)',
                'attempt': self.attempt if self.member_brief else 'unrecorded (no member brief)'}

    def dispatched_at(self):
        return ledger.parse_time((self.dispatch or {}).get('dispatched_at'))

    def baseline(self):
        """(commit, problem) from the dispatch record."""
        if self.dispatch is None:
            return None, 'no dispatch record for this member and attempt: no baseline or dispatch time to read against'
        found = self.dispatch.get('baseline')
        if isinstance(found, dict) and isinstance(found.get('commit'), str):
            return found['commit'], None
        if isinstance(found, str):
            return None, 'the dispatch record reads %s' % found
        return None, 'the dispatch record carries no baseline'

    def changes(self):
        """(canonical paths changed in the worktree against the baseline, committed or not, untracked included;
        problem)."""
        if self._changes is not None:
            return self._changes
        commit, problem = self.baseline()
        if problem:
            self._changes = (None, problem)
            return self._changes
        if self.root_problem:
            self._changes = (None, self.root_problem)
            return self._changes
        tracked, problem = git(self.root, 'diff', '--name-only', '--no-renames', '-z', commit)
        if problem is None:
            untracked, problem = git(self.root, 'ls-files', '--others', '--exclude-standard', '-z')
        if problem:
            self._changes = (None, "the worktree could not be read against its baseline: %s" % problem)
            return self._changes
        names = [name for name in (tracked + untracked).split('\0') if name]
        self._changes = (sorted(set(canonical(name, self.root) for name in names)), None)
        return self._changes

    def scratch_folders(self):
        out = []
        named = self.payload.get('scratchpad_dir')
        if isinstance(named, str) and named:
            out.append(canonical(named))
        extra = self.settings.get('scratch')
        for item in extra if isinstance(extra, list) else [extra] if isinstance(extra, str) else []:
            if isinstance(item, str) and item:
                out.append(canonical(item.replace('{session}', self.session or '')))
        return out

    def write_problem(self):
        """The reason the transcript's writes cannot be read in full, or None."""
        if self.rows is None:
            return self.lane_problem or "the member's transcript could not be read"
        waiting = [write.call_id for write in self.writes if write.state == 'no result']
        if waiting:
            return 'the transcript holds a write call with no result yet: %s' % ', '.join(waiting)
        unread = [write.call_id for write in self.writes if write.state == 'unreadable']
        if unread:
            return 'a write call\'s result cannot be read as an error or not: %s' % ', '.join(unread)
        return None

    def written(self):
        """The canonical paths of the transcript's write calls whose results are not errors, each once."""
        out = []
        for write in self.writes:
            if write.state == 'ok' and write.path:
                path = canonical(write.path, self.cwd)
                if path not in out:
                    out.append(path)
        return out

    def report_digest(self):
        return sha256(self.report_text) or 'unrecorded (%s)' % (self.report_problem or 'no report text')
