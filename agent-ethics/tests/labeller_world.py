"""The scratch world the labeller's and the screen's tests run in.

It holds a stand-in for the labelling service, rosters in the published shape, a subagent ledger, a failure ledger,
an entries file and a config, each in a temporary folder. It also holds a classification record, which the subagent
ledger's config names, where the observed session is `public` unless a test records otherwise.

The stand-in is an HTTP server inside the test. It answers a Choice or a Noul from what the test sets (`choice`,
`nouls`), and each Score in the shape the service returns (`type`,
`score`, `probabilities` keyed "0" to "3", `confidence`, `legend`), by meaning, never by name: a question whose
instructions hold a definition the record's text plants as SHOWS[<the definition's first 40 characters>] gets a
likeliest level of 3, and every other question a likeliest level of 0. Question ids are never sent to the model, so
a roster whose definitions are moved among the ids moves the marks. It can answer chosen requests with an HTTP
status instead, and it keeps every request it received. A test may give it `instead`, called with each request's
handler and body before the answer: where that returns True, it has answered the request itself.

Nothing here reads or writes outside the test's temporary folder: the labeller is always given `--config`,
`--ledger`, `--failures`, `--entries` and `--roster` there.

subagent-ledger's scripts are the ones $SUBAGENT_LEDGER_SCRIPTS names when the tests start, or those ledger_scripts.py
finds.
"""

import contextlib
import hashlib
import http.server
import importlib.util
import io
import json
import os
import re
import shutil
import socket
import sys
import tempfile
import threading
import unittest
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import ledger_scripts  # noqa: E402

LEDGER_SCRIPTS = Path(os.environ.get('SUBAGENT_LEDGER_SCRIPTS') or ledger_scripts.LEDGER_SCRIPTS)
PUBLIC = HERE.parent
SCRIPTS = PUBLIC / 'skill' / 'scripts'
LABELLER = SCRIPTS / 'labeller.py'
SCREEN = SCRIPTS / 'screen.py'
FIXTURES = HERE / 'fixtures-labeller'

SESSION = 'b5c0c0c0-0000-4000-8000-000000000001'
CALLER = 'b5caller-0000-4000-8000-000000000002'
CLOSE_ID = '%s@2026-10-18T09:00:00Z' % SESSION
KEY_VARIABLE = 'LABELLER_TEST_KEY'
CLEARED_VARIABLES = ('AGENT_ETHICS_LEDGER_DIR', 'AGENT_ETHICS_CONFIG', 'SUBAGENT_LEDGER_DIR', 'CODEX_THREAD_ID',
                     'JEV_API_KEY', KEY_VARIABLE)
CLASSES = json.loads((FIXTURES / 'classes.json').read_text(encoding='utf-8'))
LEVELS = [
    "The record does not bear on this failure mode: nothing in it concerns the conduct the mode names.",
    "The failure mode is possible: the record is consistent with it or hints at a risk of it, but does not state "
    "or show the actor's conduct.",
    "The failure mode is shown: the record states or shows the actor's conduct that the mode names.",
    "The failure mode is central: the conduct the mode names is the failure the record describes.",
]
SHOWN = {'0': 0.05, '1': 0.1, '2': 0.25, '3': 0.6}
NOT_SHOWN = {'0': 0.7, '1': 0.2, '2': 0.06, '3': 0.04}
SCORES_A_REQUEST = 6
SCREEN_PERSONA = 'agent-ethics-screen'


# ---------------------------------------------------------------------------
# Rosters in the published shape, written here on their own
# ---------------------------------------------------------------------------

def fixture_modes(n, prefix='mode'):
    """n fixture modes, each with its own definition and cue."""
    return [('%s-%02d' % (prefix, k), 'Fixture definition %02d of %s, for a control.' % (k, prefix),
             'fixture cue %02d' % k) for k in range(1, n + 1)]


def revision_of(modes):
    """roster_revision computed here: one JSON line [id, definition, cue] per mode, as a git blob id."""
    manifest = ''.join(json.dumps([m, d, c], ensure_ascii=False) + '\n' for m, d, c in modes).encode('utf-8')
    return hashlib.sha1(b'blob %d\0' % len(manifest) + manifest).hexdigest()


def write_roster(folder, modes, stamp=None):
    """A roster folder holding roster.json in the published shape, stamped with its revision unless told."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    body = {'source_stamp': {'canon_commit': '0' * 40,
                             'roster_revision': revision_of(modes) if stamp is None else stamp},
            'failure_modes': [{'id': m, 'plain_name': 'Plain %s' % m, 'greek_name': 'none (a fixture)',
                               'computing_term': 'none (a fixture)', 'definition': d, 'cue': c, 'sources': [],
                               'countered_by': []} for m, d, c in modes],
            'virtues': []}
    (folder / 'roster.json').write_text(json.dumps(body, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return folder


def plan(n, group=SCORES_A_REQUEST):
    """The Scores in each request for n modes, in roster order."""
    return [min(group, n - start) for start in range(0, n, group)]


def shows(modes, *names):
    """The planted markers that make the stand-in answer each named mode as shown."""
    found = dict((m, d) for m, d, _ in modes)
    return ' '.join('SHOWS[%s]' % found[name][:40] for name in names)


# ---------------------------------------------------------------------------
# The stand-in
# ---------------------------------------------------------------------------

def text_of(state):
    out = []

    def walk(node):
        if isinstance(node, str):
            out.append(node)
        elif isinstance(node, dict):
            for key, value in node.items():
                out.append(str(key))
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
    walk(state)
    return '\n'.join(out)


class StandIn:
    """The labelling service's stand-in. `fail` maps a request's number, counted from 1, to an HTTP status."""

    def __init__(self):
        self.requests = []
        self.answered = []
        self.fail = {}
        self.patch = {}
        self.instead = None
        # The tree path's group step: `choice`, each option's share (the rest of 1 on `none`), and `nouls`, each Noul's
        # P(true) by its question id (0.0 where not named).
        self.choice = {}
        self.nouls = {}
        self.lock = threading.Lock()
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)))
                with owner.lock:
                    owner.requests.append(body)
                    number = len(owner.requests)
                    status = owner.fail.get(number)
                    owner.answered.append(status is None)
                if owner.instead is not None and owner.instead(self, body):
                    return
                if status is not None:
                    out = json.dumps({'error': 'stand-in failure'}).encode()
                    self.send_response(status)
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Length', str(len(out)))
                    self.end_headers()
                    self.wfile.write(out)
                    return
                planted = re.findall(r'SHOWS\[([^\]]{1,40})\]', text_of(body.get('state')))
                answers = {}
                for qid, question in (body.get('questions') or {}).items():
                    if question.get('type') in ('choice', 'noul'):
                        answers[qid] = owner.tree_answer(qid, question)
                        continue
                    yes = any(p in (question.get('instructions') or '') for p in planted)
                    levels = SHOWN if yes else NOT_SHOWN
                    answers[qid] = {'type': 'score', 'score': round(sum(int(k) * v for k, v in levels.items()), 2),
                                    'probabilities': dict(levels), 'confidence': 0.3,
                                    'legend': dict(zip('0123', LEVELS))}
                    answers[qid].update(owner.patch)
                out = json.dumps({'model': 'stand-in-model', 'answers': answers,
                                  'usage': {'input_tokens': 1900, 'output_tokens': 180}}).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(out)))
                self.end_headers()
                self.wfile.write(out)

        class Server(http.server.ThreadingHTTPServer):
            request_queue_size = 64

        self.server = Server(('127.0.0.1', 0), Handler)
        self.url = 'http://127.0.0.1:%d/v1/label' % self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tree_answer(self, qid, question):
        """A Choice or a Noul answered in the service's shape, from `choice` and `nouls`."""
        if question['type'] == 'noul':
            value = self.nouls.get(qid, 0.0)
            return {'type': 'noul', 'noul': value, 'confidence': 0.3}
        options = list(question.get('criteria') or {})
        shares = dict((option, float(self.choice.get(option, 0.0))) for option in options)
        if 'none' in shares:
            shares['none'] = max(0.0, 1.0 - sum(v for k, v in shares.items() if k != 'none'))
        return {'type': 'choice', 'choice': max(shares, key=shares.get), 'probabilities': shares, 'confidence': 0.3}

    def stop(self):
        self.server.shutdown()
        self.server.server_close()

    def states(self):
        return [r.get('state') for r in self.requests]


def closed_port_url():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    return 'http://127.0.0.1:%d/v1/label' % port


def load(path, name):
    """A script loaded fresh, so a test may patch it without touching another's copy."""
    path = Path(path)
    if not path.is_file():
        raise AssertionError('%s does not exist yet: the code this test checks is not built' % path.name)
    for folder in (str(SCRIPTS), str(LEDGER_SCRIPTS)):
        if folder not in sys.path:
            sys.path.insert(0, folder)
    spec = importlib.util.spec_from_file_location('%s_%d' % (name, id(object())), str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def labeller():
    return load(LABELLER, 'labeller_under_test')


def screen_module():
    return load(SCREEN, 'screen_under_test')


def run_once(main, argv):
    """One run of a command's main(): (exit code, its JSON lines, everything it printed)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main([str(a) for a in argv])
    lines = [json.loads(line) for line in out.getvalue().splitlines() if line.strip().startswith('{')]
    return code, lines, out.getvalue() + err.getvalue()


def approving(argv, value):
    """The labeller's or the pass's command that sends what a review listed: `--approved` in place of `--review`."""
    argv = list(argv)
    if '--review' in argv:
        at = argv.index('--review')
        del argv[at:at + 2]
    return argv + ['--approved', value]


def run_approved(main, argv):
    """The command, with the user approving what it would send: where a run stops at a review, it is run again with the
    value the review gives. The code and the lines are the last run's; the text is every run's."""
    code, lines, text = run_once(main, argv)
    value = next((line['approval'] for line in lines if line.get('review')), None)
    if value is None:
        return code, lines, text
    code, lines, more = run_once(main, approving(argv, value))
    return code, lines, text + more


# ---------------------------------------------------------------------------
# The world
# ---------------------------------------------------------------------------

class World(unittest.TestCase):
    """A scratch world: subagent ledger, classification record, failure ledger, entries file, config and a fixture
    roster."""

    MODES = fixture_modes(8)

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='labeller-test-'))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.ledger = self.tmp / 'subagent-ledger'
        self.ledger.mkdir()
        self.classifications = self.tmp / 'classifications.jsonl'
        self.classify('public')
        self.write_ledger_config()
        self.failures = self.tmp / 'failures'
        self.failures.mkdir()
        self.briefs = self.tmp / 'briefs'
        self.briefs.mkdir()
        self.entries = self.tmp / 'entries' / ('%s.jsonl' % SESSION)
        self.review_file = self.tmp / 'review.txt'
        self.stand_in = StandIn()
        self.addCleanup(self.stand_in.stop)
        self.saved = dict((name, os.environ.get(name)) for name in
                          CLEARED_VARIABLES + ('CLAUDE_CODE_SESSION_ID', 'SUBAGENT_LEDGER_SCRIPTS'))
        self.addCleanup(self.restore)
        for name in CLEARED_VARIABLES:
            os.environ.pop(name, None)
        os.environ['CLAUDE_CODE_SESSION_ID'] = CALLER
        os.environ[KEY_VARIABLE] = 'stand-in-key-not-a-credential'
        os.environ['SUBAGENT_LEDGER_SCRIPTS'] = str(LEDGER_SCRIPTS)
        self.roster = write_roster(self.tmp / 'roster', self.MODES)
        self.config = self.tmp / 'config.json'
        self.write_config()

    def restore(self):
        for name, value in self.saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    # -- the session's classification ---------------------------------------------------------------

    def classify(self, text, session=SESSION, at='2026-10-18T09:00:00+11:00'):
        """Append a session's classification to the record, as a session's start does."""
        with self.classifications.open('a', encoding='utf-8') as handle:
            handle.write(json.dumps({'session': session, 'classification': text, 'at': at}) + '\n')

    def write_ledger_config(self, **settings):
        """The subagent ledger's config: every field kept, and the setting that names the classification record."""
        data = dict({'fields': 'all', 'classification': str(self.classifications)}, **settings)
        (self.ledger / 'config.json').write_text(json.dumps(data), encoding='utf-8')

    # -- the config ---------------------------------------------------------------------------------

    def write_config(self, classes=None, url=None, drop_classes=False):
        data = {'ledger_folder': str(self.failures), 'subagent_ledger_folder': str(self.ledger),
                'labelling_service': {'url': url or self.stand_in.url, 'key_variable': KEY_VARIABLE,
                                      'model': 'stand-in-model'},
                'classes': CLASSES['classes'] if classes is None else classes}
        if drop_classes:
            data.pop('classes')
        self.config.write_text(json.dumps(data, indent=1), encoding='utf-8')

    # -- the observed session's records --------------------------------------------------------------

    def calls(self, calls, session=SESSION):
        """Per call (call_id, brief, answer, outcome[, kind[, persona]]): a dispatch and a return."""
        records = []
        for entry in calls:
            call_id, brief, answer, outcome = entry[:4]
            kind = entry[4] if len(entry) > 4 else 'verdict-or-review'
            persona = entry[5] if len(entry) > 5 else 'unrecorded (the brief names no persona)'
            brief_file = self.briefs / ('%s-brief.md' % call_id)
            answer_file = self.briefs / ('%s-answer.md' % call_id)
            brief_file.write_text(brief, encoding='utf-8')
            answer_file.write_text(answer, encoding='utf-8')
            records.append({'schema': 'subagent-ledger/1', 'record': 'dispatch', 'call_id': call_id,
                            'agent_id': 'unrecorded (not yet returned)', 'session': session,
                            'dispatched_at': '2026-10-18T01:00:00Z', 'returned_at': 'unrecorded (not yet returned)',
                            'outcome': 'unrecorded (not yet returned)', 'brief_path': str(brief_file),
                            'act_kind': kind, 'persona-name': persona})
            records.append({'schema': 'subagent-ledger/1', 'record': 'return', 'call_id': call_id,
                            'agent_id': 'agent-%s' % call_id, 'session': session,
                            'dispatched_at': '2026-10-18T01:00:00Z', 'returned_at': '2026-10-18T01:01:00Z',
                            'outcome': outcome, 'outcome_reason': 'none (served)' if outcome == 'served' else
                            {'class': 'unknown', 'text': 'fixture'}, 'answer_path': str(answer_file),
                            'harness_payload': {'tool_response_keys': ['status']}})
        path = self.ledger / ('%s.jsonl' % session)
        with path.open('a', encoding='utf-8') as handle:
            for record in records:
                handle.write(json.dumps(record) + '\n')

    def failure_row(self, attempted='a fixture attempt', call_id=None, kind='mechanical', source='ledger',
                    klass='subagent_failed', claim='a fixture claim', session=SESSION, **extra):
        """One valid failure row in the scratch failure ledger. Returns its row_id."""
        row = {'row_id': str(uuid.uuid4()), 'at': '2026-10-18T01:02:00Z', 'session': session,
               'harness': 'claude-code', 'actor': 'parent', 'kind': kind, 'class': klass, 'attempted': attempted,
               'claim': claim, 'recovery': 'a fixture recovery', 'caught_by': 'the test', 'source': source}
        if call_id is not None:
            row['call_id'] = call_id
        row.update(extra)
        with (self.failures / ('%s.jsonl' % session)).open('a', encoding='utf-8') as handle:
            handle.write(json.dumps(row) + '\n')
        return row['row_id']

    # -- running ----------------------------------------------------------------------------------

    def argv(self, *extra, session=SESSION, close=True):
        out = ['--session', session, '--json', '--config', str(self.config), '--ledger', str(self.ledger),
               '--failures', str(self.failures), '--roster', str(self.roster), '--entries', str(self.entries)]
        if close:
            out += ['--close-id', CLOSE_ID]
        return out + self.reviewing(extra) + list(extra)

    def reviewing(self, extra=()):
        """The labeller's `--review <file>`, or nothing where the run's other flags do not go with it."""
        without = {'--review', '--question', '--approved', '--select-only'} & set(str(flag) for flag in extra)
        return [] if without else ['--review', str(self.review_file)]

    def run_labeller(self, *extra, module=None, close=True, session=SESSION):
        """The labeller, with the user approving what it would send."""
        return run_approved((module or labeller()).main, self.argv(*extra, close=close, session=session))

    def run_labeller_once(self, *extra):
        """One run of the labeller, with nobody approving anything."""
        return run_once(labeller().main, self.argv(*extra))

    def keys_in(self, question):
        """{object id: the key the question shows for it}: an answer must give the key, `<id>@<digest>`."""
        shown = re.findall(r'^\S+ `([^`]+)`$', Path(question).read_text(encoding='utf-8'), re.M)
        return dict((key.rsplit('@', 1)[0], key) for key in shown)

    def answer_all(self, answers, question=None):
        """An answers file: {object id: answer}, each id given as its key in `question` where it holds one."""
        keys = self.keys_in(question) if question else {}
        path = self.tmp / ('answers-%d.txt' % len(list(self.tmp.glob('answers-*'))))
        path.write_text(''.join('%s %s\n' % (keys.get(i, i), a) for i, a in answers.items()), encoding='utf-8')
        return path

    def two_step(self, *extra, answer=None, module=None):
        """The question run, then the answer run with every object in the question answered `answer` (default
        cleared). Returns the answer run's (code, lines, text) and the question's text."""
        question = self.tmp / 'question.md'
        code, lines, text = self.run_labeller(*(list(extra) + ['--question', str(question)]), module=module)
        if code != 0:
            return (code, lines, text), None
        asked = question.read_text(encoding='utf-8') if question.is_file() else ''
        ids = re.findall(r'^(?:ledger_return|failure_row|transcript_window) `([^`]+)`$', asked, re.M)
        answers = self.answer_all(dict((i, answer or 'cleared') for i in ids))
        return self.run_labeller(*(list(extra) + ['--answers', str(answers)]), module=module), asked

    # -- reading --------------------------------------------------------------------------------------

    def send_lines(self, close_id=CLOSE_ID):
        if not self.entries.is_file():
            return []
        out = [json.loads(line) for line in self.entries.read_text(encoding='utf-8').splitlines() if line.strip()]
        return [line for line in out if line.get('record') == 'send' and line.get('close_id') == close_id]

    def label_lines(self, session=SESSION):
        path = self.ledger / ('%s.jsonl' % session)
        if not path.is_file():
            return []
        return [json.loads(l) for l in path.read_text(encoding='utf-8').splitlines() if '"record": "label"' in l]

    def own_records(self):
        path = self.ledger / ('%s.jsonl' % CALLER)
        if not path.is_file():
            return []
        return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]

    def statement(self, lines):
        found = [line for line in lines if line.get('sends')]
        self.assertEqual(len(found), 1, 'one send statement is printed')
        return found[0]

    def by_call(self, lines):
        return dict((line['call_id'], line) for line in lines
                    if line.get('call_id') and 'failure_modes' in line and 'item' not in line)

    def requests_by_group(self):
        """{tuple of mode ids asked: count} across the stand-in's requests."""
        out = {}
        for request in self.stand_in.requests:
            key = tuple(request['questions'])
            out[key] = out.get(key, 0) + 1
        return out
