"""Tests that nothing goes to the labelling service until the user approves it, on every path that sends.

The labeller (`labeller.py`, its returns, its seed, its signs and its tree) and the transcript pass (`transcript_pass.py send`)
each stop at a review, which names the service, what would go and what is withheld, and gives an approval value. Only
the same command with that value sends. Every service here is a stand-in inside the test, and every record invented.

Criteria: with no value, or a value for another set of records, another answer, another address or another model, no
command makes a request; a value of the right shape that was never given makes none; the approved value sends exactly
what the review listed; the send log holds the approval before the first request; the log itself refuses a request
nobody approved; `screen.py check` fails one, and names a close logged before there were approvals without failing it.
"""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import labeller_world as lw  # noqa: E402
from test_labeller_tree import TreeWorld  # noqa: E402
from test_labeller_signs import SignWorld  # noqa: E402
from test_transcript_pass import MARKER, PassWorld  # noqa: E402

PLANTED = lw.CLASSES['planted']
CONTACT = 'address or contact detail'
INVENTED = '0123456789abcdef'


def review_in(lines):
    """The one review a run printed, or None."""
    found = [line for line in lines if line.get('review')]
    assert len(found) < 2, 'one review a run'
    return found[0] if found else None


class Asking:
    """What every path's tests read: the review, the steps in the send log and the requests made."""

    def reviewed(self, done, code=0):
        """The review a run stopped at, with nothing sent and no approval logged."""
        got, lines, text = done
        self.assertEqual(self.requests(), [], 'nothing is sent before an approval')
        self.assertEqual(got, code, text)
        review = review_in(lines)
        self.assertIsNotNone(review, 'the run printed a review: ' + text[-600:])
        self.assertEqual([l for l in self.send_lines() if l['step'] in ('approved', 'sending')], [])
        return review

    def refused(self, done):
        code, _lines, text = done
        self.assertEqual(self.requests(), [], 'a refused value sends nothing')
        self.assertEqual(code, 1, text)
        self.assertIn('--approved', text)
        self.assertEqual([l for l in self.send_lines() if l['step'] in ('approved', 'sending')], [])

    def requests(self):
        return self.stand_in.requests

    def objects_sent(self):
        return sorted(set(l['object_id'] for l in self.send_lines() if l['step'] == 'sending'))


class TheLabeller(Asking, lw.World):

    def setUp(self):
        super().setUp()
        self.calls([('call-a', 'brief a', 'answer a', 'failed', 'build'),
                    ('call-b', 'brief b', 'answer b', 'failed', 'build'),
                    ('call-ring', 'ring %s' % PLANTED['phone'], 'answer', 'failed', 'build')])

    def answers(self, **given):
        """An answers file for the two calls the patterns leave, each cleared unless told."""
        question = self.tmp / 'question.md'
        self.run_labeller_once('--question', str(question))
        return str(self.answer_all({'call-a': given.get('a', 'cleared'), 'call-b': given.get('b', 'cleared')},
                                   question))

    def test_no_command_that_labels_sends_without_an_approval(self):
        self.write_config(classes=[])
        self.failure_row(call_id='another-call')
        for command in ((), ('--write',), ('--write', '--relabel'), ('--seed',)):
            with self.subTest(command=command):
                self.reviewed(self.run_labeller_once(*command))
        self.assertEqual(self.label_lines(), [], 'and no label line is written')

    def test_the_review_names_the_service_what_would_go_and_what_is_withheld(self):
        code, lines, text = done = self.run_labeller_once('--answers', self.answers(b='name'))
        review = self.reviewed(done)
        self.assertEqual((review['service'], review['model']), (self.stand_in.url, 'stand-in-model'))
        self.assertEqual([(r['object_kind'], r['object_id']) for r in review['would_send']],
                         [('ledger_return', 'call-a')])
        self.assertEqual(sorted((r['object_id'], r['class']) for r in review['withheld']),
                         [('call-b', 'name'), ('call-ring', CONTACT)])
        self.assertRegex(review['approval'], r'^[0-9a-f]{16}$')
        self.assertIn('--approved', review['next'])
        for said in ('brief a', 'answer a', PLANTED['phone']):
            self.assertNotIn(said, text, 'the review holds no text of a record')

    def test_a_records_length_is_the_characters_that_would_be_sent(self):
        self.write_config(classes=[])
        listed = self.reviewed(self.run_labeller_once())['would_send']
        lengths = dict((r['object_id'], r['characters']) for r in listed)
        self.run_labeller()
        sent = dict((s['brief'], len(json.dumps(s, ensure_ascii=False))) for s in self.stand_in.states())
        self.assertEqual(lengths, {'call-a': sent['brief a'], 'call-b': sent['brief b'],
                                   'call-ring': sent['ring %s' % PLANTED['phone']]})

    def test_the_approved_value_sends_what_the_review_listed_and_no_more(self):
        answers = self.answers(b='name')
        value = self.reviewed(self.run_labeller_once('--answers', answers))['approval']
        code, lines, text = self.run_labeller_once('--answers', answers, '--approved', value)
        self.assertEqual(code, 0, text)
        self.assertTrue(self.stand_in.requests)
        self.assertEqual(self.objects_sent(), ['call-a'])
        self.assertIsNone(review_in(lines))

    def test_an_empty_class_list_goes_through_the_same_review(self):
        self.write_config(classes=[])
        review = self.reviewed(self.run_labeller_once())
        self.assertEqual(len(review['would_send']), 3)
        code, _, text = self.run_labeller_once('--approved', review['approval'])
        self.assertEqual(code, 0, text)
        self.assertEqual(self.objects_sent(), ['call-a', 'call-b', 'call-ring'])

    def test_a_value_is_refused_once_a_record_changes(self):
        self.write_config(classes=[])
        value = self.reviewed(self.run_labeller_once())['approval']
        (self.briefs / 'call-a-brief.md').write_text('brief A', encoding='utf-8')
        self.refused(self.run_labeller_once('--approved', value))

    def test_a_value_is_refused_once_an_answer_changes(self):
        value = self.reviewed(self.run_labeller_once('--answers', self.answers(b='name')))['approval']
        self.refused(self.run_labeller_once('--answers', self.answers(), '--approved', value))

    def test_a_value_is_refused_where_nothing_is_cleared_any_more(self):
        value = self.reviewed(self.run_labeller_once('--answers', self.answers()))['approval']
        self.refused(self.run_labeller_once('--answers', self.answers(a='name', b='name'), '--approved', value))

    def test_a_value_is_refused_for_another_address_or_another_model(self):
        self.write_config(classes=[])
        value = self.reviewed(self.run_labeller_once())['approval']
        kept = json.loads(self.config.read_text(encoding='utf-8'))
        for key, other in (('url', self.stand_in.url + '/other'), ('model', 'another-model')):
            with self.subTest(changed=key):
                changed = dict(kept, labelling_service=dict(kept['labelling_service'], **{key: other}))
                self.config.write_text(json.dumps(changed), encoding='utf-8')
                self.refused(self.run_labeller_once('--approved', value))

    def test_a_value_nobody_was_shown_is_refused(self):
        self.write_config(classes=[])
        value = self.reviewed(self.run_labeller_once())['approval']
        for given in (INVENTED, '', 'yes', value.upper() + ' ', value[:-1]):
            with self.subTest(given=given):
                self.refused(self.run_labeller_once('--approved', given))

    def test_with_nothing_cleared_there_is_nothing_to_approve(self):
        code, lines, text = self.run_labeller_once('--answers', self.answers(a='name', b='name'))
        self.assertEqual(code, 0, text)
        self.assertIsNone(review_in(lines))
        self.assertEqual(self.stand_in.requests, [])
        self.assertIn('none was sent', self.statement(lines)['statement'])

    def test_the_send_log_holds_the_approval_before_the_first_request(self):
        self.write_config(classes=[])
        value = self.reviewed(self.run_labeller_once())['approval']
        self.run_labeller_once('--approved', value)
        steps = [l['step'] for l in self.send_lines()]
        self.assertEqual(steps.count('approved'), 1)
        self.assertLess(steps.index('approved'), steps.index('sending'))
        line = next(l for l in self.send_lines() if l['step'] == 'approved')
        self.assertEqual((line['approval'], line['objects'], line['service']), (value, 3, self.stand_in.url))

    def test_a_review_and_a_refused_value_log_nothing(self):
        answers = self.answers(b='name')
        value = self.reviewed(self.run_labeller_once('--answers', answers))['approval']
        self.assertEqual(self.send_lines(), [], 'a review logs nothing')
        self.refused(self.run_labeller_once('--answers', answers, '--approved', INVENTED))
        self.assertEqual(self.send_lines(), [], 'nor does a refused value')
        self.run_labeller_once('--answers', answers, '--approved', value)
        steps = [l['step'] for l in self.send_lines()]
        self.assertEqual((steps.count('screened'), steps.count('withheld')), (3, 2), 'one line an object')

    def test_an_approval_goes_with_no_question_and_no_selection(self):
        for other in (('--question', str(self.tmp / 'q.md')), ('--select-only',)):
            with self.subTest(other=other):
                code, _, text = self.run_labeller_once('--approved', INVENTED, *other)
                self.assertEqual(code, 1, text)
                self.assertFalse((self.tmp / 'q.md').exists())


class TheTree(Asking, TreeWorld):
    """The run that asks each record's groups first (`--tree`): its first request, too, waits for the approval."""

    def setUp(self):
        super().setUp()
        self.calls([('call-a', 'brief a', 'answer a', 'failed', 'build'),
                    ('call-b', 'brief b', 'answer b', 'failed', 'build')])

    def once(self, *extra):
        return self.run_labeller_once('--tree', str(self.tree), *extra)

    def test_no_group_or_mode_is_asked_without_an_approval(self):
        for command in ((), ('--write',)):
            with self.subTest(command=command):
                review = self.reviewed(self.once(*command))
                self.assertEqual([r['object_id'] for r in review['would_send']], ['call-a', 'call-b'])
        self.assertEqual(self.label_lines(), [], 'and no label line is written')

    def test_the_seed_asks_no_group_or_mode_without_an_approval(self):
        self.failure_row(call_id='another-call')
        review = self.reviewed(self.once('--seed'))
        self.assertEqual(len(review['would_send']), 1)

    def test_a_value_is_refused_once_a_record_changes_or_where_nobody_was_shown_it(self):
        value = self.reviewed(self.once())['approval']
        self.refused(self.once('--approved', INVENTED))
        (self.briefs / 'call-a-brief.md').write_text('brief A', encoding='utf-8')
        self.refused(self.once('--approved', value))

    def test_the_approved_value_asks_both_steps_of_the_records_the_review_listed(self):
        self.stand_in.choice = {'stated': 1.0}
        value = self.reviewed(self.once())['approval']
        code, lines, text = self.once('--approved', value)
        self.assertEqual(code, 0, text)
        self.assertIsNone(review_in(lines))
        self.assertEqual(len(self.group_requests()), 2, 'one group request a record')
        self.assertTrue(self.mode_requests())
        self.assertEqual(self.objects_sent(), ['call-a', 'call-b'])


class NothingToLabel(Asking, lw.World):

    def test_a_session_with_no_failed_call_gives_no_review_and_no_request(self):
        self.write_config(classes=[])
        self.calls([('call-served', 'brief', 'answer', 'served', 'build')])
        for command in ((), ('--write',), ('--seed',)):
            with self.subTest(command=command):
                code, lines, text = self.run_labeller_once(*command)
                self.assertIsNone(review_in(lines), text)
                self.assertEqual((self.requests(), self.send_lines()), ([], []))


class TheSignPath(Asking, SignWorld):

    def requests(self):
        return self.signs_stand_in.requests

    def test_no_sign_is_asked_without_an_approval_or_with_another_sets(self):
        self.write_config(classes=[], url=self.signs_stand_in.url)
        items = self.items(self.record(), self.record('item-2'))
        review = self.reviewed(self.run_signs(items, run=lw.run_once))
        self.assertEqual([r['object_id'] for r in review['would_send']], ['item-1', 'item-2'])
        self.refused(self.run_signs(self.items(self.record()), '--approved', review['approval'], run=lw.run_once))
        code, _, text = self.run_signs(items, '--approved', review['approval'], run=lw.run_once)
        self.assertEqual(code, 0, text)
        self.assertEqual(self.objects_sent(), ['item-1', 'item-2'])


class TheTranscriptPass(Asking, PassWorld):

    def ready(self, transcript=None):
        """A run folder with every window cleared but the one holding the marker. Returns (folder, the ids)."""
        run = self.prepare(transcript=transcript)[1][-1]['run']
        ids = [w['window_id'] for w in self.windows(run)]
        self.answer(run, dict((w['window_id'], 'name' if MARKER in w['text'] else 'cleared')
                              for w in self.windows(run)))
        return Path(run), ids

    def test_the_review_names_each_window_its_length_and_the_run_folder(self):
        run, ids = self.ready()
        done = self.send_once(run)
        review = self.reviewed(done)
        self.assertEqual([(r['object_kind'], r['object_id']) for r in review['would_send']],
                         [('transcript_window', ids[0]), ('transcript_window', ids[2])])
        self.assertTrue(all(r['characters'] > 0 for r in review['would_send']))
        self.assertEqual(review['withheld'], [{'object_kind': 'transcript_window', 'object_id': ids[1],
                                               'class': 'name'}])
        self.assertEqual(review['run'], str(run))
        self.assertEqual(review['service'], self.stand_in.url)
        self.assertIn('--declined', review['next'])
        self.assertNotIn('first prompt', done[2], 'the review holds no text of a window')

    def test_the_run_folder_is_kept_until_the_send_is_approved(self):
        run, ids = self.ready()
        value = self.reviewed(self.send_once(run))['approval']
        self.assertEqual(len(self.windows(run)), 3, 'the user can open the windows')
        self.assertFalse((run / 'live.pid').exists(), 'and no process is said to hold the folder')
        code, lines, text = self.send_once(run, '--approved', value)
        self.assertEqual(code, 0, text)
        self.assertEqual(self.objects_sent(), sorted([ids[0], ids[2]]))
        self.assertFalse(run.exists())

    def test_a_declined_send_deletes_the_folder_and_sends_nothing(self):
        run, _ = self.ready()
        self.reviewed(self.send_once(run))
        code, lines, text = self.send_once(run, '--declined')
        self.assertEqual(code, 0, text)
        self.assertTrue(lines[-1]['declined'])
        self.assertFalse(run.exists())
        self.assertEqual(self.stand_in.requests, [])
        self.assertEqual(self.send_lines(), [])

    def test_a_declined_send_deletes_no_folder_the_pass_did_not_make(self):
        other = self.tmp / 'not-a-run'
        other.mkdir()
        (other / 'notes.txt').write_text('keep me', encoding='utf-8')
        code, _, text = self.send_once(other, '--declined')
        self.assertEqual(code, 1, text)
        self.assertTrue((other / 'notes.txt').is_file())

    def test_a_value_for_other_windows_is_refused_and_the_folder_kept(self):
        run, ids = self.ready()
        value = self.reviewed(self.send_once(run))['approval']
        self.answer(run, dict((i, 'cleared') for i in ids))
        self.refused(self.send_once(run, '--approved', value))
        self.assertTrue((run / 'windows.jsonl').is_file())

    def test_a_value_from_an_earlier_run_of_the_same_transcript_is_refused(self):
        run, _ = self.ready()
        value = self.reviewed(self.send_once(run))['approval']
        again, _ = self.ready()
        self.refused(self.send_once(again, '--approved', value))

    def test_an_answers_file_naming_another_runs_windows_clears_none(self):
        earlier, _ = self.ready()
        answers = (earlier / 'answers.txt').read_text(encoding='utf-8')
        self.assertIn(' cleared', answers)
        run = Path(self.prepare()[1][-1]['run'])
        (run / 'answers.txt').write_text(answers, encoding='utf-8')
        code, lines, text = self.send_once(run)
        self.assertEqual(code, 3, text)
        self.assertIsNone(review_in(lines))
        self.assertEqual(self.stand_in.requests, [])
        self.assertEqual(set(l['class'] for l in self.send_lines() if l['step'] == 'withheld'), {'screen failed'})

    def test_a_window_changed_after_the_review_is_not_sent(self):
        run, _ = self.ready()
        value = self.reviewed(self.send_once(run))['approval']
        windows = (run / 'windows.jsonl').read_text(encoding='utf-8')
        (run / 'windows.jsonl').write_text(windows.replace('first prompt', 'other prompt'), encoding='utf-8')
        self.refused(self.send_once(run, '--approved', value))

    def test_an_empty_class_list_goes_through_the_same_review(self):
        self.write_config(classes=[])
        run = self.prepare()[1][-1]['run']
        self.assertEqual(len(self.reviewed(self.send_once(run))['would_send']), 3)

    def test_a_decline_takes_no_approval_and_a_failed_screen_neither(self):
        run, _ = self.ready()
        for flags in (('--declined', '--approved', INVENTED), ('--declined', '--screen-failed'),
                      ('--screen-failed', '--approved', INVENTED)):
            with self.subTest(flags=flags):
                code, _, text = self.send_once(run, *flags)
                self.assertEqual(code, 1, text)
                self.assertTrue(run.exists())
        self.assertEqual(self.stand_in.requests, [])


class TheSendLog(lw.World):
    """The log every path writes to before a request: it holds the rule, so a path added later keeps it."""

    SERVICE = {'url': 'http://127.0.0.1:9/v1/label', 'model': 'stand-in-model'}

    def log(self, *cleared):
        self.screen = lw.screen_module()
        log = self.screen.SendLog(self.entries, lw.CLOSE_ID)
        for object_id in cleared:
            log.screened('ledger_return', object_id, 'cleared', 'agent')
        return log

    def sending(self):
        return [l for l in self.send_lines() if l['step'] == 'sending']

    def test_a_cleared_object_nobody_approved_is_refused(self):
        log = self.log('call-a')
        with self.assertRaises(self.screen.NotApproved):
            log.sending('ledger_return', 'call-a')
        self.assertEqual(self.sending(), [])

    def test_an_object_outside_the_approval_is_refused(self):
        log = self.log('call-a', 'call-b')
        log.approved(INVENTED, [('ledger_return', 'call-a', {})], self.SERVICE)
        log.sending('ledger_return', 'call-a')
        with self.assertRaises(self.screen.NotApproved):
            log.sending('ledger_return', 'call-b')
        self.assertEqual([l['object_id'] for l in self.sending()], ['call-a'])

    def test_an_approval_does_not_stand_in_for_the_screen(self):
        log = self.log()
        log.approved(INVENTED, [('ledger_return', 'call-a', {})], self.SERVICE)
        with self.assertRaises(self.screen.NotScreened):
            log.sending('ledger_return', 'call-a')


class TheCheck(lw.World):
    """`screen.py check`, on logs written here."""

    def line(self, step, request_id, close_id=lw.CLOSE_ID, **more):
        out = {'record': 'send', 'close_id': close_id, 'request_id': request_id, 'step': step}
        if step != 'approved':
            out.update(object_kind='ledger_return', object_id='call-a')
        return dict(out, **more)

    def lines(self, **by):
        """(a screened line, an approved line, a sending line), the screened line carrying `by` where given."""
        return (self.line('screened', 'none (screened before any request)', answer='cleared', **by),
                self.line('approved', 'none (approved before any request)', approval=INVENTED, objects=1,
                          service='http://127.0.0.1:9/v1/label'),
                self.line('sending', '3f1d8a20-9c4b-4e6f-a7d1-5b6c7d8e9f01'))

    def check(self, *records):
        self.entries.parent.mkdir(parents=True, exist_ok=True)
        self.entries.write_text(''.join(json.dumps(r) + '\n' for r in records), encoding='utf-8')
        valid = subprocess.run([sys.executable, '-B', str(lw.SCRIPTS / 'schemas.py'), 'entries', str(self.entries)],
                               capture_output=True, text=True)
        self.assertEqual(valid.returncode, 0, valid.stdout + valid.stderr)
        done = subprocess.run([sys.executable, '-B', str(lw.SCREEN), 'check', '--entries', str(self.entries),
                               '--close-id', lw.CLOSE_ID], capture_output=True, text=True,
                              env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
        return done.returncode, done.stdout + done.stderr

    def test_an_approved_request_passes(self):
        screened, approved, sending = self.lines(by='agent')
        code, text = self.check(screened, approved, sending)
        self.assertEqual(code, 0, text)

    def test_a_request_with_no_approval_before_it_fails(self):
        screened, approved, sending = self.lines(by='agent')
        other = dict(approved, close_id='%s@2026-10-18T10:00:00Z' % lw.SESSION)
        for name, records in (('none', (screened, sending)), ('after it', (screened, sending, approved)),
                              ('in another close', (other, screened, sending))):
            with self.subTest(approval=name):
                code, text = self.check(*records)
                self.assertEqual(code, 1, text)
                self.assertIn('no approval', text)

    def test_a_close_logged_before_approvals_is_named_and_not_failed(self):
        screened, _approved, sending = self.lines()
        code, text = self.check(screened, sending)
        self.assertEqual(code, 0, text)
        self.assertIn('logged before', text)


if __name__ == '__main__':
    unittest.main()
