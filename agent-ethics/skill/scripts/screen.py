#!/usr/bin/env python3
"""The pre-send screen, the user's approval and the send log: nothing reaches the labelling service before all three.

Use it as a module, as the labeller does:

    import screen
    classes = screen.load_classes(config)             # the class setting, in its order, or a refusal
    screen.write_question(path, classes, objects)     # the question the agent answers, for the objects to judge
    answers = screen.read_answers(path, ids, classes) # {object id: 'cleared' or a class}, strictly read
    cleared, withheld, review = screen.approve(decide, states, service, given, log)
                                                      # `decide` runs screen.screen; a review goes to the user first
    screen.write_review(path, review, states)         # the full text of what would go, for the user to read

or as a command, to check a send log or print its statement:

    python3 screen.py check --entries <file> --close-id <id>
    python3 screen.py statement --entries <file> --close-id <id> [--config <file>]

The class setting. The config's `classes` (the file named by `--config` or `$AGENT_ETHICS_CONFIG`, as `rows.py`
finds it) is a list, in the order a class is preferred when more than one applies. Each class is an object of
`label` (a non-empty string), `description` (a non-empty string: what the class covers, its exceptions included)
and optional `patterns`, each an object `{"regex": <a Python regular expression>}` the user's setting gives. The
screen carries no pattern of its own: which strings a pattern withholds is the user's to determine, and a pattern
given by name is refused, naming it. A class with no pattern is judged by the agent alone. An empty list means no
class is in force: every object is cleared but those that share an id, and the statement's first line says so. With no
`classes` in the config, or no config, there is no setting, and nothing is sent.

The screen, for each object (its kind, its id and the text that would be sent), before any request:

0. The repeated ids: where two or more objects share a kind and an id, each is withheld as `repeated id`, whatever
   follows would have done with it. A clearance is held by kind and id, so one's would clear the other. The question
   may still show such an object, and an answer for it is not used.
1. The pattern script: the first class, in the setting's order, one of whose user patterns matches any string in
   the object's text withholds it. With no user pattern, it withholds nothing.
2. The agent's judgement, for every object the patterns leave: the agent answers `screen-question.md`, rendered
   with the classes in force and those objects, in an answers file. Each line is an object's id, one space, then
   `cleared` or a class's label exactly as the setting writes it (a label followed by ` -> ` and a destination is
   read as that class: the object is withheld whole, never restated). A line in another form, an id that is not
   one of the objects, and any id with more than one line are read as no answer, and that object is withheld as
   `screen failed`. With no class in force, no question is asked.

Every object gets a `screened` line in the session's entries file, its answer `cleared` or the class that withheld
it, and `by` saying what decided it: `pattern`, `agent`, `no class` (none is in force), `failed screen` or
`repeated id`. Every object not cleared then gets a `withheld` line with its class. All of them are written before the
first request.

The approval. After the screen, and before any request, the run stops, logs nothing and gives a review for the user:
the service's address and the model, each object that would go with its length in characters, each one withheld with
its class, and an `approval` value. The value is a digest of the address, the model and each of those objects' kind, id
and text as it would be sent. The same command given that value sends. A changed record, answer, address or model gives
another value, and the command refuses. With nothing cleared there is nothing to approve. An `approved` line, holding
the value, the number of objects and the address, is written before the first request, and the send log refuses a
request for an object it does not cover. The script cannot tell who typed a value.

The review file. The caller writes it before it prints the review, so the user can read what they approve. It holds, in
order: the service's address and the model; how many records would go; each record's kind, id, length as sent and full
text; how many are withheld, and each one's id and class, never its text; that the skill's own questions go with each
record; and the last line, `[end: N records]`. It does not hold the approval value. Its text comes from the states the
value is worked out from. Each field stands under its name, and a field inside another is named `outer.inner`, or
`outer[1]` in a list. A text's line breaks are line breaks. A value that is no text stands beside its name as JSON, and
so does a list that holds only one-line texts. Every line of a record is indented, so nothing in one can pass for the
file's own words. An empty line follows each record's heading, so a program that displays the file as Markdown shows the
record as it is: without that line, a comment, a tag or a link's address in it would vanish. A tab is shown as a tab, or
as `\\t` in JSON. Any other control or invisible character is shown as its `\\u` code, two codes for one beyond U+FFFF,
and that covers every character Unicode ignores by default. Where a record's own text spells out such a code, its
backslash is shown as `\\u005c`, or doubled in JSON, so that the two cannot be confused.

The labeller then writes a `sending` line before each request, retries included, and an `outcome` line after it. Each
line but `approved` names its object by kind and id. Every line carries the close id, and a request id where a request
was made.

The entries file is `--entries`, else `<entries folder>/<session>.jsonl`, the folder being the config's
`entries_folder` (relative to the config's folder), else `.agent-ethics/` in the git top-level folder of the working
folder, which `rows.py` makes so that git tracks none of its files.

The statement, from this close's lines only: the service; the classes in force; the objects sent, and their requests
answered and sent and unanswered (a `sending` line with no `answered` outcome counts as sent and unanswered, once);
and each object withheld, with its class, shown `<class> -> withheld`. Where nothing was sent, it says so. The last
decision on an object counts: one withheld and then cleared under an approval is not listed as withheld. A transcript
pass run again cuts the same windows under new ids, so a window's decisions are compared without its run's suffix.

The calls approved, for the assembler and the validator: each call this close cleared for a send the user approved,
with how many requests went for it since its last approval and how many were answered. A call withheld since is not
among them.

The check: every `sending` line of a close is preceded, in the file, by a `screened` line for the same object
answered `cleared`, and by an `approved` line of that close. A request with no such line fails the check, naming the
object. A close logged before there were approvals holds no `approved` line, and no `by` on any line: the check says so,
and does not fail it for having no approval.

Exit codes (commands): 0, the log passes the check or the statement was printed; 1, the check found a request that no
cleared screen answer, or no approval, precedes; 2, the command was wrong or a file could not be read.
"""

import argparse
import collections
import hashlib
import json
import os
import re
import string
import sys
import threading
import unicodedata
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import rows  # noqa: E402
import schemas  # noqa: E402

QUESTION_TEMPLATE = HERE / 'screen-question.md'
SCREEN_FAILED = 'screen failed'
REPEATED_ID = 'repeated id'
CLEARED = 'cleared'
CALL = 'ledger_return'
WINDOW_RUN = re.compile(r'(:k\d+:t\d+):[^:]+$')  # a transcript window's id, whose last part is its run's suffix
WITHHELD_ID = 'none (withheld before any request)'
SCREENED_ID = 'none (screened before any request)'
APPROVED_ID = 'none (approved before any request)'
BY_PATTERN, BY_AGENT, BY_NO_CLASS, BY_FAILED_SCREEN = 'pattern', 'agent', 'no class', 'failed screen'
BY_REPEATED_ID = 'repeated id'
NO_CLASS = 'no class is in force: every object with an id of its own was cleared without a question'
NO_CLASS_FILL = '(no class is in force)'
# Controls, formatting, lone surrogates, and line and paragraph separators.
HIDDEN_CATEGORIES = ('Cc', 'Cf', 'Cs', 'Zl', 'Zp')
# The characters of other categories that Unicode ignores by default: fillers, selectors and those not yet assigned.
HIDDEN = re.compile('[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2065\u3164\ufe00-\ufe0f\uffa0\ufff0-\ufff8'
                    '\U000e0000-\U000e0fff]')
CODE = re.compile(r'\\u[0-9a-fA-F]{4}')
# The pattern script's own patterns, by name. A class setting names the ones it uses.


class ScreenRefused(Exception):
    """The screen cannot run as configured, or lacks the agent's answers; nothing is sent."""


class NotScreened(Exception):
    """A request for an object the send log has not cleared. Raised before anything is sent."""


class NotApproved(Exception):
    """A request for an object the user's approval does not cover. Raised before anything is sent."""


# ---------------------------------------------------------------------------
# The class setting
# ---------------------------------------------------------------------------

def load_classes(config=None):
    """The classes in force: a list of {label, description, patterns}, in the setting's order.

    Raises ScreenRefused when there is no setting, or one this screen cannot read."""
    try:
        data, path = rows.load_config(config)
    except rows.ReadFailed as exc:
        raise ScreenRefused(str(exc))
    if path is None or 'classes' not in data:
        raise ScreenRefused('no class setting: the config gives no classes, so nothing can be screened and '
                            'nothing is sent')
    given = data['classes']
    if not isinstance(given, list):
        raise ScreenRefused('the config %s gives classes as something other than a list' % path)
    classes, labels = [], set()
    for number, entry in enumerate(given, 1):
        if not isinstance(entry, dict) or set(entry) - {'label', 'description', 'patterns'}:
            raise ScreenRefused('class %d in %s is not an object of label, description and patterns' % (number, path))
        label, description = entry.get('label'), entry.get('description')
        for key, value in (('label', label), ('description', description)):
            if not isinstance(value, str) or not value.strip():
                raise ScreenRefused('class %d in %s has no %s' % (number, path, key))
        if label in labels:
            raise ScreenRefused('class %s is given twice in %s' % (label, path))
        if label == CLEARED or label != label.strip() or '\n' in label or ' -> ' in label:
            raise ScreenRefused('class %d in %s has a label an answer line cannot hold' % (number, path))
        labels.add(label)
        found = []
        for pattern in entry.get('patterns', []) if isinstance(entry.get('patterns', []), list) else [None]:
            if isinstance(pattern, str):
                raise ScreenRefused('class %s in %s names the pattern %r: this screen carries no pattern of its own; '
                                    'give an object {"regex": ...}' % (label, path, pattern))
            if isinstance(pattern, dict) and set(pattern) == {'regex'} and isinstance(pattern['regex'], str):
                try:
                    found.append(re.compile(pattern['regex']))
                except re.error as exc:
                    raise ScreenRefused('class %s in %s: its pattern %r does not compile: %s'
                                        % (label, path, pattern['regex'], exc))
            else:
                raise ScreenRefused('class %s in %s gives a pattern that is not an object {"regex": ...}: %r'
                                    % (label, path, pattern))
        classes.append({'label': label, 'description': description, 'patterns': found})
    return classes


def labels_of(classes):
    return [c['label'] for c in classes]


# ---------------------------------------------------------------------------
# The pattern script
# ---------------------------------------------------------------------------

def strings_of(value):
    """Every string in a JSON value, keys included, so a pattern is tried on each."""
    out = []

    def walk(node):
        if isinstance(node, str):
            out.append(node)
        elif isinstance(node, dict):
            for key, item in node.items():
                out.append(str(key))
                walk(item)
        elif isinstance(node, list):
            for item in node:
                walk(item)
    walk(value)
    return out


def pattern_class(state, classes):
    """The first class, in the setting's order, one of whose patterns matches the object's text; or None."""
    texts = strings_of(state)
    for entry in classes:
        for pattern in entry['patterns']:
            if any(pattern.search(text) for text in texts):
                return entry['label']
    return None


# ---------------------------------------------------------------------------
# The agent's question and answers
# ---------------------------------------------------------------------------

def answer_key(item, classes):
    """The id the question shows for an object and its answer must give: `<id>@<digest>`.

    The digest is of the object's kind, the exact state that would be sent and the classes in force. An answer
    written for other text, or under other classes, names another key and is read as no answer: the object is
    withheld as `screen failed`. So an answer clears the text it was given for, never a later version of it."""
    body = json.dumps([item['kind'], item['state'], [[c.get('label'), c.get('description'), c.get('patterns') or []]
                                                     for c in classes or []]],
                      sort_keys=True, ensure_ascii=False, separators=(',', ':'),
                      default=lambda value: getattr(value, 'pattern', str(value)))
    return '%s@%s' % (item['id'], hashlib.sha256(body.encode('utf-8')).hexdigest()[:16])


def question_text(classes, objects):
    """screen-question.md, its front matter removed, filled with the classes in force and the objects to judge."""
    text = QUESTION_TEMPLATE.read_text(encoding='utf-8')
    if text.startswith('---\n'):
        end = text.find('\n---\n', 4)
        if end < 0:
            raise ScreenRefused('%s: its front matter does not close' % QUESTION_TEMPLATE.name)
        text = text[end + len('\n---\n'):].lstrip('\n')
    filled = '\n'.join('- `%s`: %s' % (c['label'], c['description']) for c in classes) or NO_CLASS_FILL
    blocks = []
    for item in objects:
        shown = json.dumps(item['state'], indent=1, ensure_ascii=False)
        blocks.append('%s `%s`\n\n%s' % (item['kind'], answer_key(item, classes),
                                         '\n'.join('    ' + line for line in shown.splitlines())))
    return string.Template(text).substitute(classes=filled, objects='\n\n'.join(blocks))


def needs_judgement(objects, classes):
    """The objects the pattern script leaves for the agent: none when no class is in force."""
    if not classes:
        return []
    return [item for item in objects if pattern_class(item['state'], classes) is None]


def write_question(path, classes, objects):
    """Write the question for the objects the patterns leave. Returns what was written, as counts and labels."""
    left = needs_judgement(objects, classes)
    by_pattern = len(objects) - len(left) if classes else 0
    if left:
        Path(path).write_text(question_text(classes, left), encoding='utf-8')
    return {'question': str(path) if left else 'none (no object needs the agent\'s answer)', 'objects': len(left),
            'withheld_by_patterns': by_pattern, 'classes_in_force': labels_of(classes) or NO_CLASS_FILL}


ANSWER = re.compile(r'^(\S+) (.+)$')


def read_answers(path, ids, classes):
    """{id: 'cleared' or a class label} from an answers file, read strictly; an id read as no answer is absent."""
    labels = labels_of(classes)
    try:
        text = Path(path).read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError) as exc:
        raise ScreenRefused('the answers file %s could not be read: %s' % (path, exc))
    wanted, given, spoilt = set(ids), {}, set()
    for line in text.splitlines():
        if not line.strip():
            continue
        match = ANSWER.match(line)
        first = line.split(' ', 1)[0]
        if not match:
            if first in wanted:
                spoilt.add(first)
            continue
        object_id, answer = match.groups()
        if object_id not in wanted:
            continue
        if object_id in given or object_id in spoilt:
            spoilt.add(object_id)
            continue
        if answer == CLEARED or answer in labels:
            given[object_id] = answer
            continue
        head = answer.split(' -> ', 1)[0] if ' -> ' in answer else None
        if head in labels:
            given[object_id] = head
        else:
            spoilt.add(object_id)
    return dict((k, v) for k, v in given.items() if k not in spoilt)


# ---------------------------------------------------------------------------
# The send log
# ---------------------------------------------------------------------------

def check_close_id(close_id):
    schema = schemas.load('entries')
    problems = schemas._validate(close_id, schema['$defs']['close_id'], schema, 'close_id')
    if problems:
        raise ScreenRefused('%r is not a close id (<session>@<RFC 3339 UTC time>)' % close_id)


def entries_file(session, explicit=None, config=None, make=True):
    """The session's entries file, by the order in this module's docstring. The default folder is made where it is not
    there, unless `make` is False."""
    if explicit:
        return Path(explicit)
    data, path = rows.load_config(config)
    if data.get('entries_folder'):
        folder = rows.relative_to_config(data['entries_folder'], path)
    else:
        top = rows.git_top(Path(os.getcwd()).resolve())
        if top is None:
            raise ScreenRefused('no entries folder could be named: no --entries, no entries_folder in a config, '
                                'and the working folder is in no git repository')
        folder = rows.make_default_folder(top) if make else top / rows.SKILL_FOLDER
    return Path(folder) / rows.file_name(session)


def _lock(handle):
    if os.name == 'nt':
        import msvcrt
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        return lambda: (handle.seek(0), msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1))
    import fcntl
    fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
    return lambda: fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


class SendLog:
    """The send log's lines for one close, appended to the session's entries file, each checked against the
    entries schema before it is written. It knows which objects this run has cleared and which the user's approval
    covers, and refuses a request for any other."""

    def __init__(self, path, close_id):
        self.path = Path(path)
        self.close_id = close_id
        self.cleared = set()
        self.covered = set()
        self.lock = threading.Lock()
        self.schema = schemas.load('entries')

    def append(self, record):
        record = dict({'record': 'send', 'close_id': self.close_id}, **record)
        problems = schemas.validate(record, self.schema)
        if problems:
            raise ScreenRefused('a send-log line was refused by the entries schema: %s' % '; '.join(problems))
        data = (json.dumps(record, ensure_ascii=False) + '\n').encode('utf-8')
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(str(self.path), 'ab') as handle:
                release = _lock(handle)
                try:
                    handle.seek(0, os.SEEK_END)
                    handle.write(data)
                    handle.flush()
                finally:
                    release()
        return record

    def screened(self, kind, object_id, answer, by=None):
        self.append(dict({'request_id': SCREENED_ID, 'object_kind': kind, 'object_id': object_id, 'step': 'screened',
                          'answer': answer}, **({'by': by} if by else {})))
        if answer == CLEARED:
            self.cleared.add((kind, object_id))

    def withheld(self, kind, object_id, label):
        self.append({'request_id': WITHHELD_ID, 'object_kind': kind, 'object_id': object_id, 'step': 'withheld',
                     'class': label})

    def approved(self, value, sending, service):
        """Log the user's approval of a send: `sending` is [(kind, id, state)], the objects it covers."""
        self.append({'request_id': APPROVED_ID, 'step': 'approved', 'approval': value, 'objects': len(sending),
                     'service': service['url']})
        self.covered = set((kind, object_id) for kind, object_id, _state in sending)

    def require(self, kind, object_id):
        """Raise unless this run has cleared the object and the user's approval covers it."""
        if (kind, object_id) not in self.cleared:
            raise NotScreened('%s %s has no cleared screen answer in the send log; nothing is sent'
                              % (kind, object_id))
        if (kind, object_id) not in self.covered:
            raise NotApproved('%s %s is in no send the user has approved; nothing is sent' % (kind, object_id))

    def sending(self, kind, object_id):
        self.require(kind, object_id)
        request_id = str(uuid.uuid4())
        self.append({'request_id': request_id, 'object_kind': kind, 'object_id': object_id, 'step': 'sending'})
        return request_id

    def outcome(self, request_id, kind, object_id, answered):
        self.append({'request_id': request_id, 'object_kind': kind, 'object_id': object_id, 'step': 'outcome',
                     'outcome': 'answered' if answered else 'failed'})


def screen(objects, classes, answers, log, keyed=True):
    """Screen every object and log the answers. Returns (cleared {(kind, id)}, withheld [{kind, id, class}]).

    `answers` is read_answers()'s result, or None where the agent was not asked. With `keyed`, an answer is looked up
    by the object's answer_key(), so it clears only the text it was given for; without it, by the object's id, for a
    caller whose ids are already bound to the text the screener read. Every line is written before any
    request; with an object left for the agent and no answers, nothing is written and ScreenRefused is raised."""
    if classes and answers is None and needs_judgement(objects, classes):
        raise ScreenRefused('the screen needs the agent\'s answers for %d object(s): run with --question <file>, '
                            'answer it, then run with --answers <file>; nothing was sent'
                            % len(needs_judgement(objects, classes)))
    held = collections.Counter((item['kind'], item['id']) for item in objects)
    decided = []
    for item in objects:
        found, by = pattern_class(item['state'], classes), BY_PATTERN
        if held[(item['kind'], item['id'])] > 1:
            found, by = REPEATED_ID, BY_REPEATED_ID
        elif not classes:
            found, by = CLEARED, BY_NO_CLASS
        elif found is None:
            key = answer_key(item, classes) if keyed else item['id']
            found, by = (answers or {}).get(key), BY_AGENT
            if found is None:
                found, by = SCREEN_FAILED, BY_FAILED_SCREEN
        decided.append((item, found, by))
    return log_decisions(decided, log)


def log_decisions(decided, log):
    """Log each (object, answer, what decided it): every `screened` line, then a `withheld` line for each object not
    cleared. Returns what screen() returns."""
    cleared, withheld = set(), []
    for item, answer, by in decided:
        log.screened(item['kind'], item['id'], answer, by)
    for item, answer, _by in decided:
        if answer == CLEARED:
            cleared.add((item['kind'], item['id']))
        else:
            log.withheld(item['kind'], item['id'], answer)
            withheld.append({'object_kind': item['kind'], 'object_id': item['id'], 'class': answer})
    return cleared, withheld


# ---------------------------------------------------------------------------
# The user's approval
# ---------------------------------------------------------------------------

def approval_value(sending, service):
    """The value that approves exactly this send: a digest of the service's address, the model and each object's kind,
    id and state as it would be sent. `sending` is [(kind, id, state)]."""
    body = json.dumps([service['url'], service['model'], sending], sort_keys=True, ensure_ascii=False,
                      separators=(',', ':'))
    return hashlib.sha256(body.encode('utf-8')).hexdigest()[:16]


class Unwritten(SendLog):
    """A send log that writes nothing, for a screen whose result the user has yet to see."""

    def append(self, record):
        pass


def approve(decide, states, service, given, log):
    """Screen a send, then put it to the user or check the approval they gave. `decide(log)` runs the screen into a log
    and returns (the cleared, the withheld); `states` is [(kind, id, state as it would be sent)] for every object.

    Returns (cleared, withheld, review). Where something is cleared and `given` is None, `review` is what to show the
    user, and nothing is logged: the caller writes its file, prints it and sends nothing. Otherwise it is None and the
    caller may go on, with the screen's lines logged and then, where anything would go, the approval. Any value but this
    send's own raises ScreenRefused, and logs nothing."""
    cleared, withheld = decide(Unwritten(log.path, log.close_id))
    sending = [item for item in states if (item[0], item[1]) in cleared]
    value = approval_value(sending, service)
    if given is None and sending:
        return cleared, withheld, {
            'review': True, 'close_id': log.close_id, 'service': service['url'], 'model': service['model'],
            'would_send': [{'object_kind': kind, 'object_id': object_id,
                            'characters': len(json.dumps(state, ensure_ascii=False))}
                           for kind, object_id, state in sending],
            'withheld': withheld, 'approval': value}
    if given is not None and given != value:
        raise ScreenRefused('the value given by --approved is not the one for what would be sent now; nothing was '
                            'sent. Run the command that gave the review again for a new one')
    cleared, withheld = decide(log)
    if sending:
        log.approved(value, sending, service)
    return cleared, withheld, None


# ---------------------------------------------------------------------------
# The review file
# ---------------------------------------------------------------------------

def hidden(char):
    """Whether a reader could not see the character, line breaks and tabs aside."""
    return char not in '\n\t' and bool(unicodedata.category(char) in HIDDEN_CATEGORIES or HIDDEN.match(char))


def code_of(char):
    units = char.encode('utf-16-be', 'surrogatepass').hex()
    return ''.join('\\u' + units[start:start + 4] for start in range(0, len(units), 4))


def shown(text):
    """The text with each hidden character, and the backslash of each code typed as text, as its `\\u` code."""
    return ''.join(code_of(char) if hidden(char) or CODE.match(text, at) else char for at, char in enumerate(text))


def shown_as_json(value):
    """The value as JSON on one line, with each hidden character as its `\\u` code, which JSON reads back."""
    return ''.join(code_of(char) if hidden(char) else char for char in json.dumps(value, ensure_ascii=False))


def shown_on_one_line(text):
    return shown(text).replace('\n', '\\u000a')


def fields_of(value, name=''):
    """Each (name, value) in a state that holds no other: `outer.inner` in an object, `outer[1]` in a list. A list that
    holds only one-line texts is one value."""
    if isinstance(value, dict) and value:
        for key, inner in value.items():
            yield from fields_of(inner, '%s.%s' % (name, key) if name else key)
    elif isinstance(value, list) and not all(isinstance(inner, str) and '\n' not in inner for inner in value):
        for number, inner in enumerate(value, 1):
            yield from fields_of(inner, '%s[%d]' % (name, number))
    else:
        yield name, value


def record_lines(state):
    """A record's lines in the review file, each indented."""
    lines = []
    for name, value in fields_of(state):
        name = '    %s:' % shown_on_one_line(name)
        if isinstance(value, str) and value:
            lines += [name] + ['        ' + line for line in shown(value).split('\n')]
        else:
            lines.append('%s %s' % (name, shown_as_json(value)))
    return lines


def review_text(review, states):
    """The review file's text: approve()'s review, with the text of each record it would send from `states`."""
    held = dict(((kind, object_id), state) for kind, object_id, state in states)
    sending, withheld = review['would_send'], review['withheld']
    lines = ['Address of the labelling service: %s' % shown_on_one_line(review['service']),
             'Model: %s' % shown_on_one_line(review['model']), 'Records that would go: %d' % len(sending), '']
    for number, item in enumerate(sending, 1):
        lines.append('Record %d of %d: %s `%s`, %d characters as sent'
                     % (number, len(sending), item['object_kind'], shown_on_one_line(item['object_id']),
                        item['characters']))
        lines += [''] + record_lines(held[(item['object_kind'], item['object_id'])]) + ['']
    lines.append('Records withheld: %d' % len(withheld))
    lines += ['- `%s`: %s' % (shown_on_one_line(item['object_id']), shown_on_one_line(item['class']))
              for item in withheld]
    lines += ['', "The skill's own questions about the failure modes go with each record.", '',
              '[end: %d records]' % len(sending)]
    return '\n'.join(lines) + '\n'


def write_review(path, review, states):
    """Write the review file: `states` are the ones approve() was given."""
    Path(path).write_text(review_text(review, states), encoding='utf-8')


# ---------------------------------------------------------------------------
# Reading a close's lines: the statement and the check
# ---------------------------------------------------------------------------

def close_lines(path, close_id):
    """This close's send-log lines, in file order. A missing file gives none."""
    path = Path(path)
    if not path.is_file():
        return []
    out = []
    for number, text in rows.lines_of(path.read_bytes()):
        if text is None:
            raise ValueError('%s line %d is not a UTF-8 line' % (path, number))
        try:
            record = schemas.read_json(text)
        except ValueError:
            raise ValueError('%s line %d is not RFC 8259 JSON' % (path, number))
        if isinstance(record, dict) and record.get('record') == 'send' and record.get('close_id') == close_id:
            out.append(record)
    return out


def statement(path, close_id, service=None, classes=None):
    """What this close sent and withheld, from its own lines only."""
    lines = close_lines(path, close_id)
    sent_objects, answered, requests = [], set(), []
    withheld, cleared = {}, set()  # the objects withheld as the last decision has it; those cleared since an approval
    for line in lines:
        if line['step'] == 'approved':
            for decided in cleared:
                withheld.pop(decided, None)
            cleared = set()
            continue
        key = (line['object_kind'], line['object_id'])
        decided = (line['object_kind'], WINDOW_RUN.sub(r'\1', line['object_id']))
        if line['step'] == 'screened' and line.get('answer') == CLEARED:
            cleared.add(decided)
        elif line['step'] == 'sending':
            requests.append(line['request_id'])
            if key not in sent_objects:
                sent_objects.append(key)
        elif line['step'] == 'outcome' and line.get('outcome') == 'answered':
            answered.add(line['request_id'])
        elif line['step'] == 'withheld':
            cleared.discard(decided)
            withheld[decided] = {'object_kind': line['object_kind'], 'object_id': line['object_id'],
                                 'class': line['class']}
    unique = list(dict.fromkeys(requests))
    counts = {'objects': len(sent_objects), 'requests_answered': len([r for r in unique if r in answered]),
              'requests_unanswered': len([r for r in unique if r not in answered])}
    said = []
    if classes is not None:
        said.append(('classes in force: %s' % ', '.join(labels_of(classes))) if classes else NO_CLASS)
    if not sent_objects:
        said.append('none was sent')
    else:
        said.append('%d object(s) sent: %d request(s) answered, %d sent and unanswered'
                    % (counts['objects'], counts['requests_answered'], counts['requests_unanswered']))
    said += ['%(object_kind)s %(object_id)s: %(class)s -> withheld' % each for each in withheld.values()]
    out = {'sends': True, 'close_id': close_id, 'sent': counts, 'withheld': list(withheld.values()), 'statement': said}
    if service is not None:
        out['service'] = service.get('url')
    if classes is not None:
        out['classes_in_force'] = labels_of(classes)
    return out


def approved_calls(path, close_id):
    """{call id: (requests sent, requests answered)} for each call approved for labelling at this close, counted from
    its last approval. A call withheld since is left out: the statement names it."""
    cleared, requests = set(), {}
    for line in close_lines(path, close_id):
        if line['step'] == 'approved':
            requests.update((call_id, {}) for call_id in cleared)
            cleared = set()
            continue
        if line['object_kind'] != CALL:
            continue
        call_id = line['object_id']
        if line['step'] == 'screened' and line.get('answer') == CLEARED:
            cleared.add(call_id)
        elif line['step'] == 'withheld':
            cleared.discard(call_id)
            requests.pop(call_id, None)
        elif line['step'] in ('sending', 'outcome'):
            requests.setdefault(call_id, {})[line['request_id']] = line.get('outcome') == 'answered'
    return dict((call_id, (len(tries), sum(tries.values()))) for call_id, tries in requests.items())


def before_approvals(lines):
    """True for a close that sent something and was logged before there were approvals: no `approved` line, and no
    `by`, which the same release added, on any line."""
    steps = [line['step'] for line in lines]
    return 'sending' in steps and 'approved' not in steps and not any('by' in line for line in lines)


def check(path, close_id):
    """[why] for each `sending` line that no cleared `screened` line for its object precedes, or no `approved` line; []
    when both precede every one. A close logged before there were approvals is not failed for having none."""
    lines = close_lines(path, close_id)
    cleared, approved, problems = set(), before_approvals(lines), []
    for line in lines:
        if line['step'] == 'approved':
            approved = True
            continue
        key = (line['object_kind'], line['object_id'])
        if line['step'] == 'sending' and not approved:
            problems.append('request %s for %s %s has no approval before it' % ((line['request_id'],) + key))
        if line['step'] == 'screened':
            if line.get('answer') == CLEARED:
                cleared.add(key)
            else:
                cleared.discard(key)
        elif line['step'] == 'sending' and key not in cleared:
            problems.append('request %s for %s %s has no cleared screen answer before it'
                            % (line['request_id'], line['object_kind'], line['object_id']))
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(prog='screen.py', description='Check or state a close\'s send log.')
    parser.add_argument('command', choices=('check', 'statement'))
    parser.add_argument('--entries', required=True)
    parser.add_argument('--close-id', required=True)
    parser.add_argument('--config')
    try:
        args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    try:
        if args.command == 'check':
            problems = check(args.entries, args.close_id)
            for problem in problems:
                print('screen.py: %s' % problem)
            if before_approvals(close_lines(args.entries, args.close_id)):
                print('screen.py: this close was logged before sends were approved, so it holds no approval; it is '
                      'not failed for that')
            print(json.dumps({'checked': args.close_id, 'problems': len(problems)}))
            return 1 if problems else 0
        classes = load_classes(args.config) if args.config else None
        print(json.dumps(statement(args.entries, args.close_id, classes=classes), ensure_ascii=False))
        return 0
    except (OSError, ValueError, ScreenRefused) as exc:
        print('screen.py: %s' % exc, file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
