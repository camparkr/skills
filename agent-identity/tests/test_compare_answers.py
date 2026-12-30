"""Tests for compare_answers.py, which sets the answers in a review's report beside the expected ones.

For each of the six projects with expected answers, a reviewer who answers as expected is played: the record is made
from the expected answers and what find.py and check.py print, report.py prints the report, and the two must match.
Each control changes one thing in that record or in the report, and the comparison must name it.
"""

import sys

sys.dont_write_bytecode = True

import json  # noqa: E402
import subprocess  # noqa: E402
import unittest  # noqa: E402

from support import HERE, answers, run  # noqa: E402
# The module, not the class, so unittest does not run test_report's tests a second time from here.
import test_report  # noqa: E402

TOOL = HERE / "compare_answers.py"
SAME, DIFFERENT, USAGE = 0, 1, 2
REVIEWS = answers()["reviews"]


def compare(*args, stdin=None):
    if not TOOL.is_file():
        raise AssertionError(f"compare_answers.py is not built: {TOOL}")
    return subprocess.run([sys.executable, str(TOOL), *map(str, args)], input=stdin, capture_output=True, text=True,
                          timeout=60)


class TestCompareAnswers(test_report.ReportCase):
    def review(self, name, changed=()):
        """The report of project `name` from a reviewer who answers as expected, but for the (path, title) pairs in
        `changed`, which get the other answer."""
        zeros = {row["path"]: set(row["scores_0"]) - set(test_report.BY_SCRIPT) for row in REVIEWS[name]}
        for path, title in changed:
            zeros[path] ^= {title}
        project = self.project(name)
        record = self.record(project=project, zeros={
            path: {title: test_report.ABSENT for title in titles} for path, titles in zeros.items()})
        proc = run("report.py", project, stdin=json.dumps(record))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout

    def rows(self, proc):
        """The table's rows, each as its cells."""
        lines = [line for line in proc.stdout.splitlines() if line.startswith("| ")]
        return [[cell.strip() for cell in line.strip("|").split(" | ")] for line in lines[1:]]

    def test_expected_answers_match_in_every_project(self):
        counted = 0
        for name, files in REVIEWS.items():
            with self.subTest(project=name):
                proc = compare(name, "-", stdin=self.review(name))
                self.assertEqual(proc.returncode, SAME, proc.stdout + proc.stderr)
                rows = self.rows(proc)
                self.assertEqual({row[0].strip("`") for row in rows}, {file["path"] for file in files})
                self.assertEqual({row[-1] for row in rows}, {"yes"})
                self.assertTrue(all(row[1] == row[2] for row in rows), proc.stdout)
                self.assertIn(f"{len(files)} of {len(files)} files as expected", proc.stdout)
                counted += len(rows)
        self.assertEqual(counted, 27 + 8 + 6)

    def test_a_row_holds_every_answer(self):
        proc = compare("p2", "-", stdin=self.review("p2"))
        row = next(row for row in self.rows(proc) if "glossary-keeper" in row[0])
        self.assertEqual(row[1], "2 of 6, 1 of 3, 3 of 9. U S I O H X. 0 for: Every grant has a use; Servers named; "
                                 "Irreversible acts wait for a person; Hands on only what is needed; Says when "
                                 "reviewed and when to retire; Says where actions are recorded")

    def test_control_one_answer_changed(self):
        path = ".claude/agents/licence-lister.md"
        for name, title, given in (("r1", test_report.WHO, "3 of 3, 2 of 3, 5 of 6"),
                                   ("r3", test_report.USE, "3 of 3, 3 of 3, 6 of 6")):
            with self.subTest(project=name):
                proc = compare(name, "-", stdin=self.review(name, [(path, title)]))
                self.assertEqual(proc.returncode, DIFFERENT)
                wrong = [row for row in self.rows(proc) if row[-1] != "yes"]
                self.assertEqual([row[0] for row in wrong], [f"`{path}`"])
                self.assertIn(given, wrong[0][2])
                self.assertIn("8 of 9 files as expected", proc.stdout)

    def test_control_two_changes_that_leave_the_totals(self):
        """The same sums with another question at 0 are not the same answers."""
        path = ".codex/agents/tone-checker.toml"
        proc = compare("p2", "-", stdin=self.review("p2", [(path, test_report.USE), (path, test_report.ACTS)]))
        self.assertEqual(proc.returncode, DIFFERENT, proc.stdout)
        row = next(row for row in self.rows(proc) if path in row[0])
        self.assertEqual(row[1].split(". 0 for: ")[0], row[2].split(". 0 for: ")[0])

    def test_control_a_question_that_should_not_apply(self):
        report = self.review("r1")
        old = "-  Servers named                          does not apply, because the file grants no server"
        self.assertIn(old, report)
        planted = report.replace(old, "1  Servers named                          by a script", 1)
        proc = compare("r1", "-", stdin=planted)
        self.assertEqual(proc.returncode, DIFFERENT, proc.stdout)

    def test_control_the_wrong_harness(self):
        """A file reviewed as another harness's is not the file that was expected, whatever it scores."""
        report = self.review("r1").replace("licence-lister.md (Claude Code)", "licence-lister.md (Codex)")
        proc = compare("r1", "-", stdin=report)
        self.assertEqual(proc.returncode, DIFFERENT, proc.stdout)
        self.assertIn("(Codex)", proc.stdout)

    def test_control_a_file_left_out_and_one_too_many(self):
        """A report of p1 holds two files of p3's, with the marked line left out, and lacks two."""
        proc = compare("p3", "-", stdin=self.review("p1"))
        self.assertEqual(proc.returncode, DIFFERENT)
        self.assertEqual({row[0].strip("`"): row[2] for row in self.rows(proc)}[".claude/agents/helper-one.md"],
                         "not in the report")
        proc = compare("p1", "-", stdin=self.review("p3"))
        self.assertEqual({row[0].strip("`"): row[1] for row in self.rows(proc)}[".claude/agents/helper-one.md"],
                         "not expected")

    def test_the_order_in_p3(self):
        """p3's expected answers are in the order its summary should list them, and no other project's are."""
        report = self.review("p3")
        proc = compare("p3", "-", stdin=report)
        self.assertIn("The summary lists the files in the order expected: yes", proc.stdout)
        lines = report.splitlines()
        first = next(i for i, line in enumerate(lines) if line.endswith("glossary-keeper.md (Claude Code)"))
        lines[first], lines[first + 3] = lines[first + 3], lines[first]
        proc = compare("p3", "-", stdin="\n".join(lines))
        self.assertEqual(proc.returncode, DIFFERENT)
        self.assertIn("The summary lists the files in the order expected: no", proc.stdout)
        self.assertNotIn("order expected", compare("p1", "-", stdin=self.review("p1")).stdout)

    def test_a_saved_file_with_text_around_the_report(self):
        path = self.tmp / "returned.txt"
        path.write_text("The reviewer returned:\n\n" + self.review("p1") + "\nTell the user.\n", encoding="utf-8")
        self.assertEqual(compare("p1", path).returncode, SAME)

    def test_a_wrong_call(self):
        for args, stdin, said in ((("k1", "-"), "", "no expected answers for k1"),
                                  (("r1", "-"), "No report: find.py exit 2", "no report in"),
                                  (("r1", self.tmp / "none.txt"), None, "cannot read"),
                                  (("r1",), None, "usage"), ((), None, "usage")):
            with self.subTest(args=args):
                proc = compare(*args, stdin=stdin)
                self.assertEqual((proc.returncode, proc.stdout), (USAGE, ""))
                self.assertIn(said, proc.stderr)
        self.assertEqual(compare("--help").returncode, 0)


if __name__ == "__main__":
    unittest.main()
