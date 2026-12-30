"""The skill's scripts write nothing: nothing in the project they read, and nothing in the skill folder, not even
Python's bytecode cache.

A script that imports a sibling module, such as show.py importing secrets_mask.py, would leave __pycache__ in
skill/scripts/ unless it switches bytecode off first. Each script sets sys.dont_write_bytecode before such an import.
The test runs every script on a scratch copy of skill/ and a scratch project, with nothing in the environment that
switches bytecode off, and compares every file before and after. The control removes the setting from a second copy
and expects __pycache__ to appear, so the check can fail.
"""

import sys

sys.dont_write_bytecode = True

import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import unittest  # noqa: E402

import make_fixtures  # noqa: E402
from support import SCRIPTS, SKILL, ScratchCase  # noqa: E402

SETTING = "sys.dont_write_bytecode = True\n"
AGENT = ".claude/agents/licence-lister.md"
HOOK = json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}, "agent_type": "agent-identity-reviewer"})
RECORD = json.dumps({"files": []})
# Each script with arguments that take it through its work, its standard input and its exit code.
RUNS = [
    ("find.py", ["{project}"], None, 0),
    ("show.py", ["{agent}"], None, 0),
    ("access.py", ["{agent}", "--harness", "Claude Code"], None, 0),
    ("check.py", ["{agent}", "--harness", "Claude Code"], None, 0),
    ("report.py", ["{project}"], RECORD, 1),
    ("guard.py", [], HOOK, 2),
    *((script, ["--help"], None, 0) for script in ("find.py", "show.py", "access.py", "check.py", "report.py", "guard.py")),
]


class TestWritesNothing(ScratchCase):
    def setUp(self):
        super().setUp()
        self.shop = self.project("r1")

    def scratch_skill(self, name):
        """A copy of skill/ without any cache the real folder might hold."""
        return shutil.copytree(SKILL, self.tmp / name, ignore=shutil.ignore_patterns("__pycache__"))

    def run_all(self, skill):
        """Run every script in a copy of the skill, from the project's folder, with bytecode left on."""
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX")}
        for script, args, stdin, code in RUNS:
            args = [arg.format(project=self.shop, agent=self.shop / AGENT) for arg in args]
            proc = subprocess.run([sys.executable, str(skill / "scripts" / script), *args], input=stdin, env=env,
                                  capture_output=True, text=True, cwd=self.shop, timeout=60)
            self.assertEqual(proc.returncode, code, f"{script} {args}: {proc.stderr}")

    def test_every_script_is_run(self):
        """agentfile.py and secrets_mask.py are only imported, and the others import them."""
        self.assertEqual({script for script, *_ in RUNS} | {"agentfile.py", "secrets_mask.py"},
                         {path.name for path in SCRIPTS.glob("*.py")})

    def test_every_script_sets_it_before_a_sibling_import(self):
        siblings = "|".join(sorted(path.stem for path in SCRIPTS.glob("*.py")))
        importing = 0
        for path in sorted(SCRIPTS.glob("*.py")):
            text = path.read_text(encoding="utf-8")
            first = re.search(rf"(?m)^\s*(?:import|from) (?:{siblings})\b", text)
            if first:
                importing += 1
                with self.subTest(script=path.name):
                    self.assertIn(SETTING, text[: first.start()], f"{path.name} imports a sibling first")
        self.assertGreaterEqual(importing, 5)

    def test_nothing_changes(self):
        copy = self.scratch_skill("skill")
        before = make_fixtures.manifest(copy), make_fixtures.manifest(self.shop)
        self.run_all(copy)
        self.assertEqual((make_fixtures.manifest(copy), make_fixtures.manifest(self.shop)), before)

    def test_control_without_the_setting(self):
        copy = self.scratch_skill("skill")
        for path in (copy / "scripts").glob("*.py"):
            path.write_text(path.read_text(encoding="utf-8").replace(SETTING, ""), encoding="utf-8")
        before = make_fixtures.manifest(copy)
        self.run_all(copy)
        written = set(make_fixtures.manifest(copy)) - set(before)
        self.assertTrue(written)
        self.assertEqual({path.rsplit("/", 1)[0] for path in written}, {"scripts/__pycache__"})


if __name__ == "__main__":
    unittest.main()
