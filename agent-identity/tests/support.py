"""Helpers the tests share: run a script, build a scratch project, load the expected answers.

The tests import the skill's scripts in their own process, so this module switches bytecode off before any test can:
otherwise the imports would leave __pycache__ in skill/scripts/, a file the skill must never write.
"""

import sys

sys.dont_write_bytecode = True

import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402
import unittest  # noqa: E402
from pathlib import Path  # noqa: E402
from types import SimpleNamespace  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SKILL = ROOT / "skill"
SCRIPTS = SKILL / "scripts"
REFERENCES = SKILL / "references"

sys.path.insert(0, str(HERE))
import make_fixtures  # noqa: E402


def answers():
    """The expected answers of the reviews, committed before the skill they test."""
    return json.loads((HERE / "expected-answers.json").read_text(encoding="utf-8"))


def worked_cases():
    """The 48 files whose access and questions were worked out by hand."""
    return json.loads((HERE / "worked-cases.json").read_text(encoding="utf-8"))["cases"]


def run(script, *args, cwd=None, stdin=None, skill=SKILL):
    """Run one of the skill's scripts, or one of a scratch copy's; return the finished process, text decoded.

    Fails the test if the script leaves __pycache__ beside itself.

    A missing script fails the test outright. Python's own exit code for a missing file is 2, the
    same as a usage error, so without this a test of a refusal would hold on an empty implementation.
    """
    path = skill / "scripts" / script
    if not path.is_file():
        raise AssertionError(f"{script} is not built: {path}")
    # Without the variable that stops bytecode, which would hide a script that leaves some.
    env = {name: value for name, value in os.environ.items() if name != "PYTHONDONTWRITEBYTECODE"}
    finished = subprocess.run(
        [sys.executable, str(path), *map(str, args)],
        cwd=cwd,
        env=env,
        input=stdin,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if (path.parent / "__pycache__").exists():
        raise AssertionError(f"{script} left __pycache__ in {path.parent}")
    return finished


NO_ROW = "The table has no row for "


def read_access(text):
    """What access.py printed, by its parts. `statements` holds (place, statement, source), in the order printed."""
    *lines, end = text.split("\n")[:-1]
    if end != f"[end: {len(lines)} lines]":
        raise AssertionError(f"the last line does not count the {len(lines)} above it: {end}")
    head = re.fullmatch(r"Harness: (.+)\nLoads: (yes|no)\b.*\n((?:.|\n)*?)\n\nThe file grants: (.+)\n((?:.|\n)*)", "\n".join(lines))
    if not head:
        raise AssertionError("access.py's output is not in the form these tests read:\n" + text)
    harness, loads, said, grants, rest = head.groups()
    found = SimpleNamespace(harness=harness, loads=loads, statements=[], taken=[], given={}, decided=[], unsettled=[], reaches=[])
    found.grants = [] if grants == "nothing" else grants.split(", ")
    covered = 0
    for line in filter(None, said.split("\n")):
        source, parts = line.removeprefix("    Source: "), re.fullmatch(r"(\S.*?): (.+)", line)
        if source != line and covered < len(found.statements):
            # A source covers each statement back to the source before it, but not what the table has no row for.
            found.statements[covered:] = [(place, statement, "" if statement.startswith(NO_ROW) else source)
                                          for place, statement, _ in found.statements[covered:]]
            covered = len(found.statements)
        elif parts:
            found.statements.append((*parts.groups(), ""))
        else:
            raise AssertionError("a statement is not in the form these tests read:\n" + said)
    labels = {"  taken away again: ": "taken", "The session decides: ": "decided", "Not settled: ": "unsettled", "The agent reaches: ": "reaches"}
    for line in rest.split("\n"):
        label = next((label for label in labels if line.startswith(label)), None)
        if label:
            value = line[len(label):]
            setattr(found, labels[label], [] if value == "nothing" else value.split(", "))
        else:
            kind, _, shown = line.strip().partition(": ")
            found.given[kind] = shown.split(", ")
    return found


CHECKED = re.compile(r"(.+?): (applies|does not apply), because (.+)\. Answered by (reading|a script)(?:: ([01]))?\.")


def read_check(text):
    """What check.py printed: {title: (applies, reason, a script's answer or None)}, and the notes under each title."""
    *lines, end = text.split("\n")[:-1]
    if end != f"[end: {len(lines)} lines]":
        raise AssertionError(f"the last line does not count the {len(lines)} above it: {end}")
    found, notes, title = {}, {}, None
    for line in lines:
        if line.startswith("    "):
            notes[title].append(line.strip())
            continue
        parts = CHECKED.fullmatch(line)
        if not parts:
            raise AssertionError(f"not in the form these tests read: {line}")
        title, applies, reason, who, answer = parts.groups()
        by_script = title in ("Servers named", "Holds no secret")
        if (who == "a script") != by_script or (answer is not None) != (by_script and applies == "applies"):
            raise AssertionError(f"the wrong one answers: {line}")
        found[title], notes[title] = (applies == "applies", reason, None if answer is None else int(answer)), []
    return found, notes


class ScratchCase(unittest.TestCase):
    """A test case that builds scratch projects in its own temporary folder."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="agent-identity-test-"))
        # A clean-up and not a tearDown, which unittest skips when a test stops inside its own setUp.
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def project(self, name):
        return make_fixtures.build(name, parent=self.tmp)

    def worked_file(self, case):
        """Write one worked case's file in a folder of its own; return its path."""
        path = self.tmp / case["id"] / case["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(case["file"]) + "\n", encoding="utf-8")
        return path
