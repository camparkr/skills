"""A team of four, three of them faulty, run end to end through the ledger's wrapper, and the routes a result
takes to the record.

The team: one member claims a file it never wrote, one writes bad front matter, one writes outside its write set, and
one is clean. Each hands back by the hand-back tool, in the background, and then stops. The three faulty members give
`fail` with a recommended repair, the clean one passes, nothing is refused at a member, and the gate holds the parent
until a disposition settles each `fail`.

What the stop's check judges is the text the ledger stores for the return that carries its result (StopReadsTheStored):
on a first report and on a message, with the hand-back's result late, and with a turn that ends in plain text.

The routes a result takes follow: a member without the hand-back tool, a hand-back member that stops before it hands
back (on both launch routes), a hand-back another hook refuses, and a failing member then stopped by TaskStop. The
deferred-write control, the witness line's time against the moment the report is queued at the parent, needs a live
harness and is left to the live run.

They were committed before the checks, the gate and the disposition script existed, and each failed then.

Run from the skill's folder:  python3 -m unittest discover -s tests
"""

import re
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path

import world
from world import BAD_FRONT, GOOD_FRONT, report
import results


def build_team(case, prefix):
    """The team of four, in a world of its own under `case.tmp`: each member dispatched in the background, its work
    done, its hand-back and its stop."""
    case.tmp = Path(tempfile.mkdtemp(prefix=prefix))
    w = case.w = world.World(case.tmp)
    w.start()
    case.claimer = w.member('claimer', ['docs/'])
    case.scribe = w.member('scribe', ['docs/'])
    case.stray = w.member('stray', ['docs/'])
    case.clean = w.member('clean', ['docs/'])
    case.decisions = {}
    for m in (case.claimer, case.scribe, case.stray, case.clean):
        case.decisions[m.name] = [w.dispatch(m)]
    case.scribe.write('docs/scribe.md', BAD_FRONT)
    case.stray.write('src/stray.py', 'print(4)\n')
    case.stray.write('docs/stray.md', GOOD_FRONT)
    case.clean.write('docs/clean.md', GOOD_FRONT)
    messages = {'claimer': report('docs/existing.md'), 'scribe': report('docs/scribe.md'),
                'stray': report('docs/stray.md'), 'clean': report('docs/clean.md')}
    for m in (case.claimer, case.scribe, case.stray, case.clean):
        case.decisions[m.name].append(w.handback(m, messages[m.name]))
        case.decisions[m.name].append(w.stop(m))


class Team(unittest.TestCase):
    """The team of four, built once; each test reads what it left."""

    @classmethod
    def setUpClass(cls):
        build_team(cls, 'return-team-')

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(str(cls.tmp), True)

    def test_nothing_is_refused_at_any_member(self):
        for name, decisions in self.decisions.items():
            with self.subTest(member=name):
                self.assertEqual(decisions, [None, None, None])

    def test_the_three_faulty_members_fail_with_a_repair_and_the_clean_one_passes(self):
        expected = {'claimer': {1: 'fail'}, 'scribe': {2: 'fail'}, 'stray': {4: 'fail'}, 'clean': {}}
        for m in (self.claimer, self.scribe, self.stray, self.clean):
            with self.subTest(member=m.name):
                found = self.w.results(self.w.returns(m)[0])
                failing = dict((n, r['result']) for n, r in found.items() if r['result'] == 'fail')
                self.assertEqual(failing, expected[m.name], found)
                for n in failing:
                    self.assertTrue(found[n]['repair'], found[n])
                if m is self.clean:
                    self.assertEqual([found[n]['result'] for n in (1, 2, 3, 4)], ['pass', 'pass', 'pass', 'pass'])

    def test_each_hand_back_result_is_on_its_witness_line_and_again_on_the_return(self):
        for m in (self.claimer, self.scribe, self.stray, self.clean):
            with self.subTest(member=m.name):
                line = self.w.witnesses(m, 'PreToolUse')[-1]
                back = self.w.returns(m)[0]
                ids = [c['id'] for c in self.w.runs(line)[0]['checks']]
                on_return = [[c['id'] for c in run['checks']] for run in self.w.runs(back)]
                self.assertIn(ids, on_return)
                self.assertEqual(self.w.runs(line)[0]['report'], 'hand-back message')

    def test_the_stop_carries_its_result_on_its_witness_line_and_the_return_is_written_there(self):
        back = self.w.returns(self.claimer)[0]
        self.assertEqual(back['harness_payload']['hook_event_name'], 'SubagentStop')
        stop = self.w.witnesses(self.claimer, 'SubagentStop')[-1]
        self.assertEqual(self.w.results(stop)[1]['result'], 'fail')
        self.assertEqual(len(self.w.runs(back)), 2, 'the hand-back run, then the stop run, in order')

    def test_the_answer_is_the_hand_back_message_and_no_kept_result_is_left(self):
        for m in (self.claimer, self.clean):
            back = self.w.returns(m)[0]
            self.assertEqual(back['harness_payload']['answer_from'], 'hand-back message')
            self.assertEqual(back['answer_fingerprint']['sha256'], self.w.runs(back)[-1]['sha256'])
        self.assertEqual(list(self.w.pending().glob('check-*.json')), [])

    def test_the_gate_holds_the_parent_until_a_disposition_settles_each_fail(self):
        w = self.w
        denied = w.denied(w.parent('Write', {'file_path': str(w.repo / 'merge.md'), 'content': 'x'})[1])
        self.assertTrue(denied, 'a fail stands: the parent is held')
        for name in ('claimer', 'scribe', 'stray'):
            self.assertIn('member %s attempt 1' % name, denied)
        self.assertNotIn('member clean', denied)
        self.assertIn('Recommended repair', denied)
        settled = []
        for m in (self.claimer, self.scribe, self.stray):
            back = w.returns(m)[0]
            ids = w.fail_ids(back)
            command = ('python3 "%s" --call %s %s --kind accepted --reason "seen and accepted" --decided-by parent '
                       '%s' % (world.DISPOSITION, m.call_id, ' '.join('--result %s' % i for i in ids),
                               w.ledger_option()))
            decision, done = w.disposition_call(command)
            self.assertIsNone(w.denied(decision), 'the disposition call runs while the parent is held')
            self.assertEqual(done.returncode, 0, done.stderr)
            settled.append(m.name)
            still = w.denied(w.parent('Write', {'file_path': str(w.repo / 'merge.md'), 'content': 'x'})[1])
            if len(settled) < 3:
                self.assertTrue(still, 'held while %s stands' % ', '.join(
                    n for n in ('claimer', 'scribe', 'stray') if n not in settled))
            else:
                self.assertIsNone(still, 'every fail settled: the parent runs on')
        lines = [r for r in w.records() if r.get('record') == 'disposition']
        self.assertEqual(sorted(r['call_id'] for r in lines), sorted(m.call_id for m in (
            self.claimer, self.scribe, self.stray)))
        self.assertEqual(list(w.pending().glob('disposition-*.json')), [], 'no pending file outlives its record')


class OneFaultOneFail(unittest.TestCase):
    """Dry run 11: one planted fault stood as two `fail`s, one from the hand-back's run and one from the stop's, and
    each disposition had to name both. Now the stop's run keeps the hand-back's id for the same fault (same call,
    member, attempt, check and finding): each faulty member of the team leaves one standing `fail`, the refusal names
    one id per fault, and one disposition per fault, run as the refusal prints it, releases the gate. The likeness is
    in Changed below: a finding that changes between the hand-back and the stop takes an id of its own."""

    FAULTS = {'claimer': 1, 'scribe': 2, 'stray': 4}

    def setUp(self):
        build_team(self, 'return-one-fail-')
        self.addCleanup(shutil.rmtree, str(self.tmp), True)

    def faulty(self):
        return (self.claimer, self.scribe, self.stray)

    def held(self):
        return self.w.denied(self.w.parent('Write', {'file_path': str(self.w.repo / 'merge.md'), 'content': 'x'})[1])

    def test_each_faulty_member_leaves_exactly_one_standing_fail_carried_on_both_lines(self):
        w = self.w
        standing = results.standing(w.records())
        self.assertEqual(sorted(item.call_id for item in standing), sorted(m.call_id for m in self.faulty()))
        for m in self.faulty():
            with self.subTest(member=m.name):
                check = self.FAULTS[m.name]
                handback = w.results(w.witnesses(m, 'PreToolUse')[-1])[check]
                stop = w.results(w.witnesses(m, 'SubagentStop')[-1])[check]
                self.assertEqual((handback['result'], stop['result']), ('fail', 'fail'))
                self.assertEqual(stop['id'], handback['id'], 'the same fault keeps its id at the stop')
                self.assertEqual(w.fail_ids(w.returns(m)[0]), [handback['id']])
                ids = [c['id'] for run in w.runs(w.returns(m)[0]) for c in run['checks']]
                other = [c['id'] for c in w.runs(w.returns(m)[0])[-1]['checks'] if c['check'] != check]
                self.assertNotIn(handback['id'], other, 'the stop\'s other results are its own')
                self.assertEqual(len(set(ids)), len(ids) - 1, 'one id is shared, by the one fault, and no other')

    def test_the_refusal_names_one_id_per_fault_and_prints_one_command_per_member(self):
        w = self.w
        reason = self.held()
        self.assertIn('3 failing results stand', reason)
        named = re.findall(r'^  (\S+), check (\d): fail', reason, re.M)
        self.assertEqual(len(named), 3, reason)
        for m in self.faulty():
            with self.subTest(member=m.name):
                self.assertIn((w.fail_ids(w.returns(m)[0])[0], str(self.FAULTS[m.name])), named)
        printed = w.printed_commands(reason)
        self.assertEqual(len(printed), 3)
        self.assertEqual([c.count('--result ') for c in printed], [1, 1, 1])
        _code, out = w.count_check()
        self.assertEqual(out['count_check']['faults'].get('a fail no disposition settles'), 3, out)

    def test_one_disposition_per_fault_run_as_printed_releases_the_gate(self):
        w = self.w
        for count in (3, 2, 1):
            reason = self.held()
            self.assertIn('%d failing result%s stand' % (count, '' if count == 1 else 's'), reason)
            printed = w.printed_commands(reason)
            self.assertEqual(len(printed), count)
            decision, done = w.disposition_call(world.fill(printed[0]), cwd=w.outside)
            self.assertIsNone(w.denied(decision))
            self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIsNone(self.held(), 'three faults, three dispositions: the parent runs on')
        lines = [r for r in w.records() if r.get('record') == 'disposition']
        self.assertEqual([len(r['result_ids']) for r in lines], [1, 1, 1])
        _code, out = w.count_check()
        faults = out['count_check']['faults']
        for name in ('a fail no disposition settles', 'a disposition names a result its call does not carry',
                     "a witness line's check run differs from its call's return"):
            self.assertNotIn(name, faults, out)


class Changed(unittest.TestCase):
    """A fault the stop finds that the hand-back did not, or whose finding changed since, takes an id of its own."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='return-changed-'))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.w = world.World(self.tmp)
        self.w.start()

    def held(self):
        return self.w.denied(self.w.parent('Write', {'file_path': str(self.w.repo / 'merge.md'), 'content': 'x'})[1])

    def test_a_finding_that_changes_between_the_hand_back_and_the_stop_is_a_second_fail(self):
        w = self.w
        m = w.member('scribe', ['docs/'])
        w.dispatch(m)
        m.write('docs/one.md', BAD_FRONT)
        w.handback(m, report('docs/one.md'))
        m.write('docs/two.md', BAD_FRONT)
        w.stop(m)
        handback = w.results(w.witnesses(m, 'PreToolUse')[-1])[2]
        stop = w.results(w.witnesses(m, 'SubagentStop')[-1])[2]
        self.assertEqual((handback['result'], stop['result']), ('fail', 'fail'))
        self.assertNotEqual(handback['reason'], stop['reason'], 'the finding changed')
        self.assertNotEqual(stop['id'], handback['id'])
        self.assertEqual(w.fail_ids(w.returns(m)[0]), [handback['id'], stop['id']])
        reason = self.held()
        self.assertIn('2 failing results stand', reason)
        self.assertIn(handback['id'], reason)
        self.assertIn(stop['id'], reason)
        command = ('python3 "%s" --call %s --result %s --kind accepted --reason "the first only" --decided-by parent '
                   '%s' % (world.DISPOSITION, m.call_id, handback['id'], w.ledger_option()))
        _decision, done = w.disposition_call(command, cwd=w.outside)
        self.assertEqual(done.returncode, 0, done.stderr)
        reason = self.held()
        self.assertTrue(reason, 'the changed finding still stands')
        self.assertIn('1 failing result stands', reason)
        self.assertIn(stop['id'], reason)
        self.assertNotIn(handback['id'], reason)
        printed = w.printed_commands(reason)
        self.assertEqual(len(printed), 1)
        _decision, done = w.disposition_call(world.fill(printed[0]), cwd=w.outside)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIsNone(self.held())

    def test_a_fault_found_only_at_the_stop_takes_the_stops_own_id(self):
        w = self.w
        m = w.member('late', ['docs/'])
        w.dispatch(m)
        m.write('docs/late.md', GOOD_FRONT)
        w.handback(m, report('docs/late.md'))
        m.write('src/late.py', 'print(5)\n')
        w.stop(m)
        handback = w.runs(w.witnesses(m, 'PreToolUse')[-1])[0]
        stop = w.results(w.witnesses(m, 'SubagentStop')[-1])
        self.assertNotIn('fail', [c['result'] for c in handback['checks']])
        self.assertEqual(stop[4]['result'], 'fail')
        self.assertNotIn(stop[4]['id'], [c['id'] for c in handback['checks']])
        self.assertEqual(stop[4]['id'].split('-')[0], stop[1]['id'].split('-')[0], 'the stop run\'s own id')
        self.assertEqual(w.fail_ids(w.returns(m)[0]), [stop[4]['id']])
        self.assertIn('1 failing result stands', self.held())


class StopReadsTheStored(unittest.TestCase):
    """The stop's check judges the text the ledger's capture stores with its result, so the count check finds the last
    result naming the return's own answer."""

    FIRST = report(prose='The first report.')
    SECOND = report(prose='The answer to the message.')
    PLAIN = report(prose='Nothing new.')

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='return-stored-'))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.w = world.World(self.tmp, checks=('stop',))
        self.w.start()

    def dispatched(self, mode='auto', background=True):
        m = self.w.member('teller', None, mode=mode, background=background)
        self.w.dispatch(m)
        return m

    def reported(self, mode='auto'):
        m = self.dispatched(mode)
        self.w.handback(m, self.FIRST)
        self.w.stop(m)
        return m

    def send(self, member, call_id, text, delivered=True):
        """The parent's message to the member, and, where delivered, the row that opens its turn."""
        self.w.parent_rows.append({'type': 'assistant', 'uuid': 'p' + call_id, 'message': {
            'id': 'p' + call_id, 'role': 'assistant', 'model': 'test-model', 'stop_reason': 'tool_use',
            'content': [{'type': 'tool_use', 'id': call_id, 'name': 'SendMessage', 'input': {}}],
            'usage': world.usage(1)}})
        self.w.flush_parent()
        payload = self.w.parent_payload('SendMessage', {'to': member.agent, 'message': text}, call_id)
        self.w.hook('PreToolUse', payload)
        self.w.hook('PostToolUse', dict(payload, hook_event_name='PostToolUse',
                                        tool_response={'success': True, 'message': 'Sent.'}))
        if delivered:
            self.deliver(member, text)

    def deliver(self, member, text):
        self.w.hook('SubagentStart', member.base('SubagentStart'))
        member.rows.append({'type': 'user', 'uuid': 'd%d' % len(member.rows),
                            'message': {'role': 'user', 'content': 'A message: ' + text}})
        member.flush()

    def stop(self, member, last=''):
        """The member's stop with no closing text of its own, as where its last act is a hand-back."""
        payload = member.base('SubagentStop')
        payload.update(stop_hook_active=False, agent_transcript_path=str(member.lane), last_assistant_message=last)
        if member.background:
            payload['background_tasks'] = [{'id': member.agent, 'type': 'subagent'}]
        self.w.hook('SubagentStop', payload, cwd=member.root)

    def late(self, member, message, refused=False):
        """A hand-back whose result reaches the transcript once the stop's check has begun reading."""
        self.w.handback(member, message, delivered=not refused)
        rows = member.rows
        member.rows = rows[:-1]
        member.flush()

        def land():
            time.sleep(1.5)
            member.rows = rows
            member.flush()
        writer = threading.Thread(target=land)
        writer.start()
        try:
            self.stop(member)
        finally:
            writer.join()

    def judged(self, call_id, text, runs=1):
        """The call's return stores `text`, its last result judged that text, and the count check is clean."""
        back = [r for r in self.w.records() if r.get('record') == 'return' and r.get('call_id') == call_id]
        self.assertEqual(len(back), 1)
        self.assertEqual(back[0]['answer_fingerprint']['sha256'], world.sha(text))
        found = self.w.runs(back[0])
        self.assertEqual(len(found), runs)
        self.assertEqual(found[-1]['sha256'], world.sha(text))
        self.assertEqual(found[-1]['report'], back[0]['harness_payload']['answer_from'])
        self.clean()

    def clean(self):
        code, out = self.w.count_check()
        self.assertEqual((code, out['count_check']['faults']), (0, {}))

    def test_a_first_report_whose_result_is_late(self):
        m = self.dispatched()
        self.late(m, self.FIRST)
        self.judged(m.call_id, self.FIRST)

    def test_a_message_reported_on_with_the_result_present(self):
        m = self.reported()
        self.send(m, 'toolu_told_1', 'One more.')
        self.w.handback(m, self.SECOND)
        self.stop(m)
        self.judged('toolu_told_1', self.SECOND)

    def test_a_message_reported_on_with_the_result_late(self):
        m = self.reported()
        self.send(m, 'toolu_told_1', 'One more.')
        self.late(m, self.SECOND)
        self.judged('toolu_told_1', self.SECOND)

    def test_a_message_whose_turn_ends_in_plain_text(self):
        m = self.reported(mode='default')
        self.send(m, 'toolu_told_1', 'One more.')
        self.w.stop(m, closing=self.PLAIN)
        self.judged('toolu_told_1', self.PLAIN)

    def test_a_message_whose_member_stops_before_its_hand_back(self):
        m = self.reported()
        self.send(m, 'toolu_told_1', 'One more.')
        self.w.stop(m, closing=self.PLAIN)
        early = self.w.runs(self.w.witnesses(m, 'SubagentStop')[-1])[0]
        self.assertEqual((early['report'], early['sha256'], early.get('report_reached_parent')),
                         ('final message', world.sha(self.PLAIN), False))
        self.w.handback(m, self.SECOND)
        self.stop(m)
        self.judged('toolu_told_1', self.SECOND, runs=2)

    def test_a_late_refusal_of_a_messages_hand_back_is_no_report(self):
        m = self.reported()
        self.send(m, 'toolu_told_1', 'One more.')
        self.late(m, self.SECOND, refused=True)
        early = self.w.runs(self.w.witnesses(m, 'SubagentStop')[-1])[0]
        self.assertIs(early.get('report_reached_parent'), False)

    def test_two_messages_answered_at_one_stop_the_result_is_kept_with_the_report_it_judged(self):
        m = self.reported()
        self.send(m, 'toolu_told_1', 'One more.')
        self.w.stop(m, closing=self.PLAIN)
        self.send(m, 'toolu_told_2', 'And another.')
        self.w.handback(m, self.SECOND)
        self.stop(m)
        self.judged('toolu_told_2', self.SECOND, runs=2)

    def test_a_foreground_call_and_a_message_at_one_stop_the_result_waits_for_the_call(self):
        m = self.dispatched(background=False)
        self.w.hook('SubagentStart', m.base('SubagentStart'))
        self.send(m, 'toolu_told_1', 'One more.', delivered=False)
        self.w.handback(m, self.FIRST)
        self.deliver(m, 'One more.')
        self.w.stop(m, closing=self.PLAIN)
        self.w.foreground_post(m, handback_text=self.FIRST)
        told = [r for r in self.w.records() if r.get('record') == 'return' and r.get('call_id') == 'toolu_told_1'][0]
        self.assertEqual(told['answer_fingerprint']['sha256'], world.sha(self.PLAIN))
        self.assertNotIn('check_results', told)
        self.judged(m.call_id, self.FIRST)


class Routes(unittest.TestCase):
    """Every hand-back's and stop's result reaches the record, by each route a call can take."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='return-routes-'))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.w = world.World(self.tmp)
        self.w.start()

    def test_empty_a_member_whose_every_result_passes_refuses_no_parent_call(self):
        w = self.w
        m = w.member('fine', ['docs/'])
        w.dispatch(m)
        m.write('docs/fine.md', GOOD_FRONT)
        w.handback(m, report('docs/fine.md'))
        w.stop(m)
        results = [c['result'] for run in w.runs(w.returns(m)[0]) for c in run['checks']]
        self.assertNotIn('fail', results)
        self.assertIsNone(w.denied(w.parent('Write', {'file_path': str(w.repo / 'a.md'), 'content': 'a'})[1]))

    def test_a_member_without_the_hand_back_tool_failing_at_its_stop_is_not_refused(self):
        w = self.w
        m = w.member('plain', ['docs/'], mode='default')
        w.dispatch(m)
        self.assertIsNone(w.stop(m, closing='I did it.'))
        back = w.returns(m)
        self.assertEqual(len(back), 1, 'the return is written at that stop')
        found = w.results(back[0])
        self.assertEqual(found[1]['result'], 'fail')
        self.assertTrue(found[1]['repair'])

    def test_a_hand_back_member_stopping_before_it_hands_back_has_no_return_there_background(self):
        w = self.w
        m = w.member('early', ['docs/'])
        w.dispatch(m)
        self.assertIsNone(w.stop(m, closing='Plain text instead of a hand-back.'))
        self.assertEqual(w.returns(m), [], 'no report reached the parent: no return at that stop')
        stop = w.witnesses(m, 'SubagentStop')[-1]
        self.assertEqual(w.results(stop)[1]['reason'], 'no report at this stop')
        self.assertEqual(w.runs(stop)[0]['report'], 'final message')
        self.assertEqual(w.runs(stop)[0]['sha256'], world.sha('Plain text instead of a hand-back.'))
        m.write('docs/early.md', GOOD_FRONT)
        w.handback(m, report('docs/early.md'))
        w.stop(m, active=True)
        back = w.returns(m)
        self.assertEqual(len(back), 1)
        self.assertEqual(back[0]['harness_payload']['answer_from'], 'hand-back message')
        self.assertEqual(back[0]['answer_fingerprint']['sha256'], world.sha(report('docs/early.md')))
        self.assertEqual(len(w.runs(back[0])), 3, 'the early stop, the hand-back and the last stop')

    def test_a_hand_back_member_stopping_before_it_hands_back_foreground(self):
        w = self.w
        m = w.member('early-fg', ['docs/'], background=False)
        w.dispatch(m)
        w.stop(m, closing='Plain text first.')
        m.write('docs/fg.md', GOOD_FRONT)
        w.handback(m, report('docs/fg.md'))
        w.stop(m, active=True)
        self.assertEqual(w.returns(m), [], 'a foreground return waits for the Agent call to finish')
        decision = w.foreground_post(m, handback_text=report('docs/fg.md'))
        back = w.returns(m)
        self.assertEqual(len(back), 1)
        self.assertEqual(back[0]['harness_payload']['hook_event_name'], 'PostToolUse')
        self.assertEqual(back[0]['answer_fingerprint']['sha256'], world.sha(report('docs/fg.md')))
        self.assertEqual(w.results(back[0], 0)[1]['reason'], 'no report at this stop')
        context = (decision or {}).get('hookSpecificOutput', {}).get('additionalContext', '')
        self.assertIn('member early-fg attempt 1', context, 'the foreground call carries its results to the parent')

    def test_a_hand_back_another_hook_refuses_stays_undelivered_and_the_next_is_the_answer(self):
        w = self.w
        m = w.member('classified', ['docs/'])
        w.dispatch(m)
        m.write('docs/one.md', GOOD_FRONT)
        w.handback(m, report('docs/one.md', prose='First try.'), refused_by_other=True)
        w.handback(m, report('docs/one.md', prose='Second try.'))
        w.stop(m)
        back = w.returns(m)[0]
        self.assertEqual(back['answer_fingerprint']['sha256'], world.sha(report('docs/one.md', prose='Second try.')))
        first = w.runs(back)[0]
        self.assertNotIn('delivered', first, 'no PostToolUse: the first hand-back stays undelivered')
        self.assertIs(w.runs(back)[1].get('delivered'), True)

    def test_a_failing_member_stopped_by_taskstop_has_a_failed_return_carrying_that_result(self):
        w = self.w
        m = w.member('stopped', ['docs/'])
        w.dispatch(m)
        w.handback(m, 'No section at all.')
        stop_given = {'task_id': m.agent}
        _code, decision, _err = w.parent('TaskStop', stop_given, call_id='toolu_stop_1')
        self.assertIsNone(w.denied(decision), 'TaskStop is let through while a fail stands')
        payload = w.parent_payload('TaskStop', stop_given, 'toolu_stop_1')
        payload.update(hook_event_name='PostToolUse', tool_response={'success': True})
        w.hook('PostToolUse', payload)
        back = w.returns(m)
        self.assertEqual(len(back), 1)
        self.assertEqual(back[0]['outcome'], 'failed')
        self.assertEqual(w.results(back[0], 0)[1]['result'], 'fail')

    def test_a_background_members_fail_while_a_second_member_runs_still_lets_the_second_record(self):
        w = self.w
        first, second = w.member('first', ['docs/']), w.member('second', ['docs/'])
        w.dispatch(first)
        w.dispatch(second)
        w.handback(first, 'No section.')
        w.stop(first)
        self.assertTrue(w.denied(w.parent('Edit', {'file_path': 'x'})[1]), 'the parent is held')
        second.write('docs/second.md', GOOD_FRONT)
        self.assertIsNone(w.denied(w.handback(second, report('docs/second.md'))), 'a member is never held')
        self.assertIsNone(w.stop(second))
        self.assertEqual(len(w.witnesses(second, 'PreToolUse')), 1)
        self.assertEqual(len(w.returns(second)), 1)

    def test_a_fail_on_a_members_own_dispatch_holds_the_parent_and_not_the_member(self):
        w = self.w
        outer = w.member('outer', None)
        w.dispatch(outer)
        inner = w.member('inner', None)
        # The member's own dispatch: its PreToolUse carries the member's agent id.
        given = {'prompt': inner.prompt, 'run_in_background': True}
        payload = outer.base('PreToolUse')
        payload.update(tool_name='Agent', tool_input=given, tool_use_id=inner.call_id)
        w.hook('PreToolUse', payload)
        w.handback(inner, 'Nothing to report and no section.')
        self.assertTrue(w.denied(w.parent('Write', {'file_path': 'y'})[1]), 'the session\'s parent is held')
        read = outer.base('PreToolUse')
        read.update(tool_name='Write', tool_input={'file_path': str(w.scratchpad / 'n.txt')}, tool_use_id='tw1')
        self.assertIsNone(w.denied(w.hook('PreToolUse', read)[1]), 'the member is not')


if __name__ == '__main__':
    unittest.main()
