"""Every script with a command line exits alike on --help and on an argument it cannot read (return dry run 16):
--help prints the script's own docstring, which names each exit code, and exits 0; an argument it cannot read exits 1,
named on standard error, with standard output left empty.

Run from the skill's folder:  python3 -m unittest discover -s tests
"""

import os
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / 'skill' / 'scripts'
LIBRARIES = ('arguments.py', 'call_context.py', 'check_authorship.py', 'check_frontmatter.py', 'check_ledger.py',
             'check_write_set.py', 'ledger_lookup.py', 'results.py')


def commands():
    return [path for path in sorted(SCRIPTS.glob('*.py')) if path.name not in LIBRARIES]


def run(script, *arguments):
    env = dict(os.environ)
    for name in ('SUBAGENT_LEDGER_DIR', 'SUBAGENT_LEDGER_SESSION'):
        env.pop(name, None)
    return subprocess.run([sys.executable, str(script)] + list(arguments), input='', capture_output=True, text=True,
                          env=env, timeout=60)


class Exits(unittest.TestCase):

    def test_every_script_has_a_command_line_but_the_libraries(self):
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
                self.assertEqual(done.stdout, '')
                self.assertTrue(done.stderr.strip(), 'the error is named on standard error')


if __name__ == '__main__':
    unittest.main()
