"""Tests for the planner's own plan as a hop, and for what the close reports of kept parts.

Where the planner runs, the plan lists his hop, from the plan request to the parent, of kind `plan`. The close marks
it cited where the first dispatch after his return whose record names any plan request names his, or where the
parent's first output after his return names his plan file or one of his briefs by path; a dispatch naming no plan
request is passed over. planner.py takes each piece's kind beside its unaided effort, and where the last closed plan
of the pattern those kinds make marked his hop not cited, and no restore with a reason is given, it writes no
planner's pending file, marks the effort file and says so; the parent then writes the plan itself. The close reads the
effort file: it reports the plan's pattern beside the kinds named, a fault where he ran against such a plan with no
restore, and, given a plan request with no plan, each dispatch naming it as a fault. It reports too a dispatch whose
member and attempt match a kept record's, and the kept parts in the plan's window, apart from its members.

Each test writes its records through the ledger skill's own writer into a temporary ledger folder proved so before
anything runs, and a parent transcript of assistant rows in Claude Code's form.

Run from the skill's folder:  python3 -m unittest discover -s tests
"""

import datetime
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
PLAN = SCRIPTS / 'plan.py'
PLANNER = SCRIPTS / 'planner.py'
sys.path.insert(0, str(SCRIPTS))
import decide  # noqa: E402  The ledger skill, found as the scripts find it, wherever it sits.
LEDGER_SCRIPTS = decide.ledger_scripts(variable=None)
sys.path.insert(0, str(LEDGER_SCRIPTS))
import calls  # noqa: E402
import ledger  # noqa: E402

SESSION = '0e0e0e0e-1111-4222-8333-555555555555'
WRITTEN = '2026-01-15T00:00:00.000000Z'
BEFORE = '2026-01-14T23:58:00.000Z'
CLOSED_EARLIER = '2026-01-10T00:00:00.000000Z'
FAULT_KEPT_SENT = 'a kept part was sent'


def at(minute, second=0):
    return '2026-01-15T00:%02d:%02d.000Z' % (minute, second)


def stamped(value, when):
    return {'value': value, 'stamped_at': when}


def planner_member(request):
    return "unrecorded (the planner's own dispatch, plan request %s: its brief carries no member)" % request


def later(stamp, seconds):
    moment = ledger.parse_time(stamp) + datetime.timedelta(seconds=seconds)
    return moment.strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'


def clean_env():
    env = dict(os.environ)
    for name in ('SUBAGENT_LEDGER_DIR', 'SUBAGENT_LEDGER_SCRIPTS', 'CLAUDE_CODE_SESSION_ID'):
        env.pop(name, None)
    return env


class PlannerHop(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.ledger = self.tmp / 'ledger'
        self.ledger.mkdir()
        (self.ledger / 'config.json').write_text('{"fields": "all"}', encoding='utf-8')
        self.team = self.tmp / 'team'
        self.team.mkdir()
        self.history = self.tmp / 'plans'
        self.history.mkdir()
        for path in (self.ledger, self.team, self.history):
            # Where every write lands, proved before anything runs: inside this test's own temporary folder.
            self.assertTrue(str(path.resolve()).startswith(str(Path(tempfile.gettempdir()).resolve())))
        self.transcript = self.team / 'parent.jsonl'
        self.rows = []
        for member in ('m1', 'm2', 'm3'):
            (self.team / ('%s-1.md' % member)).write_text('A brief for %s.\n' % member, encoding='utf-8')

    def tearDown(self):
        shutil.rmtree(str(self.tmp), ignore_errors=True)

    # -- Running the scripts ------------------------------------------------------------------------------------------

    def run_script(self, script, *arguments, env=None):
        done = subprocess.run([sys.executable, str(script)] + [str(a) for a in arguments], capture_output=True,
                              text=True, env=dict(clean_env(), **(env or {})), timeout=60)
        try:
            out = json.loads(done.stdout)
        except ValueError:
            self.fail('no JSON on stdout (exit %s): %s %s' % (done.returncode, done.stdout, done.stderr))
        return done.returncode, out

    def planner(self, *pieces, restore=None, history=None):
        """planner.py for `pieces`, each (piece, level, kind)."""
        arguments = ['--ledger', self.ledger, '--session', SESSION, '--history', history or self.history]
        for piece, level, kind in pieces:
            arguments += ['--effort', '%s=%s' % (piece, level), '--kind', '%s=%s' % (piece, kind)]
        if restore is not None:
            arguments += ['--restore', restore]
        return self.run_script(PLANNER, *arguments)

    def write_plan(self, members, request=None, out=None, session=None, env=None):
        """plan.py for `members`, each (member, kind)."""
        proposal = {'task': '2026-01-15-report', 'synthesiser': 'parent', 'parallel': [[m for m, _ in members]],
                    'members': [{'member': m, 'part': 'Part %s.' % m, 'act_kind': k, 'persona': 'builder',
                                 'brief': str(self.team / ('%s-1.md' % m)), 'repository': 'none',
                                 'write_set': 'none'} for m, k in members]}
        path = self.tmp / ('proposal-%d.json' % len(list(self.tmp.glob('proposal-*.json'))))
        path.write_text(json.dumps(proposal), encoding='utf-8')
        out = out or self.history / (request or 'no-request') / 'plan.json'
        arguments = ['--proposal', path, '--out', out, '--ledger', self.ledger, '--history', self.history]
        if request:
            arguments += ['--plan-request', request]
        if session:
            arguments += ['--session', session]
        code, result = self.run_script(PLAN, *arguments, env=env)
        return code, result, Path(out)

    def close(self, *arguments):
        return self.run_script(CLOSE, *(list(arguments) + ['--session', SESSION, '--ledger', self.ledger]))

    # -- Plans, records and the transcript ----------------------------------------------------------------------------

    def closed(self, name, pattern, planner_cited, request='plan-old', closed_at=CLOSED_EARLIER):
        """A plan closed before the new one, in the history folder, with the planner's hop marked `planner_cited`,
        or no planner's hop where it is None."""
        hops = [{'from': 'a', 'to': 'parent', 'kind': 'return', 'cited': True}]
        if planner_cited is not None:
            hops.insert(0, {'from': request, 'to': 'parent', 'kind': 'plan', 'cited': planner_cited})
        plan = {'plan_request': request, 'task': 'earlier', 'written_at': '2026-01-09T00:00:00.000000Z',
                'pattern': pattern, 'members': [
                    {'member': 'a', 'attempt': 1, 'part': 'Part a.', 'act_kind': pattern[0], 'persona': 'builder',
                     'brief': str(self.team / 'a-1.md'), 'repository': 'none', 'write_set': 'none'}],
                'parallel': [['a']], 'synthesiser': 'parent', 'hops': hops, 'changes': [],
                'closed_at': closed_at}
        path = self.history / name / 'plan.json'
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(plan, indent=1), encoding='utf-8')
        return path

    def plan(self, members, request='plan-1', planner=True, folder=None):
        """A plan file as plan.py writes it, with the planner's hop first where `planner`."""
        entries = [{'member': m, 'attempt': 1, 'part': 'Part %s.' % m, 'act_kind': k, 'persona': 'builder',
                    'brief': str(self.team / ('%s-1.md' % m)), 'repository': 'none', 'write_set': 'none'}
                   for m, k in members]
        hops = [{'from': m, 'to': 'parent', 'kind': 'return', 'cited': None} for m, _ in members]
        if planner:
            hops.insert(0, {'from': request, 'to': 'parent', 'kind': 'plan', 'cited': None})
        plan = {'plan_request': request, 'task': '2026-01-15-report', 'written_at': WRITTEN,
                'pattern': sorted(set(k for _, k in members)), 'members': entries,
                'parallel': [[m for m, _ in members]], 'synthesiser': 'parent', 'hops': hops, 'changes': []}
        path = (folder or self.team) / 'plan.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(plan, indent=1), encoding='utf-8')
        return path

    def dispatch(self, call, member, attempt=1, when=None, request=None, chosen_by=None, persona='builder',
                 triaged=True):
        fields = {'session': SESSION, 'call_id': call, 'agent_id': 'unrecorded (not yet returned)',
                  'dispatched_at': when or at(1), 'route': 'subagent', 'harness': 'claude-code', 'caller': 'parent',
                  'member': member, 'attempt': attempt, 'effort_assigned': 'medium',
                  'continues_call_id': 'unrecorded (not a resumption)',
                  'harness_payload': {'transcript_path': str(self.transcript)}}
        fields['persona-name'] = persona
        triaged_at = fields['dispatched_at']  # each value stamped as the triage stamps it, before the dispatch
        if triaged:
            fields['effort_unaided'] = stamped('medium', triaged_at)
            fields['decision_records'] = stamped([
                {'question': 'd3-figure', 'answer': persona, 'uncertainty_basis': {'adequacy': 0.9, 'line': 0.5}},
                {'question': 'd4-effort', 'answer': 'medium'}], triaged_at)
        if request is not None:
            fields['plan_request'] = stamped(request, triaged_at)
        if chosen_by is not None:
            fields['chosen_by'] = stamped(chosen_by, triaged_at)
        written = ledger.dispatch(ledger=str(self.ledger), brief='A brief for %s.' % member, **fields)
        self.assertTrue(written.ok, written)

    def planner_ran(self, request, returned=at(0, 30)):
        member = planner_member(request)
        self.dispatch('toolu_planner', member, attempt=member, when=BEFORE, triaged=False)
        if returned:
            self.returned('toolu_planner', 'The plan is written.\n\n## Output\nnone\n', returned)

    def returned(self, call, answer, when):
        written = ledger.ret(call, ledger=str(self.ledger), answer=answer, session=SESSION, agent_id='agent-x',
                             returned_at=when, outcome='served', outcome_reason='none (served)', route='subagent',
                             caller='parent')
        self.assertTrue(written.ok, written)

    def kept(self, member, attempt=1, request='unrecorded (no plan request)', when=at(2)):
        values = dict((name, 'unrecorded (the pending triage file carries no %s)' % name) for name in (
            'kind', 'effort_unaided', 'decision_records', 'triage_persona', 'persona_facts', 'chosen_by',
            'overrides', 'below_line', 'triage_failure', 'harness_assigned', 'sender', 'custodians',
            'custody_binds', 'kept_or_sent_by', 'task'))
        values['kept_or_sent'] = stamped('kept', when)
        values['kept'] = stamped(True, when)
        values['plan_request'] = stamped(request, when) if not request.startswith('unrecorded (') else request
        written = ledger.kept(ledger=str(self.ledger), session=SESSION, member=member, attempt=attempt,
                              recorded_at_call='toolu_bash_%s' % member, **values)
        self.assertTrue(written.ok, written)

    def say(self, when, text=None, tool=None, given=None):
        block = {'type': 'text', 'text': text} if tool is None else {'type': 'tool_use', 'id': 'toolu_%d' % len(
            self.rows), 'name': tool, 'input': given or {}}
        self.rows.append({'type': 'assistant', 'timestamp': when, 'isSidechain': False,
                          'message': {'role': 'assistant', 'content': [block]}})
        self.transcript.write_text('\n'.join(json.dumps(row) for row in self.rows) + '\n', encoding='utf-8')

    def his_hop(self, out, request='plan-1'):
        found = [hop for hop in out['hops'] if hop['kind'] == 'plan']
        self.assertEqual([hop['from'] for hop in found], [request], out['hops'])
        return found[0]

    def records(self):
        path = Path(ledger._session_file(str(self.ledger), SESSION))
        return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]

    # -- The plan lists his hop ---------------------------------------------------------------------------------------

    def test_a_plan_written_under_the_planner_s_request_lists_his_hop_to_the_parent(self):
        code, made = self.planner(('a', 'medium', 'build'), ('b', 'low', 'verdict-or-review'))
        self.assertEqual(code, 0, made)
        code, out, path = self.write_plan([('m1', 'build'), ('m2', 'verdict-or-review')], made['plan_request'])
        self.assertEqual(code, 0, out)
        plan = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(plan['hops'][0], {'from': made['plan_request'], 'to': 'parent', 'kind': 'plan',
                                           'cited': None})
        self.assertEqual([hop['kind'] for hop in plan['hops']], ['plan', 'return', 'return'])

    def test_empty_a_delegation_with_no_planner_has_no_planner_s_hop_and_the_close_marks_none(self):
        code, out, path = self.write_plan([('m1', 'build')])
        self.assertEqual(code, 0, out)
        plan = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual([hop['kind'] for hop in plan['hops']], ['return'])
        self.assertIsNone(out['planner_hop'])
        self.dispatch('toolu_one', 'solo', when=later(plan['written_at'], 5), chosen_by='the planning skill')
        self.say(later(plan['written_at'], 9), 'Done.')
        code, closed = self.close('--plan', path, '--transcript', self.transcript)
        self.assertEqual([hop['kind'] for hop in closed['hops']], ['return'])
        self.assertIs(closed['planner_lock']['ran'], False)
        self.assertNotIn('planner', ' '.join(fault['fault'] for fault in closed['faults']))

    def test_a_plan_whose_effort_file_marks_the_planner_left_out_has_no_planner_s_hop_and_says_why(self):
        old = self.closed('old', ['build'], planner_cited=False)
        code, made = self.planner(('a', 'medium', 'build'))
        self.assertEqual(code, 0, made)
        code, out, path = self.write_plan([('m1', 'build')], made['plan_request'])
        self.assertEqual(code, 0, out)
        plan = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual([hop['kind'] for hop in plan['hops']], ['return'])
        self.assertEqual(plan['plan_request'], made['plan_request'])
        left = [c for c in plan['changes'] if c['part'] == made['plan_request']]
        self.assertEqual([c['chosen'] for c in left], ['left out'])
        self.assertIn(str(old), left[0]['reason'])

    def test_likeness_a_plan_request_no_effort_file_names_in_the_ledger_is_refused(self):
        code, out, path = self.write_plan([('m1', 'build')], 'plan-000000000000')
        self.assertEqual(code, 1, out)
        self.assertIn('plan-000000000000', out['error'])
        self.assertFalse(path.exists())

    # -- The lock: planner.py ------------------------------------------------------------------------------------------

    def test_the_planner_names_each_piece_s_kind_beside_its_unaided_effort(self):
        code, made = self.planner(('a', 'medium', 'build'), ('b', 'low', 'verdict-or-review'))
        self.assertEqual(code, 0, made)
        data = json.loads(Path(made['effort_file']).read_text(encoding='utf-8'))
        self.assertEqual(data['kinds'], {'a': 'build', 'b': 'verdict-or-review'})
        self.assertEqual(dict((k, v['value']) for k, v in data['pieces'].items()), {'a': 'medium', 'b': 'low'})
        self.assertTrue(Path(made['pending_file']).is_file())
        self.assertNotIn('left_out', data)

    def test_likeness_the_planner_refuses_a_piece_with_no_kind_an_unknown_kind_or_a_kind_for_no_piece(self):
        base = ['--ledger', self.ledger, '--session', SESSION, '--history', self.history]
        for given in (['--effort', 'a=low'], ['--effort', 'a=low', '--kind', 'a=painting'],
                      ['--effort', 'a=low', '--kind', 'a=build', '--kind', 'b=build'],
                      ['--effort', 'a=low', '--kind', 'a=build', '--kind', 'a=inquiry'],
                      ['--effort', 'a=low', '--kind', 'a']):
            with self.subTest(given=given):
                code, out = self.run_script(PLANNER, *(base + given))
                self.assertEqual(code, 1, out)
                self.assertIn('kind', out['error'])
                pending = self.ledger / '.pending'
                self.assertEqual(list(pending.rglob('*')) if pending.exists() else [], [])

    def test_a_pattern_whose_last_closed_plan_marked_his_hop_not_cited_writes_no_planner_s_pending_file(self):
        self.closed('older', ['build', 'verdict-or-review'], planner_cited=True, request='plan-older',
                    closed_at='2026-01-08T00:00:00.000000Z')
        old = self.closed('old', ['build', 'verdict-or-review'], planner_cited=False)
        code, made = self.planner(('a', 'medium', 'build'), ('b', 'low', 'verdict-or-review'))
        self.assertEqual(code, 0, made)
        self.assertIsNone(made['pending_file'])
        folder = self.ledger / '.pending' / SESSION
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ['unaided-%s.effort' % made['plan_request']])
        data = json.loads(Path(made['effort_file']).read_text(encoding='utf-8'))
        self.assertEqual((data['left_out']['plan_file'], data['left_out']['plan_request']), (str(old), 'plan-old'))
        self.assertIn('left out', made['planner'])
        self.assertIn(made['plan_request'], made['planner'])

    def test_likeness_a_pattern_whose_last_closed_plan_cited_his_hop_or_had_none_runs_him(self):
        for cited in (True, None):
            with self.subTest(cited=cited):
                shutil.rmtree(str(self.history))
                self.history.mkdir()
                self.closed('old', ['build'], planner_cited=cited)
                code, made = self.planner(('a', 'medium', 'build'))
                self.assertEqual(code, 0, made)
                self.assertTrue(Path(made['pending_file']).is_file())
                self.assertNotIn('left_out', json.loads(Path(made['effort_file']).read_text(encoding='utf-8')))

    def test_a_restore_with_its_reason_runs_him_and_the_plan_carries_it(self):
        old = self.closed('old', ['build'], planner_cited=False)
        code, made = self.planner(('a', 'medium', 'build'), restore='the pieces are new to this repository')
        self.assertEqual(code, 0, made)
        self.assertTrue(Path(made['pending_file']).is_file())
        data = json.loads(Path(made['effort_file']).read_text(encoding='utf-8'))
        self.assertNotIn('left_out', data)
        self.assertEqual((data['restore']['reason'], data['restore']['plan_file']),
                         ('the pieces are new to this repository', str(old)))
        code, out, path = self.write_plan([('m1', 'build')], made['plan_request'])
        self.assertEqual(code, 0, out)
        plan = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(plan['hops'][0]['kind'], 'plan')
        restored = [c for c in plan['changes'] if c['part'] == made['plan_request']]
        self.assertEqual([(c['chosen'], c['reason']) for c in restored],
                         [('restored', 'the pieces are new to this repository')])

    def test_likeness_a_restore_with_no_reason_or_where_nothing_left_him_out_is_refused(self):
        code, out = self.planner(('a', 'medium', 'build'), restore='the pieces are new')
        self.assertEqual(code, 1, out)
        self.closed('old', ['build'], planner_cited=False)
        code, out = self.planner(('a', 'medium', 'build'), restore='  ')
        self.assertEqual(code, 1, out)
        pending = self.ledger / '.pending'
        self.assertEqual(list(pending.rglob('*')) if pending.exists() else [], [])

    # -- The close marks his hop --------------------------------------------------------------------------------------

    def test_a_plan_whose_briefs_the_parent_dispatches_cites_his_hop(self):
        path = self.plan([('m1', 'build'), ('m2', 'build')])
        self.planner_ran('plan-1')
        self.say(at(0, 40), 'The plan looks right; sending the team.')
        self.dispatch('toolu_m1', 'm1', when=at(1), request='plan-1')
        self.dispatch('toolu_m2', 'm2', when=at(1, 5), request='plan-1')
        code, out = self.close('--plan', path, '--transcript', self.transcript)
        hop = self.his_hop(out)
        self.assertIs(hop['cited'], True, hop)
        self.assertIn('toolu_m1', hop['citation'])
        self.assertIs(json.loads(path.read_text(encoding='utf-8'))['hops'][0]['cited'], True)

    def test_a_plan_whose_every_persona_the_parent_overrides_with_new_briefs_cites_his_hop(self):
        path = self.plan([('m1', 'build'), ('m2', 'build')])
        self.planner_ran('plan-1')
        for member in ('m1', 'm2'):
            (self.team / ('override-%s-1.md' % member)).write_text('A new brief.\n', encoding='utf-8')
        self.say(at(0, 40), tool='Agent', given={'prompt': 'Read %s and do it.' % (self.team / 'override-m1-1.md')})
        self.dispatch('toolu_m1', 'm1', when=at(0, 40), request='plan-1', persona='reviewer')
        self.dispatch('toolu_m2', 'm2', when=at(1), request='plan-1', persona='reviewer')
        code, out = self.close('--plan', path, '--transcript', self.transcript)
        self.assertIs(self.his_hop(out)['cited'], True, out['hops'])

    def test_a_dispatch_naming_no_plan_request_after_his_return_is_passed_over(self):
        path = self.plan([('m1', 'build')])
        self.planner_ran('plan-1')
        self.say(at(0, 40), tool='Agent', given={'prompt': 'Check the work against its brief.'})
        self.dispatch('toolu_check', 'check-1', when=at(0, 40), chosen_by='the planning skill', triaged=True)
        self.dispatch('toolu_m1', 'm1', when=at(1), request='plan-1')
        code, out = self.close('--plan', path, '--transcript', self.transcript)
        hop = self.his_hop(out)
        self.assertIs(hop['cited'], True, hop)
        self.assertIn('toolu_m1', hop['citation'])

    def test_likeness_a_plan_replaced_before_any_dispatch_leaves_his_hop_not_cited(self):
        path = self.plan([('m1', 'build')])
        self.planner_ran('plan-1')
        self.say(at(0, 40), 'I will divide this another way.')
        self.dispatch('toolu_n1', 'n1', when=at(1), request='plan-2', chosen_by='the planning skill')
        self.dispatch('toolu_m1', 'm1', when=at(2), request='plan-1')
        code, out = self.close('--plan', path, '--transcript', self.transcript)
        hop = self.his_hop(out)
        self.assertIs(hop['cited'], False, hop)
        self.assertIn('plan-2', hop['reason'])
        self.assertIs(json.loads(path.read_text(encoding='utf-8'))['hops'][0]['cited'], False)

    def test_a_first_output_naming_nothing_and_a_first_dispatch_naming_his_request_cites_his_hop(self):
        path = self.plan([('m1', 'build')])
        self.planner_ran('plan-1')
        self.say(at(0, 40), tool='Write', given={'file_path': str(self.tmp / 'notes.md'), 'content': 'Notes.'})
        self.dispatch('toolu_m1', 'm1', when=at(1), request='plan-1')
        code, out = self.close('--plan', path, '--transcript', self.transcript)
        hop = self.his_hop(out)
        self.assertIs(hop['cited'], True, hop)
        self.assertEqual(hop['output']['tool'], 'Write')

    def test_the_parent_s_first_output_naming_his_plan_file_or_a_brief_cites_his_hop(self):
        for named in ('plan', 'brief'):
            with self.subTest(named=named):
                self.rows = []
                shutil.rmtree(str(self.ledger))
                self.ledger.mkdir()
                (self.ledger / 'config.json').write_text('{"fields": "all"}', encoding='utf-8')
                path = self.plan([('m1', 'build')])
                self.planner_ran('plan-1')
                target = path if named == 'plan' else self.team / 'm1-1.md'
                self.say(at(0, 40), 'Approved: %s' % target)
                self.dispatch('toolu_m1', 'm1', when=at(1), triaged=False)  # its record names no plan request
                code, out = self.close('--plan', path, '--transcript', self.transcript)
                hop = self.his_hop(out)
                self.assertIs(hop['cited'], True, hop)
                self.assertIn(str(target), hop['citation'])

    def test_likeness_his_hop_with_no_return_is_not_cited(self):
        path = self.plan([('m1', 'build')])
        self.planner_ran('plan-1', returned=None)
        self.say(at(0, 40), 'Approved: %s' % path)
        self.dispatch('toolu_m1', 'm1', when=at(1), request='plan-1')
        code, out = self.close('--plan', path, '--transcript', self.transcript)
        hop = self.his_hop(out)
        self.assertIs(hop['cited'], False, hop)
        self.assertIn('no return', hop['reason'])

    # -- The close reads the effort file ------------------------------------------------------------------------------

    def test_the_parent_divides_without_him_and_the_plan_is_written_before_the_first_dispatch_and_closes(self):
        self.closed('old', ['build'], planner_cited=False)
        code, made = self.planner(('a', 'medium', 'build'))
        self.assertIsNone(made['pending_file'])
        request = made['plan_request']
        code, out, path = self.write_plan([('m1', 'build')], request)
        self.assertEqual(code, 0, out)
        plan = json.loads(path.read_text(encoding='utf-8'))
        first = later(plan['written_at'], 5)
        self.dispatch('toolu_m1', 'm1', when=first, request=request)
        self.returned('toolu_m1', 'Built.\n\n## Output\nnone\n', later(first, 5))
        self.say(later(first, 10), 'Done.')
        code, out = self.close('--plan', path, '--history', self.history, '--transcript', self.transcript)
        self.assertEqual(code, 0, out)
        self.assertEqual([hop['kind'] for hop in out['hops']], ['return'])
        self.assertIs(out['planner_lock']['ran'], False)
        # A plan before the first dispatch, and the parts dispatched the parts planned.
        self.assertLess(ledger.parse_time(plan['written_at']), ledger.parse_time(first))
        self.assertEqual((out['dispatches']['planned'], out['dispatches']['dispatched']), (1, 1))
        self.assertTrue(json.loads(path.read_text(encoding='utf-8'))['closed_at'])

    def test_dispatches_under_a_left_out_request_with_no_plan_are_each_a_fault_at_the_close(self):
        self.closed('old', ['build'], planner_cited=False)
        code, made = self.planner(('a', 'medium', 'build'), ('b', 'medium', 'build'))
        request = made['plan_request']
        self.assertIsNone(made['pending_file'])
        self.dispatch('toolu_a', 'a', when=at(1), request=request)
        self.dispatch('toolu_b', 'b', when=at(2), request=request)
        self.dispatch('toolu_other', 'c', when=at(3), request='plan-9')
        self.kept('k', request=request)
        code, out = self.close('--plan-request', request, '--history', self.history)
        self.assertEqual(code, 3, out)
        self.assertEqual(sorted(fault['call_id'] for fault in out['faults']), ['toolu_a', 'toolu_b'])
        for fault in out['faults']:
            self.assertIn('no plan', fault['fault'])
        self.assertEqual(out['kept']['count'], 1)

    def test_likeness_the_close_by_plan_request_refuses_where_he_ran_or_a_plan_names_it(self):
        code, made = self.planner(('a', 'medium', 'build'))
        code, out = self.close('--plan-request', made['plan_request'], '--history', self.history)
        self.assertEqual(code, 1, out)
        self.closed('old', ['build'], planner_cited=False)
        code, made = self.planner(('a', 'medium', 'build'))
        self.plan([('m1', 'build')], request=made['plan_request'], planner=False,
                  folder=self.history / made['plan_request'])
        code, out = self.close('--plan-request', made['plan_request'], '--history', self.history)
        self.assertEqual(code, 1, out)
        self.assertIn('--plan', out['error'])

    def test_kinds_named_unlike_the_plan_s_pattern_are_reported_with_a_fault_where_he_ran_against_a_not_cited_plan(
            self):
        self.closed('old', ['build'], planner_cited=False)
        code, made = self.planner(('a', 'medium', 'verdict-or-review'))
        self.assertEqual(code, 0, made)
        self.assertTrue(Path(made['pending_file']).is_file())  # the lock reads the kinds named, and passes
        request = made['plan_request']
        path = self.plan([('m1', 'build')], request=request, folder=self.history / request)
        self.planner_ran(request)
        self.dispatch('toolu_m1', 'm1', when=at(1), request=request)
        self.say(at(1, 30), 'Done.')
        code, out = self.close('--plan', path, '--history', self.history, '--transcript', self.transcript)
        self.assertEqual(code, 3, out)
        self.assertEqual(out['pattern'], {'plan': ['build'], 'named': ['verdict-or-review'], 'differs': True})
        found = [fault for fault in out['faults'] if 'not cited' in fault['fault']]
        self.assertEqual(len(found), 1, out['faults'])
        self.assertIn(str(self.history / 'old' / 'plan.json'), found[0]['fault'])

    def test_likeness_a_restore_recorded_clears_that_fault(self):
        self.closed('old', ['build'], planner_cited=False)
        code, made = self.planner(('a', 'medium', 'build'), restore='a new repository')
        request = made['plan_request']
        path = self.plan([('m1', 'build')], request=request, folder=self.history / request)
        self.planner_ran(request)
        self.dispatch('toolu_m1', 'm1', when=at(1), request=request)
        self.say(at(1, 30), 'Done.')
        code, out = self.close('--plan', path, '--history', self.history, '--transcript', self.transcript)
        self.assertEqual(code, 0, out)
        self.assertEqual(out['pattern']['differs'], False)
        self.assertEqual(out['planner_lock']['restore']['reason'], 'a new repository')

    # -- Kept parts at the close --------------------------------------------------------------------------------------

    def test_a_kept_part_sent_in_a_divided_delegation_is_a_fault_at_the_close_and_the_count_check(self):
        path = self.plan([('m1', 'build')], planner=False)
        self.kept('m2', request='plan-1')
        self.dispatch('toolu_m1', 'm1', when=at(1), request='plan-1')
        self.dispatch('toolu_m2', 'm2', when=at(3), request='plan-1', chosen_by='the planning skill')
        self.say(at(4), 'Done.')
        code, out = self.close('--plan', path, '--transcript', self.transcript)
        self.assertEqual(code, 3, out)
        sent = [f['call_id'] for f in out['faults'] if f['fault'].startswith(FAULT_KEPT_SENT)]
        self.assertEqual(sent, ['toolu_m2'])
        self.assertEqual(calls.kept_sent(self.records()), 1)

    def test_likeness_the_same_member_sent_under_a_new_attempt_after_its_kept_record_is_no_fault(self):
        path = self.plan([('m1', 'build')], planner=False)
        self.kept('m2', request='plan-1')
        self.dispatch('toolu_m2', 'm2', attempt=2, when=at(3), request='plan-1', chosen_by='the planning skill')
        self.say(at(4), 'Done.')
        code, out = self.close('--plan', path, '--transcript', self.transcript)
        self.assertEqual([f for f in out['faults'] if f['fault'].startswith(FAULT_KEPT_SENT)], [])

    def test_a_plan_listing_a_part_kept_under_its_request_is_refused_and_nothing_written(self):
        code, made = self.planner(('a', 'medium', 'build'), ('b', 'low', 'build'))
        self.assertEqual(code, 0, made)
        self.kept('m2', request=made['plan_request'])
        code, out, path = self.write_plan([('m1', 'build'), ('m2', 'build')], made['plan_request'])
        self.assertEqual(code, 1, out)
        self.assertIn('m2', out['error'])
        self.assertFalse(path.exists())

    def test_a_plan_listing_a_part_whose_pending_file_is_still_marked_kept_is_refused(self):
        # A keep whose shell call failed: its file waits, marked kept, for the next shell call that succeeds.
        code, made = self.planner(('a', 'medium', 'build'), ('b', 'low', 'build'))
        self.assertEqual(code, 0, made)
        folder = self.ledger / '.pending' / SESSION
        folder.mkdir(parents=True, exist_ok=True)
        (folder / ('%s.json' % ledger.pending_name('triage-m2-1'))).write_text(json.dumps(
            {'plan_request': stamped(made['plan_request'], at(1)), 'kept': stamped(True, at(1))}), encoding='utf-8')
        code, out, path = self.write_plan([('m1', 'build'), ('m2', 'build')], made['plan_request'])
        self.assertEqual(code, 1, out)
        self.assertIn('m2', out['error'])
        self.assertFalse(path.exists())

    def test_control_a_part_kept_under_another_request_or_not_in_the_plan_does_not_stop_it(self):
        code, made = self.planner(('a', 'medium', 'build'), ('b', 'low', 'build'))
        self.assertEqual(code, 0, made)
        self.kept('m2', request='plan-other')
        self.kept('k9', request=made['plan_request'])
        code, out, path = self.write_plan([('m1', 'build'), ('m2', 'build')], made['plan_request'])
        self.assertEqual(code, 0, out)
        self.assertTrue(path.exists())

    def test_with_no_plan_request_a_plan_listing_a_part_kept_in_its_session_is_refused_and_nothing_written(self):
        self.kept('m2')
        code, out, path = self.write_plan([('m1', 'build'), ('m2', 'build')], session=SESSION)
        self.assertEqual(code, 1, out)
        self.assertIn('m2', out['error'])
        self.assertFalse(path.exists())

    def test_with_no_plan_request_a_part_whose_pending_file_is_still_marked_kept_is_refused(self):
        folder = self.ledger / '.pending' / SESSION
        folder.mkdir(parents=True, exist_ok=True)
        (folder / ('%s.json' % ledger.pending_name('triage-m2-1'))).write_text(json.dumps(
            {'plan_request': 'unrecorded (no plan request)', 'kept': stamped(True, at(1))}), encoding='utf-8')
        code, out, path = self.write_plan([('m1', 'build'), ('m2', 'build')], session=SESSION)
        self.assertEqual(code, 1, out)
        self.assertIn('m2', out['error'])
        self.assertFalse(path.exists())

    def test_with_no_plan_request_or_session_the_session_comes_from_the_harness_and_a_kept_part_is_refused(self):
        self.kept('m2')
        code, out, path = self.write_plan([('m1', 'build'), ('m2', 'build')], env={'CLAUDE_CODE_SESSION_ID': SESSION})
        self.assertEqual(code, 1, out)
        self.assertIn('m2', out['error'])
        self.assertFalse(path.exists())

    def test_with_no_plan_request_and_no_session_the_plan_says_no_kept_check_was_made(self):
        self.kept('m2')
        code, out, path = self.write_plan([('m1', 'build'), ('m2', 'build')])
        self.assertEqual(code, 0, out)
        self.assertEqual(out['kept_check'], 'not made: no plan request and no session')

    def test_control_with_no_plan_request_a_part_kept_in_another_session_or_another_attempt_does_not_stop_it(self):
        values = dict((name, 'unrecorded (the pending triage file carries no %s)' % name) for name in (
            'kind', 'effort_unaided', 'decision_records', 'triage_persona', 'persona_facts', 'chosen_by',
            'overrides', 'below_line', 'triage_failure', 'harness_assigned', 'sender', 'custodians',
            'custody_binds', 'kept_or_sent_by', 'task', 'plan_request'))
        values.update(kept_or_sent=stamped('kept', at(2)), kept=stamped(True, at(2)))
        written = ledger.kept(ledger=str(self.ledger), session='0e0e0e0e-1111-4222-8333-444444444444', member='m2',
                              attempt=1, recorded_at_call='toolu_bash_m2', **values)
        self.assertTrue(written.ok, written)
        self.kept('m1', attempt=2)
        code, out, path = self.write_plan([('m1', 'build'), ('m2', 'build')], session=SESSION)
        self.assertEqual(code, 0, out)
        self.assertTrue(path.exists())

    def test_empty_with_no_kept_part_the_close_reports_zero_kept_parts(self):
        path = self.plan([('m1', 'build')], planner=False)
        self.dispatch('toolu_m1', 'm1', when=at(1), request='plan-1')
        self.say(at(4), 'Done.')
        code, out = self.close('--plan', path, '--transcript', self.transcript)
        self.assertEqual(out['kept'], {'count': 0, 'parts': []})

    def test_kept_parts_in_the_plan_s_window_are_counted_apart_from_its_members(self):
        path = self.plan([('m1', 'build')], planner=False)
        self.kept('k1', request='plan-1', when=BEFORE)  # kept before the plan was written, under its request
        self.kept('k2', when=at(2))  # kept in the plan's window
        self.kept('k3', request='plan-9', when=BEFORE)  # another plan's, before this one: not counted
        self.dispatch('toolu_m1', 'm1', when=at(1), request='plan-1')
        self.say(at(4), 'Done.')
        code, out = self.close('--plan', path, '--transcript', self.transcript)
        self.assertEqual(out['kept']['count'], 2)
        self.assertEqual(sorted((p['member'], p['attempt']) for p in out['kept']['parts']), [('k1', 1), ('k2', 1)])
        self.assertEqual((out['dispatches']['planned'], out['dispatches']['dispatched']), (1, 1))


if __name__ == '__main__':
    unittest.main()
