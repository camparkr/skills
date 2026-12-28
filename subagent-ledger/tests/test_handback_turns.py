"""Fix note FN-16: a subagent resumed by `SendMessage` whose turns end with a hand-back call.

Turn read once. A lane that ends each turn by calling `SubagentHandback` (the `handback` tool in
subagent-tools.json) stops no request for a reason other than tool_use: in a real transcript every request's
`stop_reason` is null. Before the fix, `turn_begun` found no end of a turn before a delivered message, returned 0,
and each resume's return read the transcript from its first row: every earlier turn's counters and every earlier
turn's outside commands. A request that calls a hand-back tool now ends a turn too.

Every test on HandbackLane, here and in test_isolation_cut.py, checks at cleanup that no line its ledger holds is
over 64 KB (65,536 bytes as one JSON line).

The fixtures are small and synthetic: background-events.jsonl's payloads, and a transcript written turn by turn as
the lane would write it, each turn a delivered message, one `Bash` call and one `SubagentHandback` call, every
request's `stop_reason` null.

The answer to a message. A return on a message stores the report of the turn the message started, never an earlier
turn's: where the new hand-back's result is not in the transcript yet, where the turn ends in plain text, and where a
stop comes before the turn's hand-back. MessageAnswer holds these, TurnsApart where a message's turn ends, and
FirstReport what must not change. LoadedByPath holds that the rule for a turn loads wherever transcripts.py does.

Run from the skill's folder:  python3 -m unittest tests/test_handback_turns.py
"""

import hashlib
import json
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import test_capture_claude_code as base  # noqa: E402

AGENT = base.BACKGROUND_AGENT
RECORD_LIMIT = 65536
DELIVERED = 'The coordinator sent a message while you were working:\n%s'
MESSAGES = {2: 'Please also read the second notes file.', 3: 'Now read the third notes file, please.'}
MESSAGE_IDS = {2: 'toolu_fn16_message_0002', 3: 'toolu_fn16_message_0003'}


def usage(turn, request):
    """Counters that differ by turn and request, so a sum over the wrong rows shows."""
    base_value = turn * 1000 + request * 100
    return {'input_tokens': base_value + 1, 'cache_creation_input_tokens': base_value + 2,
            'cache_read_input_tokens': base_value + 3, 'output_tokens': base_value + 4}


def tokens_of(turn):
    """The four counters of one turn's two requests."""
    first, second = usage(turn, 1), usage(turn, 2)
    return {'input': first['input_tokens'] + second['input_tokens'],
            'cache_write': first['cache_creation_input_tokens'] + second['cache_creation_input_tokens'],
            'cache_read': first['cache_read_input_tokens'] + second['cache_read_input_tokens'],
            'output': first['output_tokens'] + second['output_tokens']}


class HandbackLane(base.World):
    """A background lane dispatched once and resumed twice by SendMessage, each turn ended by SubagentHandback."""

    fields = 'all'

    def setUp(self):
        super().setUp()
        self.addCleanup(self.check_record_size)

    def check_record_size(self):
        for path in sorted(self.ledger.glob('*.jsonl')):
            for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                size = len(line.encode('utf-8'))
                self.assertLessEqual(size, RECORD_LIMIT, '%s line %d is %d bytes' % (path.name, number, size))

    # -- the transcript, written turn by turn ------------------------------------------------------

    def answer_of(self, turn):
        return 'Answer of turn %d.' % turn

    def commands_of(self, turn):
        return ['cat /elsewhere/turn-%d.md' % turn]

    def turn_rows(self, turn, opening):
        cwd = str(self.work)
        rows = [{'type': 'user', 'cwd': cwd, 'message': {'role': 'user', 'content': opening}}]
        commands = self.commands_of(turn)
        rows.append({'type': 'assistant', 'cwd': cwd, 'message': {
            'id': 'msg_fn16_turn%d_bash' % turn, 'role': 'assistant', 'model': 'claude-haiku-5-5',
            'stop_reason': None,
            'content': [{'type': 'tool_use', 'id': 'toolu_fn16_bash_%d_%d' % (turn, at), 'name': 'Bash',
                         'input': {'command': command}} for at, command in enumerate(commands)],
            'usage': usage(turn, 1)}})
        rows.append({'type': 'user', 'cwd': cwd, 'message': {'role': 'user', 'content': [
            {'type': 'tool_result', 'tool_use_id': 'toolu_fn16_bash_%d_%d' % (turn, at), 'content': 'read'}
            for at in range(len(commands))]}})
        rows.append({'type': 'assistant', 'cwd': cwd, 'message': {
            'id': 'msg_fn16_turn%d_handback' % turn, 'role': 'assistant', 'model': 'claude-haiku-5-5',
            'stop_reason': None,
            'content': [{'type': 'tool_use', 'id': 'toolu_fn16_handback_%d' % turn, 'name': 'SubagentHandback',
                         'input': {'message': self.answer_of(turn)}}],
            'usage': usage(turn, 2)}})
        rows.append({'type': 'user', 'cwd': cwd, 'message': {'role': 'user', 'content': [
            {'type': 'tool_result', 'tool_use_id': 'toolu_fn16_handback_%d' % turn,
             'content': [{'type': 'text', 'text': '{"success":true,"message":"Report delivered."}'}]}]}})
        return rows

    def append_turn(self, turn, opening):
        with open(self.path, 'a', encoding='utf-8') as handle:
            for row in self.turn_rows(turn, opening):
                handle.write(json.dumps(row) + '\n')

    # -- the hook events ---------------------------------------------------------------------------

    def message_rows(self, turn):
        pre, post = json.loads(json.dumps(self.rows[0])), json.loads(json.dumps(self.rows[2]))
        for row in (pre, post):
            row['payload'].update(tool_name='SendMessage', tool_use_id=MESSAGE_IDS[turn],
                                  tool_input={'to': AGENT, 'message': MESSAGES[turn]})
        post['payload']['tool_response'] = {'success': True, 'message': 'Resuming agent %s' % AGENT}
        return [pre, post]

    def stop_rows(self, turn):
        start = json.loads(json.dumps(self.rows[1]))
        stop = json.loads(json.dumps(self.rows[3]))
        stop['payload']['last_assistant_message'] = self.answer_of(turn)
        return [start, stop]

    def run_lane(self):
        """Dispatch, then two resumes; each turn is in the transcript before its stop is fed."""
        self.rows = self.events('background-events.jsonl')
        self.path = Path(self.rows[3]['payload']['agent_transcript_path'])
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text('', encoding='utf-8')
        self.append_turn(1, self.rows[0]['payload']['tool_input']['prompt'])
        self.feed(self.rows)
        for turn in (2, 3):
            self.feed(self.message_rows(turn))
            self.append_turn(turn, DELIVERED % MESSAGES[turn])
            self.feed(self.stop_rows(turn))

    def returns(self):
        return dict((line['call_id'], line) for line in self.records() if line['record'] == 'return')

    def own_tokens(self, record):
        return dict((key, record['tokens'][key]) for key in ('input', 'cache_write', 'cache_read', 'output'))


class TurnReadOnce(HandbackLane):

    def test_fn16_the_second_resume_reads_its_own_turn_only(self):
        self.run_lane()
        self.assertEqual(self.errors(), [])
        back = self.returns()[MESSAGE_IDS[3]]
        self.assertEqual(self.own_tokens(back), tokens_of(3))
        self.assertEqual([entry['command'] for entry in back['isolation']['outside']], self.commands_of(3))

    def test_fn16_the_first_resume_reads_its_own_turn_only(self):
        self.run_lane()
        back = self.returns()[MESSAGE_IDS[2]]
        self.assertEqual(self.own_tokens(back), tokens_of(2))
        self.assertEqual([entry['command'] for entry in back['isolation']['outside']], self.commands_of(2))

    def test_fn16_the_dispatch_keeps_its_own_turn(self):
        self.run_lane()
        back = self.returns()[self.rows[0]['payload']['tool_use_id']]
        self.assertEqual(self.own_tokens(back), tokens_of(1))
        self.assertEqual([entry['command'] for entry in back['isolation']['outside']], self.commands_of(1))

    def test_fn16_control_without_the_hand_back_boundary_the_resume_reads_from_the_start(self):
        begun = self.capture.turn_begun
        with base.mock.patch.object(self.capture, 'turn_begun',
                                    lambda rows, position, handbacks=None: begun(rows, position, {})):
            self.run_lane()
        back = self.returns().get(MESSAGE_IDS[3])
        self.assertIsNotNone(back)
        self.assertEqual(self.own_tokens(back)['output'], sum(tokens_of(turn)['output'] for turn in (1, 2, 3)))


class TurnsSumOnce(HandbackLane):
    """Each distinct turn's tokens, added up once across a lane's returns, equal the transcript's own turn-by-turn
    totals. The third turn answers two messages with one hand-back: the first delivered as the user row that opens
    the turn, the second queued and delivered mid-turn as a `queued_command` attachment, as in session bc2f0e03's
    lane adec2091345ee7106 (rows 697, 776 and 892). Their two returns carry identical figures, and the sum counts
    them once. A record carries no span, so a turn is told by what its returns share: the agent, the answer file
    and the four counters."""

    QUEUED = 'And count the lines of the third notes file too.'
    QUEUED_ID = 'toolu_fn16_message_0004'

    def turn_rows(self, turn, opening):
        rows = super().turn_rows(turn, opening)
        if turn == 3:
            rows.insert(3, {'type': 'attachment', 'isSidechain': True, 'cwd': str(self.work),
                            'attachment': {'type': 'queued_command', 'prompt': self.QUEUED, 'isMeta': True,
                                           'origin': {'kind': 'coordinator'}}})
        return rows

    def queued_rows(self):
        pre, post = self.message_rows(3)
        for row in (pre, post):
            row['payload'].update(tool_use_id=self.QUEUED_ID,
                                  tool_input={'to': AGENT, 'message': self.QUEUED})
        post['payload']['tool_response'] = {'success': True,
                                            'message': 'Message queued for delivery to %s.' % AGENT}
        return [pre, post]

    def run_lane(self):
        """Dispatch; a resume; then two messages sent before the third turn's stop, both answered by that turn."""
        self.rows = self.events('background-events.jsonl')
        self.path = Path(self.rows[3]['payload']['agent_transcript_path'])
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text('', encoding='utf-8')
        self.append_turn(1, self.rows[0]['payload']['tool_input']['prompt'])
        self.feed(self.rows)
        self.feed(self.message_rows(2))
        self.append_turn(2, DELIVERED % MESSAGES[2])
        self.feed(self.stop_rows(2))
        self.feed(self.message_rows(3) + self.queued_rows())
        self.append_turn(3, DELIVERED % MESSAGES[3])
        self.feed(self.stop_rows(3))

    def transcript_turn_totals(self):
        """The four counters of each turn, read straight from the transcript: a turn ends at a hand-back call."""
        totals, current = [], dict.fromkeys(('input', 'cache_write', 'cache_read', 'output'), 0)
        names = (('input', 'input_tokens'), ('cache_write', 'cache_creation_input_tokens'),
                 ('cache_read', 'cache_read_input_tokens'), ('output', 'output_tokens'))
        for line in self.path.read_text(encoding='utf-8').splitlines():
            message = json.loads(line).get('message') or {}
            if not isinstance(message.get('usage'), dict):
                continue
            for label, native in names:
                current[label] += message['usage'][native]
            if any(part.get('name') == 'SubagentHandback' for part in message.get('content') or []
                   if isinstance(part, dict)):
                totals.append(current)
                current = dict.fromkeys(current, 0)
        return totals

    def test_fn16_each_turn_summed_once_equals_the_transcripts_turns(self):
        self.run_lane()
        self.assertEqual(self.errors(), [])
        returns = self.returns()
        self.assertEqual(len(returns), 4, sorted(returns))
        both = returns[MESSAGE_IDS[3]], returns[self.QUEUED_ID]
        self.assertEqual(self.own_tokens(both[0]), self.own_tokens(both[1]), 'one turn answered both messages')
        self.assertEqual(both[0]['answer_path'], both[1]['answer_path'])
        turns = {}
        for record in returns.values():
            own = self.own_tokens(record)
            turns[(record['agent_id'], record['answer_path'], tuple(sorted(own.items())))] = own
        self.assertEqual(len(turns), 3, 'three distinct turns')
        summed = dict((key, sum(own[key] for own in turns.values())) for key in ('input', 'cache_write',
                                                                                   'cache_read', 'output'))
        per_turn = self.transcript_turn_totals()
        self.assertEqual(len(per_turn), 3)
        self.assertEqual(summed, dict((key, sum(turn[key] for turn in per_turn)) for key in summed))


class AnswerLane(HandbackLane):
    """A lane whose first turn is reported, then sent one message, with the second turn's rows and stop as given."""

    PLAIN = 'The second notes file holds nothing new.'

    def first_turn(self, rows=None, last=None):
        self.rows = self.events('background-events.jsonl')
        self.path = Path(self.rows[3]['payload']['agent_transcript_path'])
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text('', encoding='utf-8')
        self.append(rows or self.turn_rows(1, self.rows[0]['payload']['tool_input']['prompt']))
        if last is not None:
            self.rows[3]['payload']['last_assistant_message'] = last
        self.feed(self.rows)

    def append(self, rows):
        with open(self.path, 'a', encoding='utf-8') as handle:
            handle.write(''.join(json.dumps(row) + '\n' for row in rows))

    def second_turn(self):
        return self.turn_rows(2, DELIVERED % MESSAGES[2])

    def text_row(self, text, request='msg_text'):
        return {'type': 'assistant', 'cwd': str(self.work), 'message': {
            'id': request, 'role': 'assistant', 'model': 'claude-haiku-5-5', 'stop_reason': 'end_turn',
            'content': [{'type': 'text', 'text': text}], 'usage': usage(2, 3)}}

    def refused(self, rows):
        """The turn's rows with its hand-back's result an error."""
        rows[-1]['message']['content'][0]['is_error'] = True
        return rows

    def stop(self, mode='default', last=''):
        start, stop = self.stop_rows(2)
        stop['payload'].update(permission_mode=mode, last_assistant_message=last)
        self.feed([start, stop])

    def answer(self, call_id):
        """(the fingerprint, where the answer came from) of a call's one return, or None where it has none."""
        found = [line for line in self.records() if line['record'] == 'return' and line['call_id'] == call_id]
        self.assertLessEqual(len(found), 1, 'one return per call')
        if not found:
            return None
        return found[0]['answer_fingerprint']['sha256'], found[0]['harness_payload']['answer_from']

    def report(self, text):
        return hashlib.sha256(text.encode('utf-8')).hexdigest(), 'hand-back message'

    def final_text(self, text):
        return hashlib.sha256(text.encode('utf-8')).hexdigest(), 'final message'


class MessageAnswer(AnswerLane):

    def test_t1_a_second_report_whose_result_is_not_in_the_transcript_is_the_one_stored(self):
        for mode in ('default', 'auto'):
            with self.subTest(mode=mode), base.mock.patch.object(self.capture, 'HANDBACK_RESULT_SECONDS', 0.2):
                for path in self.ledger.glob('*.jsonl'):
                    path.unlink()
                self.first_turn()
                self.feed(self.message_rows(2))
                self.append(self.second_turn()[:-1])
                self.stop(mode)
                self.assertEqual(self.answer(MESSAGE_IDS[2]), self.report(self.answer_of(2)))

    def test_t1_a_refusal_that_lands_after_the_stop_is_waited_for_and_is_no_report(self):
        # The hand-back's result reaches the transcript after the stop, and refuses it: a later stop writes the return.
        self.first_turn()
        self.feed(self.message_rows(2))
        rows = self.refused(self.second_turn())
        self.append(rows[:-1])

        def late():
            time.sleep(0.4)
            self.append(rows[-1:])
        writer = threading.Thread(target=late)
        writer.start()
        try:
            self.stop('auto')
        finally:
            writer.join()
        self.assertIsNone(self.answer(MESSAGE_IDS[2]))

    def test_t2_a_second_report_whose_result_is_in_the_transcript_is_the_one_stored(self):
        for mode in ('default', 'auto'):
            with self.subTest(mode=mode):
                for path in self.ledger.glob('*.jsonl'):
                    path.unlink()
                self.first_turn()
                self.feed(self.message_rows(2))
                self.append(self.second_turn())
                self.stop(mode)
                self.assertEqual(self.answer(MESSAGE_IDS[2]), self.report(self.answer_of(2)))

    def test_t3_a_follow_up_turn_that_ends_in_plain_text_stores_that_text(self):
        self.first_turn()
        self.feed(self.message_rows(2))
        self.append(self.second_turn()[:3] + [self.text_row(self.PLAIN)])
        self.stop(last=self.PLAIN)
        self.assertEqual(self.answer(MESSAGE_IDS[2]), self.final_text(self.PLAIN))

    def test_t3_a_follow_up_turn_with_no_text_and_no_report_is_recorded_empty(self):
        self.first_turn()
        self.feed(self.message_rows(2))
        self.append(self.second_turn()[:3] + [self.text_row('')])
        self.stop()
        back = self.returns()[MESSAGE_IDS[2]]
        self.assertEqual(back['outcome'], 'empty')
        self.assertEqual(back['outcome_reason']['class'], 'empty_answer')

    def test_t3_a_follow_up_turn_whose_hand_back_was_refused_stores_its_final_text(self):
        for name, closing in (('text after it', [self.text_row(self.PLAIN)]), ('nothing after it', [])):
            with self.subTest(name):
                for path in self.ledger.glob('*.jsonl'):
                    path.unlink()
                self.first_turn()
                self.feed(self.message_rows(2))
                self.append(self.refused(self.second_turn()) + closing)
                self.stop(last=self.PLAIN)
                self.assertEqual(self.answer(MESSAGE_IDS[2]), self.final_text(self.PLAIN))

    def test_t3_a_message_that_repeats_an_earlier_one_is_not_taken_as_delivered_with_it(self):
        # The message's words open the first turn too. Only a row timed after the message was sent delivers it.
        opened = self.turn_rows(1, DELIVERED % MESSAGES[2])
        for row in opened:
            row['timestamp'] = '2000-01-01T00:00:00.000Z'
        self.first_turn(opened)
        self.feed(self.message_rows(2))
        later = self.second_turn()[:3] + [self.text_row(self.PLAIN)]
        for row in later:
            row['timestamp'] = '2099-01-01T00:00:00.000Z'
        self.append(later)
        self.stop(last=self.PLAIN)
        self.assertEqual(self.answer(MESSAGE_IDS[2]), self.final_text(self.PLAIN))

    def test_t4_a_stop_before_the_follow_up_turns_hand_back_stores_no_earlier_report(self):
        self.first_turn()
        self.feed(self.message_rows(2))
        rows = self.second_turn()
        self.append(rows[:3] + [self.text_row(self.PLAIN)])
        self.stop('auto', last=self.PLAIN)
        self.assertIsNone(self.answer(MESSAGE_IDS[2]), 'the harness refuses this stop, so no report exists yet')
        self.append(rows[3:])
        self.stop('auto')
        self.assertEqual(self.answer(MESSAGE_IDS[2]), self.report(self.answer_of(2)))
        self.assertEqual(self.errors(), [])


class TurnsApart(AnswerLane):
    """Where one message's turn ends. Another message's delivery ends it, once the member has stopped or handed back
    since the first was delivered; a finished command's row does not."""

    COMMAND_DONE = ({'type': 'user', 'message': {'role': 'user', 'content': 'A background command finished.'}},
                    {'type': 'attachment', 'attachment': {'type': 'queued_command',
                                                          'prompt': 'A background command finished.'}})

    def third_turn(self):
        self.feed(self.message_rows(3))
        self.append(self.turn_rows(3, DELIVERED % MESSAGES[3]))
        self.stop('auto')

    def test_f1_a_foreground_call_and_a_message_waiting_at_one_stop_both_return(self):
        self.rows = self.foreground()
        pre, start, stop, post = self.rows
        agent = stop['payload']['agent_id']
        self.path = Path(stop['payload']['agent_transcript_path'])
        self.path.write_text('', encoding='utf-8')
        self.feed([pre, start])
        sent = [json.loads(json.dumps(row)) for row in (pre, post)]
        for row in sent:
            row['payload'].update(tool_name='SendMessage', tool_use_id=MESSAGE_IDS[2],
                                  tool_input={'to': agent, 'message': MESSAGES[2]})
        sent[1]['payload']['tool_response'] = {'success': True, 'message': 'Message queued.'}
        self.feed(sent)
        self.append(self.turn_rows(1, 'Begin.') + [
            {'type': 'attachment', 'attachment': {'type': 'queued_command', 'prompt': MESSAGES[2]}},
            self.text_row(self.PLAIN)])
        stop['payload'].update(permission_mode='auto', last_assistant_message=self.PLAIN)
        self.feed([stop, post])
        self.assertEqual(self.errors(), [])
        call = pre['payload']['tool_use_id']
        self.assertEqual(self.answer(call), self.report(self.answer_of(1)))
        self.assertEqual(self.returns()[call]['effort'], stop['payload']['effort']['level'])
        self.assertEqual(self.answer(MESSAGE_IDS[2]), self.final_text(self.PLAIN))

    def test_f3_a_plain_text_turn_ended_by_another_messages_delivery_stores_its_own_text(self):
        self.first_turn()
        self.feed(self.message_rows(2))
        self.append(self.second_turn()[:3] + [self.text_row(self.PLAIN)])
        self.stop('auto', last=self.PLAIN)
        self.assertIsNone(self.answer(MESSAGE_IDS[2]), 'no hand-back yet')
        self.third_turn()
        self.assertEqual(self.errors(), [])
        self.assertEqual(self.answer(MESSAGE_IDS[2]), self.final_text(self.PLAIN))
        self.assertEqual(self.answer(MESSAGE_IDS[3]), self.report(self.answer_of(3)))
        self.assertEqual(self.own_tokens(self.returns()[MESSAGE_IDS[2]])['output'],
                         usage(2, 1)['output_tokens'] + usage(2, 3)['output_tokens'], 'its own turn\'s counters')
        self.assertEqual(self.own_tokens(self.returns()[MESSAGE_IDS[3]]), tokens_of(3))

    def test_f3_a_turn_with_no_text_ended_by_another_messages_delivery_is_recorded_empty(self):
        self.first_turn()
        self.feed(self.message_rows(2))
        self.append(self.second_turn()[:3] + [self.text_row('')])
        self.stop('auto')
        self.third_turn()
        self.assertEqual(self.returns()[MESSAGE_IDS[2]]['outcome'], 'empty')

    def test_f3_a_report_whose_stop_was_missed_is_not_replaced_by_the_next_turns(self):
        self.first_turn()
        self.feed(self.message_rows(2))
        self.append(self.second_turn())
        self.third_turn()
        self.assertEqual(self.answer(MESSAGE_IDS[2]), self.report(self.answer_of(2)))
        self.assertEqual(self.answer(MESSAGE_IDS[3]), self.report(self.answer_of(3)))

    def test_f3_a_message_delivered_after_a_refused_hand_back_shares_the_turn(self):
        # The refusal leaves the member running, so one report answers both messages.
        self.first_turn()
        self.feed(self.message_rows(2) + self.message_rows(3))
        self.append(self.refused(self.second_turn()) + self.turn_rows(3, DELIVERED % MESSAGES[3]))
        self.stop('auto')
        for turn in (2, 3):
            self.assertEqual(self.answer(MESSAGE_IDS[turn]), self.report(self.answer_of(3)))

    def test_a_stop_that_waits_for_a_command_leaves_the_later_hand_back_as_the_answer(self):
        # The harness lets a hand-back member stop in plain text while a command of its own still runs.
        waiting = 'The suites are still running.'
        for row in self.COMMAND_DONE:
            with self.subTest(row['type']):
                for path in self.ledger.glob('*.jsonl'):
                    path.unlink()
                self.first_turn()
                self.feed(self.message_rows(2))
                rows = self.second_turn()
                self.append(rows[:3] + [self.text_row(waiting)])
                start, stop = self.stop_rows(2)
                stop['payload'].update(permission_mode='auto', last_assistant_message=waiting, background_tasks=[
                    {'id': AGENT, 'type': 'subagent'}, {'id': 'shell-1', 'type': 'shell', 'status': 'running'}])
                self.feed([start, stop])
                self.assertIsNone(self.answer(MESSAGE_IDS[2]))
                self.append([row] + rows[3:])
                self.stop('auto')
                self.assertEqual(self.answer(MESSAGE_IDS[2]), self.report(self.answer_of(2)))
                self.assertEqual(self.errors(), [])

    def test_a_turn_with_two_hand_backs_stores_the_second(self):
        self.first_turn()
        self.feed(self.message_rows(2))
        self.append(self.second_turn() + self.turn_rows(3, 'A background command finished.'))
        self.stop('auto')
        self.assertEqual(self.answer(MESSAGE_IDS[2]), self.report(self.answer_of(3)))


class FirstReport(AnswerLane):
    """T-8: what the repair must leave as it was. These pass before it and after it."""

    def dispatched(self):
        return self.answer(self.rows[0]['payload']['tool_use_id'])

    def test_t8_a_first_report_is_stored_with_its_result_or_without(self):
        for name, cut in (('with', None), ('without', -1)):
            with self.subTest(name):
                for path in self.ledger.glob('*.jsonl'):
                    path.unlink()
                self.first_turn(self.turn_rows(1, 'Begin.')[:cut])
                self.assertEqual(self.dispatched(), self.report(self.answer_of(1)))

    def test_t8_a_refused_first_hand_back_is_not_the_answer(self):
        self.first_turn(self.refused(self.turn_rows(1, 'Begin.')) + [self.text_row(self.PLAIN)], last=self.PLAIN)
        self.assertEqual(self.dispatched(), self.final_text(self.PLAIN))

    def test_t8_a_foreground_calls_report_is_stored(self):
        self.rows = self.foreground()
        self.path = next(Path(row['payload']['agent_transcript_path']) for row in self.rows
                         if row['payload'].get('agent_transcript_path'))
        self.append(self.turn_rows(1, 'Begin.'))
        self.feed(self.rows)
        self.assertEqual(self.dispatched(), self.report(self.answer_of(1)))


class LoadedByPath(base.World):

    LOAD = """
import importlib.util, sys
from pathlib import Path
script = Path(sys.argv[1])
assert str(script.parent) not in sys.path, 'the folder is on the import path already'
spec = importlib.util.spec_from_file_location('loaded_by_path', script)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
assert Path(module.ledger.__file__).resolve() == script.parent / 'ledger.py', module.ledger.__file__
print(module.timed_before({'timestamp': '2000-01-01T00:00:00Z'}, '2000-01-01T00:00:01Z'))
"""

    def test_transcripts_loads_by_its_path_with_its_folder_not_on_the_import_path(self):
        script = Path(self.transcripts.__file__).resolve()
        for folder in (self.work, script.parent.parent):
            with self.subTest(folder.name):
                done = subprocess.run([sys.executable, '-I', '-B', '-c', self.LOAD, str(script)], cwd=str(folder),
                                      capture_output=True, text=True, timeout=60)
                self.assertEqual((done.returncode, done.stdout.strip()), (0, 'True'), done.stderr)


if __name__ == '__main__':
    unittest.main()
