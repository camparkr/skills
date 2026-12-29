"""Tests for what the close reports of a part answered keep and sent with no override.

Where a plan was written, each of the parent's dispatches in the close's reading whose record carries the keep-or-send
answer `keep` and no override of that decision is a fault, worded as the ledger's count check words it. No script
writes `custodians` or `custody_binds` now. The close passes over an old record that shows `custody_binds` true and
its `sender` not among its `custodians`: custody, not the parent, sent the part. Where a record does not carry the
values the check reads under the ledger's field setting, the close says so and leaves its exit as the rest of the
report gives it. A dispatch whose member and attempt match a kept record's is the fault 'a kept part was sent', and is
not reported under both. A kept record naming the plan's request, whose member and attempt are a planned entry's,
clears that entry: the part is counted under `kept` and is not listed among the entries not dispatched.

Each test writes its records through the ledger skill's own writer into a temporary ledger folder proved so before
anything runs, and closes the plan with close.py, as the parent does.

Run from the skill's folder:  python3 -m unittest discover -s tests
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / 'skill' / 'scripts'
CLOSE = SCRIPTS / 'close.py'
sys.path.insert(0, str(SCRIPTS))
import decide  # noqa: E402  The ledger skill, found as the scripts find it, wherever it sits.
LEDGER_SCRIPTS = decide.ledger_scripts(variable=None)
sys.path.insert(0, str(LEDGER_SCRIPTS))
import calls  # noqa: E402
import ledger  # noqa: E402

SESSION = '0f0f0f0f-2222-4333-8444-666666666666'
WRITTEN = '2026-01-15T00:00:00.000000Z'
FAULT_SENT_AGAINST_KEEP = 'a part answered keep was sent with no override of the answer'
FAULT_KEPT_SENT = 'a kept part was sent'
CUSTODY_FIELDS = ['sender', 'custodians', 'custody_binds']


def at(minute, second=0):
    return '2026-01-15T00:%02d:%02d.000Z' % (minute, second)


def stamped(value, when):
    return {'value': value, 'stamped_at': when}


def clean_env():
    env = dict(os.environ)
    for name in ('SUBAGENT_LEDGER_DIR', 'SUBAGENT_LEDGER_SCRIPTS'):
        env.pop(name, None)
    return env


class CloseKeep(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.ledger = self.tmp / 'ledger'
        self.ledger.mkdir()
        (self.ledger / 'config.json').write_text('{"fields": "all"}', encoding='utf-8')
        self.team = self.tmp / 'team'
        self.team.mkdir()
        for path in (self.ledger, self.team):
            # Where every write lands, proved before anything runs: inside this test's own temporary folder.
            self.assertTrue(str(path.resolve()).startswith(str(Path(tempfile.gettempdir()).resolve())))
        self.transcript = self.team / 'parent.jsonl'
        row = {'type': 'assistant', 'timestamp': at(4), 'isSidechain': False,
               'message': {'role': 'assistant', 'content': [{'type': 'text', 'text': 'Done.'}]}}
        self.transcript.write_text(json.dumps(row) + '\n', encoding='utf-8')
        for member in ('m1', 'm2'):
            (self.team / ('%s-1.md' % member)).write_text('A brief for %s.\n' % member, encoding='utf-8')

    def tearDown(self):
        shutil.rmtree(str(self.tmp), ignore_errors=True)

    # -- The plan, its dispatches and the close -----------------------------------------------------------------------

    def plan(self, members=('m1', 'm2'), request='plan-1'):
        """A divided delegation's plan file, as plan.py writes it, the parent having written it itself."""
        plan = {'plan_request': request, 'task': '2026-01-15-report', 'written_at': WRITTEN, 'pattern': ['build'],
                'members': [{'member': m, 'attempt': 1, 'part': 'Part %s.' % m, 'act_kind': 'build',
                             'persona': 'builder', 'brief': str(self.team / ('%s-1.md' % m)), 'repository': 'none',
                             'write_set': 'none'} for m in members],
                'parallel': [list(members)], 'synthesiser': 'parent',
                'hops': [{'from': m, 'to': 'parent', 'kind': 'return', 'cited': None} for m in members],
                'changes': []}
        path = self.team / 'plan.json'
        path.write_text(json.dumps(plan, indent=1), encoding='utf-8')
        return path

    def dispatch(self, call, member, answer='send', override=False, binds=False, custodians=(), sender='lead',
                 attempt=1, request='plan-1', old=True):
        """The parent's dispatch of a planned part, its triage values copied from its pending file, each stamped: an
        `old` record carries the two custody values, and a new one says its pending file carries neither."""
        when = at(1)
        fields = {'session': SESSION, 'call_id': call, 'agent_id': 'unrecorded (not yet returned)',
                  'dispatched_at': when, 'route': 'subagent', 'harness': 'claude-code', 'caller': 'parent',
                  'member': member, 'attempt': attempt, 'effort_assigned': 'medium', 'persona-name': 'builder',
                  'continues_call_id': 'unrecorded (not a resumption)', 'plan_request': stamped(request, when),
                  'harness_payload': {'transcript_path': str(self.transcript)},
                  'effort_unaided': stamped('medium', when),
                  'decision_records': stamped([
                      {'question': 'd3-figure', 'answer': 'builder',
                       'uncertainty_basis': {'adequacy': 0.9, 'line': 0.5}},
                      {'question': 'd4-effort', 'answer': 'medium'},
                      {'question': 'd8-keep', 'answer': answer, 'uncertainty_basis': {'noul': 0.3, 'line': 0.5}}]
                      if answer is not None else [{'question': 'd3-figure', 'answer': 'builder'}], when),
                  'overrides': stamped([{'decision': 'd8-keep', 'decision_answer': answer, 'send_probability': 0.3,
                                         'outcome_chosen': 'sent', 'reason': 'the part needs a fresh context',
                                         'at': when}] if override else [], when),
                  'sender': stamped(sender, when), 'custodians': stamped(list(custodians), when),
                  'custody_binds': stamped(binds, when)}
        if not old:
            for name in ('custodians', 'custody_binds'):
                fields[name] = 'unrecorded (the pending triage file carries no %s)' % name
        written = ledger.dispatch(ledger=str(self.ledger), brief='A brief for %s.' % member, **fields)
        self.assertTrue(written.ok, written)

    def kept(self, member, attempt=1, request='plan-1'):
        """A kept record for `member`, as the capture writes it from the part's pending file."""
        values = dict((name, 'unrecorded (the pending triage file carries no %s)' % name) for name in (
            'kind', 'effort_unaided', 'decision_records', 'triage_persona', 'persona_facts', 'chosen_by',
            'overrides', 'below_line', 'triage_failure', 'harness_assigned', 'sender', 'custodians',
            'custody_binds', 'kept_or_sent_by', 'task'))
        values['kept_or_sent'] = stamped('kept', at(0, 30))
        values['kept'] = stamped(True, at(0, 30))
        values['plan_request'] = stamped(request, at(0, 30))
        written = ledger.kept(ledger=str(self.ledger), session=SESSION, member=member, attempt=attempt,
                              recorded_at_call='toolu_bash_%s' % member, **values)
        self.assertTrue(written.ok, written)

    def close(self, path):
        done = subprocess.run([sys.executable, str(CLOSE), '--plan', str(path), '--transcript', str(self.transcript),
                               '--session', SESSION, '--ledger', str(self.ledger)],
                              capture_output=True, text=True, env=clean_env(), timeout=60)
        try:
            out = json.loads(done.stdout)
        except ValueError:
            self.fail('no JSON on stdout (exit %s): %s %s' % (done.returncode, done.stdout, done.stderr))
        return done.returncode, out

    def records(self):
        path = Path(ledger._session_file(str(self.ledger), SESSION))
        return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]

    @staticmethod
    def against_keep(out):
        return [f['call_id'] for f in out['faults'] if f['fault'].startswith(FAULT_SENT_AGAINST_KEEP)]

    # -- A part answered keep and sent in a divided delegation -------------------------------------------------

    def test_a_part_answered_keep_and_sent_with_no_override_in_a_divided_delegation_is_a_fault_at_the_close(self):
        path = self.plan()
        self.dispatch('toolu_m1', 'm1', answer='send')
        self.dispatch('toolu_m2', 'm2', answer='keep')
        code, out = self.close(path)
        self.assertEqual(code, 3, out)
        self.assertEqual(self.against_keep(out), ['toolu_m2'])
        self.assertEqual(out['faults'], [{'call_id': 'toolu_m2',
                                          'fault': '%s: member m2, attempt 1' % FAULT_SENT_AGAINST_KEEP}])
        self.assertEqual((out['keep_answers']['answered_keep'], out['keep_answers']['sent_against_keep']), (1, 1))
        # The count check reports the same dispatch: the fault comes from both.
        self.assertEqual(calls.keep_faults(self.records()), {FAULT_SENT_AGAINST_KEEP: 1})

    def test_control_the_same_part_with_an_override_of_the_answer_is_no_fault(self):
        path = self.plan()
        self.dispatch('toolu_m1', 'm1', answer='send')
        self.dispatch('toolu_m2', 'm2', answer='keep', override=True)
        code, out = self.close(path)
        self.assertEqual((code, out['faults']), (0, []), out)
        self.assertEqual((out['keep_answers']['answered_keep'], out['keep_answers']['sent_against_keep']), (1, 0))
        self.assertEqual(calls.keep_faults(self.records()), {})

    def test_an_old_record_custody_binds_answered_keep_whose_sender_is_not_a_custodian_is_no_fault(self):
        path = self.plan()
        self.dispatch('toolu_m1', 'm1', answer='send')
        self.dispatch('toolu_m2', 'm2', answer='keep', binds=True, custodians=['keeper'], sender='lead')
        code, out = self.close(path)
        self.assertEqual((code, out['faults']), (0, []), out)
        self.assertEqual([d['call_id'] for d in out['keep_answers']['custody_sent']], ['toolu_m2'])
        self.assertEqual(out['keep_answers']['sent_against_keep'], 0)
        self.assertEqual(calls.keep_faults(self.records()), {})

    def test_control_a_new_record_with_no_custody_values_answered_keep_with_no_override_is_the_fault(self):
        path = self.plan()
        self.dispatch('toolu_m1', 'm1', answer='send', old=False)
        self.dispatch('toolu_m2', 'm2', answer='keep', old=False)
        code, out = self.close(path)
        self.assertEqual(code, 3, out)
        self.assertEqual(self.against_keep(out), ['toolu_m2'])
        self.assertEqual((out['keep_answers']['read'], out['keep_answers']['unrecorded']), (2, []))
        self.assertEqual(calls.keep_faults(self.records()), {FAULT_SENT_AGAINST_KEEP: 1})

    def test_control_the_same_where_the_sender_is_a_custodian_is_the_fault(self):
        path = self.plan()
        self.dispatch('toolu_m2', 'm2', answer='keep', binds=True, custodians=['keeper', 'lead'], sender='lead')
        code, out = self.close(path)
        self.assertEqual(code, 3, out)
        self.assertEqual(self.against_keep(out), ['toolu_m2'])
        self.assertEqual(out['keep_answers']['custody_sent'], [])

    def test_empty_a_plan_with_no_part_answered_keep_reports_no_fault_and_a_zero_not_a_pass(self):
        path = self.plan()
        self.dispatch('toolu_m1', 'm1', answer='send')
        self.dispatch('toolu_m2', 'm2', answer='send')
        code, out = self.close(path)
        self.assertEqual((code, out['faults']), (0, []), out)
        self.assertEqual(out['keep_answers'], {'read': 2, 'answered': 2, 'answered_keep': 0, 'sent_against_keep': 0,
                                               'custody_sent': [], 'unrecorded': []})

    def test_empty_a_session_with_no_part_triaged_reports_zero_keep_or_send_answers(self):
        # answer=None: each record carries no keep-or-send decision record, as where no triage ran.
        path = self.plan()
        self.dispatch('toolu_m1', 'm1', answer=None)
        self.dispatch('toolu_m2', 'm2', answer=None)
        code, out = self.close(path)
        self.assertEqual(out['keep_answers']['read'], 2, out)
        self.assertEqual(out['keep_answers']['answered'], 0, out)

    def test_control_the_same_plan_with_both_parts_answered_send_reports_two_answers(self):
        path = self.plan()
        self.dispatch('toolu_m1', 'm1', answer='send')
        self.dispatch('toolu_m2', 'm2', answer='send')
        code, out = self.close(path)
        self.assertEqual(out['keep_answers']['answered'], 2, out)

    def test_a_failed_keep_or_send_request_is_no_answer(self):
        path = self.plan()
        self.dispatch('toolu_m1', 'm1', answer='unrecorded (the request failed: timed out)')
        self.dispatch('toolu_m2', 'm2', answer='unrecorded (the request failed: timed out)')
        code, out = self.close(path)
        self.assertEqual(out['keep_answers']['answered'], 0, out)
        self.assertEqual(out['keep_answers']['read'], 2, out)

    # -- Records that do not carry the values, and a kept part sent ---------------------------------------------------

    def test_a_part_answered_keep_whose_record_does_not_carry_the_custody_values_reads_unrecorded_and_no_exit(self):
        fields = [name for name in ledger.SELECTABLE if name not in CUSTODY_FIELDS]
        (self.ledger / 'config.json').write_text(json.dumps({'fields': fields}), encoding='utf-8')
        path = self.plan()
        self.dispatch('toolu_m1', 'm1', answer='send')
        self.dispatch('toolu_m2', 'm2', answer='keep')
        code, out = self.close(path)
        self.assertEqual((code, out['faults']), (0, []), 'the note never changes the exit: %s' % out)
        unread = out['keep_answers']['unrecorded']
        self.assertEqual([d['call_id'] for d in unread], ['toolu_m2'])
        self.assertTrue(unread[0]['why'].startswith('unrecorded ('), unread)
        for name in CUSTODY_FIELDS:
            self.assertIn(name, unread[0]['why'])
        # Both answers were read; only m2's custody values were not.
        self.assertEqual((out['keep_answers']['read'], out['keep_answers']['answered_keep']), (2, 1))

    def test_a_record_that_does_not_carry_the_decision_values_reads_unrecorded_and_no_exit(self):
        fields = [name for name in ledger.SELECTABLE if name not in ('decision_records', 'overrides')]
        (self.ledger / 'config.json').write_text(json.dumps({'fields': fields}), encoding='utf-8')
        path = self.plan(members=('m2',))
        self.dispatch('toolu_m2', 'm2', answer='keep')
        code, out = self.close(path)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.against_keep(out), [])
        self.assertEqual(out['keep_answers']['read'], 0)
        self.assertIn('decision_records', out['keep_answers']['unrecorded'][0]['why'])

    def test_a_kept_part_sent_carrying_keep_is_reported_as_a_kept_part_sent_and_not_under_both(self):
        path = self.plan()
        self.kept('m2')
        self.dispatch('toolu_m2', 'm2', answer='keep')
        code, out = self.close(path)
        self.assertEqual(code, 3, out)
        self.assertEqual([f['call_id'] for f in out['faults'] if f['fault'].startswith(FAULT_KEPT_SENT)],
                         ['toolu_m2'])
        self.assertEqual(self.against_keep(out), [])
        self.assertEqual((out['keep_answers']['answered_keep'], out['keep_answers']['sent_against_keep']), (1, 0))

    # -- A kept record and the plan's entries -------------------------------------------------------------------------

    def test_control_a_planned_part_neither_kept_nor_dispatched_is_still_listed_as_not_dispatched(self):
        path = self.plan()
        self.dispatch('toolu_m1', 'm1', answer='send')
        code, out = self.close(path)
        self.assertEqual((code, out['faults']), (0, []), out)
        self.assertEqual(out['dispatches']['planned_not_dispatched'], [{'member': 'm2', 'attempt': 1}])
        self.assertEqual(out['kept']['count'], 0)

    def test_likeness_a_kept_record_naming_another_plan_request_clears_no_entry(self):
        path = self.plan()
        self.dispatch('toolu_m1', 'm1', answer='send')
        self.kept('m2', request='plan-2')
        code, out = self.close(path)
        self.assertEqual(out['dispatches']['planned_not_dispatched'], [{'member': 'm2', 'attempt': 1}], out)

    def test_likeness_a_kept_record_under_the_plan_s_request_at_an_attempt_the_plan_does_not_list_clears_none(self):
        path = self.plan()
        self.dispatch('toolu_m1', 'm1', answer='send')
        self.kept('m2', attempt=2)
        code, out = self.close(path)
        self.assertEqual(out['dispatches']['planned_not_dispatched'], [{'member': 'm2', 'attempt': 1}], out)
        self.assertEqual(out['kept']['count'], 1)


class CloseKeptPlannedPart(unittest.TestCase):
    """A planned part the parent keeps after the plan is written: decide.py under the plan's request, an override of
    its answer to kept, keep.py and the capture at the shell call's PostToolUse, then the close."""

    def setUp(self):
        from test_decide import KEYS, StandIn, classify, script_env
        self.keys, self.jev, self.script_env = KEYS, StandIn(), script_env
        self.addCleanup(self.jev.stop)
        self.world = CloseKeep('test_control_the_same_part_with_an_override_of_the_answer_is_no_fault')
        self.world.setUp()
        self.addCleanup(self.world.tearDown)
        classify(self.world.ledger, SESSION, {'fields': 'all'})

    def run_script(self, script, arguments):
        done = subprocess.run([sys.executable, str(SCRIPTS / script)] + [str(a) for a in arguments],
                              capture_output=True, text=True, env=self.script_env(self.jev.url), timeout=120)
        try:
            out = json.loads(done.stdout)
        except ValueError:
            self.fail('no JSON on stdout (exit %s): %s %s' % (done.returncode, done.stdout, done.stderr))
        self.assertEqual(done.returncode, 0, out)
        return out

    def capture_shell_post(self):
        """The capture at the PostToolUse of the parent's shell call that ran keep.py, as its hook runs it."""
        world = self.world
        env = dict(clean_env(), HOME=str(world.tmp / 'home'), CLAUDE_CONFIG_DIR=str(world.tmp / 'config'))
        payload = {'session_id': SESSION, 'cwd': str(world.team), 'tool_name': 'Bash',
                   'hook_event_name': 'PostToolUse', 'tool_use_id': 'toolu_bash_keep_m2',
                   'tool_input': {'command': 'python3 keep.py --pending triage-m2-1.json'},
                   'tool_response': {'stdout': '', 'stderr': ''}}
        done = subprocess.run([sys.executable, str(LEDGER_SCRIPTS / 'capture_claude_code.py'), 'PostToolUse',
                               '--ledger', str(world.ledger)], input=json.dumps(payload), capture_output=True,
                              text=True, env=env, cwd=str(world.team), timeout=60)
        self.assertEqual((done.returncode, done.stdout), (0, ''), done.stderr)

    def test_a_planned_part_kept_with_keep_py_under_the_plan_s_request_clears_its_entry_and_is_counted_kept(self):
        world = self.world
        made = self.run_script('planner.py', ['--ledger', world.ledger, '--session', SESSION, '--effort', 'a=medium',
                                              '--effort', 'b=medium', '--kind', 'a=build', '--kind', 'b=build',
                                              '--history', world.team])
        request = made['plan_request']
        part = world.team / 'part-m2.md'
        part.write_text('---\ntitle: m2\n---\n\nAdd a flag to the export script. MARK-BUILD\n', encoding='utf-8')
        out = self.run_script('decide.py', ['--delegation', part, '--roster', HERE / 'fixtures' / 'roster-two.yaml',
                                            '--ledger', world.ledger, '--session', SESSION, '--member', 'm2',
                                            '--attempt', '1', '--plan-request', request, '--piece', 'b']
                              + self.keys)
        self.assertEqual(out['keep']['answer'], 'send')
        pending = Path(out['pending_file'])
        path = world.plan(request=request)
        world.dispatch('toolu_m1', 'm1', answer='send', request=request)
        # After the plan is written, the parent keeps m2: an override of the answer, then the keep, in a shell call.
        self.run_script('override.py', ['--pending', pending, '--decision', 'd8-keep', '--outcome', 'kept',
                                        '--reason', 'the parent already holds what the part needs'])
        self.run_script('keep.py', ['--pending', pending])
        self.capture_shell_post()
        self.assertFalse(pending.exists())
        kept = [r for r in world.records() if r.get('record') == 'kept']
        self.assertEqual([(r['member'], r['attempt'], r['plan_request']['value']) for r in kept],
                         [('m2', 1, request)])
        code, report = world.close(path)
        self.assertEqual((code, report['faults']), (0, []), report)
        self.assertEqual(report['dispatches']['planned_not_dispatched'], [], report['dispatches'])
        self.assertEqual((report['dispatches']['planned'], report['dispatches']['dispatched']), (2, 1))
        self.assertEqual(report['kept']['count'], 1)
        self.assertEqual([(p['member'], p['attempt'], p['plan_request']) for p in report['kept']['parts']],
                         [('m2', 1, request)])


if __name__ == '__main__':
    unittest.main()
