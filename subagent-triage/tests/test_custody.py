"""Tests that no script reads custody: a part, a stage, a keep and a dispatch with no persona that write inside a
skill's folder go where they would go anywhere else, and the options that named a custodian register are unknown.

A custodian register once bound a part that wrote to a unit it recorded to that unit's custodians. No script reads one
now. A new pending triage file carries neither `custodians` nor `custody_binds`; an old file that carries them is kept
or sent as any other is. test_close_keep.py tests how the close reads old records that carry them.

Each test builds a skill's folder in a temporary folder. No path or persona here is a real one. Jev is the stand-in
test_decide.py defines; no test calls the live service.

Run from the skill's folder:  python3 -m unittest discover -s tests
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_decide import FIXTURES, KEYS, OVERRIDE, SCRIPT, SESSION, StandIn, classify, script_env  # noqa: E402

KEEP = SCRIPT.parent / 'keep.py'
SKILL = SCRIPT.parent.parent
OPTIONS = ('--register', '--register-rows-key', '--unit-key', '--custodian-key', '--register-keys', '--unit-root',
           '--repository')
# The one file that still reads an old record's custody values, as the ledger's count check does.
OLD_READERS = ['team_report.py']


class CustodyIsNotRead(unittest.TestCase):

    def setUp(self):
        self.jev = StandIn()
        self.addCleanup(self.jev.stop)
        self.tmp = Path(tempfile.mkdtemp())
        self.ledger = self.tmp / 'ledger'
        self.ledger.mkdir()
        classify(self.ledger)
        self.skill = self.tmp / 'team' / 'skills' / 'demo'
        self.skill.mkdir(parents=True)
        (self.skill / 'SKILL.md').write_text('# demo\n', encoding='utf-8')

    # -- Running the scripts on a part that writes inside the skill's folder ------------------------------------------

    def run_script(self, script, arguments):
        done = subprocess.run([sys.executable, str(script)] + [str(a) for a in arguments], capture_output=True,
                              text=True, env=script_env(self.jev.url), timeout=120, cwd=str(self.tmp))
        try:
            return done.returncode, json.loads(done.stdout), done.stderr
        except ValueError:
            self.fail('no JSON on stdout (exit %s): %s %s' % (done.returncode, done.stdout, done.stderr))

    def arguments(self, marks, member='c1'):
        part = self.tmp / ('%s.md' % member)
        part.write_text('---\ntitle: %s\n---\n\nChange the demo skill. %s\n\n## Write set\n\n%s\n%s\n' % (
            member, marks, self.skill / 'SKILL.md', self.skill / 'scripts' / 'parse.py'), encoding='utf-8')
        return ['--delegation', part, '--roster', FIXTURES / 'roster-two.yaml', '--ledger', self.ledger, '--session',
                SESSION, '--member', member, '--effort-unaided', 'medium', '--forms', FIXTURES / 'forms.json'] + KEYS

    def decide(self, marks, *extra, member='c1'):
        code, out, _ = self.run_script(SCRIPT, self.arguments(marks, member) + list(extra))
        self.assertEqual(code, 0, out)
        return out

    def path(self, member='c1'):
        return self.ledger / '.pending' / SESSION / ('triage-%s-1.json' % member)

    def data(self, member='c1'):
        return json.loads(self.path(member).read_text(encoding='utf-8'))

    def assert_no_custody(self, member='c1'):
        self.assertNotIn('custod', self.path(member).read_text(encoding='utf-8'))

    # -- Each goes where it would go anywhere else ---------------------------------------------------------------------

    def test_a_build_part_writing_in_a_skill_s_folder_goes_to_the_forms_map_s_builder(self):
        out = self.decide('MARK-BUILD MARK-CODE')
        self.assertEqual(out['persona']['persona'], 'builder', out['persona'])
        self.assertEqual(self.data()['triage_persona']['value'], 'builder')
        self.assert_no_custody()

    def test_a_stage_writing_there_goes_to_the_pipeline_s_figure_whoever_sends_it(self):
        found = []
        for member, sender in (('c1', 'cataloguer'), ('c2', 'builder')):
            out = self.decide('', '--fixed-figure', 'builder', '--fixed-by', '/build', '--parent-persona', sender,
                              member=member)
            self.assertEqual(out['persona']['persona'], 'builder', out['persona'])
            self.assertEqual(self.data(member)['kept_or_sent']['value'], 'sent')
            self.assert_no_custody(member)
            found.append(out['persona'])
        self.assertEqual(found[0], found[1])

    def test_a_part_the_parent_keeps_there_is_kept(self):
        self.decide('MARK-BUILD MARK-CODE MARK-KEEP', '--parent-persona', 'lead')
        code, out, _ = self.run_script(KEEP, ['--pending', self.path()])
        self.assertEqual(code, 0, out)
        self.assertEqual(self.data()['kept_or_sent']['value'], 'kept')

    def test_a_dispatch_with_no_persona_writing_there_is_recorded_as_sent(self):
        self.decide('MARK-BUILD MARK-CODE')
        code, out, _ = self.run_script(OVERRIDE, ['--decision', 'no-persona', '--pending', self.path(), '--reason',
                                                  'a one-off change'])
        self.assertEqual(code, 0, out)
        self.assertEqual(self.data()['kept_or_sent']['value'], 'sent')
        self.assertNotIn('triage_persona', self.data())
        self.assert_no_custody()

    def test_an_override_there_reaches_any_persona_and_the_keep_or_send_answer(self):
        self.decide('MARK-BUILD MARK-CODE', '--parent-persona', 'lead')
        for given in (['--decision', 'd3-figure', '--persona', 'cataloguer', '--parent-persona', 'lead'],
                      ['--decision', 'd8-keep', '--outcome', 'kept']):
            with self.subTest(given=given):
                code, out, _ = self.run_script(OVERRIDE, ['--pending', self.path(), '--reason', 'r'] + given)
                self.assertEqual(code, 0, out)

    def test_an_old_pending_file_that_carries_custody_is_kept_or_sent_as_any_other(self):
        self.decide('MARK-BUILD MARK-CODE MARK-KEEP', '--parent-persona', 'lead')
        data = self.data()
        at = data['sender']['stamped_at']
        data.update(custodians={'value': ['keeper'], 'stamped_at': at}, custody_binds={'value': True,
                                                                                      'stamped_at': at})
        held = {'register': 'a register', 'bound': True, 'units': ['demo'], 'custodians': {'demo': ['keeper']},
                'candidates': ['keeper'], 'left_out': ['cataloguer'],
                'sends_back': "the form's builder is not a custodian"}
        for record in data['decision_records']['value']:
            if record['question'] == 'd3-figure':
                record['exact_evidence']['custody'] = held
        old = json.dumps(data)
        for script, given in ((KEEP, []),
                              (OVERRIDE, ['--decision', 'd8-keep', '--outcome', 'sent', '--reason', 'r']),
                              (OVERRIDE, ['--decision', 'no-persona', '--reason', 'r']),
                              (OVERRIDE, ['--decision', 'd3-figure', '--persona', 'cataloguer', '--parent-persona',
                                          'lead', '--reason', 'r'])):
            with self.subTest(script=script.name, given=given):
                self.path().write_text(old, encoding='utf-8')
                code, out, _ = self.run_script(script, ['--pending', self.path()] + given)
                self.assertEqual(code, 0, out)

    def test_the_keep_key_compares_an_old_record_that_carries_custody_as_any_other(self):
        def item(name, **more):
            at = '2026-01-01T00:00:00+00:00'
            row = {'record': 'dispatch', 'persona-name': 'builder', 'sender': {'value': 'lead', 'stamped_at': at},
                   'decision_records': {'value': [{'question': 'd8-keep', 'answer': 'keep'}], 'stamped_at': at}}
            row.update((key, {'value': value, 'stamped_at': at}) for key, value in more.items())
            used = {'done': True, 'tokens': {'parent': {'input': 1}, 'brought_in': {'input': 1}}}
            return {'part': name, 'record': row, 'runs': {'kept': dict(used, tokens={'parent': {'input': 1}}),
                                                          'sent': used}}
        path = self.tmp / 'set.json'
        path.write_text(json.dumps({'parts': [item('p%d' % n) for n in range(10)] + [
            item('old', custodians=['keeper'], custody_binds=True)]}), encoding='utf-8')
        code, out, _ = self.run_script(SCRIPT.parent / 'keep_key.py', ['--set', path])
        self.assertEqual(code, 0, out)
        self.assertEqual((out['settled']['of'], out['answer']['matches'], out['key']), (11, 11, 'yes'))

    # -- The register's options, and the word ------------------------------------------------------------------------

    def test_each_option_that_named_the_register_is_refused_as_unknown(self):
        self.decide('MARK-BUILD MARK-CODE')
        override = ['--decision', 'no-persona', '--pending', self.path(), '--reason', 'r']
        for script, given, options in ((SCRIPT, self.arguments('MARK-BUILD', 'c9'), OPTIONS),
                                       (OVERRIDE, override, OPTIONS + ('--brief',))):
            for option in options:
                with self.subTest(script=script.name, option=option):
                    code, out, said = self.run_script(script, given + [option, 'x'])
                    self.assertEqual((code, out), (1, {'error': 'the arguments could not be read'}))
                    self.assertIn('unrecognized arguments: %s' % option, said)

    def test_no_script_or_decision_names_custody_but_the_close_s_reader_of_old_records(self):
        found = [path.name for folder in ('scripts', 'decisions') for path in sorted((SKILL / folder).rglob('*'))
                 if path.is_file() and path.suffix != '.pyc'
                 and 'custod' in path.read_text(encoding='utf-8').lower()]
        self.assertEqual(found, OLD_READERS)


if __name__ == '__main__':
    unittest.main()
