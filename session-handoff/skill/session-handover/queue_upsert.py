#!/usr/bin/env python3
"""Write this close's queue changes, every entry and every Contents line, in one file save.

    python3 queue_upsert.py [--clock <ISO 8601>]

    exit 0    the queue written, or every change already present and skipped
    exit 1    refused, nothing written: a held task this session does not hold; a ruled task
              another session holds or that is done; a peer task no other session holds; a
              handoff-to list handoff_items.py refuses (several
              items each name their task); an unknown close-status; a task both
              held and a peer; a kickoff that may belong to a project and no kickoff-home
              to say where it goes, asked as a question; a heading or Contents line that cannot be read; a write
              outside the queue keys a close may set; a succession succession.py refuses; the queue changed under
              the script;
              the written file not parsing to the intended change (original bytes restored);
              --clock without CLOSE_TOOLS_TEST=1; or an argument refused
    exit 2    cannot run: no git repository, no close-facts.yaml or close-input.yaml, a facts
              file this script cannot read, or any unexpected error, as one line with no traceback
    exit 3    a declared absence: no session id

What it reads, and nothing else: `close-facts.yaml` (the session id, `held`, `custody`,
`succession`, `completed-on-ruling`, `session-date`); `close-input.yaml` (`invoking-figure`,
`handoff-to`, `close-status`, `follow-on-task-id`, `source-task-disposition`, `completed-on-ruling`,
`queue-notes`, `peer-task-ids`, `kickoff-home` on each `handoff-to` item, each item handing on its
own task (handoff_items.py; the input with close_derive.py's fields laid over it), and for a new
successor's summary `kickoff-task-line`, or `task-line` where it is absent); the clock; and the queue,
read fresh from disk. The session id that names the close's folder comes from the harness, as every
close script reads it; the id the holder precondition compares is the facts' own.

Which entries it writes, in this order: the held tasks in `held-task-ids` order; the
`follow-on-task-id` entry where it differs from the primary held task; the `completed-on-ruling`
tasks in input order; and, for a peer close, a peer postscript on each `peer-task-ids` entry. No
other entry changes by a byte.

| Case | Postscript | Heading | Contents line |
|---|---|---|---|
| held, active or blocked | `re-handed to <who-figure> (<id>) @ <clock>` | struck, handoff `<who>` | Awaiting pickup |
| held, completed | `completed by <role> (<id>) — awaiting survey @ <clock>` | struck, handoff `<who>` | Awaiting survey |
| ruled | as completed, then ` — the user's ruling: '<ruling>'` | struck if plain | Awaiting survey |
| peer | `peer-closed by <role> (<id>) @ <clock>` | unchanged | not moved |

`self` stays `self` and `triage` stays `triage`. A held task's postscript gains ` — <note>` from
`queue-notes`. The kickoff field is `kickoff_path()`'s, the stamper's derivation. Where the
entry's kickoff points into a project's kickoffs folder or its branch names a repository other than
this one, the script asks where the kickoff goes unless the handoff item's `kickoff-home` says.
A peer that also holds tasks writes each postscript on its own entry. A moved
Contents line goes first in its new category and keeps its tail, such as `[on hold — after the import]`; no
other line moves. A heading keeps its tail. A succession creates the successor's entry first in
the body and gives the source the postscript its disposition names.

A custody postscript is skipped as already present only when the entry's latest custody
postscript has the same verb, session and target, and was stamped at or after the facts'
`close-started-at`. A successor entry that already exists, held by no
session, takes the succession: the handoff-to item's role and environment in its heading,
`predecessor-task-id` and the kickoff pointer, `hold lifted by` where a hold postscript stands
unlifted, then `handed to <handoff role>`; its Contents line moves as any other's, a tail beginning
`[on hold` removed. An existing successor's `opened by` is
checked this way before its holder check, so a re-run of a succession close exits 0. A peer
postscript keys on its verb and the session id in its last parenthesised group. A skipped entry
and its Contents line are left alone. The bytes are read once, read again
just before writing, and the written file is parsed back and checked against the intended change,
or the original bytes are restored.

Each run records its run time through `run_record.py`. Nothing happens at import.
"""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'queue_upsert.py'
EXIT_REFUSED = 1
EXIT_CANNOT_RUN = 2
EXIT_ABSENT = 3


def _unexpected(exc):
    """An exception this script does not raise on purpose is 'cannot run'. One line
    on standard error naming its type, message, file and line, never a traceback; returns 2."""
    last = exc.__traceback__
    while last is not None and last.tb_next is not None:
        last = last.tb_next
    where = (f'{last.tb_frame.f_code.co_filename}:{last.tb_lineno}' if last is not None
             else 'unknown')
    message = ' '.join(str(exc).split())
    print(f'{SCRIPT}: cannot run: unexpected {type(exc).__name__}: {message} ({where})',
          file=sys.stderr)
    return EXIT_CANNOT_RUN


def _import_failed(exc):
    """A failed import is an unexpected error too: its one line, then the run-time row where
    `run_record.py` itself imports, then exit 2."""
    import time as clock
    started = clock.perf_counter()
    code = _unexpected(exc)
    try:
        import run_record as recorder
    except Exception:
        sys.exit(code)
    recorder.record(SCRIPT, started, code, [])
    sys.exit(code)


try:
    import argparse
    import os
    import re
    import time
    from datetime import datetime, timezone

    import yaml

    import close_common as common
    import queue_common
    import handoff_items
    import paths
    import run_record
    from close_stamp import (Absent, CannotRun, Refused, clock_text, pinned_clock,
                             read_session_id)
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)


FACTS_NAME = 'close-facts.yaml'
INPUT_NAME = 'close-input.yaml'
TEST_SWITCH = 'CLOSE_TOOLS_TEST'
# Tests only: text appended to the queue between the first read and the second, as another session writing it would.
# Read only when CLOSE_TOOLS_TEST=1.
TEST_APPEND = 'QUEUE_UPSERT_TEST_APPEND'

# The queue keys a close reads or writes; `handoff-to` lives in the heading.
STEP_6D = ('task-id', 'handoff-to', 'branch', 'kickoff', 'opened', 'summary', 'commission',
           'git-commit', 'promoted_to_corpus', 'predecessor-task-id', 'postscripts')
STATUSES = ('active', 'completed', 'blocked')
CATEGORIES = ('Open', 'Awaiting pickup', 'Held', 'Awaiting survey')
PEER_VERBS = ('peer-closed by', 'peer close recorded by')
REHAND, COMPLETED, SUPERSEDED, PEER, OPENED = ('re-handed to', 'completed by', 'superseded by',
                                               'peer-closed by', 'opened by')
# A succession onto an existing successor entry, and its hold lifted.
HANDED, HOLD_LIFTED = 'handed to', 'hold lifted by'
HOLD_TAIL = '[on hold'
# The states an existing successor may be in to take a succession; a
# hold is a flag on either.
WRITABLE_SUCCESSOR = ('Open', 'Awaiting pickup')
# The category a postscript's verb puts its entry in; None removes the Contents line (retired).
CATEGORY_OF = {REHAND: 'Awaiting pickup', COMPLETED: 'Awaiting survey', SUPERSEDED: None,
               OPENED: 'Awaiting pickup', HANDED: 'Awaiting pickup'}
# The record files this run wrote, for its run-time row: the queue, once saved.
WROTE = []
SKIPPED = 'Postscript already present (idempotent re-entry); skipped duplicate append.'

# The bracket word is read as written and kept: old headings may hold `geography`, or a group's name, and no script
# rewrites an existing heading's words.
HEADING = re.compile(r'^### (?P<struck>~~)?(?P<task>\S+) — handoff to (?P<figure>[^\s(~]+)'
                     r'(?: \((?P<bracket>[^)]*)\))?(?P<tail>.*?)(?:~~)?$')
CONTENTS_LINE = re.compile(r'^- (?P<task>\S+) — (?P<who>.+?) — (?P<stamp>\S+)(?P<tail>.*)$')
FIELD_LINE = re.compile(r'^- (?P<key>[A-Za-z][A-Za-z0-9_-]*):')
GROUP = re.compile(r'\(([^)]*)\)')
# The verb close_facts.py's table gives each custody postscript this script writes.
TABLE_VERB = {REHAND: 're-handed to', COMPLETED: 'completed by … awaiting survey',
              SUPERSEDED: 'superseded by', OPENED: 'opened by', HANDED: 'handed to'}


# ------------------------------------------------------------------ reading the parts of a line

def session_of(text):
    """The session id from the last parenthesised group before ` @ `. On `re-handed to self
    (laptop) (<id>) @ …` it is `<id>`, never `laptop`."""
    groups = GROUP.findall(text.split(' @ ')[0])
    return groups[-1] if groups else None


def who_of(figure, bracket):
    """An existing heading's who-part as it reads: `<role>`, then ` (<bracket>)` where it has one."""
    return f'{figure} ({bracket})' if bracket else figure


def contents_line(task, who, stamp, tail):
    """`- <task-id> — <who> — <clock>`, then the tail the old line carried, byte for byte."""
    return f'- {task} — {who} — {stamp}{tail}'


def placed(new_lines, old_lines):
    """New lines first, in the order written; every other line kept in its order."""
    return list(new_lines) + list(old_lines)


# ------------------------------------------------------------------ the queue as lines

class Queue:
    """The queue's text as lines: the head, the Contents block by category, and the body in
    chunks, each `###` entry one chunk. Joined back, an untouched queue is its own bytes."""

    def __init__(self, text):
        self.newline = '\r\n' if '\r\n' in text else '\n'
        lines = text.split(self.newline)
        try:
            start = lines.index('## Contents')
            end = lines.index('---', start)
        except ValueError:
            raise Refused('the queue has no `## Contents` block closed by a `---` line')
        self.head = lines[:start + 1]
        self.intro, self.categories, self.order = [], {}, []
        current = None
        for line in lines[start + 1:end]:
            name = next((c for c in CATEGORIES if line.startswith(f'**{c}')), None)
            if name is not None:
                if name in self.categories:
                    raise Refused(f'the Contents block holds the category {name!r} twice')
                current = name
                self.categories[name] = {'heading': line, 'rest': [], 'changed': False}
                self.order.append(name)
            elif current is None:
                self.intro.append(line)
            else:
                self.categories[current]['rest'].append(line)
        missing = [c for c in CATEGORIES if c not in self.categories]
        if missing:
            raise Refused(f'the Contents block lacks the categories {", ".join(missing)}')
        self.chunks = []
        for line in lines[end:]:
            if line.startswith('### ') or line == '---' or line.startswith('## ') or not self.chunks:
                self.chunks.append([line])
            else:
                self.chunks[-1].append(line)
        self.entries = {}
        for chunk in self.chunks:
            task = chunk_task(chunk)
            if task is not None:
                self.entries.setdefault(task, chunk)

    def items(self, category):
        return [line for line in self.categories[category]['rest'] if line.startswith('- ')]

    def set_items(self, category, items):
        """A category rebuilt as its heading, a blank line, its items and a blank line, the shape
        every category of the live queue has. A category holding any other line is refused."""
        entry = self.categories[category]
        shape = [line for line in entry['rest'] if not line.startswith('- ')]
        if any(line.strip() for line in shape):
            raise Refused(f'the Contents category {category!r} holds a line that is neither an '
                          'item nor blank; this script will not reshape it')
        entry['rest'] = [''] + list(items) + ([''] if items else [])
        entry['changed'] = True

    def find_line(self, task):
        """(category, line) for the task's Contents line, found by its `- <task-id> — ` prefix,
        which must appear exactly once; (None, None) where it appears nowhere."""
        found = [(c, line) for c in self.order for line in self.items(c)
                 if line.startswith(f'- {task} — ')]
        if len(found) > 1:
            raise Refused(f'{task}: its Contents line appears {len(found)} times; it must appear '
                          'once')
        return found[0] if found else (None, None)

    def text(self):
        lines = list(self.head) + list(self.intro)
        for name in self.order:
            entry = self.categories[name]
            lines += [entry['heading']] + entry['rest']
        for chunk in self.chunks:
            lines += chunk
        return self.newline.join(lines)


def chunk_task(chunk):
    if not chunk[0].startswith('### '):
        return None
    for line in chunk[1:]:
        if line.startswith('- task-id:'):
            return line[len('- task-id:'):].strip() or None
    return None


def find_entry(queue, task):
    found = queue.entries.get(task)
    if found is None:
        raise Refused(f'{task}: no queue entry; this close cannot write it')
    return found


def entry_items(chunk):
    """The entry's postscript lines as close_facts.py reads them."""
    entries = queue_common.queue_entries('\n'.join(chunk))
    return entries[0]['items'] if entries else []


def heading_parts(task, chunk):
    match = HEADING.match(chunk[0])
    if not match or match.group('task') != task:
        raise Refused(f'{task}: the heading {chunk[0]!r} does not read as '
                      '`### <task-id> — handoff to <role>[ (<environment>)]<tail>`')
    return match


def postscripts(chunk):
    """Every stamped postscript bullet of the entry, in file order."""
    return [text for text in entry_items(chunk)
            if not text[:1].isspace() and queue_common.STAMPED.search(text)]


def check_holder(chunk, task, session_id, since):
    """The holder precondition: the queue's side, read fresh, against
    the facts' session id; the two come from different files. Custody is read as close_facts.check_held_custody
    reads it: `queue_common.read_custody`, so `opened and held by`
    holds, and `queue_common.closed_this_close` with this close's `since`, so a re-run after this close's own
    re-hand or completion still holds."""
    read = queue_common.read_custody(entry_items(chunk))
    holder = read['state']['holder']
    if holder != session_id:
        if queue_common.closed_this_close(read, session_id, since):
            return
        raise Refused(f'Cannot amend entry {task}: entry held by {holder or "none"}, this session '
                      f'is {session_id}')


def target_of(text, verb):
    """The role a custody postscript names after its verb: `re-handed to <target>`,
    `completed by <target>`, `superseded by <target>`."""
    words = text[len(verb):].split() if text.startswith(verb) else []
    return words[0] if words else None


def stamped_since(text, since):
    """A postscript is this close's own write only when stamped at or after
    `close-started-at`; with no start known, any stamp counts."""
    if since is None:
        return True
    stamp = queue_common.STAMP_AT.search(text)
    when = moment(stamp.group(1)) if stamp else None
    return when is not None and when >= moment(since)


def moment(text):
    try:
        when = datetime.fromisoformat(str(text).strip().rstrip('.').replace('Z', '+00:00'))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def duplicate(chunk, verb, target, session_id, since=None):
    """The entry's latest custody postscript, when it has the same verb, session and target as
    the one this script would write, and was stamped at or after this close's start, or
    None. Only that postscript is a re-entry: an earlier one with the same verb and session is a
    distinct act, and so is one written before this close began, even by the
    same session."""
    read = queue_common.read_custody(entry_items(chunk))
    latest = [p for p in read['postscripts'] if p[0] == read['last_custody']]
    if not latest:
        return None
    _index, text, found, _kind = latest[0]
    if not stamped_since(text, since):
        return None
    if found == TABLE_VERB[verb] and session_of(text) == session_id and target_of(text, verb) == target:
        return text
    return None


def peer_present(chunk, session_id):
    """A peer postscript of this session's already in the entry, or None. `peer close recorded by`
    counts as the same verb."""
    for text in postscripts(chunk):
        if text.startswith(PEER_VERBS) and session_of(text) == session_id:
            return text
    return None


def set_field(task, lines, key, value):
    """Set `- <key>: <value>` in the entry, in place where the key is, else after `branch` (or
    `task-id`). Only the queue keys may be written."""
    if key not in STEP_6D:
        raise Refused(f'{task}: {key} is outside the queue keys; this script writes only '
                      f'{", ".join(STEP_6D)}')
    new = f'- {key}: {value}'
    lines = list(lines)
    for index, line in enumerate(lines):
        if line.startswith(f'- {key}:'):
            lines[index] = new
            return lines
    after = next((i for i, line in enumerate(lines) if line.startswith('- branch:')),
                 next(i for i, line in enumerate(lines) if line.startswith('- task-id:')))
    lines.insert(after + 1, new)
    return lines


def append_postscript(lines, text):
    """Append one postscript line after the last line of the entry's postscripts block."""
    lines = list(lines)
    item = f'  - {text}'
    start = next((i for i, line in enumerate(lines) if line.startswith('- postscripts:')), None)
    if start is None:
        before = next((i for i, line in enumerate(lines) if line.startswith('- promoted_to_corpus:')),
                      None)
        if before is None:
            before = max(i for i, line in enumerate(lines) if line.strip()) + 1
        lines[before:before] = ['- postscripts:', item]
        return lines
    end = next((i for i in range(start + 1, len(lines))
                if lines[i].startswith('- ') or lines[i].startswith('#') or lines[i] == '---'),
               len(lines))
    last = max([i for i in range(start, end) if lines[i].strip()])
    lines.insert(last + 1, item)
    return lines


def unlisted_keys(chunk):
    return [m.group('key') for m in (FIELD_LINE.match(line) for line in chunk[1:])
            if m and m.group('key') not in STEP_6D]


def successor_lines(follow_on, who, branch, kickoff, primary, clock, summary, figure, session_id):
    """A successor's new entry: plain heading; the queue keys; `opened by` its postscript."""
    return [
        f'### {follow_on} — handoff to {who}',
        f'- task-id: {follow_on}',
        f'- branch: {branch}',
        f'- kickoff: {kickoff if kickoff is not None else "null"}',
        f'- predecessor-task-id: {primary}',
        f'- opened: {clock}',
        f'- summary: {summary}',
        '- postscripts:',
        f'  - opened by {figure} ({session_id}) @ {clock}',
        '- promoted_to_corpus: null',
        '']


# ------------------------------------------------------------------ the facts and the input

def read_yaml(where, what):
    if not where.is_file():
        raise CannotRun(f'{where} does not exist; {what}')
    try:
        data = yaml.safe_load(where.read_text(encoding='utf-8'))
    except yaml.YAMLError as exc:
        raise CannotRun(f'{where} does not parse as YAML: {exc}')
    if not isinstance(data, dict):
        raise CannotRun(f'{where} is not a mapping')
    return data


def check_facts(facts, where):
    shapes = (('session-id', str), ('session-date', str), ('held', list), ('custody', list),
              ('completed-on-ruling', list))
    wrong = [key for key, kind in shapes if not isinstance(facts.get(key), kind)]
    if not all(isinstance(h, dict) and isinstance(h.get('task-id'), str)
               for h in facts.get('held') or []):
        wrong.append('held')
    if wrong:
        raise CannotRun(f'{where} lacks or misshapes {", ".join(sorted(set(wrong)))}; run '
                        'close_facts.py again')


def check_status(data):
    """The input's `close-status`, one of STATUSES; refused naming it where not. build() and
    close_input_check.py both call it."""
    status = data.get('close-status')
    if status not in STATUSES:
        raise Refused(f'close-status {status!r} is not one of {", ".join(STATUSES)}')
    return status


def read_notes(data):
    """The input's `queue-notes` as {task id: one line}; refused where it is not that mapping.
    close_input_check.py calls it too."""
    notes = data.get('queue-notes') or {}
    if not isinstance(notes, dict) or not all(
            isinstance(k, str) and isinstance(v, str) and v.strip() and '\n' not in v.strip()
            for k, v in notes.items()):
        raise Refused('queue-notes must map a task id to one line of text')
    return {k: v.strip() for k, v in notes.items()}


def check_ruled(facts, data):
    """The ruled items close_facts.py checked, and the input as it is now, must agree."""
    from_facts = [(i.get('task-id'), i.get('ruling')) for i in facts['completed-on-ruling']]
    from_input = [(i.get('task-id'), i.get('ruling')) for i in data.get('completed-on-ruling') or []
                  if isinstance(i, dict)]
    if from_facts != from_input:
        raise Refused('completed-on-ruling differs between close-input.yaml and close-facts.yaml; '
                      'run close_facts.py again')
    return facts['completed-on-ruling']


def r1_precondition(chunk, task, session_id):
    """No session holds the task, and it is Open or Awaiting pickup, or this session's
    own completion is already its latest custody postscript (a re-entry)."""
    read = queue_common.read_custody(entry_items(chunk))
    state = read['state']
    if state['holder'] is not None:
        raise Refused(f'completed-on-ruling: {task}: the queue shows it held by {state["holder"]}; '
                      'a ruling completes only a task no session holds')
    if state['category'] not in ('Open', 'Awaiting pickup') and not queue_common.own_completion(
            read, session_id):
        raise Refused(f'completed-on-ruling: {task}: the queue shows it {state["category"]}; a '
                      'ruling completes only an Open or Awaiting pickup task')


# ------------------------------------------------------------------ building the change

class Change:
    """Every write of this run, built against the first read, checked after the save."""

    def __init__(self, queue, facts, data, clock):
        self.queue, self.facts, self.data, self.clock = queue, facts, data, clock
        self.session_id = facts['session-id']
        self.since = facts.get('close-started-at')
        self.invoking = str(data.get('invoking-figure') or '').strip()
        self.written = {}        # task -> (expected category or None for retired, verb)
        self.peers = {}          # task -> custody state before
        self.created = []
        self.moves = {c: [] for c in CATEGORIES}
        self.removed = set()
        self.messages = []

    def postscript_text(self, text, task):
        note = self.notes.get(task)
        return f'{text} — {note}' if note else text

    def move(self, task, category, who, keep_tail=True, hold_lifted=False):
        """Take the task's Contents line out of its category and queue it for the top of
        `category` (None: removed), its tail kept; with `hold_lifted`, a tail beginning `[on hold`
        is the hold and goes."""
        old_category, old_line = self.queue.find_line(task)
        tail = ''
        if old_line is not None:
            match = CONTENTS_LINE.match(old_line)
            if not match:
                raise Refused(f'{task}: the Contents line {old_line!r} does not read as '
                              '`- <task-id> — <who> — <stamp>`')
            tail = match.group('tail') if keep_tail else ''
            if hold_lifted and tail.lstrip().startswith(HOLD_TAIL):
                tail = ''
            self.removed.add(task)
        elif task not in self.created:
            raise Refused(f'{task}: no Contents line (`- {task} — `) in the Contents block')
        if category is not None:
            self.moves[category].append(contents_line(task, who, self.clock, tail))
        return old_category

    def skip(self, task, existing, verb):
        """An idempotent re-entry: nothing changes; the Contents line must already sit where the
        existing postscript puts it."""
        self.messages.append(f'{task}: {SKIPPED}')
        if verb not in CATEGORY_OF:
            return
        category, line = self.queue.find_line(task)
        expected = CATEGORY_OF[verb]
        if category != expected:
            raise Refused(f'{task}: the existing postscript {existing!r} puts its Contents line in '
                          f'{expected or "no category"}, and it is in {category or "none"}; this '
                          'script repairs nothing')

    def write_entry(self, task, lines, verb, category):
        self.queue.entries[task][:] = lines
        self.written[task] = (category, verb)
        for key in unlisted_keys(lines):
            self.messages.append(f'unlisted key kept: {task}: {key}')
        if self.on_hold.get(task):
            self.messages.append(f'on hold: {task}')

    def build(self):
        data, facts = self.data, self.facts
        status = check_status(data)
        # Each item hands on its own task.
        self.items = handoff_items.resolve(data)
        for item in self.items:
            handoff_items.handoff_who(data, item)
        self.notes = read_notes(data)
        ruled = check_ruled(facts, data)
        peers = data.get('peer-task-ids') or []
        if not isinstance(peers, list) or not all(isinstance(t, str) for t in peers):
            raise Refused('peer-task-ids must be a list of task ids')
        self.on_hold = {c.get('task-id'): c.get('on-hold') for c in facts['custody']
                        if isinstance(c, dict)}
        held = facts['held']
        held_ids = [h['task-id'] for h in held]
        both = [task for task in peers if task in held_ids]
        if both:
            raise Refused(f'{", ".join(both)}: in peer-task-ids and held by this session; a task is '
                          'closed as held or beside as a peer, never both')
        succession = facts.get('succession') or {}
        follow_on = (succession.get('follow-on-task-id')
                     if succession.get('kind') == 'cross-task-succession' else None)
        primary = held_ids[0] if held_ids else None
        if follow_on == primary:
            follow_on = None
        # Only the task a kickoff is written for takes a
        # new `kickoff:` pointer; every other held task's pointer stays as it stands. Each item's task
        # is one; a single item's is the follow-on, else the primary.
        self.kickoff_tasks = {item.task for item in self.items if item.task}

        for fact in held:
            task = fact['task-id']
            if follow_on and task == primary:
                self.write_source(fact, succession.get('source-task-disposition'), follow_on)
            else:
                self.write_held(fact, status)
        if follow_on and follow_on not in held_ids:
            self.write_follow_on(follow_on, held[0])
        for item in ruled:
            self.write_ruled(item['task-id'], item['ruling'])
        for task in peers:
            self.write_peer(task)
        self.place()
        if follow_on:
            self.check_succession(primary, follow_on, succession.get('source-task-disposition'))

    def item_of(self, task):
        """The handoff-to item handing `task` on (handoff_items.for_task); refused where none does."""
        found = handoff_items.for_task(self.items, task)
        if found is None:
            raise Refused(f'{task}: no handoff-to item hands it on')
        return found

    def kickoff(self, fact, task_id):
        """The kickoff pointer for `task_id`, by `kickoff_pointer` (one function, so the
        brief, the queue and the kickoff name one file), from the item handing it on."""
        item = self.item_of(task_id)
        return handoff_items.kickoff_pointer(item.figure, self.invoking, self.facts['session-date'], item.home,
                                             item.kickoff, fact, task_id)

    def write_held(self, fact, status):
        task = fact['task-id']
        item = self.item_of(task)
        chunk = find_entry(self.queue, task)
        check_holder(chunk, task, self.session_id, self.since)
        verb = COMPLETED if status == 'completed' else REHAND
        existing = duplicate(chunk, verb, item.figure if verb == REHAND else self.invoking,
                             self.session_id, self.since)
        if existing:
            self.skip(task, existing, verb)
            return
        if verb == REHAND:
            text = f're-handed to {item.figure} ({self.session_id}) @ {self.clock}'
        else:
            text = f'completed by {self.invoking} ({self.session_id}) — awaiting survey @ {self.clock}'
        heading = heading_parts(task, chunk)
        lines = [f'### ~~{task} — handoff to {item.who}{heading.group("tail")}~~'] + chunk[1:]
        if task in self.kickoff_tasks:
            kickoff = self.kickoff(fact, task)
            lines = self.fields(task, lines, 'null' if kickoff is None else kickoff)
        lines = append_postscript(lines, self.postscript_text(text, task))
        self.move(task, CATEGORY_OF[verb], item.who)
        self.write_entry(task, lines, verb, CATEGORY_OF[verb])

    def fields(self, task, lines, kickoff):
        """The queue keys a held task's close sets: the kickoff, and `branch` from this
        close's checkout facts (`close_common.checked_branch`), with the repositories the handoff-to item's
        `branch` names that the entry does not. A value naming no
        `<branch> on <repo>` stays, the item's parts after it."""
        if kickoff:
            lines = set_field(task, lines, 'kickoff', kickoff)
        old = next((line[len('- branch:'):].strip() for line in lines if line.startswith('- branch:')),
                   None)
        new = common.checked_branch(old, self.item_of(task).branch) if old else None
        if new and new != old:
            lines = set_field(task, lines, 'branch', new)
        return lines

    def write_source(self, fact, disposition, follow_on):
        """The source of a succession takes the postscript its disposition names; its heading
        and kickoff stay as they are, and its Contents line keeps the heading's handoff."""
        task = fact['task-id']
        if disposition not in queue_common.DISPOSITIONS:
            raise Refused(f'source-task-disposition {disposition!r} is not one of '
                          f'{", ".join(queue_common.DISPOSITIONS)}')
        chunk = find_entry(self.queue, task)
        check_holder(chunk, task, self.session_id, self.since)
        verb = {'completed': COMPLETED, 'superseded': SUPERSEDED}.get(disposition, REHAND)
        rehand_to = self.item_of(task).figure if verb == REHAND else None
        existing = duplicate(chunk, verb, rehand_to if verb == REHAND else self.invoking,
                             self.session_id, self.since)
        if existing:
            self.skip(task, existing, verb)
            return
        tail = f' — source-task-disposition: {disposition}'
        if verb == COMPLETED:
            text = f'completed by {self.invoking} ({self.session_id}) — awaiting survey @ {self.clock}'
        elif verb == SUPERSEDED:
            text = f'superseded by {self.invoking} ({self.session_id}) @ {self.clock}'
            tail += f'; folded into {follow_on}'
        else:
            text = f're-handed to {rehand_to} ({self.session_id}) @ {self.clock}'
        heading = heading_parts(task, chunk)
        lines = append_postscript(chunk, self.postscript_text(text + tail, task))
        self.move(task, CATEGORY_OF[verb], who_of(heading.group('figure'), heading.group('bracket')))
        self.write_entry(task, lines, verb, CATEGORY_OF[verb])

    def write_follow_on(self, follow_on, primary_fact):
        """The successor: created first in the body where it does not exist; where it does,
        the succession is written onto it. A re-run finds this close's own `opened by` or
        `handed to` as the latest custody postscript, stamped since the close began, and skips it
        before the holder check."""
        chunk = self.queue.entries.get(follow_on)
        item = self.item_of(follow_on)
        if chunk is not None:
            for verb, target in ((OPENED, self.invoking), (HANDED, item.figure)):
                existing = duplicate(chunk, verb, target, self.session_id, self.since)
                if existing:
                    self.skip(follow_on, existing, verb)
                    return
            self.write_onto_successor(follow_on, chunk, primary_fact)
            return
        # The follow-on's own task line where the input gives one.
        key = 'kickoff-task-line' if self.data.get('kickoff-task-line') is not None else 'task-line'
        summary = str(self.data.get(key) or '').strip()
        if not summary or '\n' in summary:
            raise Refused(f'{follow_on}: a successor\'s summary is the input\'s {key}, one line; '
                          'it is absent or longer')
        primary = primary_fact['task-id']
        kickoff = self.kickoff(primary_fact, follow_on)
        branch = (common.checked_branch(primary_fact.get('branch'), item.branch)
                  or primary_fact.get('branch'))
        lines = successor_lines(follow_on, item.who, branch, kickoff, primary,
                                self.clock, summary, self.invoking, self.session_id)
        for line in lines:
            match = FIELD_LINE.match(line)
            if match and match.group('key') not in STEP_6D:
                raise Refused(f'{follow_on}: {match.group("key")} is outside the queue keys')
        first = next((i for i, c in enumerate(self.queue.chunks) if chunk_task(c) is not None),
                     len(self.queue.chunks))
        self.queue.chunks.insert(first, lines)
        self.queue.entries[follow_on] = lines
        self.created.append(follow_on)
        self.move(follow_on, 'Awaiting pickup', item.who)
        self.written[follow_on] = ('Awaiting pickup', OPENED)

    def write_onto_successor(self, follow_on, chunk, primary_fact):
        """The successor's entry exists, opened earlier and perhaps on
        hold. No session may hold it, and it must read Open or Awaiting pickup: one completed,
        awaiting survey or retired is refused, naming its state. Its heading takes the handoff-to item's role and
        environment and keeps its tail; `predecessor-task-id` and the kickoff pointer are set; an unlifted
        `on hold by` or `held by` takes `hold lifted by <role>`; `handed to <handoff role>`
        is appended with any queue note; and its Contents line moves to its new category, a tail beginning
        `[on hold` removed."""
        read = queue_common.read_custody(entry_items(chunk))
        holder = read['state']['holder']
        if holder == self.session_id:
            raise Refused(f'{follow_on}: the follow-on entry exists and is held by this session, '
                          'but is not in held-task-ids')
        if holder is not None:
            raise Refused(f'Cannot amend entry {follow_on}: entry held by {holder}, this session is '
                          f'{self.session_id}; a succession is written onto a successor entry no '
                          'session holds')
        # Only an open, awaiting-pickup or
        # on-hold successor takes the succession; one completed or retired is refused for its state.
        category = read['state']['category']
        if category not in WRITABLE_SUCCESSOR:
            raise Refused(f'{follow_on}: the successor entry reads {category}; a succession is written '
                          'onto an existing successor only when it is open, awaiting pickup or on hold, '
                          'never one completed, awaiting survey or retired')
        item = self.item_of(follow_on)
        heading = heading_parts(follow_on, chunk)
        struck = chunk[0].startswith('### ~~')
        title = f'{follow_on} — handoff to {item.who}{heading.group("tail")}'
        lines = [f'### ~~{title}~~' if struck else f'### {title}'] + chunk[1:]
        lines = set_field(follow_on, lines, 'predecessor-task-id', primary_fact['task-id'])
        kickoff = self.kickoff(primary_fact, follow_on)
        lines = set_field(follow_on, lines, 'kickoff', kickoff if kickoff is not None else 'null')
        if read['state']['on-hold']:
            lines = append_postscript(lines, f'{HOLD_LIFTED} {self.invoking} ({self.session_id}) @ '
                                             f'{self.clock}')
        lines = append_postscript(lines, self.postscript_text(
            f'{HANDED} {item.figure} ({self.session_id}) @ {self.clock}', follow_on))
        self.move(follow_on, CATEGORY_OF[HANDED], item.who, hold_lifted=True)
        self.write_entry(follow_on, lines, HANDED, CATEGORY_OF[HANDED])

    def write_ruled(self, task, ruling):
        chunk = find_entry(self.queue, task)
        r1_precondition(chunk, task, self.session_id)
        existing = duplicate(chunk, COMPLETED, self.invoking, self.session_id, self.since)
        if existing:
            self.skip(task, existing, COMPLETED)
            return
        text = (f'completed by {self.invoking} ({self.session_id}) — awaiting survey @ {self.clock}'
                f" — {paths.user()}'s ruling: '{ruling}'")
        heading = heading_parts(task, chunk)
        who = who_of(heading.group('figure'), heading.group('bracket'))
        lines = [f'### ~~{task} — handoff to {who}{heading.group("tail")}~~'] + chunk[1:]
        lines = append_postscript(lines, text)
        self.move(task, 'Awaiting survey', who)
        self.write_entry(task, lines, COMPLETED, 'Awaiting survey')

    def write_peer(self, task):
        chunk = find_entry(self.queue, task)
        state = queue_common.read_custody(entry_items(chunk))['state']
        if state['holder'] is None or state['holder'] == self.session_id:
            raise Refused(f'peer-task-ids: {task}: the queue shows it held by '
                          f'{state["holder"] or "none"}; a peer closes beside a task another '
                          'session holds')
        existing = peer_present(chunk, self.session_id)
        if existing:
            self.skip(task, existing, PEER)
            return
        lines = append_postscript(chunk, f'peer-closed by {self.invoking} ({self.session_id}) @ '
                                         f'{self.clock}')
        self.peers[task] = state
        self.write_entry(task, lines, PEER, None)

    def place(self):
        """Every moved Contents line out of its old category, then first in its new one."""
        for category in CATEGORIES:
            old = self.queue.items(category)
            kept = [line for line in old if line.split(' — ', 1)[0][2:] not in self.removed]
            if kept != old or self.moves[category]:
                self.queue.set_items(category, placed(self.moves[category], kept))

    def check_succession(self, primary, follow_on, disposition):
        """succession.py's own check, on the fields and on the queue text about to be written."""
        module = queue_common.load_succession()
        pointer = self.kickoff(self.facts['held'][0], follow_on)
        fields = {'task-id': primary, 'follow-on-task-id': follow_on,
                  'source-task-disposition': disposition, 'kickoff-pointer': pointer}
        findings = module.check(fields, self.queue.text())
        if findings:
            raise Refused('; '.join(findings))


# ------------------------------------------------------------------ the save

def verify(old_text, new_text, change):
    """The file as written must be the first read plus the intended change, and nothing else."""
    old, new = Queue(old_text), Queue(new_text)
    expected = set(old.entries) | set(change.created)
    if set(new.entries) != expected:
        raise Refused('the written queue does not hold the same entries plus the created ones')
    for task, chunk in old.entries.items():
        if task not in change.written and new.entries[task] != chunk:
            raise Refused(f'{task}: an entry this close does not write changed')
    touched = set(change.written) | change.removed

    def untouched(queue):
        return [(c, line) for c in CATEGORIES for line in queue.items(c)
                if line.split(' — ', 1)[0][2:] not in touched]
    if untouched(old) != untouched(new):
        raise Refused('a Contents line this close does not move changed or moved')
    entries = {e['fields']['task-id']: e for e in queue_common.queue_entries(new_text)}
    for task, (category, verb) in change.written.items():
        state = queue_common.read_custody(entries[task]['items'])['state']
        line_category = new.find_line(task)[0]
        if verb == PEER:
            before = change.peers[task]
            if (state['holder'], state['category']) != (before['holder'], before['category']):
                raise Refused(f'{task}: the peer postscript changed the entry\'s custody')
            continue
        want = 'retired' if category is None else category
        if state['category'] != want or state['holder'] is not None:
            raise Refused(f'{task}: the written entry reads as {state["category"]}, not {want}')
        if line_category != category:
            raise Refused(f'{task}: its Contents line is in {line_category}, not {category}')


def _test_hook(path):
    """Tests only (CLOSE_TOOLS_TEST=1): another writer's text lands between the two reads."""
    text = os.environ.get(TEST_APPEND)
    if text and os.environ.get(TEST_SWITCH) == '1':
        with open(path, 'a', encoding='utf-8', newline='') as out:
            out.write(text)


def create(path, new_text, change):
    """The first queue of a repository that has none."""
    common.save_checked(path, None, new_text, lambda _old, written: verify(queue_common.empty_queue(), written, change))
    print(f"queue: created {paths.text('QUEUE')}")


def save(path, first, new_text, change):
    """Read again just before writing; write; parse back and check; restore on a mismatch."""
    _test_hook(path)
    now = path.read_bytes()
    if now != first:
        raise Refused(f'{path} changed between its first read and this write; nothing written '
                      '(another writer got there first)')
    with open(path, 'w', encoding='utf-8', newline='') as out:
        out.write(new_text)
    try:
        verify(first.decode('utf-8'), path.read_bytes().decode('utf-8'), change)
    except Refused as exc:
        path.write_bytes(first)
        raise Refused(f'{exc}; the original bytes are restored')


# ------------------------------------------------------------------ the run

def run(args):
    clock = pinned_clock(args.clock, os.environ) if args.clock is not None else None
    folder = paths.close_folder(read_session_id())
    facts_path = folder / FACTS_NAME
    facts = read_yaml(facts_path, 'close_facts.py writes it before queue_upsert.py runs')
    check_facts(facts, facts_path)
    data = read_yaml(folder / INPUT_NAME, 'the parent writes it before the close scripts run')
    # The fields close_derive.py read from the system, where the input gives none.
    data = common.merged(folder, data)
    if clock is None:
        clock = clock_text(datetime.now(timezone.utc))
    # The branch check: the first step after the dispatches that resolves
    # kickoff-home and writes, so a kickoff bound for another working tree of the task's repository stops here,
    # before the queue's pointer or the file exists. Imported here: verify_claims imports this module.
    import records_common
    records_common.check_kickoff_checkout(data, read_session_id())
    records_common.check_project_branches(data, read_session_id())
    where = paths.QUEUE
    first = where.read_bytes() if where.is_file() else None
    text = queue_common.empty_queue() if first is None else first.decode('utf-8')
    change = Change(Queue(text), facts, data, clock)
    change.build()
    new_text = change.queue.text()
    for message in change.messages:
        print(message)
    print(f'queue: {where}')
    if first is None:
        create(where, new_text, change)
    elif new_text == text:
        print('queue unchanged: every change was already present')
        return 0
    else:
        save(where, first, new_text, change)
    WROTE.append(where)
    for task, (_category, verb) in change.written.items():
        print(f'wrote: {task}: {verb}')
    return 0


class _Parser(argparse.ArgumentParser):
    """An argument error is a refusal on input, exit 1, not argparse's exit 2."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print(f'{self.prog}: refused: {message}', file=sys.stderr)
        sys.exit(EXIT_REFUSED)


def _exit_code(exc):
    """The code a SystemExit carries, as the process would report it."""
    if exc.code is None:
        return 0
    return exc.code if isinstance(exc.code, int) else 1


def _run(argv):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except (AttributeError, ValueError):
        pass
    parser = _Parser(prog=SCRIPT, description="Write this close's queue changes in one save.")
    parser.add_argument('--clock', help=f'pin the time; tests only, needs {TEST_SWITCH}=1')
    args = parser.parse_args(argv)
    try:
        return run(args)
    except Refused as exc:
        print(f'{SCRIPT}: refused: {exc}', file=sys.stderr)
        return EXIT_REFUSED
    except CannotRun as exc:
        print(f'{SCRIPT}: cannot run: {exc}', file=sys.stderr)
        return EXIT_CANNOT_RUN
    except Absent as exc:
        print(f'{SCRIPT}: absent: {exc}', file=sys.stderr)
        return EXIT_ABSENT


def main(argv=None):
    started = time.perf_counter()
    code = 1
    try:
        code = _run(argv)
    except SystemExit as exc:
        code = _exit_code(exc)
    except Exception as exc:  # an unexpected error is 'cannot run'
        code = _unexpected(exc)
    finally:
        run_record.record(SCRIPT, started, code, WROTE)
    return code


if __name__ == '__main__':
    sys.exit(main())
