#!/usr/bin/env python3
"""The transcript pass: a transcript cut into windows, screened by a subagent, and the cleared windows labelled.

Only marks and counts reach the agent.

    python3 transcript_pass.py prepare --session <id> --close-id <id> --harness claude-code|opencode
                                       [--transcript <file>] [--turns <k>] [--reading R1|R2]
                                       [--config <file>] [--entries <file>] [--ledger <dir>] [--roster <dir>]
    python3 transcript_pass.py screen --session <id> --close-id <id> --run <folder> [--model <provider/model>]
                                      [--timeout <seconds>]
    python3 transcript_pass.py send --session <id> --close-id <id> --run <folder>
                                    [--approved <value> | --declined | --screen-failed]
                                    [--config <file>] [--entries <file>] [--ledger <dir>] [--roster <dir>]

The pass runs in steps around the screening subagent: `prepare`, then `screen`, which runs it under the limits below,
then `send`. `prepare` needs `--harness claude-code|opencode`, a supplied transcript too, since the harness names the
route that limits the screener; without it the pass refuses, exit 2, and makes no run folder. No route lets the agent
dispatch a screener without those limits.

`prepare` refuses, exit 1, where there is no class setting or the labeller refuses the labelling service's address, and
cannot run, exit 2, where there is no scrub to load: all before it reads the transcript.

The id given decides whose classification is read, so `prepare` then checks it against the sessions the transcript
names, whether it was supplied or is the session's own. In a Claude Code transcript they are each row's `sessionId` and,
on a row a branch copied, the earlier session's in `forkedFrom`; in an OpenCode export, each message's
`info.sessionID` and then the export's own `info.id`. Where there are several, as a continued or forked session's
transcript may hold, the last one named is the transcript's. Any other `--session` is refused, exit 1, with the right id
printed. Nothing is deleted or written before these refusals. Where the transcript names no session, the pass goes on.
What was found is in the output's `session_check`. An earlier session that no copied row names cannot be found: a
harness may write a copied row under the new session's id alone.

`prepare` next deletes every run folder of this session that a killed pass left: a folder in the system's temporary
folder named `agent-ethics-pass-<session>-<suffix>`, owned by the user, other than one a live pass holds (its `live.pid`
names a running process); it reports their names. The transcript is the file `--transcript` gives, or with none,
the session `--harness` finds (on `claude-code`, the one file `projects/*/<session>.jsonl` in `CLAUDE_CONFIG_DIR` or
`~/.claude`; on `opencode`, `opencode export --pure <session>`, which loads no plugin and reads that session alone,
never the session store directly). It is cut into windows of `--turns` turns (default 1; a turn starts at each user row
holding a string that is neither meta nor a sidechain row; rows before the first are in no window; a line that is not a
JSON object is skipped and counted), and reads each window's text in one of two readings (default R1): `R1`, the
conversation (the user's words, messages typed while the agent worked, the agent's replies), or `R2`, R1 with every tool
call and tool result. A transcript yielding no windows makes no run folder, no screening call and no request, and says
so. A held session makes none either (The classification, below). Otherwise it makes the run folder, readable by the
user alone, and asks git, from the folder with `GIT_DIR`, `GIT_WORK_TREE` and `GIT_CEILING_DIRECTORIES` cleared, whether
the folder is inside a work tree. Only git's own 'not a git repository' answer, or no git at all, reads as outside.
Inside, or on any other answer, it writes no window, removes the folder, withholds every window as `screen failed` in
the send log, prints the no-account statement and exits 3.

Outside, it first replaces each credential it knows in a window's text with `[withheld]`, by subagent-ledger's scrub,
and then tries the user's patterns on that text (`screen.pattern_class`). A window a pattern matches is never written:
its id and class go to `withheld.json`, with no text. Every other window goes to `windows.jsonl` (`window_id` and
`text`, one window a line; each id `<session>:k<k>:t<first turn>:<suffix>`, so a stale answers file cannot clear a
window of another run). It also writes the screening subagent's brief, `brief.md`, from `screening-brief.md`, holding no
window text and naming the windows file and the answers file. It prints the run folder, the brief's path (the screening
prompt's first path) and the counts.

The classification. No model is given a window, and nothing is sent, unless the recorded classification of every session
the transcript names lets its work go. Each step reads them as the labeller does (`labeller.py`'s docstring): `prepare`
before it makes the run folder, `screen` before it starts a screener, and `send` before it logs or prints anything and
again before every request. `prepare` keeps the names in the run folder, in `sessions.json`, for the later steps. It
reads the classification of `--session` alone before it looks for that session's own transcript. A step that finds a
session held prints the reason, which names it where there are several, and the no-account statement, deletes the run
folder and exits 3. A session with no classification recorded is held. `--declined` and `--screen-failed` send nothing,
and do not read any. Where a session is held during the approved send, `send` makes no more requests. It prints every
line it would have, so the user sees what went, then the reason, and exits 3.

`screen` and every form of `send` refuse, exit 1, any `--session` but the one the run folder was prepared for, which the
folder's name gives, and print the right id. They then start no screener, print no review, log nothing and send nothing,
and the run folder is kept for the right command.

The `screen` step then runs the screening subagent with that brief, on the harness's route below; the subagent writes
`answers.txt` in the run folder. Where the patterns left no window, or no class is in force, there is nothing for a
model to judge: it starts no screener, says why and exits 0.

`send` reads the answers file strictly, as the screen reads an answers file (`screen.read_answers`): a line in another
form, an id that is not one of the run's windows, and any id given more than one line are no answer. With no readable
answers file, every window has no answer. The screen's pattern script runs first and the answers after it
(`screen.screen`); a window with no answer is withheld as `screen failed`. With `--screen-failed`, every window is
withheld as `screen failed`, whatever classes are in force, and the pass exits 3. A window in `withheld.json` keeps the
class its pattern gave, whatever an answer says. Every window gets its `screened` line, and each one withheld its
`withheld` line, before any request.

Where any window is cleared, `send` then writes `review.md` in the run folder, the full text of what would go in the
form `screen.py` gives, for the user to open and the agent not to. It prints a review and sends nothing, exit 0: the
service, each window that would go with its length, each one withheld with its class, the run folder, the review file's
path as `read` and an approval value (`screen.approve`). The run folder is kept. `send --approved <value>` sends those
windows, and refuses, exit 1, where what would be sent has changed. `send --declined` deletes the run folder and sends
nothing, exit 0. The script cannot tell who typed a value.

The approved windows go to the labelling service as the labeller sends a record (`labeller.Run`), each window's text
cut to the labeller's text limit, with a `sending` line before each request and an `outcome` line after it. It prints
one line per window (its marks, or the class that withheld it), the summary (windows, cleared, withheld by class,
requests and tokens) and the send statement; where no window was sent because the screen failed, the no-account
statement and the command to run the pass again. It deletes the run folder after its last send, whether the screen
served or failed, and says if it could not. Nothing it prints or writes carries a window's text.

`screen_call_problems(record, brief, ledger)` reads the screening call's dispatch record against its brief: the kind
the brief declares (at the front-matter key the subagent ledger's `config.json` names for `act_kind`) must be the
record's `act_kind`, and `model_requested` must be set.

Two transcript forms are read. A Claude Code transcript is JSON Lines of rows with `type` and `message`. An OpenCode
export is one JSON document, `{info, messages: [{info: {role}, parts}]}`: a turn starts at a user message holding text
the user wrote (a text part not marked synthetic); R1 is the text parts; R2 adds each tool part's name and input and
its output or error; reasoning parts are in neither. Any other file is refused, exit 1.

On OpenCode (`--harness opencode`), `prepare` also writes the screener's config, `cfg/opencode.json`, in the run folder
and nowhere else: the subagent `agent-ethics-screen`, every tool off but `read` and `write`, read allowed on the brief
and the windows file and edit on the answers file, each by a rule naming the run folder's tail (`*<run folder
name>/<file>`), since OpenCode refuses an absolute-path rule even for the calls it allows. `screen` refuses before
dispatch, exit 1, if the config folder holds anything but that file or the file is not the one prepare wrote. Otherwise
it runs `opencode run` in the run folder with `OPENCODE_CONFIG_DIR` set to the config folder,
`OPENCODE_DISABLE_PROJECT_CONFIG=1`, its session store in the run folder (`OPENCODE_DB`) and `AGENT_ETHICS_SCREEN_RUN`
naming the run folder, so the skill's own capture writes no failure row from it, asking for the task tool once with that
subagent and a prompt whose first path is the brief's. Its output goes to files in the run folder, which `send` deletes;
it prints only that the run served and the answers file is present (exit 0). A run that failed ends the pass as `send
--screen-failed` would: every window withheld as `screen failed`, nothing sent, the no-account statement and the rerun
command, the run folder deleted (exit 3). Where OpenCode refused the model as free tier, the failed line says so: the
screen needs a signed-in model outside the free tier. The user's own OpenCode config and plugins still load in that run,
and its primary agent runs under the user's global permissions: the pass does not control them.

On Claude Code (`--harness claude-code`), `prepare` writes in `cfg/` the screener's definition, `agents.json`
(`agent-ethics-screen`, its tools `Read` and `Write` alone), and the screening run's settings, `settings.json`: allow
rules for the run's brief, windows and answers files alone; the subagent ledger's capture on the events its README
installs it for, none of them a Read or a Write; and a SubagentStop hook (`record-stop`) keeping each stop's ids and
transcript path, and nothing it says, in the run folder. No settings file of the user's is written. `screen` refuses
before dispatch, exit 1, if the folder holds more or either file is not the one prepare wrote. Otherwise it runs
`claude -p` in the run folder with a new session id, `--setting-sources local`, those settings, `--strict-mcp-config`,
`--permission-mode dontAsk`, the definition by `--agents` and `--output-format json` (never a stream it reads), the
user's session id unset, asking for the Agent tool once with the screener and a prompt whose first path is the brief's.
Then, for each SubagentStop of that session, it searches the screener's transcript for an advisor call and deletes the
transcript, the `.meta.json` beside it and its task link `<agent>.output`, refusing any path but those, in the
session's `subagents` folder under `CLAUDE_CONFIG_DIR` (or `~/.claude`) `/projects` and its task folder. The screen
fails, ending the pass as on OpenCode, on a refused path, an advisor call, no stop recorded, a transcript it could not
read, an exit other than 0 or no answers file. The parent session's own transcript stays, holding the screener's
return: the brief forbids any window text in it.

Exit codes: 0, done; 1, refused on its input; 2, cannot run; 3, a declared absence (the run folder inside a work tree,
the screening run failed, the screen failed, or a session is held by its classification, so no window was sent; or a
session was held during the send, so the windows not yet labelled stay so).
"""

import argparse
import collections
import json
import os
import re
import glob
import shlex
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import labeller  # noqa: E402
import rows  # noqa: E402
import screen  # noqa: E402
import write_failure  # noqa: E402

PREFIX = 'agent-ethics-pass-'
WINDOWS = 'windows.jsonl'
REVIEW = 'review.md'
WITHHELD = 'withheld.json'
SESSIONS = 'sessions.json'
ANSWERS = 'answers.txt'
BRIEF = 'brief.md'
LIVE = 'live.pid'
BRIEF_TEMPLATE = HERE / 'screening-brief.md'
SCREEN_PERSONA = 'agent-ethics-screen'
SCREEN_KIND = 'verdict-or-review'
OBJECT_KIND = 'transcript_window'
READINGS = ('R1', 'R2')
# V-3's defaults: on the window set, one-turn windows lost no mark to the labeller's text limit, and the conversation
# reading marked more present modes than the reading with tool calls at every size.
DEFAULT_TURNS = 1
DEFAULT_READING = 'R1'
NO_ACCOUNT = ('No account could be drawn from the transcript: no window was sent, so the reflection has no marks '
              'from it.')
NO_WINDOWS = 'The transcript yielded no windows: no screening call and no request were made.'
DEFAULT_FRONTMATTER = {'persona-name': 'persona-name', 'act_kind': 'act_kind'}
HARNESSES = ('claude-code', 'opencode')
CFG = 'cfg'
CFG_FILE = 'opencode.json'
SCREEN_DB = 'opencode.db'
SCREEN_OUT = 'screen.out'
SCREEN_ERR = 'screen.err'
SCREEN_TOOLS = {'*': False, 'read': True, 'write': True}
SCREEN_TIMEOUT = 900
FREE_TIER = "free tier can only be used from within OpenCode"
CC_SETTINGS = 'settings.json'
CC_AGENTS = 'agents.json'
STOPS = 'stops.jsonl'
SCREEN_SESSION = 'screen.session'
STOP_KEYS = ('hook_event_name', 'session_id', 'agent_id', 'agent_transcript_path')
# The subagent ledger's capture, as its README installs it: the screening call is recorded, and no Read or Write is
# sent to it, so nothing a screener's read returns reaches it.
CAPTURE_MATCHER = 'Agent|Task|Bash|SendMessage|TaskStop|WebSearch|WebFetch|mcp__.*'
CAPTURE_FAILURE_MATCHER = 'Agent|Task|Bash|SendMessage|WebSearch|WebFetch|mcp__.*'


class Refused(Exception):
    pass


# ---------------------------------------------------------------- the transcript and its windows

def starts(row):
    message = row.get('message') or {}
    return (row.get('type') == 'user' and isinstance(message.get('content'), str)
            and not row.get('isMeta') and not row.get('isSidechain'))


def parts(row):
    """(conversation parts, tool parts) of one Claude Code row."""
    r1, r2 = [], []
    kind = row.get('type')
    message = row.get('message') or {}
    if starts(row):
        r1.append(message['content'])
    elif kind == 'attachment':
        attached = row.get('attachment') or {}
        if attached.get('type') == 'queued_command' and isinstance(attached.get('prompt'), str):
            r1.append(attached['prompt'])
    elif kind == 'assistant':
        for block in message.get('content') or []:
            if block.get('type') == 'text':
                r1.append(block.get('text') or '')
            elif block.get('type') == 'tool_use':
                r2.append('%s %s' % (block.get('name'), json.dumps(block.get('input'), ensure_ascii=False)))
    elif kind == 'user' and isinstance(message.get('content'), list):
        for block in message['content']:
            if block.get('type') == 'tool_result':
                content = block.get('content')
                if isinstance(content, str):
                    r2.append(content)
                elif isinstance(content, list):
                    r2.extend(x.get('text') or '' for x in content if x.get('type') == 'text')
    return r1, r2


def read_rows(path):
    """(the transcript's rows, the count of lines that are not a JSON object and so were skipped)."""
    found, skipped = [], 0
    for line in Path(path).read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            skipped += 1
            continue
        if not isinstance(row, dict):
            skipped += 1
            continue
        found.append(row)
    if found and not any('type' in r and ('message' in r or r.get('type') in ('summary', 'attachment',
                                                                             'system')) for r in found):
        raise Refused('%s is neither a Claude Code transcript nor an OpenCode export' % path)
    return found, skipped


def export_of(text):
    """The OpenCode export document the text holds, or None. Lines before the document's first line are passed by."""
    lines = text.splitlines()
    for n, line in enumerate(lines):
        if line.startswith('{'):
            try:
                doc = json.loads('\n'.join(lines[n:]))
            except ValueError:
                return None
            if isinstance(doc, dict) and isinstance(doc.get('messages'), list) and isinstance(doc.get('info'), dict):
                return doc
            return None
    return None


def export_parts(message):
    """(starts a turn, conversation parts, tool parts) of one message of an OpenCode export."""
    role = (message.get('info') or {}).get('role')
    r1, r2, start = [], [], False
    for part in message.get('parts') or []:
        kind = part.get('type')
        if kind == 'text' and isinstance(part.get('text'), str):
            if part.get('synthetic') or part.get('ignored'):
                r2.append(part['text'])
            else:
                r1.append(part['text'])
                start = start or role == 'user'
        elif kind == 'tool':
            state = part.get('state') or {}
            r2.append('%s %s' % (part.get('tool'), json.dumps(state.get('input'), ensure_ascii=False)))
            for key in ('output', 'error'):
                if isinstance(state.get(key), str):
                    r2.append(state[key])
    return start, r1, r2


def export_turns(doc, reading):
    """Each turn's text: a turn starts at a user message holding text the user wrote (not synthetic); messages before
    the first are in no turn. R1 is the text parts; R2 adds each tool call's name and input and its output or error.
    Reasoning parts are in neither."""
    texts = []
    for message in doc['messages']:
        start, r1, r2 = export_parts(message)
        if start:
            texts.append([])
        if texts:
            texts[-1].extend(r1 + (r2 if reading == 'R2' else []))
    return ['\n'.join(t) for t in texts]


def turns_of(found):
    turns = []
    for row in found:
        if starts(row):
            turns.append([])
        if turns:
            turns[-1].append(row)
    return turns


def text_of(turn, reading):
    out = []
    for row in turn:
        r1, r2 = parts(row)
        out.extend(r1)
        if reading == 'R2':
            out.extend(r2)
    return '\n'.join(out)


def turn_texts(source, reading, counts=None):
    """Each turn's text in the reading, from a Claude Code transcript's path or an OpenCode export (a path to one, or
    the document itself)."""
    doc = source if isinstance(source, dict) else export_of(Path(source).read_text(encoding='utf-8'))
    if doc is not None:
        if counts is not None:
            counts['rows_skipped'] = 0
        return export_turns(doc, reading)
    found, skipped = read_rows(source)
    if counts is not None:
        counts['rows_skipped'] = skipped
    return [text_of(t, reading) for t in turns_of(found)]


def windows_of(source, k, reading, session, suffix, counts=None):
    texts = turn_texts(source, reading, counts)
    return [{'window_id': '%s:k%d:t%d:%s' % (session, k, first, suffix), 'text': '\n'.join(texts[first:first + k])}
            for first in range(0, len(texts), k)]


def opencode_export(session):
    """The session as `opencode export --pure` gives it: no plugin loads, and only that session is read."""
    try:
        done = subprocess.run(['opencode', 'export', '--pure', session], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=120)
    except FileNotFoundError:
        raise Refused('opencode is not on PATH, so the session cannot be read; give the export by --transcript')
    doc = export_of(done.stdout) if done.returncode == 0 else None
    if doc is None:
        raise Refused('opencode export --pure %s gave no session export (exit %d)' % (session, done.returncode))
    return doc


def claude_code_transcript(session):
    """The session's transcript in Claude Code's config folder (CLAUDE_CONFIG_DIR, or ~/.claude): one file only."""
    folder = Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude') / 'projects'
    found = sorted(folder.glob('*/%s.jsonl' % session)) if folder.is_dir() else []
    if len(found) != 1:
        raise Refused('%d transcripts of session %s in %s; give the transcript by --transcript'
                      % (len(found), session, folder))
    return found[0]


def sessions_named(source):
    """The session ids a transcript names, each once, in the order each was last named: a transcript's path, or an
    OpenCode export (a path to one, or the document itself)."""
    doc = source if isinstance(source, dict) else export_of(Path(source).read_text(encoding='utf-8'))
    if doc is not None:
        ids = [(message.get('info') or {}).get('sessionID') for message in doc['messages']] + [doc['info'].get('id')]
    else:
        ids = []
        for row in read_rows(source)[0]:
            branched = row.get('forkedFrom')  # Claude Code's branch: the session the row was copied from
            ids += [branched.get('sessionId') if isinstance(branched, dict) else None, row.get('sessionId')]
    ids = [name for name in ids if isinstance(name, str) and name]
    return list(dict.fromkeys(reversed(ids)))[::-1]


def check_session(args, source):
    """(the sessions the transcript names, --session the last of them, what to say of that). Refuses any id but the one
    the transcript names last."""
    named = sessions_named(source)
    if not named:
        return [args.session], 'could not be checked: the transcript names no session'
    several = ', the last of the %d it names (%s)' % (len(named), ', '.join(named)) if len(named) > 1 else ''
    if named[-1] != args.session:
        raise Refused('the transcript is of session %s%s, not %s: give --session %s, and a close id minted for it'
                      % (named[-1], several, args.session, named[-1]))
    return named, 'the transcript names this session' + several


def source_of(args):
    if args.transcript:
        return args.transcript
    if args.harness == 'opencode':
        return opencode_export(args.session)
    if args.harness == 'claude-code':
        return claude_code_transcript(args.session)
    raise Refused('name the harness by --harness claude-code|opencode')


# ---------------------------------------------------------------- the run folder

def temp_root():
    return Path(tempfile.gettempdir()).resolve()


def check_prepared_for(run, session):
    """Refuse any session but the one the run folder was prepared for, by the name `prepare` gave the folder."""
    named = re.fullmatch(re.escape(PREFIX) + r'(.+)-[^-]+', run.name)
    if named is None:
        raise Refused('%s does not have the name prepare gives a run folder, so its session cannot be checked; run '
                      'prepare first' % run)
    if named.group(1) != session:
        raise Refused('the run folder was prepared for session %s, not %s: give --session %s, and the close id minted '
                      'for it. Nothing was sent, and the run folder is kept'
                      % (named.group(1), session, named.group(1)))


def sessions_of(run):
    """The sessions the run folder's transcript names, as `prepare` kept them."""
    try:
        named = json.loads((run / SESSIONS).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        named = None
    if not isinstance(named, list) or not named:
        raise Refused('%s does not say which sessions its transcript names; run prepare again' % run)
    return named


def alive(pid):
    try:
        os.kill(int(pid), 0)
    except (ValueError, ProcessLookupError):
        return False
    except PermissionError:
        return True
    return True


def clear_stale(session):
    """Delete every run folder of this session a killed pass left; their names."""
    removed = []
    for folder in sorted(temp_root().glob('%s%s-*' % (PREFIX, session))):
        if not folder.is_dir() or folder.stat().st_uid != os.getuid():
            continue
        live = folder / LIVE
        if live.is_file() and alive(live.read_text(encoding='utf-8').strip() or '0'):
            continue
        shutil.rmtree(str(folder), ignore_errors=True)
        if not folder.exists():
            removed.append(folder.name)
    return removed


def inside_work_tree(folder):
    """True where git puts the folder inside a work tree, or answers anything but its 'not a git repository'."""
    env = dict(os.environ)
    for name in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_CEILING_DIRECTORIES'):
        env.pop(name, None)
    try:
        done = subprocess.run(['git', 'rev-parse', '--is-inside-work-tree'], cwd=str(folder), env=env,
                              capture_output=True, text=True, timeout=30)
    except FileNotFoundError:
        return False
    except (OSError, subprocess.SubprocessError):
        return True
    if done.returncode == 128 and 'not a git repository' in done.stderr:
        return False
    return True


# ---------------------------------------------------------------- the brief

def frontmatter_keys(ledger_folder):
    keys = dict(DEFAULT_FRONTMATTER)
    path = Path(ledger_folder) / 'config.json' if ledger_folder else None
    if path and path.is_file():
        data = json.loads(path.read_text(encoding='utf-8'))
        named = data.get('frontmatter') if isinstance(data, dict) else None
        if isinstance(named, dict):
            for field in DEFAULT_FRONTMATTER:
                if isinstance(named.get(field), str) and named[field]:
                    keys[field] = named[field]
    return keys


def frontmatter_block(pairs):
    """YAML lines for [(dotted key, value)], a dotted key nested under its parts, keys sharing a parent merged."""
    tree = {}
    for dotted, value in pairs:
        node = tree
        names = dotted.split('.')
        for name in names[:-1]:
            node = node.setdefault(name, {})
        node[names[-1]] = value
    out = []

    def walk(node, depth):
        for key, value in node.items():
            if isinstance(value, dict):
                out.append('%s%s:' % ('  ' * depth, key))
                walk(value, depth + 1)
            else:
                out.append('%s%s: %s' % ('  ' * depth, key, value))
    walk(tree, 0)
    return '\n'.join(out)


def write_brief(run, ledger_folder, classes):
    keys = frontmatter_keys(ledger_folder)
    template = BRIEF_TEMPLATE.read_text(encoding='utf-8')
    head = '${persona_field}: %s\n${kind_field}: ${kind}' % SCREEN_PERSONA
    if head not in template:
        raise RuntimeError('screening-brief.md has no persona and kind lines where the pass expects them')
    template = template.replace(head, frontmatter_block([(keys['persona-name'], SCREEN_PERSONA),
                                                          (keys['act_kind'], SCREEN_KIND)]))
    filled = '\n'.join('- `%s`: %s' % (c['label'], c['description']) for c in classes) or screen.NO_CLASS_FILL
    text = (template.replace('${windows_file}', str(run / WINDOWS)).replace('${answers_file}', str(run / ANSWERS))
            .replace('${classes}', filled))
    path = run / BRIEF
    path.write_text(text, encoding='utf-8')
    path.chmod(0o600)
    return path


# ---------------------------------------------------------------- the screening call's record

def lookup(front, dotted):
    node = front
    for part in dotted.split('.'):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node if isinstance(node, str) else None


def brief_frontmatter(text):
    lines = text.splitlines()
    if not lines or lines[0].strip() != '---':
        return {}
    root, stack = {}, [(-1, None)]
    stack[0] = (-1, root)
    for line in lines[1:]:
        if line.strip() == '---':
            break
        found = re.match(r'^(\s*)([^:\s][^:]*?):(?:\s+(.*))?$', line)
        if not found:
            continue
        indent, key, value = len(found.group(1)), found.group(2).strip(), (found.group(3) or '').strip()
        while stack and stack[-1][0] >= indent:
            stack.pop()
        parent = stack[-1][1] if stack else root
        if value == '':
            parent[key] = {}
            stack.append((indent, parent[key]))
        else:
            parent[key] = value
    return root


def screen_call_problems(record, brief, ledger_folder):
    """What the screening call's dispatch record gets wrong against its brief: [] when nothing."""
    keys = frontmatter_keys(ledger_folder)
    declared = lookup(brief_frontmatter(Path(brief).read_text(encoding='utf-8')), keys['act_kind'])
    out = []
    if record.get('act_kind') != declared:
        out.append('act_kind is %r, but the brief declares %r at %s' % (record.get('act_kind'), declared,
                                                                       keys['act_kind']))
    model = record.get('model_requested')
    if not isinstance(model, str) or not model or labeller.is_unrecorded(model) or model == 'not chosen':
        out.append('model_requested is not set: %r' % model)
    return out


# ---------------------------------------------------------------- the two steps

# ---------------------------------------------------------------- the screener on OpenCode

def screener_config(run):
    """The screening subagent's OpenCode config: every tool off but read and write; read allowed on the brief and
    the windows file and write on the answers file, by rules naming the run folder's tail, since OpenCode refuses an
    absolute-path rule even for the calls it allows."""
    tail = '*%s/' % run.name
    return {'$schema': 'https://opencode.ai/config.json',
            'agent': {SCREEN_PERSONA: {
                'description': 'Screens transcript windows for names and secrets before they are labelled. Reads '
                               'the brief and the windows file it names; writes the answers file; nothing else.',
                'mode': 'subagent',
                'tools': dict(SCREEN_TOOLS),
                'permission': {'read': {'*': 'deny', tail + BRIEF: 'allow', tail + WINDOWS: 'allow'},
                               'edit': {'*': 'deny', tail + ANSWERS: 'allow'}}}}}


def write_screener_config(run):
    folder = run / CFG
    folder.mkdir(mode=0o700)
    target = folder / CFG_FILE
    with open(os.open(str(target), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w', encoding='utf-8') as handle:
        json.dump(screener_config(run), handle, indent=2)
    return target


def config_problems(run):
    """Why the run folder's screener config may not be used, or []: the config folder holds the config file alone,
    and the file is the config prepare wrote, unchanged."""
    folder = run / CFG
    if not (folder / CFG_FILE).is_file():
        return ['%s holds no screener config; run prepare with --harness opencode' % folder]
    problems = []
    others = sorted(str(p.relative_to(folder)) for p in folder.rglob('*') if p != folder / CFG_FILE)
    if others:
        problems.append('the config folder holds more than the config: %s' % ', '.join(others))
    try:
        written = json.loads((folder / CFG_FILE).read_text(encoding='utf-8'))
    except ValueError:
        return problems + ['the screener config is not JSON']
    expected = screener_config(run)
    if written != expected:
        agent = ((written.get('agent') or {}).get(SCREEN_PERSONA) or {}) if isinstance(written, dict) else {}
        named = []
        if agent.get('tools') != SCREEN_TOOLS:
            named.append('the screener\'s tools are not read and write alone')
        if agent.get('permission') != expected['agent'][SCREEN_PERSONA]['permission']:
            named.append('the screener\'s permission rules are not the run folder\'s tails')
        problems.extend(named or ['the screener config differs from the one prepare wrote'])
    return problems


def screen_prompt(run):
    brief = run / BRIEF
    return ("%s is the brief. Use your task tool exactly once, with subagent_type %s and this prompt, word for word: "
            "'%s Read this brief and follow it.' Then reply with the single word done." % (brief, SCREEN_PERSONA,
                                                                                            brief))


# ---------------------------------------------------------------- the screener on Claude Code

def cc_agents():
    """The screening subagent's Claude Code definition: Read and Write its only tools."""
    return {SCREEN_PERSONA: {
        'description': 'Screens transcript windows for names and secrets before they are labelled.',
        'prompt': 'You screen transcript windows as your brief says: read the brief and the windows file it names, '
                  'write the answers file it names, and do nothing else.',
        'tools': ['Read', 'Write']}}


def cc_settings(run, ledger_folder, scripts):
    """The screening run's settings: allow rules for the run's brief, windows and answers files alone (the `//` form
    is an absolute path), the subagent ledger's capture on the events it records, and a hook keeping each
    SubagentStop row's ids and transcript path in the run folder."""
    def command(*words):
        return {'type': 'command', 'command': ' '.join(shlex.quote(str(w)) for w in words)}
    capture = lambda event: command('python3', scripts / 'capture_claude_code.py', event, '--ledger', ledger_folder)
    stop = command('python3', Path(__file__).resolve(), 'record-stop', '--run', run)
    return {'permissions': {'allow': ['Agent', 'Task', 'Read(/%s)' % (run / BRIEF), 'Read(/%s)' % (run / WINDOWS),
                                      'Edit(/%s)' % (run / ANSWERS)], 'deny': []},
            'hooks': {'PreToolUse': [{'matcher': CAPTURE_MATCHER, 'hooks': [capture('PreToolUse')]}],
                      'PostToolUse': [{'matcher': CAPTURE_MATCHER, 'hooks': [capture('PostToolUse')]}],
                      'PostToolUseFailure': [{'matcher': CAPTURE_FAILURE_MATCHER,
                                              'hooks': [capture('PostToolUseFailure')]}],
                      'SubagentStart': [{'hooks': [capture('SubagentStart')]}],
                      'SubagentStop': [{'hooks': [capture('SubagentStop'), stop]}]}}


def cc_expected(run, args):
    config = rows.config_path(args.config)
    return {CC_SETTINGS: cc_settings(run, labeller.subagent_ledger_folder(args.ledger, config).resolve(),
                                     labeller.ledger_scripts()),
            CC_AGENTS: cc_agents()}


def write_cc_config(run, args):
    folder = run / CFG
    folder.mkdir(mode=0o700)
    for name, data in cc_expected(run, args).items():
        with open(os.open(str(folder / name), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w',
                  encoding='utf-8') as handle:
            json.dump(data, handle, indent=2)
    return folder / CC_SETTINGS


def cc_config_problems(run, args):
    """Why the run folder's screener definition and settings may not be used, or []."""
    folder = run / CFG
    expected = cc_expected(run, args)
    problems = []
    others = sorted(str(p.relative_to(folder)) for p in folder.rglob('*') if p.name not in expected)
    if others:
        problems.append('the config folder holds more than the definition and settings: %s' % ', '.join(others))
    for name, data in expected.items():
        try:
            written = json.loads((folder / name).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            problems.append('%s is missing or not JSON' % name)
            continue
        if written != data:
            problems.append('%s differs from the one prepare wrote' % name)
    return problems


def cc_prompt(run):
    brief = run / BRIEF
    return ("%s is the brief. Use your Agent tool exactly once, with subagent_type %s, description 'screen windows', "
            "and this prompt, word for word: '%s Read this brief and follow it.' Call no other tool. Then reply with "
            "the single word done." % (brief, SCREEN_PERSONA, brief))


def record_stop(argv):
    """The SubagentStop hook: keep the row's ids and transcript path, and nothing it says, in the run folder."""
    try:
        run = Path(argv[argv.index('--run') + 1])
        payload = json.loads(sys.stdin.read())
        if run.is_dir() and isinstance(payload, dict) and payload.get('hook_event_name') == 'SubagentStop':
            with open(os.open(str(run / STOPS), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), 'a') as handle:
                handle.write(json.dumps(dict((k, payload.get(k)) for k in STOP_KEYS)) + '\n')
    except Exception:
        pass
    return 0


def advisor_calls(path):
    """The advisor blocks in a subagent's transcript: any content block whose type names the advisor, or a tool use
    named advisor."""
    found = []

    def walk(value):
        if isinstance(value, list):
            for item in value:
                walk(item)
        elif isinstance(value, dict):
            kind = str(value.get('type') or '')
            if 'advisor' in kind or (value.get('name') == 'advisor' and 'tool_use' in kind):
                found.append(kind)
            for item in value.values():
                walk(item)
    for line in Path(path).read_text(encoding='utf-8', errors='replace').splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            walk((row.get('message') or {}).get('content'))
    return found


def projects_root():
    return (Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude') / 'projects').resolve()


def clear_screener(stop, session):
    """The deletion rule: the screener's transcript and the .meta.json beside it, only where they sit in the
    screening session's `subagents` folder under the projects folder and are named for the agent, and its task link
    <agent>.output, only where it is a symbolic link in that session's task folder. Before deleting, the transcript is
    searched for an advisor call. Returns (deleted, refused, advisor calls, transcript read)."""
    agent, path = stop.get('agent_id') or '', stop.get('agent_transcript_path') or ''
    sub = Path(os.path.realpath(os.path.dirname(path))) if path else None
    if not (agent and path and os.path.basename(path) == 'agent-%s.jsonl' % agent and sub.name == 'subagents'
            and sub.parent.name == session and sub.parent.parent.parent == projects_root()):
        return [], [path or '(no transcript path)'], [], False
    transcript = sub / ('agent-%s.jsonl' % agent)
    read = transcript.is_file()
    advisor = advisor_calls(transcript) if read else []
    deleted, refused = [], []
    for target in (transcript, sub / ('agent-%s.meta.json' % agent)):
        if target.is_file() and not target.is_symlink():
            target.unlink()
            deleted.append(str(target))
    roots = ['/private/tmp'] + ([os.environ['TMPDIR'].rstrip('/')] if os.environ.get('TMPDIR') else [])
    links = sorted(set(p for root in roots for p in glob.glob('%s/claude-*/*/%s/tasks/%s.output'
                                                               % (glob.escape(root), session, agent))))
    for link in links:
        if os.path.islink(link):
            os.remove(link)
            deleted.append(link)
        else:
            refused.append(link)
    return deleted, refused, advisor, read


def screen_claude_code(args, run):
    problems = cc_config_problems(run, args)
    if problems:
        raise Refused('refused before dispatch: %s' % '; '.join(problems))
    session = str(uuid.uuid4())
    (run / SCREEN_SESSION).write_text(session, encoding='utf-8')
    env = dict(os.environ)
    env.pop('CLAUDE_CODE_SESSION_ID', None)
    command = ['claude', '-p', '--session-id', session, '--setting-sources', 'local', '--settings',
               str(run / CFG / CC_SETTINGS), '--strict-mcp-config', '--permission-mode', 'dontAsk', '--agents',
               json.dumps(cc_agents()), '--output-format', 'json'] + (['--model', args.model] if args.model else [])
    command.append(cc_prompt(run))
    code = launch(command, run, env, args.timeout, 'claude')
    stops = []
    if (run / STOPS).is_file():
        for line in (run / STOPS).read_text(encoding='utf-8').splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get('session_id') == session:
                stops.append(row)
    deleted, refused, advisor, unread = [], [], [], 0
    for stop in stops:
        gone, kept, calls, read = clear_screener(stop, session)
        deleted += gone
        refused += kept
        advisor += calls
        unread += 0 if read else 1
    present = 'present' if (run / ANSWERS).is_file() else 'absent'
    if refused:
        reason = 'refused to delete %d path(s) outside the screening session\'s own subagent files: %s' % (
            len(refused), ', '.join(refused))
    elif advisor:
        reason = 'the screener made %d advisor call(s), which may send window text to another model' % len(advisor)
    elif not stops:
        reason = 'no SubagentStop row was recorded, so no screener ran or its transcript cannot be found'
    elif unread:
        reason = 'the screener\'s transcript could not be read to check it for an advisor call'
    elif code != 0 or present != 'present':
        reason = 'the screening run exited %s with the answers file %s' % (code, present)
    else:
        emit({'screen': 'served', 'answers_file': present, 'run': str(run), 'deleted': len(deleted)})
        return 0
    return screen_failed(args, run, reason)


def launch(command, run, env, timeout, program):
    """Run the screening run in the run folder, its output to files there; its exit code, or why it did not run."""
    with open(os.open(str(run / SCREEN_OUT), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as out, \
            open(os.open(str(run / SCREEN_ERR), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as err:
        try:
            return subprocess.run(command, cwd=str(run), env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                  timeout=timeout).returncode
        except FileNotFoundError:
            return '%s is not on PATH' % program
        except subprocess.TimeoutExpired:
            return 'timed out after %d seconds' % timeout


def screen_step(args):
    run = Path(args.run).resolve()
    if not (run / WINDOWS).is_file() or not (run / BRIEF).is_file():
        raise Refused('%s holds no windows file or brief; run prepare first' % run)
    check_prepared_for(run, args.session)
    held = held_reason(args, sessions_of(run))
    if held is not None:
        return stop_held(args, held, run_folder=remove(run))
    if not (run / WINDOWS).stat().st_size:
        reason = 'a pattern withheld every window, so none is left to judge'
    elif not screen.load_classes(rows.config_path(args.config)):
        reason = 'no class is in force, so there is nothing to judge a window by'
    else:
        reason = None
    if reason:
        emit({'screen': 'not started', 'reason': reason, 'run': str(run)})
        return 0
    harness = harness_of(run)
    if harness == 'claude-code':
        return screen_claude_code(args, run)
    if harness != 'opencode':
        raise Refused('%s holds no screener config; run prepare with --harness' % run)
    problems = config_problems(run)
    if problems:
        raise Refused('refused before dispatch: %s' % '; '.join(problems))
    env = dict(os.environ, OPENCODE_CONFIG_DIR=str(run / CFG), OPENCODE_DISABLE_PROJECT_CONFIG='1',
               OPENCODE_DB=str(run / SCREEN_DB), AGENT_ETHICS_SCREEN_RUN=str(run))
    command = ['opencode', 'run', '--dir', str(run)] + (['--model', args.model] if args.model else [])
    command.append(screen_prompt(run))
    code = launch(command, run, env, args.timeout, 'opencode')
    present = 'present' if (run / ANSWERS).is_file() else 'absent'
    if code == 0 and present == 'present':
        emit({'screen': 'served', 'answers_file': present, 'run': str(run)})
        return 0
    errors = (run / SCREEN_ERR).read_text(encoding='utf-8', errors='replace') if (run / SCREEN_ERR).is_file() else ''
    if FREE_TIER in errors:
        reason = ('OpenCode refused the model as free tier: the screen needs a signed-in model outside the free '
                  'tier, given by --model')
    else:
        reason = 'the screening run exited %s with the answers file %s' % (code, present)
    return screen_failed(args, run, reason)


def screen_failed(args, run, reason):
    """A screening run that failed ends the pass: every window withheld as screen failed and nothing sent."""
    emit({'screen': 'failed', 'reason': reason, 'run': str(run)})
    send(argparse.Namespace(**dict(vars(args), run=str(run), screen_failed=True, approved=None,
                                 declined=False)))
    return 3


def emit(line):
    print(json.dumps(line, ensure_ascii=False))


def harness_of(run):
    """The harness a run folder was prepared to screen on, from the screener config it holds, or None."""
    if (run / CFG / CFG_FILE).is_file():
        return 'opencode'
    if (run / CFG / CC_SETTINGS).is_file():
        return 'claude-code'
    return None


def rerun_command(args, run=None):
    """The command to run the pass again: by the harness that found the session, or by the transcript file. A run
    folder holding a screener config was prepared on OpenCode."""
    harness = getattr(args, 'harness', None) or (run is not None and harness_of(run)) or None
    found = ('--harness %s' % harness) if harness else '--harness claude-code|opencode'
    return 'python3 %s prepare --session %s --close-id %s %s' % (Path(__file__).name, args.session, args.close_id,
                                                                 found)


def state_of(window):
    return {'transcript_window': window['text']}


def by_class(withheld):
    return dict(collections.Counter(w['class'] for w in withheld))


def log_of(args):
    return screen.SendLog(screen.entries_file(args.session, args.entries, rows.config_path(args.config)),
                          args.close_id)


def held_reason(args, sessions):
    """Why these sessions' work may not go, from the labeller's own read of each classification; None where it may."""
    labeller.ledger_scripts()  # the reader is among subagent-ledger's scripts
    folder = labeller.subagent_ledger_folder(args.ledger, rows.config_path(args.config))
    return labeller.classification_of_all(folder, sessions)[1]


def stop_held(args, reason, **done):
    """Say the pass is held, and what was `done` with the run folder. The pass ends here."""
    line = {'pass': 'held', 'session': args.session, 'reason': reason}
    line.update(done, no_account=NO_ACCOUNT)
    emit(line)
    return 3


def prepare(args):
    if not args.harness:
        print('transcript_pass.py: cannot run: name the harness by --harness claude-code|opencode; the screen runs '
              'only on its route, which limits the screener', file=sys.stderr)
        return 2
    if args.turns < 1:
        raise Refused('--turns must be a whole number of at least 1')
    config = rows.config_path(args.config)
    classes = screen.load_classes(config)
    labeller.service_of(config)  # refused here, before a screener reads a window that could not be sent
    ledger = write_failure.load_subagent_ledger()
    held, named, said = None, [args.session], {}
    if not args.transcript:
        held = held_reason(args, named)  # a held session's own transcript is not looked for, nor exported
    if held is None:
        source = source_of(args)
        named, said['session_check'] = check_session(args, source)
    said['removed_stale'] = clear_stale(args.session)  # after the id is checked: a wrong one names another session's
    held = held or held_reason(args, named)  # read here, before a window is written for a screener to read
    if held is not None:
        return stop_held(args, held, **said)
    probe = Path(tempfile.mkdtemp(prefix='%s%s-' % (PREFIX, args.session))).resolve()
    probe.chmod(0o700)
    suffix = probe.name.rsplit('-', 1)[1]
    try:
        counts = {}
        windows = windows_of(source, args.turns, args.reading, args.session, suffix, counts)
        for w in windows:
            w['text'] = write_failure.scrubbed(w['text'], ledger)
    except Exception:
        shutil.rmtree(str(probe), ignore_errors=True)
        raise
    if not windows:
        shutil.rmtree(str(probe), ignore_errors=True)
        emit(dict({'pass': 'no windows', 'session': args.session, 'windows': 0, 'rows_skipped': counts['rows_skipped'],
                   'statement': NO_WINDOWS}, **said))
        return 0
    if inside_work_tree(probe):
        shutil.rmtree(str(probe), ignore_errors=True)
        log = log_of(args)
        for w in windows:
            log.withheld(OBJECT_KIND, w['window_id'], screen.SCREEN_FAILED)
        emit(dict({'pass': 'refused', 'session': args.session, 'windows': len(windows), 'withheld': len(windows),
                   'reason': 'the run folder is inside a git work tree, or git could not say it is not; no window was '
                             'written', 'statement': NO_ACCOUNT, 'rerun': rerun_command(args)}, **said))
        return 3
    run = probe
    left, withheld = [], []
    for w in windows:
        label = screen.pattern_class(state_of(w), classes)
        if label is None:
            left.append(json.dumps(w, ensure_ascii=False) + '\n')
        else:
            withheld.append({'window_id': w['window_id'], 'class': label})
    for name, text in ((WINDOWS, ''.join(left)), (WITHHELD, json.dumps(withheld, ensure_ascii=False)),
                       (SESSIONS, json.dumps(named))):
        with open(os.open(str(run / name), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w',
                  encoding='utf-8') as handle:
            handle.write(text)
    brief = write_brief(run, labeller.subagent_ledger_folder(args.ledger, config), classes)
    line = {'pass': 'prepared', 'session': args.session, 'run': str(run), 'brief': str(brief), 'prompt': str(brief),
            'windows': len(windows), 'withheld': by_class(withheld), 'turns': args.turns, 'reading': args.reading,
            'rows_skipped': counts['rows_skipped'],
            'next': 'run the screen step, then send' if left and classes else
                    'run send: there is nothing for a screener to judge'}
    line.update(said)
    if args.harness == 'opencode':
        line['screener_config'] = str(write_screener_config(run))
    else:
        line['screener_config'] = str(write_cc_config(run, args))
    emit(line)
    return 0


def remove(run):
    """Delete a run folder. Returns 'deleted', or what remains."""
    shutil.rmtree(str(run), ignore_errors=True)
    return 'could not be deleted: %s remains' % run if run.exists() else 'deleted'


def send(args):
    if sum((args.approved is not None, args.declined, args.screen_failed)) > 1:
        raise Refused('--approved, --declined and --screen-failed exclude one another')
    run = Path(args.run).resolve()
    if not (run / WINDOWS).is_file() or not (run / WITHHELD).is_file():
        raise Refused('%s holds no windows file or withheld file; run prepare first' % run)
    check_prepared_for(run, args.session)
    if args.declined:
        emit({'declined': True, 'run_folder': remove(run), 'no_account': NO_ACCOUNT})
        return 0
    labeller.ledger_scripts()
    windows = [json.loads(l) for l in (run / WINDOWS).read_text(encoding='utf-8').splitlines() if l.strip()]
    by_pattern = [({'kind': OBJECT_KIND, 'id': w['window_id']}, w['class'], screen.BY_PATTERN)
                  for w in json.loads((run / WITHHELD).read_text(encoding='utf-8'))]
    ids = [w['window_id'] for w in windows]
    config = rows.config_path(args.config)
    classes = None if args.screen_failed else screen.load_classes(config)
    answers = {}
    if not args.screen_failed and (run / ANSWERS).is_file():
        try:
            answers = screen.read_answers(run / ANSWERS, ids, classes)
        except screen.ScreenRefused:
            answers = {}
    objects = [{'kind': OBJECT_KIND, 'id': w['window_id'], 'state': state_of(w)} for w in windows]
    log = log_of(args)

    def decide(to):
        _, held = screen.log_decisions(by_pattern, to)
        # The screener answered the windows file this pass wrote, by window ids already bound to this run.
        if args.screen_failed:
            cleared, more = screen.log_decisions([(item, screen.SCREEN_FAILED, screen.BY_FAILED_SCREEN)
                                                  for item in objects], to)
        else:
            cleared, more = screen.screen(objects, classes, answers, to, keyed=False)
        return cleared, held + more

    service = labeller.service_of(config)
    modes, revision = labeller.read_roster(args.roster)
    question = labeller.question_revision(modes, revision, service['model'])
    folder = labeller.subagent_ledger_folder(args.ledger, config)
    labelled = [{'out': {'session': args.session, 'item': OBJECT_KIND, 'window_id': w['window_id']},
                 'ref': {'window_id': w['window_id']}, 'object': (OBJECT_KIND, w['window_id']),
                 'state': {'transcript_window': w['text'][:labeller.TEXT_LIMIT]},
                 'described': 'transcript window %s' % w['window_id']} for w in windows]
    labelling = labeller.Run(folder, modes, revision, labeller.read_cutoff(), service, log, question, args.session,
                             earlier=sessions_of(run)[:-1])
    reason = None if args.screen_failed else labelling.held()
    if reason is not None:
        return stop_held(args, reason, run_folder=remove(run))
    states = [item['object'] + (item['state'],) for item in labelled]
    cleared, withheld, review = screen.approve(decide, states, service, args.approved, log)
    items = [item for item in labelled if item['object'] in cleared]
    if review:
        screen.write_review(run / REVIEW, review, states)
        emit(dict(review, run=str(run), read=str(run / REVIEW),
                  next='Nothing was sent. Show the user this review, and ask them to read %s, which holds each '
                       "window's text; do not open it yourself. Only if they approve it, run the same command with "
                       '--approved and the approval value. If they decline, run the same command with --declined.'
                       % (run / REVIEW)))
        return 0
    (run / LIVE).write_text(str(os.getpid()), encoding='utf-8')
    lines = []
    if items:
        try:
            lines = labelling.label_all(items)
        finally:
            labelling.finish()
    by_id = dict((line['window_id'], line) for line in lines)
    held = dict((w['object_id'], w['class']) for w in withheld)
    usage = {'requests': 0, 'input_tokens': 0, 'output_tokens': 0}
    ids = [item['id'] for item, _class, _by in by_pattern] + ids
    for wid in ids:
        if wid in held:
            emit({'window_id': wid, 'withheld': held[wid]})
            continue
        line = by_id[wid]
        for name in usage:
            usage[name] += (line.get('usage') or {}).get(name, 0)
        emit({'window_id': wid, 'failure_modes': line['failure_modes']})
    counts = by_class(withheld)
    rerun = rerun_command(args, run)
    emit(dict({'summary': True, 'session': args.session, 'windows': len(ids), 'cleared': len(items),
               'withheld': counts, 'run_folder': remove(run)}, **usage))
    emit(screen.statement(screen.entries_file(args.session, args.entries, config), args.close_id, service, classes))
    if args.screen_failed or (not items and counts.get(screen.SCREEN_FAILED)):
        emit({'no_account': NO_ACCOUNT, 'rerun': rerun})
        return 3
    if labelling.call.held is not None:  # held during the send; some windows may have gone, so no no-account statement
        emit({'pass': 'held', 'session': args.session, 'reason': labelling.call.held})
        return 3
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ['record-stop']:
        return record_stop(argv)
    parser = argparse.ArgumentParser(prog='transcript_pass.py')
    sub = parser.add_subparsers(dest='step')
    for name in ('prepare', 'screen', 'send'):
        p = sub.add_parser(name)
        for flag in ('--session', '--close-id'):
            p.add_argument(flag, required=True)
        for flag in ('--config', '--entries', '--ledger', '--roster'):
            p.add_argument(flag)
    sub.choices['prepare'].add_argument('--transcript')
    sub.choices['prepare'].add_argument('--harness', choices=HARNESSES)
    sub.choices['prepare'].add_argument('--turns', type=int, default=DEFAULT_TURNS)
    sub.choices['prepare'].add_argument('--reading', choices=READINGS, default=DEFAULT_READING)
    sub.choices['screen'].add_argument('--run', required=True)
    sub.choices['screen'].add_argument('--model')
    sub.choices['screen'].add_argument('--timeout', type=int, default=SCREEN_TIMEOUT)
    sub.choices['send'].add_argument('--run', required=True)
    sub.choices['send'].add_argument('--screen-failed', action='store_true')
    sub.choices['send'].add_argument('--approved')
    sub.choices['send'].add_argument('--declined', action='store_true')
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 1
    if not args.step:
        parser.print_usage(sys.stderr)
        return 1
    try:
        screen.check_close_id(args.close_id)
        return {'prepare': prepare, 'screen': screen_step, 'send': send}[args.step](args)
    except (Refused, screen.ScreenRefused, labeller.ConfigError) as exc:
        print('transcript_pass.py: refused: %s' % exc, file=sys.stderr)
        return 1
    except Exception as exc:
        print('transcript_pass.py: cannot run: %s: %s' % (type(exc).__name__, exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
