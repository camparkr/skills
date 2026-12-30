"""Tests that two lists here still match the sibling skills they came from.

  persona-judge     the four locations of agent files
  subagent-ledger   the forms of secret: every made-up secret in its own tests is masked here too

Usage:
  test_siblings.py [PATH]

PATH is a checkout of the repository that holds both skills. With no PATH, or where a sibling is not in it, this
prints 'not run' and exits 2: that is never a pass. Nothing in the checkout is changed.
"""

import sys

sys.dont_write_bytecode = True

import ast  # noqa: E402
import importlib.util  # noqa: E402
import io  # noqa: E402
import os  # noqa: E402
import unittest  # noqa: E402
from pathlib import Path  # noqa: E402
from unittest import mock  # noqa: E402

from support import SCRIPTS  # noqa: E402

sys.path.insert(0, str(SCRIPTS))
import find  # noqa: E402
import secrets_mask  # noqa: E402

PERSONA_JUDGE = "persona-judge/skill/scripts/find.py"
SUBAGENT_LEDGER = "subagent-ledger/tests/test_ledger.py"
NO_PATH = "give the path of a checkout that holds persona-judge and subagent-ledger"
CHECKOUT = None


def setUpModule():
    if CHECKOUT is None:
        print(f"test_siblings.py: not run: {NO_PATH}", file=sys.stderr)
        raise unittest.SkipTest(f"not run: {NO_PATH}")


class TestPersonaJudge(unittest.TestCase):
    SIBLING = PERSONA_JUDGE

    def test_the_four_locations_are_the_same(self):
        tree = ast.parse((CHECKOUT / self.SIBLING).read_text(encoding="utf-8"))
        rows = next(ast.literal_eval(node.value) for node in tree.body
                    if isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == "DEDICATED")
        theirs = sorted((pattern, harness) for pattern, _, harness in rows)
        self.assertEqual(sorted(find.LOCATIONS), theirs)
        print(f"persona-judge: {len(theirs)} locations compared, all the same")


class TestSubagentLedger(unittest.TestCase):
    SIBLING = SUBAGENT_LEDGER

    def setUp(self):
        # Its tests start Python themselves, and a run of theirs must leave no __pycache__ either.
        patch = mock.patch.dict(os.environ, {"PYTHONDONTWRITEBYTECODE": "1"})
        patch.start()
        self.addCleanup(patch.stop)
        spec = importlib.util.spec_from_file_location("subagent_ledger_tests", CHECKOUT / self.SIBLING)
        self.theirs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.theirs)

    def scrubbed(self):
        """Every text its tests send to its scrubber, and every value it withholds only because of its name."""
        texts, by_name, scrub = set(), set(), self.theirs.ledger._scrub

        def record(value, secrets, shapes):
            if isinstance(value, str):
                texts.add(value)
                by_name.update(secret for secret in secrets if secret in value)
            return scrub(value, secrets, shapes)

        cases = [case for name, case in vars(self.theirs).items()
                 if isinstance(case, type) and issubclass(case, unittest.TestCase) and name != "ShapeSpeed"]
        suite = unittest.TestSuite(map(unittest.defaultTestLoader.loadTestsFromTestCase, cases))
        quiet = mock.patch.multiple(sys, stdout=io.StringIO(), stderr=io.StringIO())
        with mock.patch.object(self.theirs.ledger, "_scrub", record), quiet:
            result = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
        self.assertTrue(result.testsRun and result.wasSuccessful(), "subagent-ledger's own tests do not pass")
        return texts, by_name

    def written(self):
        """Every text its test file puts together from constants, for a secret that never reaches the scrubber."""
        tree = ast.parse((CHECKOUT / self.SIBLING).read_text(encoding="utf-8"))
        notes = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}
        names = {name: value for name, value in vars(self.theirs).items() if isinstance(value, str)}
        parts = (ast.Constant, ast.BinOp, ast.Name, ast.Add, ast.Mult, ast.Load)
        for node in ast.walk(tree):
            if isinstance(node, (ast.Constant, ast.BinOp)) and id(node) not in notes:
                inside = list(ast.walk(node))
                if all(isinstance(part, parts) and getattr(part, "id", None) in (None, *names) for part in inside):
                    value = eval(compile(ast.Expression(node), self.SIBLING, "eval"), {"__builtins__": {}}, names)
                    if isinstance(value, str):
                        yield value

    def test_every_made_up_secret_in_its_tests_is_masked(self):
        texts, by_name = self.scrubbed()
        shapes = self.theirs.ledger._shapes()
        compared, missed = 0, []
        for text in sorted(texts | set(self.written())):
            masked = secrets_mask.mask(text)
            for number, shape in enumerate(shapes, 1):
                for secret in (found[0].strip("\\\"'") for found in shape.finditer(text)):
                    # Its speed test gives a lone backslash as a password, which is not a secret to look for.
                    if any(char.isalnum() for char in secret):
                        compared += 1
                        missed += [number] if secret in masked else []
        self.assertEqual(missed, [], "the numbers of subagent-ledger's forms that are not masked here")
        self.assertGreater(compared, len(shapes))
        print(f"subagent-ledger: {compared} made-up secrets compared, all masked; {len(by_name)} more are known to it "
              "only by the name of an environment variable, which no text shows")


def main(argv):
    global CHECKOUT
    path = Path(argv[0]).resolve() if argv else None
    ready, status = [], 0
    for case in (TestPersonaJudge, TestSubagentLedger):
        if path and (path / case.SIBLING).is_file():
            ready.append(unittest.defaultTestLoader.loadTestsFromTestCase(case))
        else:
            print(f"{case.SIBLING.split('/')[0]}: not run: {f'{case.SIBLING} is not in {path}' if path else NO_PATH}")
            status = 2
    if ready:
        CHECKOUT = path
        status = status if unittest.TextTestRunner().run(unittest.TestSuite(ready)).wasSuccessful() else 1
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
