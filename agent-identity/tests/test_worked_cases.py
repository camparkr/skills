"""Tests access.py and check.py on the 48 worked cases, whose access and questions were worked out by hand.

Each case is run through both scripts twice. Beside the tests, one row is printed for each case, separated by tabs: its
name, the harness, whether the file loads, what it grants, the access questions that apply, and the script's answers to
'Servers named' and 'Holds no secret'.
"""

import sys

sys.dont_write_bytecode = True

import unittest  # noqa: E402

from support import ScratchCase, answers, read_access, read_check, run, worked_cases  # noqa: E402

LETTERS = answers()["access_questions"]
SET_ASIDE = "Set aside: "


class TestWorkedCases(ScratchCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = []

    @classmethod
    def tearDownClass(cls):
        print("\n".join(cls.rows))

    def found(self, case):
        """What the two scripts print for a case, in the form of its expected answer."""
        path = self.worked_file(case)
        first, second = ([run(script, path, "--harness", case["harness"]) for script in ("access.py", "check.py")] for _ in range(2))
        self.assertEqual([proc.stdout.encode() for proc in first], [proc.stdout.encode() for proc in second], "two runs differ")
        self.assertEqual([(proc.returncode, proc.stderr) for proc in first], [(0, "")] * 2)
        access, check = (proc.stdout for proc in first)
        if access.startswith(SET_ASIDE):
            self.assertEqual(check, access)
            return dict(grants=[], without=[], servers=[], session_decides_the_rest=False, loads="set aside", questions="", servers_named=None,
                        holds_no_secret=None)
        said, (asked, _) = read_access(access), read_check(check)
        return dict(
            grants=said.grants, without=[name.replace("`", "") for name in said.taken],
            servers=[name.strip("`") for name in said.given.get("one server", ())], session_decides_the_rest=bool(said.decided),
            loads=said.loads, questions=" ".join(letter for letter, title in LETTERS.items() if asked[title][0]),
            servers_named=asked[LETTERS["S"]][2], holds_no_secret=asked[LETTERS["X"]][2])

    def test_each_case_has_its_expected_answer(self):
        cases = worked_cases()
        self.assertEqual(len(cases), 48)
        for case in cases:
            with self.subTest(case=case["id"], harness=case["harness"]):
                wanted = {name: value for name, value in case["expected"].items() if name != "in_words"}
                got = self.found(case)
                self.rows.append("\t".join((case["id"], case["harness"], got["loads"], ", ".join(got["grants"]) or "nothing", got["questions"],
                                            f"S {got['servers_named']}", f"X {got['holds_no_secret']}")))
                self.assertEqual(got, wanted)


if __name__ == "__main__":
    unittest.main()
