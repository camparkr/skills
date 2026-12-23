"""Tests that decide.py asks Jev only for a session whose classification may go, and records the answer.

Before each request decide.py asks the ledger skill's classification.py whether the session's work may go. A request
that may not go is held: nothing is sent, and it ends as a failed request does. Each check here is named for the
statement it proves:

  D-1   public: every request goes; each pair of ledger records, and each decision record that asked, says so
  D-2   sensitive: no request; exit 3; the pending file is written; each held pair and each asked decision say so
  D-3   no setting, an empty record, another session's line: no request; `none`, held, with the reason for each
  D-4   public, changed to sensitive at the first request: one request, and every later one is held
  D-5   sensitive, with no key: held by the check, not reported as a missing key
  D-6   a marker in the part, on one line and on several, public and sensitive: no file the run writes holds it
  D-7   a stage, with one harness and one model listed: only the effort decision asked, so only its record says so
  D-8   the record named by a path relative to the ledger folder, the script run from another folder: every request goes
  D-10  a ledger skill with no classification.py, or with one that cannot be imported: no request; `none`, held
  D-11  a failed request whose reply quotes it: only the HTTP status or the error's class is kept, and nothing the run
        writes or prints holds the part
  D-12  public, changed to sensitive at a first request that fails and is retried: the retry is held
  D-13  requests held for different reasons: a decision's record takes its own requests' binding, the first held one's
  D-14  internal, which the ledger folder lets go: every request goes; client-confidential, which it does not: none
  S-1   every ledger record of a request, and every decision record that asked, carries `classification`,
        `endpoint_binding` and `binding_verification`, and each that reads `permitted` reads a classification the
        ledger folder lets go (assert_s1, which every check here calls)

Jev is the stand-in test_decide.py defines; no test calls the live service. Each check writes its own classification
record and names it through the `classification` setting of its own ledger folder's config.json. The reader's own rules
are tested in the ledger skill.

Run from the skill's folder:  python3 -m unittest discover -s tests
"""

import datetime
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_decide import FIXTURES, KEYS, LEDGER_SCRIPTS, SCRIPT, SESSION, StandIn, script_env  # noqa: E402

OTHER_SESSION = SESSION[:-1] + '6'                    # the likeness: only the last character differs
TEST_KEY = 'stand-in-key-not-a-credential'
BINDING = ('classification', 'endpoint_binding', 'binding_verification')
NO_REQUEST = 'unrecorded (no request was sent)'
NO_HTTP = 'unrecorded (no HTTP answer)'
# The parent's harness is on the list, so the model decision is asked even where the harness decision is held.
SEVERAL_LISTED = ['--reachable', str(FIXTURES / 'reachable-two.json'), '--parent-harness', 'harness-b',
                  '--parent-model', 'model-b1']
ONE_LISTED = ['--reachable', str(FIXTURES / 'reachable-one.json')]
STAGE = ['--fixed-figure', 'builder', '--fixed-by', '/build']
EVERY_DECISION = {'d1-act', 'd5-form', 'd3-figure', 'd6-harness', 'd7-model', 'd4-effort', 'd8-keep'}
# With the act decision held no kind is read, so the form, the persona and keep or send are not asked.
ASKED_WHEN_HELD = {'d1-act', 'd6-harness', 'd7-model', 'd4-effort'}

# The reasons, word for word.
NOT_CONFIGURED = 'held: no classification source is configured'
NONE_RECORDED = 'held: no classification is recorded for this session'
SENSITIVE = "held: the session's classification is sensitive"
READER_FAILED = "held: the ledger skill's classification.py could not be used (%s)"

# A stand-in for the ledger skill's reader: public for the first request, sensitive for the second, then internal.
CHANGING_READER = '''answers = [('public', None), ('sensitive', 'held: sensitive')]


def read(folder, session):
    return answers.pop(0) if answers else ('internal', 'held: internal')
'''


def change(classification, hours=0, session=SESSION):
    """One line of a classification record, stamped `hours` from now."""
    at = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=hours)
    return json.dumps({'session': session, 'classification': classification, 'at': at.isoformat()}) + '\n'


def binding(holder):
    """What a decision record, or a ledger record's harness_payload, says of the binding."""
    return tuple(holder.get(key) for key in BINDING)


class OnFirstRequest(list):
    """The stand-in's list of requests: `hook` runs as the first arrives, before the stand-in answers it."""

    def __init__(self, hook):
        list.__init__(self)
        self.hook = hook

    def append(self, item):
        list.append(self, item)
        if len(self) == 1:
            self.hook()


class ClassificationGate(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='classification-gate-'))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.fresh('run')

    def fresh(self, name):
        """What one run needs, in a folder of its own: a stand-in, the ledger and pending ledger folders the script
        writes in, a place for the classification record, and a marker for the part."""
        self.jev = StandIn()
        self.addCleanup(self.jev.stop)
        self.home = self.tmp / name
        self.written = self.home / 'written'
        self.ledger = self.written / 'ledger'
        self.pending_ledger = self.written / 'pending-ledger'
        self.record = self.home / 'classification' / 'sessions.jsonl'
        for folder in (self.ledger, self.pending_ledger, self.record.parent):
            folder.mkdir(parents=True)
        self.marker = 'MARK-%s' % uuid.uuid4()

    def classified(self, *lines, setting=None):
        """The classification record holding `lines`, and a config.json that names it, by `setting` where given."""
        self.record.write_text(''.join(lines), encoding='utf-8')
        self.configure(classification=setting or str(self.record))

    def quotes_each_request(self, as_body):
        """The stand-in sends each request's own text back: as the body of an HTTP 422, or in place of the status
        line."""
        jev = self.jev

        class Quoting(jev.server.RequestHandlerClass):
            def do_POST(self):
                sent = self.rfile.read(int(self.headers['Content-Length']))
                jev.seen.append(json.loads(sent))
                if as_body:
                    self.send_response(422)
                    self.send_header('Content-Length', str(len(sent)))
                    self.end_headers()
                self.wfile.write(sent)
        jev.server.RequestHandlerClass = Quoting

    def configure(self, **settings):
        (self.ledger / 'config.json').write_text(json.dumps(dict({'fields': 'all'}, **settings)), encoding='utf-8')

    def run_decide(self, extra=SEVERAL_LISTED, several_lines=False, key=TEST_KEY, folder=None, **variables):
        """(exit code, output) for a part that asks for a build and holds the marker, on one line or on several."""
        text = 'Add a flag to the export script, as the settled design says. MARK-BUILD %s' % self.marker
        if several_lines:
            text = 'Add a flag to the export script.\n%s\nIt is in the settled design, %s.\nMARK-BUILD\n' % (
                self.marker, self.marker)
        part = self.home / 'part.md'
        part.write_text(text, encoding='utf-8')
        env = dict(script_env(self.jev.url), **variables)
        env.pop('JEV_API_KEY')
        if key is not None:
            env['JEV_API_KEY'] = key
        done = subprocess.run([sys.executable, str(SCRIPT), '--delegation', str(part),
                               '--roster', str(FIXTURES / 'roster-two.yaml'), '--ledger', str(self.ledger),
                               '--pending-ledger', str(self.pending_ledger), '--session', SESSION, '--member', 'm1',
                               '--effort-unaided', 'medium'] + KEYS + list(extra),
                              capture_output=True, text=True, env=env, cwd=folder, timeout=120)
        self.printed = done.stdout + done.stderr
        try:
            return done.returncode, json.loads(done.stdout)
        except ValueError:
            self.fail('no JSON on stdout (exit %s): %s %s' % (done.returncode, done.stdout, done.stderr))

    # What the run left

    def pairs(self):
        """The ledger's records of the run's requests, in order: a dispatch and its return for each."""
        path = self.ledger / ('%s.jsonl' % SESSION)
        rows = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
        rows = [row for row in rows if row.get('record') in ('dispatch', 'return')]
        found = list(zip(rows[::2], rows[1::2]))
        self.assertTrue(found, 'the run recorded no request')
        self.assertEqual([row['record'] for row in rows], ['dispatch', 'return'] * len(found))
        for sent, back in found:
            self.assertEqual(sent['call_id'], back['call_id'])
        return found

    def pending(self):
        path = self.pending_ledger / '.pending' / SESSION / 'triage-m1-1.json'
        self.assertTrue(path.is_file(), 'no pending file at %s' % path)
        return json.loads(path.read_text(encoding='utf-8'))

    def decisions(self):
        """The pending file's decision records, by the decision each is of."""
        return dict((record['question'], record) for record in self.pending()['decision_records']['value'])

    @staticmethod
    def asked(out):
        """The decisions that asked Jev anything, read from the requests the output lists."""
        return set(call['item'].split()[0] for call in out['jev_calls'])

    def assert_s1(self, out):
        """Every ledger record of a request carries the three keys, and so does the record of every decision that
        asked; each that reads `permitted` reads a classification the run's ledger folder lets go."""
        settings = json.loads((self.ledger / 'config.json').read_text(encoding='utf-8'))
        allowed = settings.get('classifications_sent', ['public'])
        pairs, records = self.pairs(), self.decisions()
        self.assertEqual([sent['call_id'] for sent, _ in pairs], [call['call_id'] for call in out['jev_calls']])
        holders = [('a %s' % row['record'], row.get('harness_payload') or {}) for pair in pairs for row in pair]
        holders += [('the %s record' % question, records[question]) for question in sorted(self.asked(out))]
        for name, holder in holders:
            self.assertEqual([key for key in BINDING if key not in holder], [], '%s lacks these keys' % name)
            self.assertIn(holder['binding_verification'], ('permitted', 'held'), name)
            if holder['binding_verification'] == 'permitted':
                self.assertIn(holder['classification'], allowed, '%s is permitted and may not go' % name)

    def assert_permitted(self, code, out, asked, classification='public'):
        """Every request reached the stand-in, and each pair and each decision in `asked`, which are all that asked,
        reads `classification`, the stand-in's address and permitted."""
        self.assertEqual(code, 0, out)
        self.assert_s1(out)
        self.assertEqual(self.asked(out), asked)
        self.assertEqual(len(self.jev.seen), len(out['jev_calls']))
        expected = (classification, self.jev.url, 'permitted')
        for sent, back in self.pairs():
            self.assertEqual((binding(sent['harness_payload']), binding(back['harness_payload'])), (expected,) * 2)
        records = self.decisions()
        for question in asked:
            self.assertEqual(binding(records[question]), expected, question)

    def assert_held(self, code, out, classification, reason):
        """No request reached the stand-in; exit 3; each pair is a held one; each decision that asked took its 'the
        request fails' outcome; and all read `classification`, the stand-in's address and held."""
        self.assertEqual(len(self.jev.seen), 0, 'a held request reached the stand-in')
        self.assertEqual(code, 3, out)
        self.assert_s1(out)
        self.assertEqual(self.asked(out), ASKED_WHEN_HELD)
        expected = (classification, self.jev.url, 'held')
        for sent, back in self.pairs():
            self.assertEqual((binding(sent['harness_payload']), binding(back['harness_payload'])), (expected,) * 2)
            self.assertEqual(sent['harness_payload']['try'], 0)
            self.assertIn('no key was used', sent['auth_route'])
            self.assertEqual(back['outcome'], 'refused')
            self.assertEqual(back['outcome_reason'], {'class': 'refused_by_check', 'text': reason})
            self.assertEqual((back['model'], back['tokens']), (NO_REQUEST, NO_REQUEST))
            self.assertEqual(back['harness_payload']['http_status'], NO_HTTP)
        records = self.decisions()
        for question in ASKED_WHEN_HELD:
            self.assertEqual(binding(records[question]), expected, question)
            self.assertEqual(records[question]['answer'], 'unrecorded (%s)' % reason)
        self.assertIn(reason, self.pending()['triage_failure']['value'])

    # The checks

    def test_d1_public_every_request_goes(self):
        self.classified(change('public', -1))
        code, out = self.run_decide()
        self.assert_permitted(code, out, EVERY_DECISION)

    def test_d2_sensitive_no_request_goes(self):
        self.classified(change('sensitive', -1))
        code, out = self.run_decide()
        self.assert_held(code, out, 'sensitive', SENSITIVE)

    def test_d3_no_setting(self):
        self.configure()
        code, out = self.run_decide()
        self.assert_held(code, out, 'none', NOT_CONFIGURED)

    def test_d3_empty_record(self):
        self.classified()
        code, out = self.run_decide()
        self.assert_held(code, out, 'none', NONE_RECORDED)

    def test_d3_likeness_another_session_s_line(self):
        self.classified(change('public', -1, session=OTHER_SESSION))
        code, out = self.run_decide()
        self.assert_held(code, out, 'none', NONE_RECORDED)

    def test_d4_a_change_during_the_run_holds_every_later_request(self):
        self.classified(change('public', -1))

        def to_sensitive():
            with self.record.open('a', encoding='utf-8') as handle:
                handle.write(change('sensitive'))
        self.jev.seen = OnFirstRequest(to_sensitive)
        code, out = self.run_decide()
        self.assertEqual(len(self.jev.seen), 1, 'a request reached the stand-in after the change')
        self.assertEqual(code, 3, out)
        self.assert_s1(out)
        found = [binding(row['harness_payload']) for pair in self.pairs() for row in pair]
        held = ('sensitive', self.jev.url, 'held')
        self.assertEqual(found[:2], [('public', self.jev.url, 'permitted')] * 2)
        self.assertEqual(found[2:], [held] * (len(found) - 2))
        self.assertGreater(len(found), 2)
        self.assertEqual(binding(self.decisions()['d1-act']), held)

    def test_d5_held_before_the_key_is_looked_for(self):
        self.classified(change('sensitive', -1))
        code, out = self.run_decide(key=None)
        classes = set(back['outcome_reason']['class'] for _, back in self.pairs())
        self.assertEqual(classes, {'refused_by_check'})
        self.assert_held(code, out, 'sensitive', SENSITIVE)

    def test_d6_no_file_the_run_writes_holds_the_part(self):
        for classification in ('public', 'sensitive'):
            for several_lines in (False, True):
                with self.subTest(classification=classification, several_lines=several_lines):
                    self.fresh('%s-%s' % (classification, 'several' if several_lines else 'one'))
                    self.classified(change(classification, -1))
                    _, out = self.run_decide(several_lines=several_lines)
                    held = [str(path.relative_to(self.written)) for path in sorted(self.written.rglob('*'))
                            if path.is_file() and self.marker.encode('utf-8') in path.read_bytes()]
                    self.assertEqual(held, [], 'these files hold the part')
                    # The part did hold the marker: each request that went carried it.
                    self.assertEqual([body for body in self.jev.seen if self.marker not in body['state']['part']], [])
                    self.assertEqual(bool(self.jev.seen), classification == 'public')
                    self.assert_s1(out)

    def test_d7_a_decision_that_asked_nothing_carries_none_of_the_keys(self):
        self.classified(change('public', -1))
        code, out = self.run_decide(extra=STAGE + ONE_LISTED)
        self.assert_permitted(code, out, {'d4-effort'})
        records = self.decisions()
        for question in ('d3-figure', 'd6-harness', 'd7-model', 'd8-keep'):
            self.assertEqual([key for key in BINDING if key in records[question]], [], question)

    def test_d8_a_relative_setting_is_read_against_the_ledger_folder(self):
        self.classified(change('public', -1), setting='../../classification/sessions.jsonl')
        elsewhere = self.home / 'elsewhere'
        elsewhere.mkdir()
        code, out = self.run_decide(folder=str(elsewhere))
        self.assert_permitted(code, out, EVERY_DECISION)

    def test_d10_a_ledger_skill_with_no_usable_reader_holds_every_request(self):
        for name, script, error in (('absent', None, 'ModuleNotFoundError'),
                                    ('broken', "raise RuntimeError('not usable')\n", 'RuntimeError')):
            with self.subTest(name):
                self.fresh(name)
                scripts = self.home / 'ledger-skill' / 'scripts'
                shutil.copytree(str(LEDGER_SCRIPTS), str(scripts),
                                ignore=shutil.ignore_patterns('__pycache__', 'classification.py'))
                if script:
                    (scripts / 'classification.py').write_text(script, encoding='utf-8')
                self.classified(change('public', -1))
                code, out = self.run_decide(SUBAGENT_LEDGER_SCRIPTS=str(scripts))
                self.assert_held(code, out, 'none', READER_FAILED % error)

    def test_d11_a_failed_reply_s_text_is_not_kept(self):
        for name, as_body, failure in (('body', True, 'Jev failed: HTTP 422'),
                                       ('status-line', False, 'Jev is unreachable: BadStatusLine')):
            with self.subTest(name):
                self.fresh(name)
                self.classified(change('public', -1))
                self.quotes_each_request(as_body)
                code, out = self.run_decide()
                self.assertTrue(self.jev.seen, 'no request reached the stand-in')
                self.assertEqual([body for body in self.jev.seen if self.marker not in body['state']['part']], [])
                held = [str(path.relative_to(self.written)) for path in sorted(self.written.rglob('*'))
                        if path.is_file() and self.marker.encode('utf-8') in path.read_bytes()]
                self.assertEqual(held, [], 'these files hold the part')
                self.assertNotIn(self.marker, self.printed)
                self.assertEqual(code, 3, out)
                self.assertEqual(out['act']['failure'], failure)
                self.assert_s1(out)

    def test_d12_a_retry_after_a_change_is_held(self):
        self.classified(change('public', -1))

        def to_sensitive():
            with self.record.open('a', encoding='utf-8') as handle:
                handle.write(change('sensitive'))
        self.jev.seen = OnFirstRequest(to_sensitive)
        self.jev.fail.add('noul')  # the first request is a Noul: HTTP 500, which is retried
        code, out = self.run_decide()
        self.assertEqual(len(self.jev.seen), 1, 'the retry reached the stand-in after the change')
        self.assertEqual(code, 3, out)
        self.assert_s1(out)
        (first, failed), (retry, refused) = self.pairs()[:2]
        self.assertEqual((failed['outcome'], failed['harness_payload']['http_status']), ('failed', 500))
        for key in ('item', 'question_revision'):
            self.assertEqual(retry['harness_payload'][key], first['harness_payload'][key])
        self.assertEqual([binding(row['harness_payload']) for row in (first, failed, retry, refused)],
                         [('public', self.jev.url, 'permitted')] * 2 + [('sensitive', self.jev.url, 'held')] * 2)
        self.assertEqual(refused['outcome'], 'refused')

    def test_d13_a_record_takes_its_own_first_held_request_s_binding(self):
        scripts = self.home / 'ledger-skill' / 'scripts'
        shutil.copytree(str(LEDGER_SCRIPTS), str(scripts), ignore=shutil.ignore_patterns('__pycache__'))
        (scripts / 'classification.py').write_text(CHANGING_READER, encoding='utf-8')
        self.classified(change('public', -1))
        code, out = self.run_decide(SUBAGENT_LEDGER_SCRIPTS=str(scripts))
        self.assertEqual(code, 3, out)
        self.assert_s1(out)
        self.assertEqual(self.asked(out), ASKED_WHEN_HELD)
        records = self.decisions()
        self.assertEqual(binding(records['d1-act']), ('sensitive', self.jev.url, 'held'))
        for question in ('d6-harness', 'd7-model', 'd4-effort'):
            self.assertEqual(binding(records[question]), ('internal', self.jev.url, 'held'), question)

    def test_d14_a_classification_the_ledger_folder_lets_go(self):
        for classification, goes in (('internal', True), ('client-confidential', False)):
            with self.subTest(classification=classification):
                self.fresh(classification)
                self.classified(change(classification, -1))
                self.configure(classification=str(self.record), classifications_sent=['public', 'internal'])
                code, out = self.run_decide()
                if goes:
                    self.assert_permitted(code, out, EVERY_DECISION, classification)
                else:
                    self.assert_held(code, out, classification,
                                     "held: the session's classification is %s" % classification)


if __name__ == '__main__':
    unittest.main()
