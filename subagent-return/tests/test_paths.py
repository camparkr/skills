"""Where the return skill's scripts find the ledger skill with no variable naming it, and where check 2 finds the
front-matter validator.

The skills ship in two layouts, and the scripts must find the ledger in each:

  * camparkr/skills': <root>/<skill>/skill/;
  * an install: each skill's runtime folder at <skills>/<skill>/.

So call_context.py looks for the ledger's scripts folder in two places, one per layout, beside this skill's runtime
folder: <its parent>/subagent-ledger/scripts and <its grandparent>/subagent-ledger/skill/scripts (places()). Each
case copies this skill's scripts folder into a layout in a temporary folder, since a link would resolve back to this
checkout. The ledger there is a stand-in holding only the files the lookup reads and the modules call_context.py
imports. The pairs:

  * empty: no ledger in any layout and no variable set: return_check.py exits 2, naming every place tried, never
    with a traceback and never with exit 0;
  * likeness: a `subagent-ledger` folder beside the skill that holds no ledger.py or kinds.json is not taken: the real
    one is found where it exists, and the script exits 2 where it does not. In an install the decoy stands where the
    real one would, so only the second half applies there;
  * the validator: a relative script path in `return_check.validator` is resolved against the ledger folder; an
    absolute one is run as given; a command whose script is missing reads `not_checkable`, with the path in its
    reason.

The validator test imports this checkout's check 2, which finds the ledger as call_context.py always does:
SUBAGENT_LEDGER_SCRIPTS where it is set, else beside this skill. It reads one member's written files through a
stand-in for the call, so it needs no transcript, worktree or hook.

Run from the skill's folder:  python3 -m unittest discover -s tests
"""

import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import world
from world import BAD_FRONT, GOOD_FRONT

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / 'skill' / 'scripts'
RETURN, LEDGER = 'subagent-return', 'subagent-ledger'
VARIABLES = ('SUBAGENT_LEDGER_SCRIPTS', 'SUBAGENT_LEDGER_DIR', 'SUBAGENT_LEDGER_SESSION')
# Each layout's runtime folder for a skill, under the layout's root.
LAYOUTS = (('camparkr/skills', lambda root, skill: root / skill / 'skill'),
           ('an install', lambda root, skill: root / skill))
INSTALL = 'an install'


def places(runtime):
    """The places a script in the runtime folder `runtime` looks for the ledger's scripts folder, one for each
    layout: an install's and camparkr/skills'."""
    return [runtime.parent / LEDGER / 'scripts', runtime.parent.parent / LEDGER / 'skill' / 'scripts']


def bare_env():
    env = dict(os.environ)
    for name in VARIABLES:
        env.pop(name, None)
    return env


def stand_in_ledger(scripts):
    """A ledger skill's scripts folder holding the two files the lookup reads, and empty modules for the three
    call_context.py imports."""
    scripts.mkdir(parents=True)
    for name in ('ledger.py', 'capture_claude_code.py', 'transcripts.py'):
        (scripts / name).write_text('', encoding='utf-8')
    (scripts / 'kinds.json').write_text('{"kinds": []}\n', encoding='utf-8')


def decoy(scripts):
    """A scripts folder where the ledger's would be, holding none of the files the lookup reads."""
    scripts.mkdir(parents=True)
    (scripts / 'README.md').write_text('Not the ledger skill.\n', encoding='utf-8')


class Layouts(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='return-paths-')).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)

    def layout(self, make):
        """(the root, this skill's runtime folder) of this skill's scripts copied into a layout. Each root sits two
        folders below a folder of its own, so every place the lookup tries, even from an install, falls inside this
        test's temporary folder."""
        root = Path(tempfile.mkdtemp(dir=str(self.tmp))) / 'within' / 'root'
        runtime = make(root, RETURN)
        shutil.copytree(str(SCRIPTS), str(runtime / 'scripts'), ignore=shutil.ignore_patterns('__pycache__'))
        return root, runtime

    def return_check(self, runtime):
        """(exit code, standard output and error together) of the copied return_check.py, with no variable set."""
        done = subprocess.run([sys.executable, str(runtime / 'scripts' / 'return_check.py')], input='{}',
                              capture_output=True, text=True, env=bare_env(), cwd=str(self.tmp), timeout=60)
        return done.returncode, done.stdout + done.stderr

    def found(self, runtime):
        """The ledger module the copied call_context.py imports, with no variable set."""
        code = 'import sys; sys.path.insert(0, %r); import call_context; print(call_context.ledger.__file__)' % (
            str(runtime / 'scripts'))
        done = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=bare_env(),
                              cwd=str(self.tmp), timeout=60)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout.strip()

    def assertCannotRun(self, code, said, tried):
        self.assertNotIn('Traceback', said)
        self.assertEqual(code, 2, said)
        for place in tried:
            self.assertIn(str(place), said, 'the place %s is not named' % place)

    def test_empty_no_ledger_in_any_layout_exits_2_naming_every_place_tried(self):
        for name, make in LAYOUTS:
            with self.subTest(layout=name):
                _root, runtime = self.layout(make)
                code, said = self.return_check(runtime)
                self.assertCannotRun(code, said, places(runtime))

    def test_likeness_a_ledger_folder_without_its_files_is_not_taken(self):
        for name, make in LAYOUTS:
            with self.subTest(layout=name, real='none'):
                _root, runtime = self.layout(make)
                for place in places(runtime):
                    decoy(place)
                code, said = self.return_check(runtime)
                self.assertCannotRun(code, said, places(runtime))
            if name == INSTALL:
                continue
            with self.subTest(layout=name, real='its own place'):
                root, runtime = self.layout(make)
                decoy(places(runtime)[0])
                real = make(root, LEDGER) / 'scripts'
                stand_in_ledger(real)
                self.assertEqual(self.found(runtime), str(real / 'ledger.py'))


class Member(object):
    """A member's call as check 2 reads it: the files its transcript shows it wrote, with no worktree."""
    writer = False

    def __init__(self, folder, root, paths, settings):
        self.folder, self.root, self.paths, self.settings = folder, root, paths, settings

    def write_problem(self):
        return None

    def written(self):
        return [str(path) for path in self.paths]


class Validator(unittest.TestCase):
    """Check 2's validator: a relative script path read against the ledger folder, so the setting holds on any
    machine that keeps the validator in the same place beside the ledger folder."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='return-validator-')).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.ledger = self.tmp / 'ledger'
        (self.ledger / 'tools').mkdir(parents=True)
        shutil.copy(str(world.VALIDATOR), str(self.ledger / 'tools' / 'validator.py'))
        self.work = self.tmp / 'work'
        self.work.mkdir()
        self.good = self.work / 'good.md'
        self.good.write_text(GOOD_FRONT, encoding='utf-8')
        self.bad = self.work / 'bad.md'
        self.bad.write_text(BAD_FRONT, encoding='utf-8')
        self.python = shlex.quote(sys.executable)

    def check(self, command, path):
        """Check 2's result for a member that wrote `path`, with the validator `command`."""
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        import check_frontmatter
        return check_frontmatter.run(Member(self.ledger, self.work, [path], {'validator': command}))

    def test_validator_a_relative_script_is_read_against_the_ledger_folder_and_an_absolute_one_as_given(self):
        relative = '%s tools/validator.py' % self.python
        absolute = '%s %s' % (self.python, shlex.quote(str(self.ledger / 'tools' / 'validator.py')))
        for command in (relative, absolute):
            with self.subTest(command=command):
                self.assertEqual(self.check(command, self.good)['result'], 'pass')
                found = self.check(command, self.bad)
                self.assertEqual(found['result'], 'fail', found)
                self.assertIn("Missing required field: 'type'", found['reason'])

    def test_validator_a_command_whose_script_is_missing_reads_not_checkable_naming_it(self):
        found = self.check('%s tools/absent.py' % self.python, self.good)
        self.assertEqual(found['result'], 'not_checkable', found)
        self.assertIn(str(self.ledger / 'tools' / 'absent.py'), found['reason'])


class OneHome(unittest.TestCase):
    """A function two scripts or two skills need has one home: the ledger lookup's is this skill's ledger_lookup.py,
    `shown`'s is results.py and the time parse's is the ledger skill's ledger.py. No other script keeps a copy."""

    def scripts(self):
        return dict((path.name, path.read_text(encoding='utf-8')) for path in sorted(SCRIPTS.glob('*.py')))

    def test_one_home_only_ledger_lookup_names_where_the_ledger_skill_sits(self):
        naming = sorted(name for name, text in self.scripts().items() if "'subagent-ledger'" in text)
        self.assertEqual(naming, ['ledger_lookup.py'])

    def test_one_home_shown_is_defined_in_results_alone(self):
        defining = sorted(name for name, text in self.scripts().items() if '\ndef shown(' in text)
        self.assertEqual(defining, ['results.py'])

    def test_one_home_no_script_parses_a_time_itself(self):
        for name, text in self.scripts().items():
            self.assertNotIn('fromisoformat', text, '%s parses a time itself' % name)


if __name__ == '__main__':
    unittest.main()
