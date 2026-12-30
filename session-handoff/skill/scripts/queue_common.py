"""The task queue as every step reads it: its entries, the postscript verb table and each entry's custody.

It stands here so that the handover and review steps read the queue without importing a script of the close step. A
module, not a script: it is imported, never run, records no run time and does nothing at import.

    queue_entries(text)         every entry of the queue: its heading, fields and postscript lines
    read_custody(items)         what an entry's lines say about custody, read by the verb table
    classify(text)              a postscript's verb and class, by VERBS, the longest matching verb first
    last_group, figure_of       a postscript's session id and role
    unread_taking(...)          this session's own taking postscript that read_custody did not read as its
    own_completion(...)         the entry's latest custody postscript is this session's own completion
    closed_this_close(...)      ... or its completion or re-hand stamped at or after this close's start
    unquote(value)              a queue field's value without quotes, or None for an empty one
    queue_goal(held)            the primary held task's queue `summary:`, or `none (no queued task)`
    load_succession()           `succession.py`, loaded as a module
"""

import importlib.util
import re

import close_common as common
import paths
from close_stamp import CannotRun


# ------------------------------------------------------------------ the queue's file

# The Contents categories, in order, each with its heading's words.
CONTENTS = (('Open', 'never started.'), ('Awaiting pickup', 'nobody has taken it.'),
            ('Held', 'a session has it now.'), ('Awaiting survey', 'the work is done; the user has not yet closed the task for good.'))


def empty_queue():
    """The text of a queue holding no entry: what a repository with none is read as, and what its first close makes."""
    contents = '\n'.join(f'**{name}** — {words}\n' for name, words in CONTENTS)
    return f"""# Session handoff queue

## Contents

The Contents lists live entries only: `- <task-id> — <who> — <time>`.

{contents}
---

One entry for each task.
"""


def queue_text():
    """The queue as it stands, or an empty one where the repository has none yet."""
    return paths.QUEUE.read_text(encoding='utf-8') if paths.QUEUE.is_file() else empty_queue()


# ------------------------------------------------------------------ the queue and its postscripts, from close_facts.py

# The verb table: 33 verbs in eight classes. Each row is (verb, class, how it
# is matched). A plain verb matches the start of the postscript; a pattern is a regular expression
# matched at the start.
RELEASED, TAKEN, REVERTED = 'custody, released', 'custody, taken', 'custody, reverted'
SURVEY, RETIRED = 'state, awaiting survey', 'state, retired'
FLAG, PEER, WORK = 'flag', 'peer', 'work'
CUSTODY_CLASSES = (RELEASED, TAKEN, REVERTED, SURVEY, RETIRED)
VERBS = (
    ('opened by', RELEASED, None),
    ('opened at pickup by', RELEASED, None),
    ('handed to', RELEASED, None),
    ('re-handed to', RELEASED, None),
    ('re-routed from <a> to', RELEASED, r're-routed from \S+ to\b'),
    ('picked up by', TAKEN, None),
    # A session that opens a task it is itself working; the holder
    # is the session id in its parentheses, as for `picked up by`.
    ('opened and held by', TAKEN, None),
    ('re-hand rescinded by', REVERTED, None),
    ('completed by … awaiting survey', SURVEY, r'completed by\b.*\bawaiting survey'),
    ('superseded by', RETIRED, None),
    ('folded by', RETIRED, None),
    ('on hold by', FLAG, None),
    ('held by', FLAG, None),
    ('hold lifted by', FLAG, None),
    ('peer close recorded by', PEER, None),
    ('peer-closed by', PEER, None),
    ('peer-linked by', PEER, None),
    ('peer-amended by', PEER, None),
    ('amended by', WORK, None),
    ('corrected by', WORK, None),
    ('record corrected by', WORK, None),
    ('session-close by', WORK, None),
    ('self-handoff by', WORK, None),
    ('commissioned by', WORK, None),
    ('evidence added by', WORK, None),
    ('delivered by', WORK, None),
    ('built by', WORK, None),
    ('widened by', WORK, None),
    ('continued by', WORK, None),
    ('continued post-close by', WORK, None),
    ('recorded as predecessor by', WORK, None),
    ('survey deferred by', WORK, None),
    ('status clarified by', WORK, None),
)
# Longest verb first, so `opened at pickup by` is tried before `opened by`.
ORDERED = sorted(VERBS, key=lambda row: len(row[0]), reverse=True)
HOLD_SET, HOLD_CLEAR = ('on hold by', 'held by'), ('hold lifted by',)

STAMPED = re.compile(r' @ \d{4}-\d\d-\d\d')
GROUP = re.compile(r'\(([^)]*)\)')
FIGURE_BEFORE_GROUP = re.compile(r'(\S+) \(')
STAMP_AT = re.compile(r' @ (\S+)')
# Where a postscript's action ends: its session id stands before its time, and before any note.
BEFORE_TIME_OR_NOTE = re.compile(r' @ | — ')
HEADING = re.compile(r'^###\s+(?P<text>.+?)\s*$')


FIELD = re.compile(r'^-\s+(?P<name>[A-Za-z][A-Za-z0-9_-]*):[ \t]*(?P<value>.*)$')
ITEM = re.compile(r'^\s+-\s+(?P<text>.*)$')


def classify(text):
    """(verb, class) for a postscript's leading verb phrase, or (None, None)."""
    for verb, kind, pattern in ORDERED:
        if pattern is not None:
            if re.match(pattern, text):
                return verb, kind
        elif text.startswith(verb):
            return verb, kind
    return None, None


def queue_entries(text):
    """Every entry of the queue: a `###` heading whose block carries `task-id:`, in file order."""
    entries, current = [], None
    for line in text.splitlines():
        heading = HEADING.match(line)
        if heading:
            current = {'heading': heading.group('text').strip('~ ').strip(), 'fields': {},
                       'items': [], 'in_postscripts': False}
            entries.append(current)
            continue
        if current is None:
            continue
        field = FIELD.match(line)
        if field and not line.startswith(' '):
            name = field.group('name')
            current['fields'].setdefault(name, field.group('value').strip())
            current['in_postscripts'] = name == 'postscripts'
            continue
        if current['in_postscripts']:
            # Each line is read on its own: a wrapped postscript's second line carries no
            # stamp, so it is a note, as any free-text line is.
            if not line.strip():
                continue
            if not line.startswith((' ', '\t')):
                current['in_postscripts'] = False
                continue
            # A bullet is kept as its text; any other line keeps its indent, which marks it as a
            # note however it reads: only a bullet carrying a stamp is a postscript.
            item = ITEM.match(line)
            current['items'].append(item.group('text').strip() if item else line.rstrip())
    return [e for e in entries if e['fields'].get('task-id')]


def read_custody(items):
    """Walk an entry's lines in order; return what they say about custody and what they hold."""
    # Categories by the queue's own Contents names (session-handover/queue-rules.md).
    state = {'holder': None, 'category': 'Open', 'on-hold': False, 'peers': []}
    before_rehand = None
    last_custody = -1
    postscripts, notes, unknown = [], 0, []
    for index, text in enumerate(items):
        if text[:1].isspace() or not STAMPED.search(text):
            notes += 1
            continue
        verb, kind = classify(text)
        postscripts.append((index, text, verb, kind))
        if kind is None:
            unknown.append((index, text))
            continue
        if kind in CUSTODY_CLASSES:
            last_custody = index
        if kind == RELEASED:
            if verb == 're-handed to':
                before_rehand = (state['holder'], state['category'])
            state.update(holder=None, category='Awaiting pickup')
        elif kind == TAKEN:
            state.update(holder=last_group(text), category='Held')
        elif kind == REVERTED:
            # Custody returns to the state before the latest `re-handed to`; flags and peers stand.
            if before_rehand is not None:
                state.update(holder=before_rehand[0], category=before_rehand[1])
        elif kind == SURVEY:
            state.update(holder=None, category='Awaiting survey')
        elif kind == RETIRED:
            state.update(holder=None, category='retired')
        elif kind == FLAG:
            state['on-hold'] = verb in HOLD_SET
        elif kind == PEER:
            state['peers'].append(peer_item(verb, text))
    return {'state': state, 'last_custody': last_custody, 'postscripts': postscripts,
            'notes': notes, 'unknown': unknown}


def unread_taking(items, read, session_id):
    """This session's own `picked up by` or `opened and held by` line which `read`, read_custody's reading of `items`,
    did not take as its holding the entry: one with no time, or with a note between the session id and the time. None
    where the session holds the entry, or wrote no such line from the latest custody postscript on. The id is looked
    for only before the time and the note, since another holder's note may name this session."""
    if read['state']['holder'] == session_id:
        return None
    for text in reversed(items[max(read['last_custody'], 0):]):
        before = BEFORE_TIME_OR_NOTE.split(text)[0]
        if classify(text)[1] == TAKEN and f'({session_id})' in before:
            return text
    return None


def peer_item(verb, text):
    """`{verb, session, role, at}` for a peer postscript: the session id from its parentheses."""
    stamp = STAMP_AT.search(text)
    return {'verb': verb, 'session': last_group(text), 'figure': figure_of(text),
            'at': stamp.group(1) if stamp else None}


def last_group(text):
    """The session id: the last parenthesised group before ` @ `. On `picked up by
    checker (laptop) (<id>) @ …` it is `<id>`, never `laptop`."""
    groups = GROUP.findall(text.split(' @ ')[0])
    return groups[-1] if groups else None


def figure_of(text):
    """The figure: the word before the first parenthesised group."""
    match = FIGURE_BEFORE_GROUP.search(text.split(' @ ')[0])
    return match.group(1) if match else None


def unquote(value):
    value = (value or '').strip()
    if len(value) > 1 and value[0] == value[-1] and value[0] in '"\'':
        value = value[1:-1].strip()
    return None if value in ('', 'null', '~', 'none', 'None') else value


NO_TASK_GOAL = 'none (no queued task)'


def queue_goal(held):
    """The goal the session log and the two briefs give: the primary held task's queue `summary:`;
    `none (no queued task)` where the close holds no task, or the queue holds no entry for it."""
    if not held:
        return NO_TASK_GOAL
    entries = {e['fields'].get('task-id'): e for e in queue_entries(queue_text())}
    entry = entries.get(held[0])
    summary = unquote(entry['fields'].get('summary')) if entry else None
    return ' '.join(summary.split()) if summary else NO_TASK_GOAL


def own_completion(read, session_id):
    """True when the entry's latest custody postscript is this session's own `completed by … awaiting
    survey`: a re-entry, which queue_upsert.py's idempotency check then skips."""
    latest = [p for p in read['postscripts'] if p[0] == read['last_custody']]
    return bool(latest) and latest[0][3] == SURVEY and last_group(latest[0][1]) == session_id


# This close's own custody postscripts: written by queue_upsert.py at this close.
CLOSED_THIS_CLOSE = ('re-handed to', 'handed to')


def closed_this_close(read, session_id, started_at):
    """True when the entry's latest custody postscript is this session's own `completed by …
    awaiting survey` or `re-handed to`, stamped at or after this close's close-started-at: a
    re-run of this script after queue_upsert.py wrote it, so the session still holds the task for
    this close. An earlier close's postscript, or another session's, is no such thing."""
    latest = [p for p in read['postscripts'] if p[0] == read['last_custody']]
    if not latest:
        return False
    _index, text, verb, kind = latest[0]
    if last_group(text) != session_id:
        return False
    if not (kind == SURVEY or (kind == RELEASED and verb in CLOSED_THIS_CLOSE)):
        return False
    stamp = STAMP_AT.search(text)
    when = common.moment_of(stamp.group(1)) if stamp else None
    start = common.moment_of(started_at)
    return when is not None and start is not None and when >= start


# What a succession may make of the task the session held, and the two shapes a close takes, as succession.py names
# them.
DISPOSITIONS = ('remains-active', 'completed', 'superseded', 'blocked')
CONTINUATION, SUCCESSION = 'same-task-continuation', 'cross-task-succession'


class OwnSuccession:
    """succession.py's two questions, answered here where the settings name no folder holding it."""

    @staticmethod
    def kind(task, follow_on):
        return CONTINUATION if follow_on in (None, '', task) else SUCCESSION

    @classmethod
    def check(cls, fields, _queue_text=None):
        disposition = fields.get('source-task-disposition')
        if cls.kind(fields.get('task-id'), fields.get('follow-on-task-id')) == CONTINUATION:
            return [] if not disposition else [
                f'source-task-disposition is {disposition!r}, and follow-on-task-id names no other task']
        return [] if disposition in DISPOSITIONS else [
            f'source-task-disposition {disposition!r} is not one of {", ".join(DISPOSITIONS)}; say what becomes of '
            f'{fields.get("task-id")}, now {fields.get("follow-on-task-id")} follows it']


def load_succession():
    if not paths.named('LEGACY_TOOLS'):
        return OwnSuccession
    where = paths.LEGACY_TOOLS / 'succession.py'
    spec = importlib.util.spec_from_file_location('succession', str(where))
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        raise CannotRun(f'succession.py at {where} would not load: {exc}')
    return module
