"""Tests for keep or send: the decision decide.py asks last, after the effort, for each part the triage gives a
persona; keep.py, which records a keep in the part's own pending triage file; and the overrides override.py records
of the answer, and of a dispatch with no persona where custody binds the part. Also custody for a stage a pipeline
fixes, and for a write set that holds a unit's reach.

The keep-or-send decision never reads the sender. Where it is not asked (a part read as none, split or the user's to
decide, a part no persona was chosen for, a part custody sends back), no keep-or-send record is written; a stage's
record says the pipeline fixes the figure, and the stage is sent. A failed request reads `unrecorded (<reason>)`, and
the part is sent. keep.py refuses a keep where custody binds the part and the parent's persona, the file's sender, is
not among its custodians; where custody sent the part back as a finding by the builder's or the pipeline's rule; for a
stage, unless its figure is the parent's own and no independence condition excludes the parent's harness or model;
and where the answer was not `keep` and no override of it chose the keep. It writes the kept mark last.

Jev is the stand-in test_decide.py defines; no test calls the live service. The custody tests read the workspace
test_custody.py builds. No path, persona or register here is a real one.

Run from the skill's folder:  python3 -m unittest discover -s tests
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_custody import APPLY_UNIT, LINKED_UNIT, LOOSE_UNIT, NAMED_UNIT, VALIDATE_UNIT, CustodyWorld  # noqa: E402
from test_decide import (FIXTURES, KEYS, LEDGER_SCRIPTS, OVERRIDE, SCRIPT, SESSION, StandIn,  # noqa: E402
                         script_env)

KEEP = SCRIPT.parent / 'keep.py'
KEEP_QUESTION = 'd8-keep'
NO_REGISTER = 'no register was read'
STAGE_NOT_ASKED = 'not asked (the pipeline /build fixes the figure)'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def keep_records(records):
    return [r for r in records if r.get('question') == KEEP_QUESTION]


def keep_requests(jev):
    return [body for body in jev.seen if list(body['questions']) == ['send']]


def validate(data):
    sys.path.insert(0, str(LEDGER_SCRIPTS))
    import ledger
    schema = json.loads((LEDGER_SCRIPTS / 'pending.schema.json').read_text(encoding='utf-8'))
    return ledger.validate(data, schema, ref='#/$defs/triage')


class Runs:
    """Running decide.py, keep.py and override.py under the stand-in."""

    def run_script(self, arguments, script=SCRIPT, cwd=None):
        done = subprocess.run([sys.executable, str(script)] + [str(a) for a in arguments], capture_output=True,
                              text=True, env=script_env(self.jev.url), timeout=120, cwd=cwd)
        try:
            out = json.loads(done.stdout)
        except ValueError:
            self.fail('no JSON on stdout (exit %s): %s %s' % (done.returncode, done.stdout, done.stderr))
        return done.returncode, out

    def keep(self, path):
        return self.run_script(['--pending', path], script=KEEP)

    def override_keep(self, path, outcome, reason='the parent judges it so'):
        return self.run_script(['--pending', path, '--decision', KEEP_QUESTION, '--outcome', outcome,
                                '--reason', reason], script=OVERRIDE)

    def assert_refused_unchanged(self, done, path, says):
        code, out = done
        before = self.before
        self.assertEqual(code, 1, out)
        for text in says:
            self.assertIn(text, out['error'])
        self.assertEqual(Path(path).read_text(encoding='utf-8'), before)


class KeepOrSendTests(Runs, unittest.TestCase):

    def setUp(self):
        self.jev = StandIn()
        self.tmp = Path(tempfile.mkdtemp())
        self.ledger = self.tmp / 'ledger'
        self.ledger.mkdir()

    def tearDown(self):
        self.jev.stop()

    def part(self, name, text):
        path = self.tmp / ('%s.md' % name)
        path.write_text('---\ntitle: %s\n---\n\n%s\n' % (name, text), encoding='utf-8')
        return path

    def decide(self, part, member='k1', roster='roster-two.yaml', extra=(), code=0):
        given = ['--delegation', part, '--roster', FIXTURES / roster, '--ledger', self.ledger, '--session', SESSION,
                 '--member', member, '--attempt', '1', '--effort-unaided', 'medium'] + KEYS + list(extra)
        got, out = self.run_script(given)
        self.assertEqual(got, code, out)
        return out

    def pending_path(self, member='k1'):
        return self.ledger / '.pending' / SESSION / ('triage-%s-1.json' % member)

    # -- Where it is asked, and what it reads --------------------------------------------------------------------

    def test_a_part_given_a_persona_is_asked_keep_or_send_last_after_the_effort(self):
        out = self.decide(self.part('build', 'Add a flag to the export script. MARK-BUILD'))
        self.assertEqual(out['persona']['persona'], 'builder')
        questions = [r['question'] for r in out['decision_records']]
        self.assertEqual(questions[-2:], ['d4-effort', KEEP_QUESTION])
        asked = [list(body['questions'])[0] for body in self.jev.seen]
        self.assertEqual(asked[-2:], ['effort', 'send'])
        record, = keep_records(out['decision_records'])
        self.assertEqual(record['answer'], 'send')
        self.assertEqual(record['uncertainty_basis']['noul'], 0.8)
        self.assertEqual(record['uncertainty_basis']['line'], 0.5)
        self.assertEqual(record['lane'], 'delivered')
        self.assertIn('delegated_authority', record)
        data = read(self.pending_path())
        self.assertEqual(keep_records(data['decision_records']['value']), [record])
        self.assertEqual(data['kept_or_sent']['value'], 'sent')
        self.assertEqual(data['kept_or_sent_by']['value'], 'the planning skill')
        self.assertFalse(data['custody_binds']['value'])
        self.assertNotIn('kept', data)
        self.assertEqual(validate(data), [])

    def test_the_record_reads_both_ways_and_never_the_sender(self):
        out = self.decide(self.part('ways', 'Add a flag to the export script. MARK-BUILD'),
                          extra=['--parent-persona', 'zz-sender-zz', '--parent-harness', 'harness-p',
                                 '--parent-model', 'model-p', '--reachable', FIXTURES / 'reachable-two.json'])
        record, = keep_records(out['decision_records'])
        facts = record['exact_evidence']
        self.assertEqual(facts['parent_harness'], 'harness-p')
        self.assertEqual(facts['parent_model'], 'model-p')
        for name in ('kind', 'persona', 'stage', 'harness', 'model', 'effort', 'words', 'input_files_resolving',
                     'input_bytes', 'write_set_paths', 'persona_file_bytes', 'persona_memory_index_bytes'):
            self.assertIn(name, facts)
        self.assertEqual((facts['harness'], facts['model'], facts['effort']), ('harness-b', 'model-b2', 'medium'))
        self.assertEqual(facts['persona_file_bytes'], (FIXTURES / 'personas' / 'builder.md').stat().st_size)
        self.assertTrue(str(facts['persona_memory_index_bytes']).startswith('unrecorded ('))
        self.assertNotIn('zz-sender-zz', json.dumps(record))
        request, = keep_requests(self.jev)
        self.assertNotIn('zz-sender-zz', json.dumps(request))
        self.assertEqual(request['state']['parent_model'], 'model-p')

    def test_likeness_a_record_without_the_parent_s_model_or_harness_names_each_unrecorded(self):
        out = self.decide(self.part('no-parent', 'Add a flag to the export script. MARK-BUILD'))
        facts = keep_records(out['decision_records'])[0]['exact_evidence']
        self.assertEqual(facts['parent_model'], 'unrecorded (no --parent-model was given)')
        self.assertIn('parent_harness', facts)

    def test_the_memory_index_is_found_as_the_brief_finds_it(self):
        index = self.tmp / 'personas' / 'builder-index.md'
        index.parent.mkdir()
        index.write_text('an index of eighteen\n', encoding='utf-8')
        (self.ledger / 'config.json').write_text(json.dumps({'memory_index': str(index)}), encoding='utf-8')
        out = self.decide(self.part('index', 'Add a flag to the export script. MARK-BUILD'))
        facts = keep_records(out['decision_records'])[0]['exact_evidence']
        self.assertEqual(facts['persona_memory_index_bytes'], index.stat().st_size)

    def test_the_same_part_from_two_senders_gets_the_same_answer(self):
        part = self.part('two-senders', 'Add a flag to the export script. MARK-BUILD MARK-KEEP')
        first = self.decide(part, 'k1', extra=['--parent-persona', 'one'])
        second = self.decide(part, 'k2', extra=['--parent-persona', 'two'])
        answers = [keep_records(out['decision_records'])[0]['answer'] for out in (first, second)]
        self.assertEqual(answers, ['keep', 'keep'])
        states = [body['state'] for body in keep_requests(self.jev)]
        self.assertEqual(len(states), 2)
        self.assertEqual(states[0], states[1])

    def test_a_part_of_a_plan_answered_keep_is_left_out_of_the_plan_and_records_its_request_and_task(self):
        code, made = self.run_script(['--ledger', self.ledger, '--session', SESSION, '--effort', 'a=high',
                                      '--kind', 'a=build', '--history', Path(self.ledger).parent / 'plans'],
                                     script=SCRIPT.parent / 'planner.py')
        self.assertEqual(code, 0, made)
        given = ['--delegation', self.part('planned', 'Add a flag to the export script. MARK-BUILD MARK-KEEP'),
                 '--roster', FIXTURES / 'roster-two.yaml', '--ledger', self.ledger, '--session', SESSION,
                 '--member', 'k1', '--attempt', '1', '--plan-request', made['plan_request'], '--piece', 'a',
                 '--task', 'task-x'] + KEYS
        code, out = self.run_script(given)
        self.assertEqual(code, 0, out)
        self.assertEqual(out['keep']['answer'], 'keep')
        self.assertIn("plan's members", out['keep']['next'])
        self.assertIn('left to the parent', out['keep']['next'])
        data = read(self.pending_path())
        self.assertEqual(data['plan_request']['value'], made['plan_request'])
        self.assertEqual(data['task']['value'], 'task-x')
        self.assertNotIn('kept_or_sent', data)
        self.assertEqual(validate(data), [])

    # -- What is not asked ---------------------------------------------------------------------------------------

    def test_empty_a_part_read_as_none_split_or_the_user_s_is_asked_no_keep_or_send(self):
        for member, text in (('n1', 'The weather was fine on Tuesday.'),
                             ('n2', 'Build the flag, then review the script. MARK-TWO'),
                             ('n3', 'Ask the user which flag to keep. MARK-USER')):
            with self.subTest(member=member):
                out = self.decide(self.part(member, text), member)
                self.assertEqual(keep_records(out['decision_records']), [])
                self.assertFalse(out['keep']['asked'])
                self.assertTrue(out['keep']['answer'].startswith('not asked ('), out['keep'])
        self.assertEqual(keep_requests(self.jev), [])
        self.assertIn('user', out['keep']['answer'])
        self.assertNotIn('kept_or_sent', read(self.pending_path('n3')))

    def test_empty_a_part_with_no_persona_is_asked_no_keep_or_send(self):
        out = self.decide(self.part('nobody', 'Add a flag to the export script. MARK-BUILD'),
                          roster='roster-empty.yaml')
        self.assertIsNone(out['persona']['persona'])
        self.assertEqual(keep_records(out['decision_records']), [])
        self.assertIn('no persona', out['keep']['answer'])
        self.assertEqual(keep_requests(self.jev), [])

    def test_empty_a_pipeline_stage_is_not_asked_and_is_sent(self):
        out = self.decide(self.part('stage', 'Add a flag to the export script.'),
                          extra=['--fixed-figure', 'builder', '--fixed-by', '/build'])
        record, = keep_records(out['decision_records'])
        self.assertEqual(record['answer'], STAGE_NOT_ASKED)
        self.assertEqual(keep_requests(self.jev), [])
        data = read(self.pending_path())
        self.assertEqual(data['kept_or_sent']['value'], 'sent')
        self.assertEqual(data['kept_or_sent_by']['value'], 'fixed by the pipeline /build')
        self.assertEqual(validate(data), [])

    def test_likeness_a_failed_request_reads_unrecorded_and_the_part_is_sent(self):
        self.jev.fail_qids.add('send')
        out = self.decide(self.part('failed', 'Add a flag to the export script. MARK-BUILD'), code=3)
        record, = keep_records(out['decision_records'])
        self.assertTrue(record['answer'].startswith('unrecorded ('), record['answer'])
        data = read(self.pending_path())
        self.assertEqual(data['kept_or_sent']['value'], 'sent')
        self.assertIn('keep-or-send', data['triage_failure']['value'])

    # -- The keep ------------------------------------------------------------------------------------------------

    def test_a_part_answered_keep_is_kept_and_the_mark_is_written_last(self):
        out = self.decide(self.part('kept', 'Add a flag to the export script. MARK-BUILD MARK-KEEP'),
                          extra=['--parent-persona', 'builder'])
        self.assertEqual(out['keep']['answer'], 'keep')
        code, done = self.keep(self.pending_path())
        self.assertEqual(code, 0, done)
        data = read(self.pending_path())
        self.assertEqual(data['kept_or_sent']['value'], 'kept')
        self.assertEqual(data['kept_or_sent_by']['value'], 'the planning skill')
        self.assertIs(data['kept']['value'], True)
        self.assertEqual(list(data)[-1], 'kept')
        self.assertGreaterEqual(data['kept']['stamped_at'], data['kept_or_sent']['stamped_at'])
        self.assertEqual(validate(data), [])
        # A second keep of the same file is refused.
        self.before = self.pending_path().read_text(encoding='utf-8')
        self.assert_refused_unchanged(self.keep(self.pending_path()), self.pending_path(), ['already'])

    def test_likeness_a_part_answered_send_is_not_kept_without_an_override(self):
        self.decide(self.part('send', 'Add a flag to the export script. MARK-BUILD'))
        self.before = self.pending_path().read_text(encoding='utf-8')
        self.assert_refused_unchanged(self.keep(self.pending_path()), self.pending_path(), ['send', 'override'])

    def test_likeness_a_part_answered_send_that_the_parent_keeps_carries_its_override_on_the_kept_record(self):
        self.decide(self.part('send-kept', 'Add a flag to the export script. MARK-BUILD'))
        code, done = self.override_keep(self.pending_path(), 'kept', 'the parent holds the file open already')
        self.assertEqual(code, 0, done)
        code, kept = self.keep(self.pending_path())
        self.assertEqual(code, 0, kept)
        sys.path.insert(0, str(LEDGER_SCRIPTS))
        import ledger
        import pending
        (path, values, problem), = pending.take_kept(self.pending_path().parent, ledger.validate)
        self.assertIsNone(problem)
        overrides = values['overrides']['value']
        entry, = [o for o in overrides if o['decision'] == KEEP_QUESTION]
        self.assertEqual(entry['decision_answer'], 'send')
        self.assertEqual(entry['send_probability'], 0.8)
        self.assertEqual(entry['outcome_chosen'], 'kept')
        self.assertEqual(entry['reason'], 'the parent holds the file open already')
        self.assertEqual(values['kept_or_sent']['value'], 'kept')
        self.assertEqual(values['kept_or_sent_by']['value'], 'the dispatching agent')

    def test_likeness_an_override_of_keep_or_send_with_no_reason_is_refused(self):
        self.decide(self.part('no-reason', 'Add a flag to the export script. MARK-BUILD MARK-KEEP'))
        self.before = self.pending_path().read_text(encoding='utf-8')
        self.assert_refused_unchanged(self.override_keep(self.pending_path(), 'sent', '  '), self.pending_path(),
                                      ['reason is empty'])
        code, done = self.override_keep(self.pending_path(), 'sent', 'the part needs a fresh read')
        self.assertEqual(code, 0, done)
        data = read(self.pending_path())
        entry, = data['overrides']['value']
        self.assertEqual((entry['decision'], entry['decision_answer'], entry['send_probability'],
                          entry['outcome_chosen']), (KEEP_QUESTION, 'keep', 0.2, 'sent'))
        self.assertEqual(data['kept_or_sent']['value'], 'sent')
        self.assertEqual(data['kept_or_sent_by']['value'], 'the dispatching agent')
        self.assertEqual(validate(data), [])

    def test_likeness_an_override_to_the_answer_s_own_outcome_or_of_a_stage_is_refused(self):
        self.decide(self.part('same', 'Add a flag to the export script. MARK-BUILD'))
        self.before = self.pending_path().read_text(encoding='utf-8')
        self.assert_refused_unchanged(self.override_keep(self.pending_path(), 'sent'), self.pending_path(),
                                      ['nothing to override'])
        self.decide(self.part('stage-o', 'Add a flag.'), 'k2', extra=['--fixed-figure', 'builder', '--fixed-by',
                                                                      '/build'])
        self.before = self.pending_path('k2').read_text(encoding='utf-8')
        self.assert_refused_unchanged(self.override_keep(self.pending_path('k2'), 'kept'), self.pending_path('k2'),
                                      ['not asked'])

    def test_likeness_a_stage_fixed_to_the_parent_whose_condition_excludes_its_model_is_sent_not_kept(self):
        out = self.decide(self.part('stage-barred', 'Review the flag.'),
                          extra=['--fixed-figure', 'builder', '--fixed-by', '/build', '--parent-persona', 'builder',
                                 '--parent-harness', 'harness-b', '--parent-model', 'model-b2',
                                 '--exclude-model', 'model-b2', '--reachable', FIXTURES / 'reachable-two.json'])
        self.assertEqual(keep_records(out['decision_records'])[0]['answer'], STAGE_NOT_ASKED)
        self.before = self.pending_path().read_text(encoding='utf-8')
        self.assert_refused_unchanged(self.keep(self.pending_path()), self.pending_path(),
                                      ['independence', 'model-b2'])

    def test_likeness_a_stage_fixed_to_the_parent_with_no_condition_may_be_kept(self):
        self.decide(self.part('stage-own', 'Review the flag.'),
                    extra=['--fixed-figure', 'builder', '--fixed-by', '/build', '--parent-persona', 'builder'])
        code, done = self.keep(self.pending_path())
        self.assertEqual(code, 0, done)
        data = read(self.pending_path())
        self.assertEqual(data['kept_or_sent_by']['value'], 'fixed by the pipeline /build')
        self.decide(self.part('stage-other', 'Review the flag.'), 'k2',
                    extra=['--fixed-figure', 'builder', '--fixed-by', '/build', '--parent-persona', 'cataloguer'])
        self.before = self.pending_path('k2').read_text(encoding='utf-8')
        self.assert_refused_unchanged(self.keep(self.pending_path('k2')), self.pending_path('k2'),
                                      ['builder', 'own persona'])


class KeepCustodyTests(Runs, CustodyWorld):
    """Custody before the keep, for a stage and for the no-persona override."""

    def pending_text(self, member):
        return self.pending_path(member).read_text(encoding='utf-8')

    def keep_member(self, member):
        self.before = self.pending_text(member)
        return self.keep(self.pending_path(member))

    # -- A part custody binds ------------------------------------------------------------------------------------

    def test_a_bound_part_answered_keep_whose_custodians_exclude_the_parent_is_not_kept(self):
        part = self.delegation('bound-keep', 'Fix the apply step. MARK-BUILD MARK-KEEP', ['tools/lint/lint_apply.py'])
        out = self.decide(part, 'b01', extra=['--parent-persona', 'builder'])
        self.assertEqual(out['keep']['answer'], 'keep')
        self.assertEqual(out['persona']['persona'], 'cataloguer')
        data = json.loads(self.pending_text('b01'))
        self.assertTrue(data['custody_binds']['value'])
        self.assertEqual(data['custodians']['value'], ['cataloguer', 'reasoner'])
        self.assert_refused_unchanged(self.keep_member('b01'), self.pending_path('b01'),
                                      ['builder', 'custodian', 'cataloguer', 'reasoner'])
        # No override of the answer reaches it either.
        self.assert_refused_unchanged(self.override_keep(self.pending_path('b01'), 'sent'), self.pending_path('b01'),
                                      ['custod'])

    def test_the_same_bound_part_whose_custodians_include_the_parent_may_be_kept(self):
        part = self.delegation('bound-own', 'Fix the apply step. MARK-BUILD MARK-KEEP', ['tools/lint/lint_apply.py'])
        self.decide(part, 'b02', extra=['--parent-persona', 'reasoner'])
        code, done = self.keep_member('b02')
        self.assertEqual(code, 0, done)
        self.assertIs(json.loads(self.pending_text('b02'))['kept']['value'], True)

    def test_a_build_part_whose_builder_is_not_a_custodian_is_refused_as_a_keep_even_by_a_custodian(self):
        part = self.delegation('loose-keep', 'Change the writing skill\'s parser. MARK-BUILD MARK-CODE MARK-KEEP',
                               ['writing-skill/skill/SKILL.md'])
        out = self.decide(part, 'b03', repository='projects', extra=['--parent-persona', 'cataloguer'])
        self.assertIsNone(out['persona']['persona'])
        self.assertIn(LOOSE_UNIT, out['persona']['answer'])
        self.assertEqual(keep_records(out['decision_records']), [])
        self.assert_refused_unchanged(self.keep_member('b03'), self.pending_path('b03'), ['builder', 'finding'])

    # -- A write set that holds a unit's reach -------------------------------------------------------------------

    def test_a_write_set_naming_a_folder_binds_the_custodians_of_each_unit_in_it(self):
        part = self.delegation('lint-folder', 'Tidy the lint tools. MARK-BUILD', ['tools/lint/'])
        out = self.decide(part, 'b04')
        self.assert_bound(out, [APPLY_UNIT, 'team/tools/lint/lint_cross.py', VALIDATE_UNIT], ['reasoner'])

    def test_a_write_set_naming_the_source_folder_binds_the_linked_skill_s_custodians(self):
        part = self.delegation('source-folder', 'Tidy the ledger skill. MARK-BUILD', ['ledger/'])
        out = self.decide(part, 'b05', repository='projects/skills-dev')
        self.assert_bound(out, [LINKED_UNIT], ['reasoner'])

    def test_likeness_a_write_beside_the_skill_s_reach_is_not_bound(self):
        part = self.delegation('readme', 'Tidy the ledger readme. MARK-BUILD', ['ledger/README.md'])
        out = self.decide(part, 'b06', repository='projects/skills-dev')
        self.assert_unbound(out)

    def test_a_write_set_holding_units_whose_custodians_share_no_persona_goes_back_as_a_finding(self):
        part = self.delegation('wide', 'Tidy the public skills. MARK-BUILD', ['public/skills/'])
        out = self.decide(part, 'b07', repository='')
        held = self.custody(out)
        self.assertEqual(sorted(held['units']), sorted([LINKED_UNIT, NAMED_UNIT]))
        self.assertIsNone(out['persona']['persona'])
        for text in (LINKED_UNIT, NAMED_UNIT, 'reasoner', 'reviewer'):
            self.assertIn(text, out['persona']['answer'])

    # -- A stage and custody -------------------------------------------------------------------------------------

    def stage(self, member, write_set, figure, parent=None, register=True):
        part = self.delegation('stage-%s' % member, 'Carry out the stage.', write_set)
        extra = ['--fixed-figure', figure, '--fixed-by', '/build']
        if parent:
            extra += ['--parent-persona', parent]
        return self.decide(part, member, register=register, extra=extra)

    def test_empty_with_no_register_a_stage_is_bound_to_nothing_and_says_so(self):
        out = self.stage('s01', ['tools/lint/lint_validate.py'], 'builder', register=False)
        held = self.custody(out)
        self.assertFalse(held['bound'])
        self.assertIn(NO_REGISTER, held['register'])
        self.assertEqual(out['persona']['persona'], 'builder')

    def test_empty_a_stage_that_writes_nothing_and_names_no_unit_goes_to_the_pipeline_s_figure(self):
        out = self.stage('s02', ['none'], 'builder')
        self.assertFalse(self.custody(out)['bound'])
        self.assertEqual(out['persona']['persona'], 'builder')
        self.assertEqual(keep_records(out['decision_records'])[0]['answer'], STAGE_NOT_ASKED)

    def test_a_stage_whose_figure_is_a_custodian_goes_to_it_with_the_custodians_recorded(self):
        out = self.stage('s03', ['tools/lint/lint_validate.py'], 'reasoner')
        held = self.custody(out)
        self.assertTrue(held['bound'])
        self.assertEqual(held['custodians'][VALIDATE_UNIT], ['reasoner'])
        self.assertEqual(out['persona']['persona'], 'reasoner')
        self.assertEqual(keep_records(out['decision_records'])[0]['answer'], STAGE_NOT_ASKED)
        data = json.loads(self.pending_text('s03'))
        self.assertEqual(data['custodians']['value'], ['reasoner'])
        self.assertEqual(data['triage_persona']['value'], 'reasoner')

    def test_a_stage_whose_figure_is_not_a_custodian_goes_back_as_a_finding(self):
        out = self.stage('s04', ['tools/lint/lint_validate.py'], 'builder', parent='builder')
        self.assertIsNone(out['persona']['persona'])
        answer = out['persona']['answer']
        for text in ('/build', 'builder', VALIDATE_UNIT, 'reasoner', 'the register must name builder'):
            self.assertIn(text, answer)
        self.assertEqual(keep_records(out['decision_records']), [])
        self.assertEqual(keep_requests(self.jev), [])
        data = json.loads(self.pending_text('s04'))
        self.assertNotIn('triage_persona', data)
        self.assertNotIn('kept_or_sent', data)
        # The stage was fixed to the parent's own persona, which is no custodian: the keep is refused.
        self.assert_refused_unchanged(self.keep_member('s04'), self.pending_path('s04'), ['finding'])

    def test_a_stage_fixed_to_the_parent_where_the_parent_is_a_custodian_may_be_kept(self):
        self.stage('s05', ['tools/lint/lint_validate.py'], 'reasoner', parent='reasoner')
        code, done = self.keep_member('s05')
        self.assertEqual(code, 0, done)

    def test_the_same_bound_stage_from_two_senders_gets_the_same_result(self):
        first = self.stage('s06', ['tools/lint/lint_validate.py'], 'builder', parent='builder')
        second = self.stage('s07', ['tools/lint/lint_validate.py'], 'builder', parent='reasoner')
        self.assertEqual(first['persona']['answer'], second['persona']['answer'])
        self.assertEqual(self.custody(first), self.custody(second))

    # -- The no-persona override ---------------------------------------------------------------------------------

    def no_persona(self, *extra):
        return self.run_script(['--decision', 'no-persona', '--reason', 'a one-off fetch'] + list(extra),
                               script=OVERRIDE, cwd=str(self.root))

    def test_a_no_persona_override_on_a_part_custody_binds_is_refused(self):
        part = self.delegation('np-bound', 'Fix the apply step. MARK-BUILD', ['tools/lint/lint_apply.py'])
        self.decide(part, 'p01')
        self.before = self.pending_text('p01')
        self.assert_refused_unchanged(self.no_persona('--pending', self.pending_path('p01')), self.pending_path('p01'),
                                      [APPLY_UNIT, 'cataloguer', 'reasoner'])

    def test_likeness_a_no_persona_override_on_an_open_part_is_recorded(self):
        part = self.delegation('np-open', 'Tidy the file. MARK-BUILD', ['rules/start.md'])
        self.decide(part, 'p02')
        code, done = self.no_persona('--pending', self.pending_path('p02'))
        self.assertEqual(code, 0, done)
        self.assertFalse(done['override']['custody']['bound'])
        data = json.loads(self.pending_text('p02'))
        self.assertEqual(data['kept_or_sent']['value'], 'sent')

    def test_a_no_persona_override_with_no_triage_reads_custody_from_the_brief_it_names(self):
        bound = self.delegation('np-brief', 'Fix the apply step.', ['tools/lint/lint_apply.py'])
        register = ['--register', self.register, '--register-keys', self.settings, '--unit-root', self.root,
                    '--repository', self.root / 'team']
        member = ['--ledger', self.ledger, '--session', SESSION, '--member', 'p03']
        code, out = self.no_persona(*(member + ['--brief', bound] + register))
        self.assertEqual(code, 1, out)
        self.assertIn(APPLY_UNIT, out['error'])
        self.assertFalse(self.pending_path('p03').exists())
        # With a register and no brief, custody cannot be read: refused.
        code, out = self.no_persona(*(member + register))
        self.assertEqual(code, 1, out)
        self.assertIn('--brief', out['error'])
        # An open brief is recorded, its custody with it.
        open_brief = self.delegation('np-brief-open', 'Tidy the file.', ['rules/start.md'])
        code, done = self.no_persona(*(member + ['--brief', open_brief] + register))
        self.assertEqual(code, 0, done)
        self.assertFalse(done['override']['custody']['bound'])

    def test_empty_with_no_register_a_no_persona_override_with_no_triage_is_bound_to_nothing(self):
        code, done = self.no_persona('--ledger', self.ledger, '--session', SESSION, '--member', 'p04')
        self.assertEqual(code, 0, done)
        self.assertIn(NO_REGISTER, done['override']['custody']['register'])


if __name__ == '__main__':
    unittest.main()
