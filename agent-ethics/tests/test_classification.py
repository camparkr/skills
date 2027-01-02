"""Tests that nothing goes to the labelling service unless the session's recorded classification lets it go.

subagent-ledger's reader, `classification.py`, says whether a session's work may go. The labeller asks it on its three
paths, by record, by tree and by sign, and so does the transcript pass. Every service here is a stand-in on this
machine, and every key, record and classification is invented.

Criteria: a permitted run sends, and a held one asks the user nothing, logs nothing, sends nothing and exits 3; each
reason a session is held is the reader's own, or says the reader could not be used; a ledger config that cannot be read
holds the run on every path, and leaves no record, and `--select-only` lists nothing there; the classification is read
again before every request, ahead of the key, and the first held read stops the run, whatever is recorded after it; the
session read is the one labelled; both of a run's records carry `classification`, `endpoint_binding` and
`binding_verification`, and no text that was sent; a held transcript pass leaves no run folder, whichever of its steps
the hold stops; the classification record is never written; and a failed request leaves none of the service's reply on
record.
"""

import datetime
import json
import os
import shutil
import subprocess
import sys
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import labeller_world as lw  # noqa: E402
from test_labeller_signs import GOOD  # noqa: E402
from test_labeller_tree import TREE, published_modes  # noqa: E402
from test_transcript_pass import MARKER, PassWorld, the_pass  # noqa: E402

FIELDS = ('classification', 'endpoint_binding', 'binding_verification')
HELD = "held: the session's classification is %s"
NOT_CONFIGURED = 'held: no classification source is configured'
NO_RECORD = 'held: no classification record at the path configured'
CONFIG_UNREADABLE = "held: the ledger's config.json could not be read"
NOT_JSON = 'held: the classification record could not be read (line 1 is not JSON)'
NONE_RECORDED = 'held: no classification is recorded for this session'
UNUSABLE = "held: the ledger skill's classification.py could not be used (%s)"
NO_REQUEST = 'unrecorded (no request was sent)'


def say(handler, status, body):
    handler.send_response(status)
    handler.send_header('Content-Length', str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


class ClassifiedWorld(PassWorld):
    """The pass's scratch world, with one failed call whose brief holds the marker, and no class in force."""

    def setUp(self):
        super().setUp()
        self.stand_in.choice = {'not_stated': 1.0}    # the sign path's answer to every sign
        self.write_config(classes=[])
        self.calls([('call-1', '%s a brief' % MARKER, 'an answer', 'failed', 'build')])
        self.failure_row(attempted='%s attempted' % MARKER)

    def tearDown(self):
        self.records()

    # -- the four paths ---------------------------------------------------------------------------

    def score(self, *extra, run=lw.run_approved, module=None):
        lw.write_roster(self.roster, self.MODES)
        return run((module or lw.labeller()).main, self.argv(*extra))

    def by_tree(self, *extra, run=lw.run_approved):
        lw.write_roster(self.roster, published_modes())
        return run(lw.labeller().main, self.argv('--tree', TREE, *extra))

    def by_sign(self, *extra, run=lw.run_approved):
        items = self.tmp / 'items.jsonl'
        items.write_text(json.dumps({'item_id': 'item-1', 'kind': 'failure_row',
                                     'state': {'text': '%s a record' % MARKER}}) + '\n', encoding='utf-8')
        return run(lw.labeller().main, ['--session', lw.SESSION, '--close-id', lw.CLOSE_ID, '--config', self.config,
                                        '--ledger', self.ledger, '--entries', self.entries, '--signs', GOOD,
                                        '--items', items] + self.reviewing(extra) + list(extra))

    def prepared(self):
        """A run folder made while the session was `public`, for a test of `send`: `prepare` stops a held session. The
        classification record is then as it was."""
        lw.write_roster(self.roster, self.MODES)
        recorded = self.classifications.read_bytes()
        self.classify('public')
        code, lines, text = self.prepare()
        self.classifications.write_bytes(recorded)
        self.assertEqual(code, 0, text)
        return Path(lines[-1]['run'])

    def by_pass(self, *extra, run=lw.run_approved):
        return run(the_pass().main, ['send'] + self.common() + ['--run', self.prepared()] + list(extra))

    def paths(self):
        return {'by record': self.score, 'by tree': self.by_tree, 'by sign': self.by_sign,
                'transcript pass': self.by_pass}

    # -- what a run leaves ------------------------------------------------------------------------

    def fresh(self):
        """The next case's own records: nothing of the case before it."""
        for path in (self.entries, self.ledger / ('%s.jsonl' % lw.CALLER)):
            if path.exists():
                path.unlink()
        self.stand_in.requests.clear()

    def records(self):
        """The run's own subagent-ledger records. Every case's go through here: each carries the three fields, and each
        that says `permitted` holds a classification the test's settings let go: those `classifications_sent` lists, or
        only `public` where it is not set."""
        settings = json.loads((self.ledger / 'config.json').read_text(encoding='utf-8'))
        found = self.own_records()
        for record in found:
            payload = record['harness_payload']
            self.assertEqual([name for name in FIELDS if name not in payload], [], 'a %s lacks it' % record['record'])
            self.assertEqual(payload['endpoint_binding'], self.stand_in.url)
            self.assertIn(payload['binding_verification'], ('permitted', 'held'))
            if payload['binding_verification'] == 'permitted':
                self.assertIn(payload['classification'], settings.get('classifications_sent', ['public']))
        return found

    def pair(self):
        """The run's one dispatch and one return."""
        found = self.records()
        self.assertEqual([record['record'] for record in found], ['dispatch', 'return'])
        return found

    def bound(self, record):
        return tuple(record['harness_payload'][name] for name in ('classification', 'binding_verification'))

    def assert_marker_not_kept(self, *printed):
        self.assertEqual(self.marker_found(self.everything_kept(*printed)), [])

    def everything_kept(self, *printed):
        """The subagent ledger's files, the send log and what was printed; the failure rows hold the marker by design."""
        places = dict(('printed %d' % n, text) for n, text in enumerate(printed))
        for path in list(self.ledger.rglob('*')) + [self.entries]:
            if path.is_file():
                places[str(path)] = path.read_text(encoding='utf-8', errors='replace')
        return places

    def assert_held(self, code, lines, text, recorded, reason, dispatched=None):
        """A run held before any request: nothing asked, logged or sent, and the refused pair."""
        self.assertEqual(code, 3, text)
        self.assertIn(reason, text)
        self.assertEqual([line for line in lines if line.get('review') or line.get('screen')], [])
        self.assertEqual(self.stand_in.requests, [])
        self.assertEqual(self.send_lines(), [])
        self.assertEqual(self.label_lines(), [])
        sent, back = self.assert_refused_pair(recorded, reason, dispatched)
        self.assertNotIn(lw.KEY_VARIABLE, sent['auth_route'])
        self.assert_marker_not_kept(text)

    def assert_refused_pair(self, recorded, reason, dispatched=None):
        sent, back = self.pair()
        self.assertEqual(self.bound(sent), dispatched or (recorded, 'held'))
        self.assertEqual(self.bound(back), (recorded, 'held'))
        self.assertEqual((back['outcome'], back['outcome_reason']),
                         ('refused', {'class': 'refused_by_check', 'text': reason}))
        self.assertEqual((back['model'], back['tokens']), (NO_REQUEST, NO_REQUEST))
        self.assertEqual(back['harness_payload']['requests'], 0)
        return sent, back


class WhatMayGo(ClassifiedWorld):

    def assert_sent_on_every_path(self, recorded):
        for name, path in self.paths().items():
            with self.subTest(path=name):
                self.fresh()
                code, _lines, text = path()
                self.assertEqual(code, 0, text)
                self.assertTrue(self.requests_with_marker(), 'the record reached the service')
                for record in self.pair():
                    self.assertEqual(self.bound(record), (recorded, 'permitted'))
                self.assertEqual(self.pair()[1]['outcome'], 'served')
                self.assert_marker_not_kept(text)

    def test_a_public_sessions_work_is_sent_on_every_path_and_both_records_say_so(self):
        self.assert_sent_on_every_path('public')

    def test_an_internal_sessions_work_is_sent_on_every_path_where_the_settings_let_it_go(self):
        self.write_ledger_config(classifications_sent=['public', 'internal'])
        self.classify('internal')
        self.assert_sent_on_every_path('internal')

    def test_an_internal_sessions_work_is_held_on_every_path_before_a_question_or_a_review(self):
        self.classify('internal')
        question = self.tmp / 'question.md'
        asks = ['--question', question]
        cases = [(self.score, extra) for extra in ([], ['--write'], ['--seed'], asks, ['--write'] + asks,
                                                   ['--seed'] + asks, ['--write', '--approved', 'a-value'])]
        cases += [(path, extra) for path in (self.by_tree, self.by_sign) for extra in ([], asks)]
        cases += [(self.by_pass, []), (self.by_pass, ['--approved', 'a-value'])]
        for path, extra in cases:
            with self.subTest(path=path.__name__, extra=[str(e) for e in extra]):
                self.fresh()
                done = path(*extra, run=lw.run_once)
                self.assertFalse(question.exists(), 'no question is written')
                self.assert_held(*done, recorded='internal', reason=HELD % 'internal')

    def test_a_client_confidential_sessions_work_is_held(self):
        """The user would approve a review here, so a run wrongly let go leaves the records that show it."""
        self.classify('client-confidential')
        self.assert_held(*self.score('--write'), recorded='client-confidential', reason=HELD % 'client-confidential')

    def test_a_classification_in_another_case_is_held(self):
        self.classify('Public')
        self.assert_held(*self.score('--write', run=lw.run_once), recorded='Public', reason=HELD % 'Public')

    def test_the_session_read_is_the_one_labelled_and_not_the_one_running(self):
        self.classify('internal')
        self.classify('public', session=lw.CALLER)
        self.assert_held(*self.score('--write'), recorded='internal', reason=HELD % 'internal')
        self.fresh()
        self.classify('public')
        self.classify('internal', session=lw.CALLER)
        code, _lines, text = self.score('--write')
        self.assertEqual(code, 0, text)
        self.assertEqual([self.bound(record) for record in self.pair()], [('public', 'permitted')] * 2)

    def test_a_list_a_declined_send_and_a_failed_screen_read_no_classification(self):
        self.classify('internal')
        code, lines, text = lw.run_once(lw.labeller().main, self.argv('--select-only', close=False))
        self.assertEqual((code, [line['session'] for line in lines if line.get('selection')]), (0, [lw.SESSION]), text)
        code, lines, text = self.by_pass('--declined', run=lw.run_once)
        self.assertEqual((code, lines[-1].get('declined')), (0, True), text)
        code, lines, text = self.by_pass('--screen-failed', run=lw.run_once)
        self.assertEqual((code, 'rerun' in lines[-1]), (3, True), text)
        self.assertEqual((self.stand_in.requests, self.records()), ([], []))


class WhatHoldsARunWithNoClassification(ClassifiedWorld):

    def test_each_reason_no_classification_was_read(self):
        ahead = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)).isoformat()
        cases = {
            'no setting': (lambda: (self.ledger / 'config.json').write_text('{"fields": "all"}', encoding='utf-8'),
                           NOT_CONFIGURED),
            'no file': (lambda: None, NO_RECORD),
            'not JSON Lines': (lambda: self.classifications.write_text('public\n', encoding='utf-8'), NOT_JSON),
            'an empty file': (lambda: self.classifications.write_text('', encoding='utf-8'), NONE_RECORDED),
            'a session id that differs in its last character': (
                lambda: self.classify('public', session=lw.SESSION[:-1] + '2'), NONE_RECORDED),
            'a line dated an hour ahead': (lambda: self.classify('public', at=ahead), NONE_RECORDED),
        }
        for name, (make, reason) in cases.items():
            with self.subTest(case=name):
                self.fresh()
                self.write_ledger_config()
                self.classifications.unlink(missing_ok=True)
                make()
                self.assert_held(*self.score('--write', run=lw.run_once), recorded='none', reason=reason)

    def test_a_ledger_skill_whose_reader_cannot_be_used_holds_the_run(self):
        for name, reader, error in (('absent', None, 'ModuleNotFoundError'),
                                    ('failing as it loads', 'raise RuntimeError("a fixture")\n', 'RuntimeError')):
            with self.subTest(reader=name):
                self.fresh()
                scripts = self.tmp / ('ledger-scripts-%s' % error)
                shutil.copytree(str(lw.LEDGER_SCRIPTS), str(scripts),
                                ignore=shutil.ignore_patterns('__pycache__', 'classification.py'))
                if reader:
                    (scripts / 'classification.py').write_text(reader, encoding='utf-8')
                env = dict(os.environ, SUBAGENT_LEDGER_SCRIPTS=str(scripts))
                done = subprocess.run([sys.executable, '-B', str(lw.LABELLER)] + self.argv('--write'), env=env,
                                      capture_output=True, text=True, timeout=60)
                lines = [json.loads(line) for line in done.stdout.splitlines()]
                self.assert_held(done.returncode, lines, done.stdout + done.stderr, recorded='none',
                                 reason=UNUSABLE % error)

    # -- a ledger config that cannot be read ------------------------------------------------------

    def damages(self):
        """Each damage to the config as it stands: three that leave it unreadable, and two that are not an object."""
        config = self.ledger / 'config.json'
        return {'not JSON': lambda: config.write_bytes(config.read_bytes()[:-1]),
                'not text': lambda: config.write_bytes(config.read_bytes() + b'\xff'),
                'not opened': lambda: config.chmod(0),
                'a list': lambda: config.write_text('[1]', encoding='utf-8'),
                'null': lambda: config.write_text('null', encoding='utf-8')}

    def run_damaged(self, damage, run):
        """What `run` gives with the ledger config damaged. The config is put back after it."""
        config = self.ledger / 'config.json'
        sound = config.read_bytes()
        damage()
        try:
            return run()
        finally:
            config.unlink()
            config.write_bytes(sound)

    def test_a_ledger_config_that_cannot_be_read_holds_the_pass_before_a_window_is_written(self):
        for damaged, damage in self.damages().items():
            with self.subTest(damage=damaged):
                code, lines, text = self.run_damaged(damage, self.prepare)
                self.assertEqual((code, lines[-1]['reason']), (3, CONFIG_UNREADABLE), text)
                self.assertEqual(list(self.tmpdir.iterdir()), [])

    def assert_default_kinds_said(self, text):
        said = [line for line in text.splitlines() if str(self.ledger / 'config.json') in line]
        self.assertEqual(len(said), 1, text)
        self.assertIn('default', said[0])

    def test_a_ledger_config_that_cannot_be_read_holds_every_path(self):
        """The ledger refuses records there too, so the run leaves none."""
        question = self.tmp / 'question.md'
        asks = ['--question', question]
        cases = [(path, extra) for path in (self.score, self.by_tree, self.by_sign) for extra in ([], asks)]
        cases += [(self.score, ['--write']), (self.score, ['--seed']), (self.by_pass, [])]
        for damaged, damage in self.damages().items():
            for path, extra in cases:
                with self.subTest(damage=damaged, path=path.__name__, extra=[str(e) for e in extra]):
                    self.fresh()
                    if path == self.by_pass:
                        prepared = self.prepared()    # before the damage, which holds `prepare` too
                        code, lines, text = self.run_damaged(damage, lambda: self.send_once(prepared))
                    else:
                        code, lines, text = self.run_damaged(damage, lambda: path(*extra, run=lw.run_once))
                    self.assertEqual(code, 3, text)
                    self.assertIn(CONFIG_UNREADABLE, text)
                    if path in (self.score, self.by_tree):
                        self.assert_default_kinds_said(text)
                    self.assertFalse(question.exists(), 'no question is written')
                    self.assertEqual([line for line in lines if line.get('review') or line.get('screen')], [])
                    self.assertEqual((self.stand_in.requests, self.send_lines(), self.label_lines()), ([], [], []))
                    self.assertEqual(self.own_records(), [])
                    self.assert_marker_not_kept(text)

    def select_only(self, module=None):
        return lw.run_once((module or lw.labeller()).main, self.argv('--select-only', close=False))

    def only_the_users_own_kind_selects(self):
        """One call, which the user's own `always_label` selects and the default does not."""
        self.write_ledger_config(always_label=['inquiry'])
        (self.ledger / ('%s.jsonl' % lw.SESSION)).unlink()
        self.calls([('call-2', 'a brief', 'an answer', 'served', 'inquiry')])

    def assert_the_call_is_listed(self, code, lines, text):
        self.assertEqual(code, 0, text)
        self.assertEqual([line.get('labelled_because') for line in lines if line.get('call_id') == 'call-2'],
                         [['always: inquiry']])

    def test_select_only_lists_nothing_where_the_ledger_config_cannot_be_read(self):
        """The user's own kinds are unknown there, so a list could leave out a call they select."""
        self.only_the_users_own_kind_selects()
        self.assert_the_call_is_listed(*self.select_only())
        for damaged, damage in self.damages().items():
            with self.subTest(damage=damaged):
                code, lines, text = self.run_damaged(damage, self.select_only)
                self.assertEqual((code, lines, text), (3, [], 'labeller: %s\n' % CONFIG_UNREADABLE))
                self.assertEqual((self.stand_in.requests, self.own_records()), ([], []))
        self.assert_the_call_is_listed(*self.select_only())

    def test_select_only_says_to_run_it_again_where_the_ledger_config_is_mended_before_the_reason_is_read(self):
        self.only_the_users_own_kind_selects()
        config = self.ledger / 'config.json'
        sound = config.read_bytes()
        module = lw.labeller()
        read = module.classification_of

        def mended_first(folder, session):
            config.write_bytes(sound)
            return read(folder, session)
        with mock.patch.object(module, 'classification_of', mended_first):
            code, lines, text = self.run_damaged(self.damages()['not JSON'], lambda: self.select_only(module))
        self.assertEqual((code, lines), (1, []), text)
        self.assertIn('run the command again', text)
        self.assertEqual(self.own_records(), [])


class WhenItIsRead(ClassifiedWorld):

    def test_a_change_during_a_run_stops_it_before_the_next_request(self):
        """The service records the change as it answers the run's first request, by a failure tried again or by an
        answer. One worker, so no other request is in flight."""
        self.calls([('call-2', '%s another brief' % MARKER, 'an answer', 'failed', 'build')])

        def change(_handler, _body):
            self.classify('internal')
        self.stand_in.instead = change
        for status, tokens in ((503, 'unrecorded (no request was served)'), (None, 1900)):
            with self.subTest(status=status):
                self.fresh()
                self.classify('public')
                self.stand_in.fail = {1: status}
                module = lw.labeller()
                module.WORKERS = 1
                with mock.patch.object(module.time, 'sleep'):
                    code, lines, text = self.score('--write', module=module)
                self.assertEqual(code, 3, text)
                self.assertEqual(len(self.stand_in.requests), 1, 'no request starts after the change')
                self.assertEqual([l['step'] for l in self.send_lines() if l['step'] == 'sending'], ['sending'])
                sent, back = self.pair()
                self.assertEqual(self.bound(sent), ('public', 'permitted'))
                self.assertEqual(self.bound(back), ('internal', 'held'))
                self.assertEqual((back['outcome'], back['outcome_reason']['class']), ('failed', 'refused_by_check'))
                self.assertRegex(back['outcome_reason']['text'], r'^%s\b.*\b1\b' % (HELD % 'internal'))
                self.assertEqual(back['harness_payload']['requests'], 1)
                self.assertEqual(back['tokens']['input'] if status is None else back['tokens'], tokens)
                for call in ('call-1', 'call-2'):
                    self.assertIn(HELD % 'internal', self.by_call(lines)[call]['failure_modes'])
                self.assertEqual(self.label_lines(), [])
                self.assert_marker_not_kept(text)

    def test_a_held_run_stays_held_when_the_session_is_set_back_to_public(self):
        """The service records `internal` as it answers the first request, and `public` is recorded again as soon as the
        run has read that. One worker, so no other request is in flight."""
        self.calls([('call-2', '%s another brief' % MARKER, 'an answer', 'failed', 'build')])
        module = lw.labeller()
        module.WORKERS = 1
        read, held_reads = module.classification_of, []

        def change(_handler, _body):
            if len(self.stand_in.requests) == 1:
                self.classify('internal')

        def set_back_once_held(folder, session):
            recorded, reason = read(folder, session)
            if reason is not None:
                held_reads.append(reason)
                self.classify('public')
            return recorded, reason
        self.stand_in.instead = change
        with mock.patch.object(module, 'classification_of', set_back_once_held):
            code, lines, text = self.score('--write', module=module)
        self.assertEqual(held_reads, [HELD % 'internal'])
        self.assertEqual(module.classification_of(self.ledger, lw.SESSION), ('public', None))
        self.assertEqual(len(self.stand_in.requests), 1, 'no request starts after the held read')
        self.assertEqual(code, 3, text)
        sent, back = self.pair()
        self.assertEqual([self.bound(sent), self.bound(back)], [('public', 'permitted'), ('internal', 'held')])
        for call in ('call-1', 'call-2'):
            self.assertIn(HELD % 'internal', self.by_call(lines)[call]['failure_modes'])

    def test_a_held_run_never_reports_a_missing_key(self):
        os.environ.pop(lw.KEY_VARIABLE)
        self.classify('internal')
        self.assert_held(*self.score('--write', run=lw.run_once), recorded='internal', reason=HELD % 'internal')

    def test_a_change_before_the_first_request_is_read_ahead_of_the_key(self):
        os.environ.pop(lw.KEY_VARIABLE)
        module = lw.labeller()
        label_all = module.Run.label_all

        def changed(run, items):
            self.classify('internal')
            return label_all(run, items)
        with mock.patch.object(module.Run, 'label_all', changed):
            code, lines, text = self.score('--write', module=module)
        self.assertEqual(code, 3, text)
        self.assertEqual(self.stand_in.requests, [])
        self.assertIn(HELD % 'internal', self.by_call(lines)['call-1']['failure_modes'])
        self.assert_refused_pair('internal', HELD % 'internal', dispatched=('public', 'permitted'))

    def test_a_permitted_run_with_no_key_stays_permitted(self):
        os.environ.pop(lw.KEY_VARIABLE)
        code, _lines, text = self.score('--write')
        self.assertEqual(code, 3, text)
        sent, back = self.pair()
        self.assertEqual(back['outcome_reason']['class'], 'missing_key')
        self.assertEqual([self.bound(sent), self.bound(back)], [('public', 'permitted')] * 2)


class WhatIsLeftBehind(ClassifiedWorld):

    def test_a_held_transcript_pass_leaves_no_run_folder(self):
        self.classify('internal')
        run = self.prepared()
        code, _lines, text = self.send_once(run)
        self.assertEqual(code, 3, text)
        self.assertFalse(run.exists(), 'no transcript text is left')

    def test_the_classification_record_is_never_written(self):
        for text in ('public', 'internal'):
            self.classify(text)
            before = self.classifications.read_bytes()
            for name, path in self.paths().items():
                with self.subTest(classification=text, path=name):
                    self.fresh()
                    path()
                    self.assertEqual(self.classifications.read_bytes(), before)
                    self.pair()
            self.prepare()
            self.assertEqual(self.classifications.read_bytes(), before)


class AReplyThatQuotesTheRequest(ClassifiedWorld):
    """The stand-in quotes the record it was sent, in each part of a reply the labeller could keep."""

    def quoted(self, body):
        return body['state']['brief']

    def in_an_error(self, handler, body):
        say(handler, 422, self.quoted(body).encode())
        return True

    def in_place_of_the_status_line(self, handler, body):
        handler.wfile.write(('%s\r\n\r\n' % self.quoted(body)).encode())
        handler.close_connection = True
        return True

    def in_an_answer_that_is_not_json(self, handler, body):
        say(handler, 200, self.quoted(body).encode())
        return True

    def in_the_address_of_a_redirect(self, handler, body):
        handler.send_response(302)
        handler.send_header('Location', '%s?%s' % (self.stand_in.url, urllib.parse.quote(self.quoted(body))))
        handler.send_header('Content-Length', '0')
        handler.end_headers()
        return True

    def in_an_answer_with_no_scores(self, handler, body):
        say(handler, 200, json.dumps({'model': self.quoted(body), 'answers': {'note': self.quoted(body)},
                                      'usage': {'input_tokens': 1, 'output_tokens': 1}}).encode())
        return True

    def as_a_token_count(self, handler, body):
        answers = dict((name, {'type': 'score', 'score': 0.4, 'probabilities': lw.NOT_SHOWN, 'confidence': 0.3})
                       for name in body['questions'])
        say(handler, 200, json.dumps({'model': 'stand-in-model', 'answers': answers,
                                      'usage': {'input_tokens': self.quoted(body), 'output_tokens': 1}}).encode())
        return True

    def test_no_part_of_the_reply_is_kept_or_printed(self):
        cases = ((self.in_an_error, 'HTTP 422'),
                 (self.in_place_of_the_status_line, 'BadStatusLine'),
                 (self.in_an_answer_that_is_not_json, 'the answer is not JSON'),
                 (self.in_the_address_of_a_redirect, 'HTTP 302: a redirect was refused'),
                 (self.in_an_answer_with_no_scores, 'the answer carried no Score'),
                 (self.as_a_token_count, 'the answer carried no usage'))
        for one_call in (True, False):
            for answer, failure in cases:
                with self.subTest(quoted=answer.__name__, one_call_per_run=one_call):
                    self.fresh()
                    self.stand_in.instead = answer
                    module = lw.labeller()
                    module.ONE_CALL_PER_RUN = one_call
                    code, lines, text = self.score('--write', module=module)
                    self.assertEqual(code, 3, text)
                    self.assertTrue(self.requests_with_marker(), 'the record reached the service')
                    self.assert_marker_not_kept(text)
                    self.assertIn(failure, self.by_call(lines)['call-1']['failure_modes'])
                    returns = [record for record in self.records() if record['record'] == 'return']
                    self.assertEqual(len(returns), 1 if one_call else 2)
                    for back in returns:
                        self.assertEqual((back['outcome'], self.bound(back)), ('failed', ('public', 'permitted')))
                        self.assertIn(failure, back['outcome_reason']['text'])


if __name__ == '__main__':
    unittest.main()
