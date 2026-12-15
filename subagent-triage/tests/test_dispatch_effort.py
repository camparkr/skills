"""Tests for dispatch_check.py's effort rule: a call goes out at the effort its pending triage file records, or is
refused. The level is the last effort override's, else the effort decision's where that is a level. A refused call keeps
its pending triage file, so the corrected call is held to the same level and carries the triage's values.

Each test runs the ledger skill's own wrapper, with config.json's `checks.dispatch` naming this check, on a PreToolUse
payload, as a session does. Unless a test says otherwise, the member's file holds an unaided level of `medium` and an
effort decision of `high`. Overrides are written by override.py, the script the parent runs. Every ledger folder is a
temporary folder, proved so before anything runs; no setting any other session loads is touched.

The tests are numbered t01 to t25. t01 is the empty case (no effort at all) and t02 the likeness (a true level, but not
the one recorded).

Run from the skill's folder:  python3 -m unittest discover -s tests
"""

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / 'skill' / 'scripts'
SCRIPT = SCRIPTS / 'dispatch_check.py'
sys.path.insert(0, str(SCRIPTS))
import decide  # noqa: E402  The ledger skill, found as the scripts find it, wherever it sits.
LEDGER_SCRIPTS = decide.ledger_scripts(variable=None)
WRAPPER = LEDGER_SCRIPTS / 'wrapper.py'
SESSION = '0e0e0e0e-1111-4222-8333-555555555555'
STAMP = '2026-01-15T00:00:00.000Z'
LATER = '2026-01-15T00:00:01.000Z'
WRITTEN = '2026-01-15T00:00:00.000000Z'
FILE = 'triage-m1-1.json'
PLANNER_FILE = 'planner-plan-7a7a.json'
FAILED = 'unrecorded (the effort request failed: HTTP 500)'
NO_LEVEL = ('unrecorded (the assigned harness harness-a offers the assigned model model-a no level this decision '
            'defines)')
GATE = "import json, sys; sys.stdin.read(); print(json.dumps({'refuse': True, 'reason': 'held by the gate'}))\n"


def clean_env():
    env = dict(os.environ)
    for name in ('SUBAGENT_LEDGER_DIR', 'SUBAGENT_LEDGER_SCRIPTS', 'SUBAGENT_LEDGER_SESSION'):
        env.pop(name, None)
    return env


def stamped(value, at=LATER):
    return {'value': value, 'stamped_at': at}


class DispatchEffortTests(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.ledger = self.tmp / 'a ledger'  # a space, so a printed command that quotes no path fails
        self.ledger.mkdir()
        self.work = self.tmp / 'work'
        self.work.mkdir()
        for path in (self.ledger, self.work):
            # Where every write lands, proved before anything runs: inside this test's own temporary folder.
            self.assertTrue(str(path).startswith(str(Path(tempfile.gettempdir()).resolve())))
        self.configure()
        self.pending = self.ledger / '.pending' / SESSION
        self.pending.mkdir(parents=True)
        self.sent = 0

    # -- Builders -----------------------------------------------------------------------------------------------------

    def configure(self, gate=False):
        checks = {'dispatch': '%s %s' % (shlex.quote(sys.executable), shlex.quote(str(SCRIPT)))}
        if gate:
            script = self.tmp / 'gate.py'
            script.write_text(GATE, encoding='utf-8')
            checks['gate'] = '%s %s' % (shlex.quote(sys.executable), shlex.quote(str(script)))
        (self.ledger / 'config.json').write_text(json.dumps({'fields': 'all', 'checks': checks}), encoding='utf-8')

    def brief(self, member='m1', attempt=1, text='The task.'):
        path = self.work / ('%s-%s.md' % (member, attempt))
        front = '---\nmember: %s\nattempt: %s\n---\n\n' % (member, attempt) if member else ''
        path.write_text(front + text + '\n', encoding='utf-8')
        return path

    def triage_file(self, level='high', attempt=1, failure=None, text=None):
        """The pending triage file of member m1: an unaided `medium`, and an effort decision answering `level`."""
        path = self.pending / ('triage-m1-%s.json' % attempt)
        data = {'effort_unaided': stamped('medium', STAMP), 'kind': stamped('build'),
                'decision_records': stamped([{'question': 'd1-act', 'answer': 'build'},
                                             {'question': 'd4-effort', 'answer': level}])}
        if failure:
            data['triage_failure'] = stamped(failure)
        path.write_text(text if text is not None else json.dumps(data), encoding='utf-8')
        return path

    def override(self, *arguments):
        done = subprocess.run([sys.executable, str(SCRIPTS / 'override.py')] + [str(a) for a in arguments],
                              capture_output=True, text=True, env=clean_env(), timeout=60)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def overridden_file(self):
        """A file whose decision is `high`, overridden to `low` and then to `max`."""
        path = self.triage_file()
        for level in ('low', 'max'):
            self.override('--pending', path, '--decision', 'd4-effort', '--level', level, '--reason', 'a reason')

    def planner_file(self):
        """The planner's own pending file, and the brief that names its plan request."""
        (self.pending / PLANNER_FILE).write_text('{}', encoding='utf-8')
        return self.brief(member=None, text='Plan the team for plan request plan-7a7a.')

    def send(self, effort=None, brief=None, tool='Agent', agent=None, wrapper=WRAPPER):
        """One call through the wrapper: (the reason it was denied or None, its dispatch record, its returns)."""
        self.sent += 1
        call = 'toolu_effort_%d' % self.sent
        given = {'prompt': 'Read %s and do it.' % (brief or self.brief()), 'description': 'a member'}
        if tool == 'SendMessage':
            given = {'to': 'a-running-member', 'message': 'Carry on.'}
        if effort is not None:
            given['effort'] = effort
        payload = {'session_id': SESSION, 'hook_event_name': 'PreToolUse', 'tool_name': tool, 'tool_use_id': call,
                   'cwd': str(self.work), 'tool_input': given}
        if agent:
            payload['agent_id'] = agent
        done = subprocess.run([sys.executable, str(wrapper), 'PreToolUse', '--ledger', str(self.ledger)],
                              input=json.dumps(payload), capture_output=True, text=True, env=clean_env(), timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        denied = None
        if done.stdout.strip():
            said = json.loads(done.stdout)['hookSpecificOutput']
            self.assertEqual(said['permissionDecision'], 'deny')
            denied = said['permissionDecisionReason']
        rows = [json.loads(line) for line in (self.ledger / ('%s.jsonl' % SESSION)).read_text(
            encoding='utf-8').splitlines() if line.strip()]
        rows = [row for row in rows if row.get('call_id') == call]
        dispatch, = [row for row in rows if row.get('record') == 'dispatch']
        return denied, dispatch, [row for row in rows if row.get('record') == 'return']

    def left(self):
        """The triage and planner's files left in the session's pending folder."""
        return sorted(p.name for p in self.pending.glob('*.json') if p.name.startswith(('triage-', 'planner-')))

    # -- What each outcome means --------------------------------------------------------------------------------------

    def assert_refused(self, found, passed, recorded, name=FILE, left=(FILE,)):
        """Denied, with one dispatch record and one `failed` return of class refused_by_check, and the file left. The
        reason gives the value passed, the level recorded and what to do."""
        denied, dispatch, returns = found
        self.assertIsNotNone(denied, 'the call went out, passing %s where %s is recorded' % (passed, recorded))
        for words in ('the call passes %s' % passed, '%s records the effort %s' % (name, recorded),
                      'send the call again with effort %s' % recorded):
            self.assertIn(words, denied)
        returned, = returns
        self.assertEqual(returned['outcome'], 'failed')
        self.assertEqual(returned['outcome_reason']['class'], 'refused_by_check')
        self.assertIn('send the call again with effort %s' % recorded, returned['outcome_reason']['text'])
        self.assertIs(dispatch['harness_payload']['wrapper']['refused'], True)
        self.assertEqual(self.left(), list(left))
        return denied

    def assert_through(self, found, left=()):
        """Nothing denied, no return, and the call's own triage or planner's file gone. Returns the dispatch record
        and the check's reason."""
        denied, dispatch, returns = found
        self.assertIsNone(denied)
        self.assertEqual(returns, [])
        note = dispatch['harness_payload']['wrapper']
        self.assertEqual((note['refused'], note['result']), (False, 'checked'))
        self.assertEqual(self.left(), list(left))
        return dispatch, note['reason']

    def assert_triage_values(self, dispatch, data):
        """The dispatch went out at `high`, with the pending file's values on its record."""
        self.assertEqual(dispatch['effort_assigned'], 'high')
        self.assertEqual(dispatch['effort_unaided'], data['effort_unaided'])
        self.assertEqual(dispatch['decision_records'], data['decision_records'])

    def report(self):
        """team_report.py on a plan listing m1 alone: (exit code, its output)."""
        plan = {'plan_request': 'plan-1', 'task': '2026-01-15-report', 'written_at': WRITTEN, 'pattern': ['build'],
                'members': [{'member': 'm1', 'attempt': 1, 'part': 'Part m1.', 'act_kind': 'build',
                             'persona': 'builder', 'brief': str(self.work / 'm1-1.md'), 'repository': 'none',
                             'write_set': 'none'}],
                'parallel': [['m1']], 'synthesiser': 'parent',
                'hops': [{'from': 'm1', 'to': 'parent', 'kind': 'return', 'cited': None}], 'changes': []}
        path = self.tmp / 'plan.json'
        path.write_text(json.dumps(plan), encoding='utf-8')
        done = subprocess.run([sys.executable, str(SCRIPTS / 'team_report.py'), '--plan', str(path), '--session',
                               SESSION, '--ledger', str(self.ledger)], capture_output=True, text=True,
                              env=clean_env(), timeout=60)
        self.assertIn(done.returncode, (0, 3), done.stdout + done.stderr)
        return done.returncode, json.loads(done.stdout)

    def assert_report_names_the_unaided_level(self):
        code, out = self.report()
        self.assertEqual(code, 3, out['faults'])
        fault, = out['faults']
        self.assertIn('the unaided level medium is the one to pass', fault['fault'])

    # -- The file records a level -------------------------------------------------------------------------------------

    def test_t01_empty_no_effort_passed_is_refused_with_both_values_and_the_override_command(self):
        path = self.triage_file()
        denied = self.assert_refused(self.send(), 'no effort', 'high')
        self.assertIn('override.py --pending %s --decision d4-effort --level "<level>" --reason "<why>"'
                      % shlex.quote(str(path)), denied)

    def test_t02_likeness_another_level_passed_is_refused_the_command_carrying_that_level(self):
        path = self.triage_file()
        denied = self.assert_refused(self.send('low'), 'the effort low', 'high')
        self.assertIn('override.py --pending %s --decision d4-effort --level low --reason "<why>"'
                      % shlex.quote(str(path)), denied)

    def test_t03_the_recorded_level_goes_through(self):
        self.triage_file()
        dispatch, reason = self.assert_through(self.send('high'))
        self.assertEqual(dispatch['effort_assigned'], 'high')
        self.assertIn('%s exists' % FILE, reason)

    # -- An effort override is recorded -------------------------------------------------------------------------------

    def test_t04_after_two_overrides_the_decision_s_own_level_is_refused(self):
        self.overridden_file()
        self.assert_refused(self.send('high'), 'the effort high', 'max')

    def test_t05_after_two_overrides_the_first_one_s_level_is_refused(self):
        self.overridden_file()
        self.assert_refused(self.send('low'), 'the effort low', 'max')

    def test_t06_after_two_overrides_the_last_one_s_level_goes_through(self):
        self.overridden_file()
        self.assert_through(self.send('max'))

    # -- The planner, and a dispatch with no persona ------------------------------------------------------------------

    def test_t07_the_planner_s_own_dispatch_is_held_to_no_effort(self):
        brief = self.planner_file()
        dispatch, _ = self.assert_through(self.send(brief=brief))
        self.assertIn('plan request plan-7a7a', dispatch['member'])

    def test_t08_no_persona_and_no_triage_is_held_to_no_effort(self):
        self.override('--decision', 'no-persona', '--ledger', self.ledger, '--session', SESSION, '--member', 'm1',
                      '--reason', 'a read-only search')
        self.assertEqual(self.left(), [FILE])
        _, reason = self.assert_through(self.send())
        self.assertIn('a read-only search', reason)

    def no_persona_after_the_triage(self):
        self.override('--decision', 'no-persona', '--pending', self.triage_file(), '--reason', 'a read-only search')

    def test_t09_no_persona_after_a_triage_is_held_to_the_level_the_triage_decided(self):
        self.no_persona_after_the_triage()
        self.assert_refused(self.send(), 'no effort', 'high')

    def test_t10_no_persona_after_a_triage_goes_through_at_the_level_decided(self):
        self.no_persona_after_the_triage()
        _, reason = self.assert_through(self.send('high'))
        self.assertIn('no persona', reason)
        self.assertIn('a read-only search', reason)

    # -- A decision failed, or offered no level -----------------------------------------------------------------------

    def test_t11_a_failed_effort_decision_lets_the_call_through_naming_the_unaided_level(self):
        self.triage_file(level=FAILED, failure='effort decision: HTTP 500')
        dispatch, reason = self.assert_through(self.send())
        self.assertEqual(dispatch['triage_failure']['value'], 'effort decision: HTTP 500')
        self.assertIn('unaided level, medium, is the one to pass', reason)
        self.assert_report_names_the_unaided_level()

    def test_t12_a_model_offered_no_level_lets_the_call_through_naming_the_unaided_level(self):
        self.triage_file(level=NO_LEVEL)
        _, reason = self.assert_through(self.send())
        self.assertIn('unaided level, medium, is the one to pass', reason)
        self.assert_report_names_the_unaided_level()

    def test_t13_another_decision_s_failure_does_not_lift_the_effort_decided(self):
        self.triage_file(failure='persona decision: HTTP 500')
        self.assert_refused(self.send(), 'no effort', 'high')

    def test_t14_another_decision_s_failure_lets_the_call_through_at_the_effort_decided(self):
        self.triage_file(failure='persona decision: HTTP 500')
        dispatch, reason = self.assert_through(self.send('high'))
        self.assertEqual(dispatch['triage_failure']['value'], 'persona decision: HTTP 500')
        self.assertIn('persona decision: HTTP 500', reason)

    # -- What the check cannot read, or the caller cannot set ---------------------------------------------------------

    def test_t15_a_file_that_cannot_be_read_refuses_nothing(self):
        for case, text in (('not JSON', '{not json'), ('JSON, but no object', '["a list"]')):
            with self.subTest(case=case):
                self.triage_file(text=text)
                self.assert_through(self.send())

    def test_t16_a_tool_that_takes_no_effort_is_let_through_and_the_reason_says_so(self):
        scripts = self.tmp / 'ledger-scripts'
        shutil.copytree(str(LEDGER_SCRIPTS), str(scripts), ignore=shutil.ignore_patterns('__pycache__'))
        tools = json.loads((scripts / 'subagent-tools.json').read_text(encoding='utf-8'))
        del tools['harnesses']['claude-code']['effort_keys']
        (scripts / 'subagent-tools.json').write_text(json.dumps(tools), encoding='utf-8')
        self.triage_file()
        dispatch, reason = self.assert_through(self.send(wrapper=scripts / 'wrapper.py'))
        self.assertIn('lets the caller set no effort for this call', dispatch['effort_assigned'])
        self.assertIn('lets the caller set no effort for this call', reason)

    # -- A resumption, a re-dispatch, a member's own dispatch and the other dispatch tool -----------------------------

    def test_t17_a_message_to_a_member_never_meets_the_check(self):
        path = self.triage_file()
        before = path.read_bytes()
        denied, dispatch, _ = self.send(tool='SendMessage')
        self.assertIsNone(denied)
        self.assertNotIn('wrapper', dispatch['harness_payload'])
        self.assertEqual(path.read_bytes(), before)

    def two_attempts(self):
        self.triage_file(level='low', attempt=1)
        self.triage_file(level='high', attempt=2)
        return self.brief(attempt=2)

    def test_t18_a_re_dispatch_is_held_to_its_own_attempt_s_level(self):
        brief = self.two_attempts()
        self.assert_refused(self.send('low', brief=brief), 'the effort low', 'high', name='triage-m1-2.json',
                            left=(FILE, 'triage-m1-2.json'))

    def test_t19_a_re_dispatch_at_its_own_attempt_s_level_goes_through(self):
        brief = self.two_attempts()
        self.assert_through(self.send('high', brief=brief), left=(FILE,))

    def test_t20_a_member_s_own_dispatch_is_not_checked(self):
        self.triage_file()
        dispatch, reason = self.assert_through(self.send(agent='agent-member-1'))
        self.assertEqual(dispatch['caller'], 'agent-member-1')
        self.assertIn('a member\'s own dispatch', reason)

    def test_t21_the_task_tool_is_held_as_the_agent_tool_is(self):
        self.triage_file()
        self.assert_refused(self.send(tool='Task'), 'no effort', 'high')

    # -- A refused call, sent again -----------------------------------------------------------------------------------

    def test_t22_a_call_refused_for_its_effort_and_sent_again_carries_its_triage_values(self):
        data = json.loads(self.triage_file().read_text(encoding='utf-8'))
        self.assert_refused(self.send(), 'no effort', 'high')
        dispatch, _ = self.assert_through(self.send('high'))
        self.assert_triage_values(dispatch, data)

    def test_t23_a_call_the_gate_refused_and_sent_again_carries_its_triage_values(self):
        path = self.triage_file()
        data = json.loads(path.read_text(encoding='utf-8'))
        self.configure(gate=True)
        denied, _, returns = self.send('high')
        self.assertEqual(denied, 'held by the gate')
        self.assertEqual([r['outcome_reason']['class'] for r in returns], ['refused_by_check'])
        self.assertEqual(self.left(), [FILE], 'a gate refusal keeps the triage file')
        self.configure()
        dispatch, _ = self.assert_through(self.send('high'))
        self.assert_triage_values(dispatch, data)

    def test_t24_the_close_lists_a_refused_call_under_refused_and_reports_no_fault(self):
        self.triage_file()
        self.assert_refused(self.send(), 'no effort', 'high')
        code, out = self.report()
        self.assertEqual((code, out['faults']), (0, []))
        self.assertEqual(len(out['dispatches']['refused']), 1)
        self.assertEqual(out['dispatches']['dispatched'], 0)
        self.assertEqual(out['pending_never_dispatched'], [FILE])
        self.assert_through(self.send('high'))
        code, out = self.report()
        self.assertEqual((code, out['faults']), (0, []))
        self.assertEqual(len(out['dispatches']['refused']), 1)
        self.assertEqual(out['dispatches']['dispatched'], 1)
        self.assertEqual(out['pending_never_dispatched'], [])

    def test_t25_the_printed_command_run_with_its_reason_filled_lets_the_other_level_through(self):
        self.triage_file()
        denied = self.assert_refused(self.send('low'), 'the effort low', 'high')
        command = denied[denied.index('python3 '):]
        self.assertEqual(command.count('"<why>"'), 1)
        done = subprocess.run(command.replace('"<why>"', '"the part is one line"'), shell=True, capture_output=True,
                              text=True, env=clean_env(), timeout=60)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        dispatch, _ = self.assert_through(self.send('low'))
        self.assertEqual(dispatch['effort_assigned'], 'low')
        entry, = dispatch['overrides']['value']
        self.assertEqual((entry['decision_level'], entry['level_passed'], entry['reason']),
                         ('high', 'low', 'the part is one line'))


if __name__ == '__main__':
    unittest.main()
