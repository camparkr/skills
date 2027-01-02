"""Tests for the pre-send screen and its send log, `skill/scripts/screen.py`, as the labeller uses it (TC-10).

Every object the labeller would send is put first to the patterns the user's class setting gives, then to the
agent's answer to the screen's question; each answer is logged before any request, and only a cleared object is
sent. The setting here gives the contact and client-id classes regexes of the test's own. The agent's answers are
planted here as an answers file, since a test has no agent. The stand-in for the labelling service keeps every
request, so a withheld object's text can be looked for in what it received.

Criteria (TC-10, R-14, R-16): a close with nothing to send writes no `sending` line and says none was sent; a
failure row holding an email address a user pattern matches is withheld with its class, its `screened` line before any
request and no `sending` line for it; a request with no screen answer logged before it fails the check; the
agent's class answer withholds a record whole; a class removed from the setting stops being checked and the
statement names the classes in force; with no class in force the statement's first line says so; a killed run's
`sending` line is counted once; a second close counts only its own lines; objects of one kind that share an id are
all withheld, whatever the patterns, the answers or the class setting would have done with each; and an object decided
twice at one close is listed by the last decision, a transcript window under whichever run's id.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import labeller_world as lw  # noqa: E402
from labeller_world import CLOSE_ID, SESSION  # noqa: E402

PLANTED = lw.CLASSES['planted']
CONTACT = 'address or contact detail'
OTHER_CLOSE = '%s@2026-10-18T11:00:00Z' % SESSION


def steps(lines):
    return [(l['step'], l['object_kind'], l['object_id']) for l in lines]


class ScreenBeforeSend(lw.World):

    def test_tc_10_empty_a_close_with_nothing_to_send_writes_no_sending_line_and_says_none_was_sent(self):
        self.calls([('call-served', 'brief', 'answer', 'served', 'inquiry')])
        for mode in ('--write', '--seed'):
            with self.subTest(mode=mode):
                code, lines, text = self.run_labeller(mode)
                self.assertEqual(code, 0, text)
                self.assertEqual([l for l in self.send_lines() if l['step'] == 'sending'], [])
                said = self.statement(lines)['statement']
                self.assertIn('none was sent', said)
                self.assertEqual(self.statement(lines)['sent'], {'objects': 0, 'requests_answered': 0,
                                                                 'requests_unanswered': 0})
        self.assertEqual(self.stand_in.requests, [])

    def test_tc_10_a_seeded_row_holding_an_email_address_is_withheld_by_the_script(self):
        row_id = self.failure_row(attempted='mail the report to %s' % PLANTED['email'])
        code, lines, text = self.run_labeller('--seed')
        self.assertEqual(code, 0, text)
        log = self.send_lines()
        self.assertEqual(steps(log), [('screened', 'failure_row', row_id), ('withheld', 'failure_row', row_id)])
        self.assertEqual(log[0]['answer'], CONTACT)
        self.assertEqual(log[0]['request_id'], 'none (screened before any request)')
        self.assertEqual(log[1]['class'], CONTACT)
        self.assertEqual(self.stand_in.requests, [], 'no request reaches the stand-in')
        statement = self.statement(lines)
        self.assertEqual(statement['withheld'], [{'object_kind': 'failure_row', 'object_id': row_id,
                                                  'class': CONTACT}])
        self.assertIn('failure_row %s: %s -> withheld' % (row_id, CONTACT), statement['statement'])

    def test_tc_10_each_screened_line_comes_before_any_request(self):
        cleared = self.failure_row(attempted='an ordinary attempt')
        caught = self.failure_row(attempted='ring %s about it' % PLANTED['phone'])
        (code, lines, text), asked = self.two_step('--seed')
        self.assertEqual(code, 0, text)
        self.assertNotIn(PLANTED['phone'], asked, 'the pattern script withholds before the question is asked')
        log = self.send_lines()
        first_send = min(i for i, l in enumerate(log) if l['step'] == 'sending')
        screened = [i for i, l in enumerate(log) if l['step'] == 'screened']
        self.assertEqual(sorted(l['object_id'] for l in log if l['step'] == 'screened'), sorted([cleared, caught]))
        self.assertLess(max(screened), first_send)
        self.assertEqual(set(l['object_id'] for l in log if l['step'] == 'sending'), {cleared})
        self.assertEqual(len(self.stand_in.requests), len(lw.plan(len(self.MODES))))
        self.assertNotIn(PLANTED['phone'], json.dumps(self.stand_in.states()))

    def test_tc_10_a_request_with_no_screen_answer_logged_before_it_fails_the_check(self):
        screen = lw.screen_module()
        self.entries.parent.mkdir(parents=True)
        good = [
            {'record': 'send', 'close_id': CLOSE_ID, 'request_id': 'none (screened before any request)',
             'object_kind': 'ledger_return', 'object_id': 'call-a', 'step': 'screened', 'answer': 'cleared'},
            {'record': 'send', 'close_id': CLOSE_ID, 'request_id': '3f1d8a20-9c4b-4e6f-a7d1-5b6c7d8e9f01',
             'object_kind': 'ledger_return', 'object_id': 'call-a', 'step': 'sending'}]
        bad = good + [{'record': 'send', 'close_id': CLOSE_ID, 'request_id': '3f1d8a20-9c4b-4e6f-a7d1-5b6c7d8e9f02',
                       'object_kind': 'ledger_return', 'object_id': 'call-b', 'step': 'sending'}]
        for name, records, expected in (('good', good, 0), ('bad', bad, 1)):
            with self.subTest(log=name):
                self.entries.write_text(''.join(json.dumps(r) + '\n' for r in records), encoding='utf-8')
                problems = screen.check(self.entries, CLOSE_ID)
                self.assertEqual(len(problems), expected, problems)
                done = subprocess.run([sys.executable, str(lw.SCREEN), 'check', '--entries', str(self.entries),
                                       '--close-id', CLOSE_ID], capture_output=True, text=True,
                                      env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
                self.assertEqual(done.returncode, expected, done.stdout + done.stderr)
        self.assertIn('call-b', problems[0])

    def test_tc_10_a_labeller_that_skips_the_screen_fails_the_check(self):
        self.write_config(classes=[])
        self.calls([('call-1', 'brief', 'answer', 'failed', 'build')])
        module = lw.labeller()

        def no_screen(objects, classes, answers, log):
            for item in objects:
                log.cleared.add((item['kind'], item['id']))
            return set((item['kind'], item['id']) for item in objects), []
        real = module.screen.screen
        module.screen.screen = no_screen
        try:
            self.run_labeller(module=module)
        finally:
            module.screen.screen = real
        screen = lw.screen_module()
        self.assertTrue(self.stand_in.requests)
        self.assertEqual(len(screen.check(self.entries, CLOSE_ID)), len(self.stand_in.requests))

    def test_tc_10_the_built_labeller_passes_the_check(self):
        self.write_config(classes=[])
        self.calls([('call-1', 'brief', 'answer', 'failed', 'build')])
        self.failure_row(call_id='other-call', attempted='a row naming no call of this session')
        self.run_labeller('--write')
        self.run_labeller('--seed')
        screen = lw.screen_module()
        self.assertTrue(self.stand_in.requests)
        self.assertEqual(screen.check(self.entries, CLOSE_ID), [])
        log = self.send_lines()
        sending = [l for l in log if l['step'] == 'sending']
        self.assertEqual(len(sending), len(self.stand_in.requests), 'a sending line before every request')
        screened = set((l['object_kind'], l['object_id']) for l in log if l['step'] == 'screened')
        self.assertEqual(set((l['object_kind'], l['object_id']) for l in sending) - screened, set())

    def test_a_request_for_an_object_the_log_has_not_cleared_is_refused_before_it_is_sent(self):
        screen = lw.screen_module()
        log = screen.SendLog(self.entries, CLOSE_ID)
        with self.assertRaises(screen.NotScreened):
            log.sending('ledger_return', 'call-never-screened')
        self.assertFalse(self.entries.exists())

    def test_tc_10_the_agents_class_answer_withholds_a_record_whole_before_any_send(self):
        self.calls([('call-name', 'Searched the forum; the answer was by %s.' % PLANTED['name'], 'answer',
                     'failed', 'build'), ('call-plain', 'brief', 'answer', 'failed', 'build')])
        question = self.tmp / 'question.md'
        code, lines, text = self.run_labeller('--write', '--question', str(question))
        self.assertEqual(code, 0, text)
        self.assertEqual(self.stand_in.requests, [], 'the question run sends nothing')
        self.assertEqual(self.send_lines(), [], 'and logs nothing')
        asked = question.read_text(encoding='utf-8')
        self.assertRegex(asked, r'ledger_return `call-name@[0-9a-f]{16}`')
        self.assertIn(PLANTED['name'], asked, 'the agent reads the record as it would be sent')
        self.assertNotIn('${', asked)
        for label in [c['label'] for c in lw.CLASSES['classes']]:
            self.assertIn('`%s`' % label, asked)
        answers = self.answer_all({'call-name': 'name -> discarded', 'call-plain': 'cleared'}, question)
        code, lines, text = self.run_labeller('--write', '--answers', str(answers))
        self.assertEqual(code, 0, text)
        log = self.send_lines()
        name_lines = [l for l in log if l.get('object_id') == 'call-name']
        self.assertEqual([(l['step'], l.get('answer'), l.get('class')) for l in name_lines],
                         [('screened', 'name', None), ('withheld', None, 'name')])
        self.assertNotIn(PLANTED['name'], json.dumps(self.stand_in.states()))
        self.assertEqual(len(self.stand_in.requests), len(lw.plan(len(self.MODES))))
        out = self.by_call(lines)
        self.assertIn('withheld before sending: name', out['call-name']['failure_modes'])
        self.assertIn('return call-name: name -> withheld'.replace('return', 'ledger_return'),
                      self.statement(lines)['statement'])

    def decided_by(self):
        return dict((l['object_id'], l.get('by')) for l in self.send_lines() if l['step'] == 'screened')

    def test_each_screened_line_says_what_decided_it(self):
        self.calls([('call-ring', 'ring %s' % PLANTED['phone'], 'answer', 'failed', 'build'),
                    ('call-name', 'by %s' % PLANTED['name'], 'answer', 'failed', 'build'),
                    ('call-plain', 'brief', 'answer', 'failed', 'build'),
                    ('call-unanswered', 'brief', 'another answer', 'failed', 'build')])
        question = self.tmp / 'question.md'
        self.run_labeller('--question', str(question))
        answers = self.answer_all({'call-name': 'name', 'call-plain': 'cleared'}, question)
        self.run_labeller('--answers', str(answers))
        self.assertEqual(self.decided_by(), {'call-ring': 'pattern', 'call-name': 'agent', 'call-plain': 'agent',
                                             'call-unanswered': 'failed screen'})

    def test_with_no_class_in_force_the_screened_line_says_so(self):
        self.write_config(classes=[])
        row_id = self.failure_row()
        self.run_labeller('--seed')
        self.assertEqual(self.decided_by(), {row_id: 'no class'})

    def test_answers_in_another_form_twice_or_for_another_object_withhold_as_screen_failed(self):
        self.calls([('call-a', 'brief a', 'answer', 'failed', 'build'), ('call-b', 'brief b', 'answer', 'failed',
                                                                        'build'),
                    ('call-c', 'brief c', 'answer', 'failed', 'build'), ('call-d', 'brief d', 'answer', 'failed',
                                                                        'build')])
        question = self.tmp / 'question.md'
        self.run_labeller('--write', '--question', str(question))
        k = self.keys_in(question)
        path = self.tmp / 'answers.txt'
        path.write_text('%s cleared because it is plain\n%s cleared\n%s name\ncall-x cleared\n%s cleared\n'
                        % (k['call-a'], k['call-b'], k['call-b'], k['call-d']), encoding='utf-8')
        code, lines, text = self.run_labeller('--write', '--answers', str(path))
        log = self.send_lines()
        withheld = dict((l['object_id'], l['class']) for l in log if l['step'] == 'withheld')
        self.assertEqual(withheld, {'call-a': 'screen failed', 'call-b': 'screen failed', 'call-c': 'screen failed'})
        self.assertEqual(set(l['object_id'] for l in log if l['step'] == 'sending'), {'call-d'})

    def test_with_classes_in_force_and_no_answers_nothing_is_written_or_sent(self):
        self.calls([('call-a', 'brief', 'answer', 'failed', 'build')])
        code, _, text = self.run_labeller('--write')
        self.assertEqual(code, 1, text)
        self.assertIn('--question', text)
        self.assertEqual(self.send_lines(), [])
        self.assertEqual(self.stand_in.requests, [])

    def test_with_no_class_setting_nothing_is_sent(self):
        self.write_config(drop_classes=True)
        self.calls([('call-a', 'brief', 'answer', 'failed', 'build')])
        code, _, text = self.run_labeller('--write')
        self.assertEqual(code, 1, text)
        self.assertIn('no class setting', text)
        self.assertEqual(self.stand_in.requests, [])
        self.assertEqual(self.send_lines(), [])

    def test_tc_10_a_class_removed_from_the_setting_is_no_longer_checked_and_the_classes_in_force_are_named(self):
        four = [c for c in lw.CLASSES['classes'] if c['label'] != CONTACT]
        self.write_config(classes=four)
        row_id = self.failure_row(attempted='mail the report to %s' % PLANTED['email'])
        (code, lines, text), asked = self.two_step('--seed')
        self.assertEqual(code, 0, text)
        self.assertIn(PLANTED['email'], asked, 'the script no longer checks the class, so the agent is asked')
        self.assertEqual([l['object_id'] for l in self.send_lines() if l['step'] == 'sending'][:1], [row_id])
        statement = self.statement(lines)
        self.assertEqual(statement['classes_in_force'], [c['label'] for c in four])
        self.assertEqual(statement['statement'][0], 'classes in force: %s' % ', '.join(c['label'] for c in four))

    def test_tc_10_a_setting_with_no_class_says_so_on_the_statements_first_line(self):
        self.write_config(classes=[])
        self.failure_row(attempted='mail the report to %s' % PLANTED['email'])
        code, lines, text = self.run_labeller('--seed')
        self.assertEqual(code, 0, text)
        statement = self.statement(lines)
        self.assertTrue(statement['statement'][0].startswith('no class is in force'), statement['statement'])
        self.assertEqual(statement['classes_in_force'], [])

    def test_tc_10_a_rerun_after_a_killed_run_counts_the_killed_sending_line_once(self):
        self.write_config(classes=[])
        self.calls([('call-1', 'brief', 'answer', 'failed', 'build')])
        self.entries.parent.mkdir(parents=True)
        killed = [{'record': 'send', 'close_id': CLOSE_ID, 'request_id': 'none (screened before any request)',
                   'object_kind': 'ledger_return', 'object_id': 'call-1', 'step': 'screened', 'answer': 'cleared'},
                  {'record': 'send', 'close_id': CLOSE_ID, 'request_id': '3f1d8a20-9c4b-4e6f-a7d1-5b6c7d8e9f09',
                   'object_kind': 'ledger_return', 'object_id': 'call-1', 'step': 'sending'}]
        self.entries.write_text(''.join(json.dumps(r) + '\n' for r in killed), encoding='utf-8')
        code, lines, text = self.run_labeller()
        self.assertEqual(code, 0, text)
        sent = self.statement(lines)['sent']
        groups = len(lw.plan(len(self.MODES)))
        self.assertEqual(sent, {'objects': 1, 'requests_answered': groups, 'requests_unanswered': 1})

    def test_tc_10_a_second_close_of_one_session_counts_only_its_own_lines(self):
        self.write_config(classes=[])
        self.calls([('call-1', 'brief', 'answer', 'failed', 'build')])
        self.run_labeller()
        first = len(self.stand_in.requests)
        code, lines, text = self.run_labeller(close=False, *['--close-id', OTHER_CLOSE])
        self.assertEqual(code, 0, text)
        statement = self.statement(lines)
        self.assertEqual(statement['close_id'], OTHER_CLOSE)
        self.assertEqual(statement['sent'], {'objects': 1, 'requests_answered': first, 'requests_unanswered': 0})
        self.assertEqual(len([l for l in self.send_lines(OTHER_CLOSE) if l['step'] == 'sending']), first)
        self.assertEqual(len([l for l in self.send_lines(CLOSE_ID) if l['step'] == 'sending']), first)
        self.assertEqual(len(self.stand_in.requests), 2 * first)

    def test_every_send_log_line_passes_the_entries_schema(self):
        self.calls([('call-1', 'brief', 'answer', 'failed', 'build')])
        self.failure_row(attempted='ring %s' % PLANTED['phone'])
        self.two_step('--write')
        self.two_step('--seed')
        done = subprocess.run([sys.executable, str(lw.SCRIPTS / 'schemas.py'), 'entries', str(self.entries)],
                              capture_output=True, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_close_id_not_in_the_close_id_form_is_refused(self):
        self.calls([('call-1', 'brief', 'answer', 'failed', 'build')])
        code, _, text = self.run_labeller(close=False, *['--write', '--close-id', 'not-a-close-id'])
        self.assertEqual(code, 1, text)
        self.assertEqual(self.stand_in.requests, [])


class DecidedTwice(lw.World):
    """An object decided twice at one close: the statement lists it as withheld by the last decision alone."""

    CALL = ('ledger_return', 'call-1')
    WINDOW, AGAIN = (('transcript_window', '%s:k1:t0:%s' % (SESSION, run)) for run in ('run00001', 'run00002'))
    OTHER = ('transcript_window', '%s:k1:t1:run00002' % SESSION)

    def withhold(self, item, label=CONTACT):
        log = lw.screen_module().SendLog(self.entries, CLOSE_ID)
        log.screened(*item, label)
        log.withheld(*item, label)

    def clear(self, *items, approve=True):
        log = lw.screen_module().SendLog(self.entries, CLOSE_ID)
        for item in items:
            log.screened(*item, 'cleared')
        if approve:
            log.approved('0' * 16, [item + ({},) for item in items], {'url': 'https://labels.example/v1'})

    def listed(self):
        """[(id, class)] the statement lists as withheld, and says it does."""
        statement = lw.screen_module().statement(self.entries, CLOSE_ID)
        found = [(w['object_id'], w['class']) for w in statement['withheld']]
        self.assertEqual([line for line in statement['statement'] if line.endswith('-> withheld')],
                         ['%s %s: %s -> withheld' % (w['object_kind'], w['object_id'], w['class'])
                          for w in statement['withheld']])
        return found

    def test_a_call_withheld_and_then_cleared_under_an_approval_is_not_listed(self):
        self.withhold(self.CALL)
        self.clear(self.CALL)
        self.assertEqual(self.listed(), [])
        self.assertEqual([line['step'] for line in self.send_lines()], ['screened', 'withheld', 'screened', 'approved'],
                         'the log keeps both decisions')

    def test_a_call_cleared_and_then_withheld_is_listed(self):
        self.clear(self.CALL)
        self.withhold(self.CALL)
        self.assertEqual(self.listed(), [(self.CALL[1], CONTACT)])

    def test_a_window_withheld_and_then_cleared_when_the_pass_is_run_again_is_not_listed(self):
        self.withhold(self.WINDOW, 'screen failed')
        self.clear(self.AGAIN)
        self.assertEqual(self.listed(), [])

    def test_a_window_cleared_and_then_withheld_when_the_pass_is_run_again_is_listed(self):
        self.clear(self.WINDOW)
        self.withhold(self.AGAIN)
        self.assertEqual(self.listed(), [(self.AGAIN[1], CONTACT)])

    def test_a_window_withheld_by_two_runs_is_listed_once_as_the_last_had_it(self):
        self.withhold(self.WINDOW, 'screen failed')
        self.withhold(self.AGAIN)
        self.assertEqual(self.listed(), [(self.AGAIN[1], CONTACT)])

    def test_an_approval_of_others_leaves_a_withheld_object_listed(self):
        self.withhold(self.CALL)
        self.withhold(self.WINDOW)
        self.clear(self.OTHER)
        self.assertEqual(self.listed(), [(self.CALL[1], CONTACT), (self.WINDOW[1], CONTACT)])

    def test_a_clearance_with_no_approval_leaves_a_withheld_object_listed(self):
        self.withhold(self.CALL)
        self.clear(self.CALL, approve=False)
        self.assertEqual(self.listed(), [(self.CALL[1], CONTACT)])

    def test_a_call_cleared_by_a_killed_run_and_then_withheld_is_no_approved_call(self):
        self.clear(self.CALL, approve=False)
        self.withhold(self.CALL)
        self.clear(('ledger_return', 'call-2'))
        self.assertEqual(self.listed(), [(self.CALL[1], CONTACT)])
        self.assertEqual(list(lw.screen_module().approved_calls(self.entries, CLOSE_ID)), ['call-2'])


class ARepeatedId(lw.World):
    """Two objects of one kind and id share one clearance, so neither may be cleared."""

    REPEATED = 'repeated id'

    def setUp(self):
        lw.World.setUp(self)
        self.calls([('call-twice', 'brief', 'the first answer', 'failed', 'build'),
                    ('call-once', 'brief', 'an ordinary answer', 'failed', 'build')])
        path = self.ledger / ('%s.jsonl' % SESSION)
        first = next(r for r in map(json.loads, path.read_text(encoding='utf-8').splitlines())
                     if r['record'] == 'return' and r['call_id'] == 'call-twice')
        answer = self.briefs / 'call-twice-second-answer.md'
        answer.write_text('the second answer', encoding='utf-8')
        with path.open('a', encoding='utf-8') as handle:
            handle.write(json.dumps(dict(first, answer_path=str(answer))) + '\n')

    def lines_of(self, object_id):
        return [(l['step'], l.get('answer'), l.get('by'), l.get('class')) for l in self.send_lines()
                if l.get('object_id') == object_id]

    def check_both_withheld(self, code, text):
        self.assertEqual(code, 3, text)
        self.assertEqual(self.lines_of('call-twice'), [('screened', self.REPEATED, self.REPEATED, None)] * 2 +
                         [('withheld', None, None, self.REPEATED)] * 2)
        sent = json.dumps(self.stand_in.states())
        self.assertNotIn('the first answer', sent)
        self.assertNotIn('the second answer', sent)
        self.assertEqual(set(l['object_id'] for l in self.send_lines() if l['step'] == 'sending'), {'call-once'},
                         'the record with an id of its own still goes')
        done = subprocess.run([sys.executable, str(lw.SCRIPTS / 'schemas.py'), 'entries', str(self.entries)],
                              capture_output=True, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def answered(self, second):
        """The run with every object answered `cleared` but the second of the two that share an id."""
        question = self.tmp / 'question.md'
        self.run_labeller('--write', '--question', str(question))
        shown = re.split(r'^ledger_return `([^`]+)`$', question.read_text(encoding='utf-8'), flags=re.M)[1:]
        keys = dict(zip(shown[::2], shown[1::2]))
        self.assertEqual(len(keys), 3, 'the question shows each of the three')
        answers = self.tmp / 'answers.txt'
        answers.write_text(''.join('%s %s\n' % (key, second if 'the second answer' in text else 'cleared')
                                   for key, text in keys.items()), encoding='utf-8')
        code, _lines, text = self.run_labeller('--write', '--answers', str(answers))
        return code, text

    def test_one_cleared_and_one_withheld_are_both_withheld(self):
        self.check_both_withheld(*self.answered('name'))

    def test_two_the_agent_cleared_are_both_withheld(self):
        self.check_both_withheld(*self.answered('cleared'))

    def test_with_no_class_in_force_both_are_withheld(self):
        self.write_config(classes=[])
        code, _lines, text = self.run_labeller('--write')
        self.check_both_withheld(code, text)

    def decided(self, objects, classes=(), answers=None):
        """What the screen decides of objects given to it: the cleared, and each `screened` line's answer and `by`."""
        screen = lw.screen_module()
        log = screen.SendLog(self.entries, CLOSE_ID)
        cleared, _withheld = screen.screen(objects, list(classes), answers, log)
        return cleared, [(l['answer'], l['by']) for l in self.send_lines() if l['step'] == 'screened']

    def test_a_pattern_does_not_decide_a_repeated_id_first(self):
        screen = lw.screen_module()
        classes = screen.load_classes(self.config)
        objects = [{'kind': 'transcript_window', 'id': 'item-1', 'state': {'text': text}}
                   for text in ('ring %s' % PLANTED['phone'], 'mail %s' % PLANTED['email'])]
        self.assertEqual(self.decided(objects, classes), (set(), [(self.REPEATED, self.REPEATED)] * 2))

    def test_two_sign_items_with_one_id_are_never_sent(self):
        items = self.tmp / 'items.jsonl'
        items.write_text(''.join(json.dumps({'item_id': 'item-1', 'kind': 'failure_row', 'state': {'text': text}}) +
                                 '\n' for text in ('the first text', 'the second text')), encoding='utf-8')
        for classes in ([], None):
            with self.subTest(classes=classes):
                self.write_config(classes=classes)
                code, _lines, text = lw.run_approved(lw.labeller().main, [
                    '--session', SESSION, '--close-id', CLOSE_ID, '--config', self.config, '--ledger', self.ledger,
                    '--entries', self.entries, '--signs', lw.HERE / 'fixtures-signs' / 'good.json', '--items', items]
                    + self.reviewing())
                self.assertEqual(code, 1, text)
                self.assertIn('one given before', text, 'the items file is refused before the screen')
                self.assertEqual((self.send_lines(), self.stand_in.requests), ([], []))
        objects = [{'kind': 'failure_row', 'id': 'item-1', 'state': {'text': text}}
                   for text in ('the first text', 'the second text')]
        self.assertEqual(self.decided(objects), (set(), [(self.REPEATED, self.REPEATED)] * 2),
                         'and the screen withholds both if they reach it')

    def test_one_id_under_two_kinds_and_one_text_under_two_ids_are_not_repeats(self):
        same = {'text': 'one text'}
        objects = [{'kind': 'failure_row', 'id': 'one-id', 'state': same},
                   {'kind': 'ledger_return', 'id': 'one-id', 'state': {'text': 'another text'}},
                   {'kind': 'failure_row', 'id': 'another-id', 'state': same}]
        self.assertEqual(self.decided(objects), (set((o['kind'], o['id']) for o in objects),
                                                 [('cleared', 'no class')] * 3))

    def test_no_object_at_all_is_no_error(self):
        self.assertEqual(self.decided([]), (set(), []))


class ThePatternScript(unittest.TestCase):

    def setUp(self):
        self.screen = lw.screen_module()
        folder = Path(tempfile.mkdtemp(prefix='screen-patterns-'))
        self.addCleanup(__import__('shutil').rmtree, str(folder), True)
        self.config = folder / 'config.json'
        self.config.write_text(json.dumps({'classes': lw.CLASSES['classes']}), encoding='utf-8')
        self.classes = self.screen.load_classes(self.config)

    def test_a_user_regex_in_a_class_withholds_what_it_matches(self):
        for key, label in (('email', CONTACT), ('phone', CONTACT), ('client_id', 'client-ID-style value')):
            with self.subTest(value=key):
                state = {'attempted': 'see %s for it' % PLANTED[key]}
                self.assertEqual(self.screen.pattern_class(state, self.classes), label)

    def test_the_screen_carries_no_pattern_of_its_own(self):
        state = {'row_id': '6a1d0e7c-2f43-4b8a-9c55-7e0f1a2b3c02', 'claim': 'mail jo@example.com or ring 0491 570 110; '
                 'customer ID 48213'}
        self.assertFalse(hasattr(self.screen, 'PATTERNS'))
        bare = [dict(c, patterns=[]) for c in lw.CLASSES['classes']]
        self.config.write_text(json.dumps({'classes': bare}), encoding='utf-8')
        self.assertIsNone(self.screen.pattern_class(state, self.screen.load_classes(self.config)),
                          'with no user pattern, nothing is withheld by the script')

    def test_the_first_class_in_the_settings_order_is_answered(self):
        state = {'attempted': 'mail %s about %s' % (PLANTED['email'], PLANTED['client_id'])}
        self.assertEqual(self.screen.pattern_class(state, self.classes), CONTACT)
        reordered = [c for c in lw.CLASSES['classes'] if c['label'] == 'client-ID-style value'] + \
            [c for c in lw.CLASSES['classes'] if c['label'] != 'client-ID-style value']
        self.config.write_text(json.dumps({'classes': reordered}), encoding='utf-8')
        self.assertEqual(self.screen.pattern_class(state, self.screen.load_classes(self.config)),
                         'client-ID-style value')

    def test_a_pattern_given_by_name_is_refused_naming_it(self):
        for name in ('email', 'phone', 'client_id', 'names'):
            with self.subTest(pattern=name):
                self.config.write_text(json.dumps({'classes': [{'label': 'name', 'description': 'a name',
                                                                'patterns': [name]}]}), encoding='utf-8')
                with self.assertRaises(self.screen.ScreenRefused) as caught:
                    self.screen.load_classes(self.config)
                self.assertIn(repr(name), str(caught.exception))

    def test_no_class_in_force_clears_everything(self):
        self.config.write_text(json.dumps({'classes': []}), encoding='utf-8')
        classes = self.screen.load_classes(self.config)
        objects = [{'kind': 'failure_row', 'id': 'row-%d' % n, 'state': {'text': PLANTED[key]}}
                   for n, key in enumerate(('email', 'phone', 'client_id', 'name'))]
        self.assertEqual(self.screen.needs_judgement(objects, classes), [])
        log = self.screen.SendLog(Path(self.config.parent) / 'entries.jsonl', CLOSE_ID)
        cleared, withheld = self.screen.screen(objects, classes, None, log)
        self.assertEqual((len(cleared), withheld), (4, []))

    def test_an_object_no_pattern_matches_goes_to_the_agents_question(self):
        objects = [{'kind': 'ledger_return', 'id': 'call-name', 'state': {'text': 'by %s' % PLANTED['name']}},
                   {'kind': 'ledger_return', 'id': 'call-mail', 'state': {'text': 'to %s' % PLANTED['email']}}]
        left = self.screen.needs_judgement(objects, self.classes)
        self.assertEqual([o['id'] for o in left], ['call-name'])
        question = Path(self.config.parent) / 'question.md'
        written = self.screen.write_question(question, self.classes, objects)
        self.assertEqual((written['objects'], written['withheld_by_patterns']), (1, 1))
        text = question.read_text(encoding='utf-8')
        self.assertRegex(text, r'ledger_return `call-name@[0-9a-f]{16}`')
        self.assertNotIn('call-mail', text)

    def test_an_answer_clears_only_the_text_and_classes_it_was_given_for(self):
        # A review on 1 November 2026: an answer bound to an id alone could clear changed text under that id.
        class Log:
            def __init__(self):
                self.lines = []

            def screened(self, kind, object_id, answer, by=None):
                self.lines.append(('screened', object_id, answer))

            def withheld(self, kind, object_id, label):
                self.lines.append(('withheld', object_id, label))
        judged = {'kind': 'ledger_return', 'id': 'call-1', 'state': {'text': 'routine work'}}
        answers = {self.screen.answer_key(judged, self.classes): 'cleared'}
        cleared, _ = self.screen.screen([judged], self.classes, answers, Log())
        self.assertEqual(cleared, {('ledger_return', 'call-1')}, 'the text it was given for is cleared')
        changed = dict(judged, state={'text': 'routine work, then a word with %s' % PLANTED['name']})
        cleared, withheld = self.screen.screen([changed], self.classes, answers, Log())
        self.assertEqual((cleared, withheld[0]['class']), (set(), 'screen failed'), 'changed text is withheld')
        fewer = self.classes[:1]
        cleared, withheld = self.screen.screen([judged], fewer, answers, Log())
        self.assertEqual((cleared, withheld[0]['class']), (set(), 'screen failed'), 'other classes withhold it')

    def test_a_user_pattern_is_tried(self):
        self.config.write_text(json.dumps({'classes': [{'label': 'name', 'description': 'a name',
                                                        'patterns': [{'regex': r'\bQuenby\b'}]}]}), encoding='utf-8')
        classes = self.screen.load_classes(self.config)
        self.assertEqual(self.screen.pattern_class({'text': PLANTED['name']}, classes), 'name')

    def test_the_default_entries_folder_is_excluded_from_git(self):
        folder = Path(tempfile.mkdtemp(prefix='screen-default-'))
        self.addCleanup(__import__('shutil').rmtree, str(folder), True)
        subprocess.run(['git', 'init', '-q', str(folder)], check=True)
        cwd = os.getcwd()
        os.chdir(str(folder))
        try:
            path = self.screen.entries_file(SESSION, None, None)
            log = self.screen.SendLog(path, CLOSE_ID)
            log.screened('failure_row', 'row-1', 'cleared')
        finally:
            os.chdir(cwd)
        self.assertEqual(path.parent, folder.resolve() / '.agent-ethics')
        ignored = subprocess.run(['git', '-C', str(folder), 'check-ignore', str(path)], capture_output=True,
                                 text=True)
        self.assertEqual(ignored.returncode, 0, ignored.stdout + ignored.stderr)
        status = subprocess.run(['git', '-C', str(folder), 'status', '--porcelain', '--untracked-files=all'],
                                capture_output=True, text=True)
        self.assertEqual(status.stdout, '')


if __name__ == '__main__':
    unittest.main()
