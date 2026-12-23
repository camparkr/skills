"""Tests for custody by write set: which register units a part works on, and so which personas it may go to.

A part works on a unit where it would change it. A writer (a part whose delegation carries a `## Write set`) works on
a unit where one of its write-set paths lies within the unit's reach, or where its text names the unit, standing
whole. A read-only part works on none. Every unit and every write-set path is compared by its canonical path, links
resolved, and under each name the repository-names setting gives the folder it lies in. A unit's reach is the folder
of its `SKILL.md`; a folder unit's folder; a script's own file and each module in its own folder it imports, read from
its import lines; and any other file alone. A unit that lies in no git repository cannot be changed by a sent writer,
so the part goes back to the parent as a finding. A build part whose form's builder is not a custodian of every unit
it works on goes back as a finding naming the builder, the units and their custodians. A persona override to a
persona the rule left out is refused.

Each test builds its own small workspace in a temporary folder: three git repositories, a folder in no repository,
a link from one repository into another, and a register and a repository-names setting written for it. No path,
persona or register here is a real one. Jev is the stand-in test_decide.py defines; no test calls the live service.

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
from test_decide import FIXTURES, KEYS, OVERRIDE, SCRIPT, SESSION, StandIn, classify, script_env  # noqa: E402

NO_REGISTER = 'no register was read'
SKILL_UNIT = 'team/skills/demo/SKILL.md'
LINKED_UNIT = 'team/skills/ledger/SKILL.md'
APPLY_UNIT = 'team/tools/lint/lint_apply.py'
CROSS_UNIT = 'team/tools/lint/lint_cross.py'
VALIDATE_UNIT = 'team/tools/lint/lint_validate.py'
GATE_UNIT = 'team/tools/gate/gate.py'
END_UNIT = 'team/rules/end.md'
LONE_UNIT = 'team/tools/lone/lone.py'
LOOSE_UNIT = 'projects/writing-skill/skill/SKILL.md'
NAMED_UNIT = 'org/skills/judge/skill/SKILL.md'
NOT_A_PATH = 'A hosted service, its search skill'

REGISTER = [
    (SKILL_UNIT, 'cataloguer'),
    (LINKED_UNIT, 'reasoner'),
    (APPLY_UNIT, 'cataloguer'), (APPLY_UNIT, 'reasoner'),
    (CROSS_UNIT, 'cataloguer'), (CROSS_UNIT, 'reasoner'),
    (VALIDATE_UNIT, 'reasoner'),
    (GATE_UNIT, 'reasoner'),
    (END_UNIT, 'reasoner'),
    (LONE_UNIT, 'ghost'),
    (LOOSE_UNIT, 'cataloguer'),
    (NAMED_UNIT, 'reviewer'),
    (NOT_A_PATH, 'reviewer'),
]


def git_init(folder):
    folder.mkdir(parents=True, exist_ok=True)
    subprocess.run(['git', 'init', '-q', str(folder)], check=True, capture_output=True)


def write(path, text=''):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


class CustodyWorld(unittest.TestCase):
    """The workspace and the helpers each custody test reads; it holds no test of its own."""

    def setUp(self):
        self.jev = StandIn()
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / 'root'
        self.ledger = self.tmp / 'ledger'
        self.ledger.mkdir()
        classify(self.ledger)
        self.build_workspace()

    def tearDown(self):
        self.jev.stop()

    # -- The workspace each test reads ---------------------------------------------------------------------------

    def build_workspace(self):
        root = self.root
        team, public, dev = root / 'team', root / 'public' / 'skills', root / 'projects' / 'skills-dev'
        for repository in (team, public, dev):
            git_init(repository)
        write(team / 'skills' / 'demo' / 'SKILL.md', '# demo\n')
        write(team / 'skills' / 'demo' / 'references' / 'notes.md', 'notes\n')
        # A skill the team links to from the public repository, whose source is a third repository.
        write(public / 'ledger' / 'skill' / 'SKILL.md', '# ledger\n')
        write(public / 'ledger' / 'skill' / 'scripts' / 'capture.py', 'import os\n')
        write(dev / 'ledger' / 'skill' / 'SKILL.md', '# ledger\n')
        write(dev / 'ledger' / 'skill' / 'scripts' / 'capture.py', 'import os\n')
        write(public / 'judge' / 'skill' / 'SKILL.md', '# judge\n')
        os.symlink(os.path.join('..', '..', 'public', 'skills', 'ledger', 'skill'), str(team / 'skills' / 'ledger'))
        lint = team / 'tools' / 'lint'
        write(lint / 'lint_apply.py', 'import sys\n\nfrom paths import top\n')
        write(lint / 'lint_cross.py', 'import json\ntry:\n    import paths\nexcept ImportError:\n    paths = None\n')
        write(lint / 'paths.py', 'def top():\n    return None\n')
        write(lint / 'lint_validate.py', 'import re\n')
        gate = team / 'tools' / 'gate'
        write(gate / 'gate.py', 'import os\n')
        write(gate / 'figure.py', 'import os\n')
        write(team / 'tools' / 'lone' / 'lone.py', 'import os\n')
        write(team / 'rules' / 'end.md', 'the end\n')
        write(team / 'rules' / 'start.md', 'the start\n')
        # A skill in no git repository.
        write(root / 'projects' / 'writing-skill' / 'skill' / 'SKILL.md', '# writing\n')
        self.write_register()
        self.settings = self.tmp / 'register-keys.json'
        self.settings.write_text(json.dumps({'repositories': {
            'org/skills/': ['public/skills/', 'projects/skills-dev/']}}), encoding='utf-8')
        roster = {'rows': [{'name': name, 'group': group, 'file': str(FIXTURES / 'personas' / ('%s.md' % name))}
                           for name, group in (('cataloguer', 'library'), ('builder', 'workshop'),
                                               ('reasoner', 'workshop'), ('reviewer', 'court'))]}
        self.roster = self.tmp / 'roster.json'
        self.roster.write_text(json.dumps(roster), encoding='utf-8')

    def write_register(self, extra=()):
        self.register = self.tmp / 'register.json'
        rows = [{'unit': unit, 'custodian': who} for unit, who in list(REGISTER) + list(extra)]
        self.register.write_text(json.dumps({'rows': rows}), encoding='utf-8')

    def delegation(self, name, text, write_set=None):
        body = '---\ntitle: %s\n---\n\n%s\n' % (name, text)
        if write_set is not None:
            body += '\n## Write set\n\n%s\n' % '\n'.join(write_set)
        path = self.tmp / ('%s.md' % name)
        path.write_text(body, encoding='utf-8')
        return path

    def run_script(self, arguments, script=SCRIPT):
        done = subprocess.run([sys.executable, str(script)] + arguments, capture_output=True, text=True,
                              env=script_env(self.jev.url), timeout=120, cwd=str(self.root))
        try:
            out = json.loads(done.stdout)
        except ValueError:
            self.fail('no JSON on stdout (exit %s): %s %s' % (done.returncode, done.stdout, done.stderr))
        return done.returncode, out

    def decide(self, delegation, member, repository='team', register=True, settings=True, extra=()):
        given = ['--delegation', str(delegation), '--roster', str(self.roster), '--ledger', str(self.ledger),
                 '--session', SESSION, '--member', member, '--effort-unaided', 'medium',
                 '--forms', str(FIXTURES / 'forms.json'), '--unit-root', str(self.root),
                 '--repository', str(self.root / repository)] + KEYS
        if register:
            given += ['--register', str(self.register)]
        if settings:
            given += ['--register-keys', str(self.settings)]
        code, out = self.run_script(given + list(extra))
        self.assertEqual(code, 0, out)
        return out

    def custody(self, out):
        record, = [r for r in out['decision_records'] if r['question'] == 'd3-figure']
        held = record['exact_evidence'].get('custody')
        self.assertIsNotNone(held, 'the d3-figure record carries no custody: %s' % record['exact_evidence'])
        return held

    def pending_path(self, member):
        return self.ledger / '.pending' / SESSION / ('triage-%s-1.json' % member)

    def assert_unbound(self, out):
        self.assertEqual(out['persona']['eligible'], ['cataloguer', 'builder', 'reasoner', 'reviewer'])
        self.assertEqual(out['persona']['persona'], 'builder')
        held = self.custody(out)
        self.assertFalse(held['bound'], held)
        return held

    def assert_bound(self, out, units, candidates):
        self.assertEqual(out['persona']['eligible'], candidates)
        held = self.custody(out)
        self.assertTrue(held['bound'], held)
        self.assertEqual(sorted(held['units']), sorted(units))
        for name in set(['cataloguer', 'builder', 'reasoner', 'reviewer']) - set(candidates):
            self.assertIn(name, held['left_out'])
            self.assertIn('the part works on a unit the register records against other personas only',
                          out['persona']['excluded'][name])
        return held


class CustodyTests(CustodyWorld):

    # -- Empty: no register given ---------------------------------------------------------------------------

    def test_empty_no_register_binds_no_part_and_its_record_says_no_register_was_read(self):
        part = self.delegation('no-register', 'Add a section to the notes. MARK-BUILD',
                               ['skills/demo/references/notes.md'])
        out = self.decide(part, 'c01', register=False)
        held = self.assert_unbound(out)
        self.assertIn(NO_REGISTER, held['register'])
        data = json.loads(self.pending_path('c01').read_text(encoding='utf-8'))
        d3, = [r for r in data['decision_records']['value'] if r['question'] == 'd3-figure']
        self.assertIn(NO_REGISTER, d3['exact_evidence']['custody']['register'])

    # -- Likeness ---------------------------------------------------------------------------------------------

    def test_a_writer_inside_a_skill_s_folder_naming_no_unit_is_bound_to_its_custodians(self):
        part = self.delegation('skill-folder', 'Add a section to the notes. MARK-BUILD',
                               ['skills/demo/references/notes.md'])
        out = self.decide(part, 'c02')
        held = self.assert_bound(out, [SKILL_UNIT], ['cataloguer'])
        self.assertEqual(held['reached_by'][SKILL_UNIT], 'write set')
        self.assertEqual(out['persona']['units_named'], [])
        self.assertEqual(out['persona']['persona'], 'cataloguer')

    def test_a_read_only_part_whose_text_names_a_unit_is_not_bound(self):
        for member, write_set in (('c03', None), ('c04', ['none'])):
            part = self.delegation('read-only-%s' % member, 'Read `%s` and report its sections. MARK-BUILD'
                                   % SKILL_UNIT, write_set)
            out = self.decide(part, member)
            held = self.assert_unbound(out)
            self.assertEqual(held['units'], [])

    def test_likeness_a_writer_whose_text_names_a_unit_is_bound_to_it(self):
        part = self.delegation('named', 'Bring `%s` into line with the notes. MARK-BUILD' % SKILL_UNIT,
                               ['elsewhere/notes.md'])
        out = self.decide(part, 'c05')
        held = self.assert_bound(out, [SKILL_UNIT], ['cataloguer'])
        self.assertEqual(held['reached_by'][SKILL_UNIT], 'text')

    def test_a_write_to_a_script_unit_is_bound_to_its_custodians(self):
        part = self.delegation('apply', 'Fix the apply step. MARK-BUILD', ['tools/lint/lint_apply.py'])
        out = self.decide(part, 'c06')
        self.assert_bound(out, [APPLY_UNIT], ['cataloguer', 'reasoner'])

    def test_a_write_to_a_module_two_units_import_is_bound_to_the_custodians_of_both(self):
        part = self.delegation('paths', 'Fix the path helper. MARK-BUILD', ['tools/lint/paths.py'])
        out = self.decide(part, 'c07')
        held = self.assert_bound(out, [APPLY_UNIT, CROSS_UNIT], ['cataloguer', 'reasoner'])
        self.assertEqual(held['custodians'][APPLY_UNIT], ['cataloguer', 'reasoner'])
        self.assertEqual(held['custodians'][CROSS_UNIT], ['cataloguer', 'reasoner'])

    def test_a_file_sharing_a_folder_with_units_that_do_not_import_it_is_not_bound(self):
        for member, write_set in (('c08', ['rules/start.md']), ('c09', ['tools/gate/figure.py'])):
            part = self.delegation('beside-%s' % member, 'Tidy the file. MARK-BUILD', write_set)
            out = self.decide(part, member)
            held = self.assert_unbound(out)
            self.assertEqual(held['units'], [])

    def test_a_write_in_the_source_repository_is_bound_through_the_link_and_the_repository_names(self):
        part = self.delegation('capture', 'Change the capture. MARK-BUILD', ['ledger/skill/scripts/capture.py'])
        out = self.decide(part, 'c10', repository='projects/skills-dev')
        held = self.assert_bound(out, [LINKED_UNIT], ['reasoner'])
        self.assertEqual(held['reached_by'][LINKED_UNIT], 'write set')

    def test_likeness_without_the_repository_names_the_source_repository_is_not_bound(self):
        part = self.delegation('capture-unnamed', 'Change the capture. MARK-BUILD',
                               ['ledger/skill/scripts/capture.py'])
        out = self.decide(part, 'c11', repository='projects/skills-dev', settings=False)
        self.assert_unbound(out)

    def test_a_unit_named_by_its_repository_name_reaches_the_folders_that_name_stands_for(self):
        part = self.delegation('judge', 'Change the judge. MARK-BUILD', ['judge/skill/SKILL.md'])
        out = self.decide(part, 'c12', repository='public/skills')
        self.assert_bound(out, [NAMED_UNIT], ['reviewer'])

    def test_a_change_to_a_unit_in_no_repository_goes_back_as_a_finding(self):
        part = self.delegation('loose', 'Change the writing skill\'s parser. MARK-BUILD MARK-CODE',
                               ['writing-skill/skill/SKILL.md'])
        out = self.decide(part, 'c13', repository='projects')
        self.assertIsNone(out['persona']['persona'])
        held = self.custody(out)
        self.assertTrue(held['bound'], held)
        self.assertEqual(held['no_repository'], [LOOSE_UNIT])
        answer = out['persona']['answer']
        self.assertTrue(answer.startswith('none adequate ('), answer)
        self.assertIn(LOOSE_UNIT, answer)
        self.assertIn('no git repository', answer)
        # A build part whose form's builder is not its custodian: the builder finding is named too.
        self.assertIn('builder', answer)
        self.assertIn('the register must name builder as a custodian', answer)

    def test_a_bound_part_with_no_eligible_custodian_goes_back_naming_the_units_and_custodians(self):
        part = self.delegation('lone', 'Fix the lone tool. MARK-BUILD', ['tools/lone/lone.py'])
        out = self.decide(part, 'c14')
        self.assertEqual(out['persona']['eligible'], [])
        self.assertIsNone(out['persona']['persona'])
        held = self.custody(out)
        self.assertTrue(held['bound'], held)
        answer = out['persona']['answer']
        self.assertTrue(answer.startswith('none adequate ('), answer)
        self.assertIn(LONE_UNIT, answer)
        self.assertIn('ghost', answer)

    def test_a_code_change_whose_builder_is_not_the_custodian_goes_back_as_a_finding_naming_the_builder(self):
        part = self.delegation('validate', 'Change how the validator reads links. MARK-BUILD MARK-CODE',
                               ['tools/lint/lint_validate.py'])
        out = self.decide(part, 'c15')
        self.assertEqual(out['form']['form'], 'code')
        self.assertIsNone(out['persona']['persona'])
        answer = out['persona']['answer']
        self.assertTrue(answer.startswith('none adequate ('), answer)
        for text in ('builder', VALIDATE_UNIT, 'reasoner', 'the register must name builder as a custodian'):
            self.assertIn(text, answer)
        # No other custodian takes the builder's place: no persona Choice is asked.
        self.assertFalse([body for body in self.jev.seen if list(body['questions']) == ['persona']])
        self.assertNotIn('triage_persona', json.loads(self.pending_path('c15').read_text(encoding='utf-8')))

    def test_the_same_code_change_with_the_builder_a_custodian_goes_to_the_builder(self):
        self.write_register(extra=[(VALIDATE_UNIT, 'builder')])
        part = self.delegation('validate-kept', 'Change how the validator reads links. MARK-BUILD MARK-CODE',
                               ['tools/lint/lint_validate.py'])
        out = self.decide(part, 'c16')
        self.assert_bound(out, [VALIDATE_UNIT], ['builder', 'reasoner'])
        self.assertEqual(out['persona']['persona'], 'builder')

    def test_the_same_bound_part_from_two_senders_gets_the_same_candidates_and_figure(self):
        part = self.delegation('senders', 'Fix the apply step. MARK-BUILD', ['tools/lint/lint_apply.py'])
        first = self.decide(part, 'c17', extra=['--parent-persona', 'cataloguer'])
        second = self.decide(part, 'c18', extra=['--parent-persona', 'builder'])
        self.assertEqual(first['persona']['eligible'], second['persona']['eligible'])
        self.assertEqual(first['persona']['persona'], second['persona']['persona'])
        self.assertEqual(self.custody(first), self.custody(second))

    def test_a_unit_that_is_no_path_is_reached_only_by_a_writer_naming_it(self):
        part = self.delegation('service', 'Change the settings of %s. MARK-BUILD' % NOT_A_PATH, ['notes/service.md'])
        out = self.decide(part, 'c19')
        self.assert_bound(out, [NOT_A_PATH], ['reviewer'])

    def test_an_unreadable_repository_names_setting_cannot_run(self):
        part = self.delegation('bad-setting', 'Fix the apply step. MARK-BUILD', ['tools/lint/lint_apply.py'])
        bad = self.tmp / 'bad.json'
        bad.write_text(json.dumps({'repositories': {'org/skills/': 'public/skills/'}}), encoding='utf-8')
        code, out = self.run_script(['--delegation', str(part), '--roster', str(self.roster), '--ledger',
                                     str(self.ledger), '--session', SESSION, '--member', 'c20', '--effort-unaided',
                                     'medium', '--unit-root', str(self.root), '--repository', str(self.root / 'team'),
                                     '--register', str(self.register), '--register-keys', str(bad)] + KEYS)
        self.assertEqual(code, 2, out)
        self.assertIn('bad.json', out['error'])
        self.assertFalse(self.pending_path('c20').exists())

    # -- A persona override to a persona the rule left out --------------------------------------------------

    def override(self, member, persona):
        return self.run_script(['--pending', str(self.pending_path(member)), '--decision', 'd3-figure', '--persona',
                                persona, '--parent-persona', 'lead', '--reason', 'the parent prefers it'],
                               script=OVERRIDE)

    def test_a_persona_override_to_a_persona_the_custodian_rule_left_out_is_refused(self):
        part = self.delegation('override', 'Fix the apply step. MARK-BUILD', ['tools/lint/lint_apply.py'])
        out = self.decide(part, 'c21')
        self.assertEqual(out['persona']['persona'], 'cataloguer')
        before = self.pending_path('c21').read_text(encoding='utf-8')
        code, refused = self.override('c21', 'builder')
        self.assertEqual(code, 1, refused)
        self.assertIn('custod', refused['error'])
        self.assertEqual(self.pending_path('c21').read_text(encoding='utf-8'), before)

    def test_likeness_a_persona_override_to_another_custodian_is_recorded(self):
        part = self.delegation('override-ok', 'Fix the apply step. MARK-BUILD', ['tools/lint/lint_apply.py'])
        self.decide(part, 'c22')
        code, done = self.override('c22', 'reasoner')
        self.assertEqual(code, 0, done)
        self.assertEqual(done['override']['persona_chosen'], 'reasoner')


if __name__ == '__main__':
    unittest.main()
