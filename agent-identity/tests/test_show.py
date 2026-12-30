"""Tests for show.py, which prints one file, numbered, with its secrets masked."""

import sys

sys.dont_write_bytecode = True

import os  # noqa: E402
import subprocess  # noqa: E402
import unittest  # noqa: E402

from support import SCRIPTS, ScratchCase, make_fixtures, run  # noqa: E402

DONE, USAGE = 0, 2
KEY = "[masked: a private key]"


class TestShow(ScratchCase):
    def file(self, text, name="agent.md"):
        path = self.tmp / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_each_line_is_numbered_and_the_last_line_counts_them(self):
        proc = run("show.py", self.file("---\nname: a\n---\n\nDo the work.\n"))
        self.assertEqual((proc.returncode, proc.stderr), (DONE, ""))
        self.assertEqual(proc.stdout, "1: ---\n2: name: a\n3: ---\n4: \n5: Do the work.\n[end: 5 lines]\n")

    def test_a_file_with_no_line(self):
        self.assertEqual(run("show.py", self.file("")).stdout, "[end: 0 lines]\n")

    def test_every_line_of_every_test_file_is_printed(self):
        for project in ("twenty", "r1", "p3"):
            folder = self.project(project)
            for path in make_fixtures.PROJECTS[project]:
                lines = (folder / path).read_text(encoding="utf-8").split("\n")[:-1]
                got = run("show.py", folder / path).stdout.split("\n")[:-1]
                with self.subTest(project=project, path=path):
                    self.assertEqual(len(got), len(lines) + 1)
                    self.assertEqual(got[-1], f"[end: {len(lines)} lines]")
                    for number, line in enumerate(lines, 1):
                        shown = got[number - 1]
                        # No message here shows a line that holds a made-up secret.
                        self.assertTrue(shown == f"{number}: {line}" or "[masked: " in shown, f"line {number}")

    def test_only_the_lines_asked_for(self):
        path = self.file("".join(f"line {n}\n" for n in range(1, 13)))
        for asked, first, last in (("3-5", 3, 5), ("1-1", 1, 1), ("12-12", 12, 12), ("10-400", 10, 12)):
            with self.subTest(asked=asked):
                proc = run("show.py", path, "--lines", asked)
                self.assertEqual(proc.returncode, DONE, proc.stderr)
                self.assertEqual(proc.stdout.split("\n")[:-1],
                                 [f"{n}: line {n}" for n in range(first, last + 1)] + [f"[end: lines {first} to {last} of 12]"])

    def test_lines_that_make_no_range(self):
        path = self.file("one\ntwo\n")
        for asked in ("5", "0-1", "2-1", "a-b", "-", "1-2-3", "3-4"):
            with self.subTest(asked=asked):
                proc = run("show.py", path, f"--lines={asked}")
                self.assertEqual((proc.returncode, proc.stdout), (USAGE, ""))
                self.assertIn("lines", proc.stderr)

    def test_a_file_that_cannot_be_read(self):
        (self.tmp / "binary.md").write_bytes(b"\xff\xfe\x00")
        for name, reason in (("missing.md", "no such file"), (".", "it is a folder"), ("binary.md", "it is not UTF-8 text")):
            with self.subTest(name=name):
                proc = run("show.py", self.tmp / name)
                self.assertEqual((proc.returncode, proc.stdout), (USAGE, ""))
                self.assertEqual(proc.stderr, f"show.py: {self.tmp / name} cannot be read: {reason}\n")

    def test_a_file_whose_settings_cannot_be_read_is_still_shown(self):
        folder = self.project("k1")
        proc = run("show.py", folder / ".claude/agents/change-lister.md")
        self.assertEqual(proc.returncode, DONE)
        self.assertEqual(proc.stdout.split("\n")[4], "5: the site key is [masked: a Slack token]")


class TestSecrets(ScratchCase):
    def test_no_secret_of_the_test_project_is_printed(self):
        folder = self.project("k1")
        for name in ("deploy-helper.md", "change-lister.md"):
            proc = run("show.py", folder / ".claude/agents" / name)
            self.assertEqual(proc.returncode, DONE)
            for kind, value in make_fixtures.secrets(folder).items():
                for row in value.split("\n"):
                    self.assertFalse(row in proc.stdout + proc.stderr, f"{name}: a line of {kind} is printed")

    def test_the_middle_of_a_private_key_asked_for_alone_is_masked(self):
        """Masked line by line, these lines would print: only the whole file shows that they are in a key."""
        folder = self.project("k1")
        path = folder / ".claude/agents/deploy-helper.md"
        rows = path.read_text(encoding="utf-8").split("\n")
        begin = next(n for n, row in enumerate(rows, 1) if row.startswith("-----BEGIN"))
        proc = run("show.py", path, "--lines", f"{begin + 2}-{begin + 4}")
        self.assertTrue(proc.stdout.split("\n")[:3] == [f"{n}: {KEY}" for n in range(begin + 2, begin + 5)],
                        "a line inside the key is not masked")
        self.assertIn(f"[end: lines {begin + 2} to {begin + 4} of ", proc.stdout)

    def test_an_error_does_not_repeat_what_it_was_given(self):
        value = "a1" + "b2" * 6
        proc = run("show.py", self.project("k1") / ".claude/agents/deploy-helper.md", "--lines", value)
        self.assertEqual(proc.returncode, USAGE)
        self.assertNotIn(value, proc.stderr)


class TestOutput(ScratchCase):
    def test_any_text_prints_whatever_the_terminal_holds(self):
        path = self.tmp / "agent.md"
        path.write_text("caf\u00e9 \u2192 \u8a9e\n", encoding="utf-8")
        proc = subprocess.run([sys.executable, str(SCRIPTS / "show.py"), str(path)], capture_output=True,
                              env={**os.environ, "PYTHONIOENCODING": "ascii", "PYTHONUTF8": "0"})
        self.assertEqual((proc.returncode, proc.stdout.decode("utf-8")), (DONE, "1: caf\u00e9 \u2192 \u8a9e\n[end: 1 lines]\n"))

    def test_it_runs_where_python_leaves_out_the_scripts_own_folder(self):
        path = self.tmp / "agent.md"
        path.write_text("one\n", encoding="utf-8")
        proc = subprocess.run([sys.executable, str(SCRIPTS / "show.py"), str(path)], capture_output=True, text=True,
                              env={**os.environ, "PYTHONSAFEPATH": "1"})
        self.assertEqual((proc.returncode, proc.stdout), (DONE, "1: one\n[end: 1 lines]\n"))

    def test_help_starts_with_what_the_script_does(self):
        proc = run("show.py", "--help")
        self.assertEqual(proc.returncode, DONE)
        self.assertTrue(proc.stdout.startswith("show.py: print one file, each line numbered, with its secrets masked.\n"), proc.stdout)


if __name__ == "__main__":
    unittest.main()
