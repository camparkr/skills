"""Where the triage skill's scripts find the ledger and return skills with no variable naming them, and the
front-matter validator the brief names.

The skills ship in two layouts, and the scripts must find each other in each:

  * camparkr/skills': <root>/<skill>/skill/;
  * an install: each skill's runtime folder at <skills>/<skill>/.

So a script looks for another skill's scripts folder in two places, one per layout, beside its own skill's runtime
folder: <its parent>/<other>/scripts and <its grandparent>/<other>/skill/scripts (places()). Each case copies this
skill's scripts folder into a layout in a temporary folder, since a link would resolve back to this checkout. The
other skills there are stand-ins holding only the files the lookup reads. The pairs:

  * empty: no ledger skill (or return skill) in any layout and no variable set: exit 2, naming every place tried,
    never a traceback and never exit 0;
  * likeness: a `subagent-ledger` (or `subagent-return`) folder beside the skill that holds none of the files the
    lookup reads is not taken: the real one is found where it exists, and the script exits 2 where it does not. In an
    install the decoy stands where the real one would, so only the second half applies there;
  * the validator: a relative script path in the ledger folder's `return_check.validator` is resolved against the
    ledger folder in the brief; an absolute one is written as given.

The ledger skill is found through the return skill: its ledger_lookup.py is the lookup's one home. So a layout that
looks for the ledger holds a return skill too, a stand-in with the real ledger_lookup.py, and a layout with no return
skill names the places the return skill was looked for.

The validator test runs this checkout's brief.py, which finds the ledger and return skills as it always does:
SUBAGENT_LEDGER_SCRIPTS and SUBAGENT_RETURN_SCRIPTS where they are set, else beside this skill.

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
FIXTURES = HERE / 'fixtures'
BRIEF_FIXTURES = FIXTURES / 'brief'
PERSONA = BRIEF_FIXTURES / 'personas' / 'builder' / 'builder.md'
TRIAGE, LEDGER, RETURN = 'subagent-triage', 'subagent-ledger', 'subagent-return'
VARIABLES = ('SUBAGENT_LEDGER_SCRIPTS', 'SUBAGENT_LEDGER_DIR', 'SUBAGENT_LEDGER_SESSION', 'SUBAGENT_RETURN_SCRIPTS')
SESSION = '0e0e0e0e-1111-4222-8333-555555555555'
sys.path.insert(0, str(SCRIPTS))
import common  # noqa: E402  The return skill, found as the scripts find it, wherever it sits.
LEDGER_LOOKUP = common.return_scripts() / 'ledger_lookup.py'
# Each layout's runtime folder for a skill, under the layout's root.
LAYOUTS = (('camparkr/skills', lambda root, skill: root / skill / 'skill'),
           ('an install', lambda root, skill: root / skill))
INSTALL = 'an install'


def places(runtime, other):
    """The places a script in the runtime folder `runtime` looks for the skill `other`'s scripts folder, one for each
    layout: an install's and camparkr/skills'."""
    return [runtime.parent / other / 'scripts', runtime.parent.parent / other / 'skill' / 'scripts']


def bare_env():
    env = dict(os.environ)
    for name in VARIABLES:
        env.pop(name, None)
    return env


def stand_in_ledger(scripts):
    """A ledger skill's scripts folder holding only the two files the lookup reads."""
    scripts.mkdir(parents=True)
    (scripts / 'ledger.py').write_text('', encoding='utf-8')
    (scripts / 'kinds.json').write_text('{"kinds": []}\n', encoding='utf-8')


def stand_in_return(scripts):
    """A return skill's scripts folder holding only the two files the lookup reads, the real ledger_lookup.py, which
    the triage finds the ledger skill with, and the real arguments.py, which reads the triage's command lines."""
    scripts.mkdir(parents=True)
    (scripts / 'output_section.py').write_text('', encoding='utf-8')
    shutil.copy2(str(LEDGER_LOOKUP), str(scripts / 'ledger_lookup.py'))
    shutil.copy2(str(LEDGER_LOOKUP.parent / 'arguments.py'), str(scripts / 'arguments.py'))
    (scripts.parent / 'references').mkdir()
    (scripts.parent / 'references' / 'brief-instruction.md').write_text('', encoding='utf-8')


def decoy(scripts):
    """A scripts folder where another skill's would be, holding none of the files the lookup reads."""
    scripts.mkdir(parents=True)
    (scripts / 'README.md').write_text('Not the skill these scripts look for.\n', encoding='utf-8')


class Layouts(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='triage-paths-')).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)

    def layout(self, name, make):
        """(the root, this skill's runtime folder) of this skill's scripts copied into the layout `name`. Each root
        sits two folders below a folder of its own, so every place the lookup tries, even from an install, falls
        inside this test's temporary folder."""
        root = Path(tempfile.mkdtemp(dir=str(self.tmp))) / 'within' / 'root'
        runtime = make(root, TRIAGE)
        shutil.copytree(str(SCRIPTS), str(runtime / 'scripts'), ignore=shutil.ignore_patterns('__pycache__'))
        return root, runtime

    def run_script(self, runtime, name, arguments):
        """(exit code, standard output and error together) of a copied script, with no variable set."""
        done = subprocess.run([sys.executable, str(runtime / 'scripts' / name)] + arguments, capture_output=True,
                              text=True, env=bare_env(), cwd=str(self.tmp), timeout=120)
        return done.returncode, done.stdout + done.stderr

    def probe(self, runtime, statement):
        """What a copied module prints, imported from its layout with no variable set."""
        code = 'import sys; sys.path.insert(0, %r); %s' % (str(runtime / 'scripts'), statement)
        done = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=bare_env(),
                              cwd=str(self.tmp), timeout=60)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout.strip()

    def decide(self, runtime):
        return self.run_script(runtime, 'decide.py', [
            '--delegation', str(FIXTURES / 'part-build.md'), '--roster', str(FIXTURES / 'roster-two.yaml'),
            '--ledger', str(self.tmp / 'ledger-folder'), '--session', SESSION, '--member', 'm1',
            '--effort-unaided', 'medium'])

    def brief(self, runtime):
        return self.run_script(runtime, 'brief.py', [
            '--out', str(self.tmp / 'briefs' / 'm1-1.md'), '--member', 'm1', '--attempt', '1', '--persona', 'builder',
            '--persona-file', str(PERSONA), '--kind', 'build', '--task', 'a-task',
            '--body', str(BRIEF_FIXTURES / 'task-plain.md'), '--write-set', 'none'])

    def assertCannotRun(self, code, said, tried):
        self.assertNotIn('Traceback', said)
        self.assertEqual(code, 2, said)
        for place in tried:
            self.assertIn(str(place), said, 'the place %s is not named' % place)

    # -- The ledger skill, as decide.py finds it ----------------------------------------------------------------------

    def test_empty_no_ledger_in_any_layout_exits_2_naming_every_place_tried(self):
        for name, make in LAYOUTS:
            with self.subTest(layout=name):
                root, runtime = self.layout(name, make)
                stand_in_return(make(root, RETURN) / 'scripts')
                code, said = self.decide(runtime)
                self.assertCannotRun(code, said, places(runtime, LEDGER))

    def test_empty_no_return_skill_the_ledger_is_looked_for_through_exits_2_naming_its_places(self):
        for name, make in LAYOUTS:
            with self.subTest(layout=name):
                root, runtime = self.layout(name, make)
                stand_in_ledger(make(root, LEDGER) / 'scripts')
                code, said = self.decide(runtime)
                self.assertCannotRun(code, said, places(runtime, RETURN))

    def test_likeness_a_ledger_folder_without_its_files_is_not_taken(self):
        for name, make in LAYOUTS:
            with self.subTest(layout=name, real='none'):
                root, runtime = self.layout(name, make)
                stand_in_return(make(root, RETURN) / 'scripts')
                for place in places(runtime, LEDGER):
                    decoy(place)
                code, said = self.decide(runtime)
                self.assertCannotRun(code, said, places(runtime, LEDGER))
            if name == INSTALL:
                continue
            with self.subTest(layout=name, real='its own place'):
                root, runtime = self.layout(name, make)
                stand_in_return(make(root, RETURN) / 'scripts')
                decoy(places(runtime, LEDGER)[0])
                real = make(root, LEDGER) / 'scripts'
                stand_in_ledger(real)
                self.assertEqual(self.probe(runtime, 'import common; print(common.ledger_scripts())'), str(real))

    # -- The return skill, as brief.py finds it -----------------------------------------------------------------------

    def test_empty_no_return_skill_in_any_layout_exits_2_naming_every_place_tried(self):
        for name, make in LAYOUTS:
            with self.subTest(layout=name):
                root, runtime = self.layout(name, make)
                stand_in_ledger(make(root, LEDGER) / 'scripts')
                code, said = self.brief(runtime)
                self.assertCannotRun(code, said, places(runtime, RETURN))
                self.assertFalse((self.tmp / 'briefs' / 'm1-1.md').exists(), 'no brief is written')

    def test_likeness_a_return_folder_without_its_files_is_not_taken(self):
        for name, make in LAYOUTS:
            with self.subTest(layout=name, real='none'):
                root, runtime = self.layout(name, make)
                stand_in_ledger(make(root, LEDGER) / 'scripts')
                for place in places(runtime, RETURN):
                    decoy(place)
                code, said = self.brief(runtime)
                self.assertCannotRun(code, said, places(runtime, RETURN))
            if name == INSTALL:
                continue
            with self.subTest(layout=name, real='its own place'):
                root, runtime = self.layout(name, make)
                decoy(places(runtime, RETURN)[0])
                real = make(root, RETURN) / 'scripts'
                stand_in_return(real)
                self.assertEqual(self.probe(runtime, 'import common; print(common.return_scripts())'), str(real))


class Validator(unittest.TestCase):
    """The validator the brief names: a relative script path read against the ledger folder, an absolute one as
    given, so a member reading its brief gets a command it can run from its own folder."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='triage-validator-')).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)

    def written(self, validator):
        """The brief written with the ledger's validator set to `validator`."""
        case = Path(tempfile.mkdtemp(dir=str(self.tmp)))
        ledger = case / 'ledger'
        shutil.copytree(str(BRIEF_FIXTURES / 'ledger'), str(ledger))
        config = json.loads((ledger / 'config.json').read_text(encoding='utf-8'))
        config['return_check']['validator'] = validator
        (ledger / 'config.json').write_text(json.dumps(config), encoding='utf-8')
        body = case / 'task.md'
        body.write_text('Refresh the monthly export.\n', encoding='utf-8')
        out = case / 'briefs' / 'm1-1.md'
        env = dict(os.environ)
        env.pop('SUBAGENT_LEDGER_DIR', None)
        done = subprocess.run([sys.executable, str(SCRIPTS / 'brief.py'), '--out', str(out), '--member', 'm1',
                               '--attempt', '1', '--persona', 'builder', '--persona-file', str(PERSONA),
                               '--kind', 'build', '--task', 'a-task', '--body', str(body), '--write-set', 'none',
                               '--ledger', str(ledger)], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return ledger, out.read_text(encoding='utf-8')

    def test_validator_a_relative_script_is_read_against_the_ledger_folder_and_an_absolute_one_as_given(self):
        ledger, text = self.written('python3 tools/validate.py')
        self.assertIn('`python3 %s`' % (ledger / 'tools' / 'validate.py'), text)
        self.assertNotIn('`python3 tools/validate.py`', text)
        _ledger, text = self.written('python3 /opt/checker/validate.py')
        self.assertIn('`python3 /opt/checker/validate.py`', text)


class OneHome(unittest.TestCase):
    """A function two skills need has one home, and dependence runs one way: the triage calls the return skill's and
    the ledger skill's functions there, and keeps no copy. The ledger lookup's home is the return skill's
    ledger_lookup.py, and the time parse's the ledger skill's ledger.py."""

    def scripts(self):
        return dict((path.name, path.read_text(encoding='utf-8')) for path in sorted(SCRIPTS.glob('*.py')))

    def test_one_home_the_triage_keeps_no_ledger_lookup_of_its_own(self):
        for name, text in self.scripts().items():
            self.assertNotIn("'subagent-ledger'", text, '%s names where the ledger skill sits' % name)

    def test_one_home_the_triage_keeps_no_time_parse_of_its_own(self):
        for name, text in self.scripts().items():
            self.assertNotIn('fromisoformat', text, '%s parses a time itself' % name)


if __name__ == '__main__':
    unittest.main()
