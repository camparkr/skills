"""Every script with a command line exits alike on --help and on an argument it cannot read (dry runs 18 and 20):
--help prints the script's own docstring, which names each exit code, and exits 0; an argument it cannot read exits 1,
with the triage's error object on standard output. The rule has one home, the return skill's arguments.py, which the
triage reads through common.read_arguments(), as dependence runs: triage, then return, then ledger.

Run from the skill's folder:  python3 -m unittest discover -s tests
"""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / 'skill' / 'scripts'
LIBRARIES = ('common.py',)
sys.path.insert(0, str(SCRIPTS))
import common  # noqa: E402  The return skill, found as the scripts find it, wherever it sits.


def commands():
    return [path for path in sorted(SCRIPTS.glob('*.py')) if path.name not in LIBRARIES]


def run(script, *arguments):
    env = dict(os.environ)
    for name in ('SUBAGENT_LEDGER_DIR', 'SUBAGENT_LEDGER_SESSION'):
        env.pop(name, None)
    return subprocess.run([sys.executable, str(script)] + list(arguments), input='', capture_output=True, text=True,
                          env=env, timeout=60)


class Exits(unittest.TestCase):

    def test_every_script_has_a_command_line_but_the_library(self):
        self.assertEqual([path.name for path in sorted(SCRIPTS.glob('*.py')) if '__main__' not in
                          path.read_text(encoding='utf-8')], list(LIBRARIES))

    def test_help_prints_the_docstring_naming_each_exit_code_and_exits_0(self):
        for script in commands():
            with self.subTest(script=script.name):
                done = run(script, '--help')
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn('Exit codes:', done.stdout)

    def test_an_argument_a_script_cannot_read_exits_1(self):
        for script in commands():
            with self.subTest(script=script.name):
                done = run(script, '--no-such-option')
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                self.assertEqual(json.loads(done.stdout), {'error': 'the arguments could not be read'})

    def test_the_exit_rule_has_one_home_the_return_skills_arguments_py(self):
        held = [path.name for folder in (SCRIPTS, common.return_scripts()) for path in sorted(folder.glob('*.py'))
                if 'except SystemExit' in path.read_text(encoding='utf-8')]
        self.assertEqual(held, ['arguments.py'])


if __name__ == '__main__':
    unittest.main()
