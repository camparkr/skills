"""Tests for run_triggers.py and the 20 requests it makes. No harness and no model is called.

The detector is tested on events made here, in the form each harness's own code prints them: Claude Code's
stream-json, Codex's `exec --json`, Gemini CLI's stream-json and OpenCode's `run --format json`. The controls name a
skill where no tool call loads it: in the prompt, in the model's reply, and in what a command printed.

How a session ends is tested the same way, on each harness's own last event and exit code: a session that finished, one
that failed and one stopped at a limit.

The runner itself is tested with a stand-in for each harness on the PATH and a throwaway home folder. A stand-in
prints the events its harness would print for the skill and the ending a table gives each request, so the counts, the
three rates and the exit codes are known before the run.
"""

import sys

sys.dont_write_bytecode = True

import json  # noqa: E402
import os  # noqa: E402
import subprocess  # noqa: E402
import unittest  # noqa: E402

from support import HERE, ScratchCase  # noqa: E402
import run_triggers  # noqa: E402

RUNNER = HERE / "run_triggers.py"
TRIGGERS = HERE / "triggers.json"
HARNESSES = ("claude", "codex", "gemini", "opencode")
OURS, THEIRS = "agent-identity", "persona-judge"


def event(harness, tool, args):
    """One tool call as the harness prints it."""
    return json.dumps({
        "claude": lambda: {"type": "assistant", "message": {"model": "model-1", "content": [
            {"type": "text", "text": "Working."}, {"type": "tool_use", "id": "t1", "name": tool, "input": args}]}},
        "codex": lambda: {"type": "item.completed", "item": {"id": "item_1", "type": tool, **args}},
        "gemini": lambda: {"type": "tool_use", "tool_name": tool, "tool_id": "t1", "parameters": args},
        "opencode": lambda: {"type": "tool_use", "sessionID": "s1", "part": {
            "type": "tool", "tool": tool, "callID": "c1", "state": {"status": "completed", "input": args}}},
    }[harness]())


# How each harness loads a skill: the tool and its arguments.
LOADS = {
    "claude": lambda name: ("Skill", {"skill": name}),
    "codex": lambda name: ("command_execution", {"command": f"bash -lc 'cat /h/.codex/skills/{name}/SKILL.md'"}),
    "gemini": lambda name: ("activate_skill", {"name": name}),
    "opencode": lambda name: ("skill", {"name": name}),
}


LIMIT = "You've hit your usage limit."


def lines(*rows):
    return "\n".join(json.dumps(row) for row in rows)


# How each harness ends a session: its last events and its exit code. Claude Code calls a session that a usage limit
# stopped a 'success' with an error, and OpenCode prints no event for the end of a session, only for each step.
ENDS = {
    "claude": {
        "finished": (lines({"type": "result", "subtype": "success", "is_error": False, "result": "Done."}), 0),
        "failed": (lines({"type": "result", "subtype": "success", "is_error": True, "api_error_status": 429,
                          "result": LIMIT}), 1),
        "limit": (lines({"type": "result", "subtype": "error_max_turns", "is_error": True,
                         "errors": ["Reached maximum number of turns (6)"]}), 1),
    },
    "codex": {
        "finished": (lines({"type": "turn.completed", "usage": {"output_tokens": 9}}), 0),
        "failed": (lines({"type": "error", "message": LIMIT}, {"type": "turn.failed", "error": {"message": LIMIT}}), 1),
    },
    "gemini": {
        "finished": (lines({"type": "result", "status": "success", "stats": {}}), 0),
        "failed": (lines({"type": "result", "status": "error", "error": {"type": "TerminalQuotaError",
                                                                         "message": LIMIT}}), 1),
        "limit": (lines({"type": "result", "status": "error", "error": {
            "type": "FatalTurnLimitedError", "message": "Reached max session turns for this session."}}), 53),
    },
    "opencode": {
        "finished": (lines({"type": "step_finish", "part": {"type": "step-finish", "reason": "stop"}}), 0),
        "failed": (lines({"type": "error", "error": {"name": "APIError", "data": {"message": LIMIT}}}), 1),
        "limit": (lines({"type": "step_finish", "part": {"type": "step-finish", "reason": "tool-calls"}}), 0),
    },
}
STOPPED_AT_A_LIMIT = tuple(harness for harness in HARNESSES if "limit" in ENDS[harness])


class TestEnding(unittest.TestCase):
    """What ending() makes of a session's last event and exit code."""

    def ending(self, harness, output, code):
        return run_triggers.ending(harness, output, code)

    def test_each_ending_in_each_harness(self):
        for harness, ends in ENDS.items():
            for name, how in (("finished", run_triggers.FINISHED), ("failed", run_triggers.FAILED),
                              ("limit", run_triggers.STOPPED)):
                if name in ends:
                    with self.subTest(harness=harness, name=name):
                        output, code = ends[name]
                        got, why = self.ending(harness, "starting\n" + output + "\na line on standard error", code)
                        self.assertEqual(got, how, why)
                        if name == "failed":
                            self.assertEqual(why, LIMIT)

    def test_exit_code_0_is_not_enough(self):
        """No last event, and one that says the session was not done, each with exit code 0."""
        for harness, output in (
            *((harness, "") for harness in HARNESSES),
            ("claude", event("claude", "Read", {"file_path": "x"})),
            ("codex", lines({"type": "turn.started"}, {"type": "item.completed", "item": {"type": "agent_message"}})),
            ("gemini", lines({"type": "result", "status": "error", "stats": {}})),
            ("opencode", lines({"type": "step_finish", "part": {"reason": "stop"}}, {"type": "step_start"})),
            ("opencode", lines({"type": "step_finish", "part": {"reason": "length"}})),
        ):
            with self.subTest(harness=harness, output=output):
                self.assertEqual(self.ending(harness, output, 0)[0], run_triggers.FAILED)

    def test_the_last_event_is_not_enough(self):
        """A session that says it finished, and then exits with an error or is timed out."""
        for harness in HARNESSES:
            for code in (1, None):
                with self.subTest(harness=harness, code=code):
                    self.assertEqual(self.ending(harness, ENDS[harness]["finished"][0], code)[0], run_triggers.FAILED)

    def test_the_last_of_two_endings_decides(self):
        """Claude Code gives a result again when a helper it left running comes back."""
        done, failed = ENDS["claude"]["finished"][0], ENDS["claude"]["failed"][0]
        self.assertEqual(self.ending("claude", f"{done}\n{failed}", 1)[0], run_triggers.FAILED)
        self.assertEqual(self.ending("claude", f"{failed}\n{done}", 0)[0], run_triggers.FINISHED)

    def test_a_notice_is_not_an_ending(self):
        """Codex prints an error event each time it connects again, and the turn can still complete."""
        again = lines({"type": "error", "message": "Reconnecting... 1/5"})
        self.assertEqual(self.ending("codex", f"{again}\n{ENDS['codex']['finished'][0]}", 0)[0], run_triggers.FINISHED)

    def test_gemini_stops_at_a_limit_and_says_success(self):
        for message in ("Maximum session turns exceeded", "Loop detected, stopping execution"):
            with self.subTest(message=message):
                output = lines({"type": "error", "severity": "warning", "message": message},
                               {"type": "result", "status": "success"})
                self.assertEqual(self.ending("gemini", output, 0), (run_triggers.STOPPED, message))

    def test_a_harness_that_never_started(self):
        """Its last line says why, on standard error."""
        for harness in HARNESSES:
            with self.subTest(harness=harness):
                self.assertEqual(self.ending(harness, "\n\nWarning: x\nnot signed in\n", 1),
                                 (run_triggers.FAILED, "not signed in"))

    def test_the_reason_is_one_short_line(self):
        output = lines({"type": "result", "subtype": "success", "is_error": True, "result": "a\nb " + "long " * 99})
        _, why = self.ending("claude", output, 1)
        self.assertTrue(why.startswith("a b long"))
        self.assertLessEqual(len(why), 120)


class TestDetector(unittest.TestCase):
    def assertChosen(self, names, harness, *events):
        self.assertEqual(run_triggers.chosen(harness, "\n".join(events)), names)

    def test_each_harness_names_the_skill_it_loads(self):
        for harness in HARNESSES:
            for name in (OURS, THEIRS, "another-skill"):
                with self.subTest(harness=harness, name=name):
                    self.assertChosen([name], harness, "a line that is not JSON", event(harness, *LOADS[harness](name)))

    def test_the_plugin_prefix(self):
        self.assertChosen([OURS], "claude", event("claude", "Skill", {"skill": f"{OURS}:{OURS}"}))

    def test_a_skill_named_in_another_ones_arguments(self):
        """The skill's own field decides, and not the words passed on to it."""
        self.assertChosen([THEIRS], "claude", event("claude", "Skill", {"skill": THEIRS, "args": f"not {OURS}"}))

    def test_a_slash_request(self):
        """It loads the skill with no Skill call, so the next tool call shows it: a file in the skill's folder, or its
        reviewer started by name."""
        for tool, args in (
            ("Read", {"file_path": f"/h/.claude/skills/{OURS}/reviewer.md"}),
            ("Bash", {"command": f"python3 /h/src/{OURS}/skill/scripts/find.py /h/shop"}),
            ("Agent", {"subagent_type": f"{OURS}-reviewer", "prompt": "Review the project."}),
            ("Agent", {"subagent_type": f"{OURS}:{OURS}-reviewer", "prompt": "Review the project."}),
        ):
            with self.subTest(tool=tool, args=args):
                self.assertChosen([OURS], "claude", event("claude", tool, args))

    def test_the_reviewer_in_the_other_harnesses(self):
        self.assertChosen([OURS], "opencode", event("opencode", "task", {"subagent_type": f"{OURS}-reviewer"}))
        self.assertChosen([OURS], "gemini", event("gemini", "invoke_agent", {"agent_name": f"{OURS}-reviewer"}))

    def test_a_linked_skill_folder(self):
        """The installer links skill/, so a harness that follows the link names <repository>/skill/SKILL.md."""
        self.assertChosen([THEIRS], "codex", event("codex", "command_execution", {
            "command": f"sed -n 1,80p /h/src/{THEIRS}/skill/SKILL.md", "aggregated_output": "", "exit_code": 0}))

    def test_two_skills_in_one_session(self):
        calls = [event("claude", *LOADS["claude"](name)) for name in (THEIRS, OURS, THEIRS)]
        self.assertChosen([THEIRS, OURS], "claude", *calls)

    def test_control_words_that_load_nothing(self):
        for harness, line in (
            ("claude", json.dumps({"type": "user", "message": {"content": f"/{OURS} review {OURS}/SKILL.md"}})),
            ("claude", json.dumps({"type": "assistant", "message": {"content": [
                {"type": "text", "text": f"I would read {OURS}/SKILL.md."}]}})),
            ("claude", event("claude", "Grep", {"pattern": OURS, "path": "."})),
            ("claude", event("claude", "Bash", {"command": f"echo {OURS}-notes/x.md; ls /h/{OURS}"})),
            ("codex", event("codex", "command_execution", {
                "command": "find /h -name '*.md'", "aggregated_output": f"/h/skills/{OURS}/SKILL.md"})),
            ("codex", event("codex", "agent_message", {"text": f"Use {OURS}/SKILL.md."})),
            ("gemini", json.dumps({"type": "message", "role": "assistant", "content": f"{OURS}/SKILL.md"})),
            ("opencode", json.dumps({"type": "text", "part": {"type": "text", "text": f"{OURS}/SKILL.md"}})),
            ("opencode", json.dumps({"type": "tool_use", "part": {"type": "tool", "tool": "glob", "state": {
                "status": "completed", "input": {"pattern": "**/*.md"}, "output": f"/h/{OURS}/SKILL.md"}}})),
        ):
            with self.subTest(harness=harness, line=line):
                self.assertChosen([], harness, line)


class TestRequests(ScratchCase):
    def faults(self, rows):
        path = self.tmp / "triggers.json"
        path.write_text(json.dumps(rows), encoding="utf-8")
        try:
            run_triggers.load_triggers(path)
        except ValueError as err:
            return str(err)
        return ""

    def test_the_20_requests(self):
        rows = run_triggers.load_triggers(TRIGGERS)
        self.assertEqual([sum(row["should_trigger"] for row in rows), len(rows)], [10, 20])
        self.assertEqual([row["should_trigger"] for row in rows if row.get("belongs_to") == THEIRS], [False] * 5)
        self.assertEqual(len({row["query"] for row in rows}), 20)

    def test_control_the_wrong_counts(self):
        rows = json.loads(TRIGGERS.read_text(encoding="utf-8"))
        self.assertEqual(self.faults(rows), "")
        self.assertIn("9 that should choose it", self.faults(rows[1:] if rows[0]["should_trigger"] else rows[:-1]))
        theirs = next(row for row in rows if row.get("belongs_to"))
        self.assertIn("4 that belong to persona-judge", self.faults([{k: v for k, v in row.items() if row is not theirs
                                                                     or k != "belongs_to"} for row in rows]))
        self.assertIn("expected a JSON array", self.faults({"query": "x"}))


# A stand-in for all four harnesses: it finds its own name, looks its prompt up in a table, prints the events its
# harness prints for the skill and the ending the table gives, and exits as its harness does.
STAND_IN = """#!{python}
import json, os, sys
table = json.load(open(os.environ["STAND_IN_TABLE"], encoding="utf-8"))
harness = os.path.basename(sys.argv[0])
prompt = next(arg for arg in sys.argv[1:] if arg in table)
with open(os.environ["STAND_IN_TABLE"] + ".log", "a", encoding="utf-8") as log:
    log.write(json.dumps([harness, sys.argv[1:], os.getcwd(), os.environ.get("OPENCODE_PERMISSION")]) + "\\n")
print("starting")
output, code = table[prompt]
print(output)
sys.exit(code)
"""


class TestRunner(ScratchCase):
    """run_triggers.py from start to finish, with stand-ins."""

    STOPPED_EARLY = "stopped early with no skill chosen"

    def setUp(self):
        super().setUp()
        self.rows = json.loads(TRIGGERS.read_text(encoding="utf-8"))
        self.bin, self.home = self.tmp / "bin", self.tmp / "home"
        self.bin.mkdir()
        for harness in HARNESSES:
            stand_in = self.bin / harness
            stand_in.write_text(STAND_IN.format(python=sys.executable), encoding="utf-8")
            stand_in.chmod(0o755)
        self.env = {k: v for k, v in os.environ.items()
                    if k not in ("CODEX_HOME", "GEMINI_CLI_HOME", "XDG_CONFIG_HOME")}
        self.env |= {"HOME": str(self.home), "PATH": f"{self.bin}:/usr/bin:/bin", "TMPDIR": str(self.tmp),
                     "STAND_IN_TABLE": str(self.tmp / "table.json")}

    def install(self, harness, *names):
        """Put a skill folder for each name where the harness looks; Gemini's own two sit in linked extensions."""
        folder = self.home / {"claude": ".claude/skills", "codex": ".codex/skills", "gemini": ".gemini/skills",
                              "opencode": ".config/opencode/skills"}[harness]
        for name in names:
            skill = folder / name
            if harness == "gemini" and name in (OURS, THEIRS):
                source = self.tmp / "src" / name
                skill = source / "skills" / name
                record = self.home / ".gemini" / "extensions" / name / ".gemini-extension-install.json"
                record.parent.mkdir(parents=True)
                record.write_text(json.dumps({"source": str(source), "type": "link"}), encoding="utf-8")
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("---\nname: x\n---\n", encoding="utf-8")

    @staticmethod
    def session(harness, name, end="finished"):
        """What a session prints that chooses the skill name, or none, and ends so; and its exit code."""
        output, code = ENDS[harness][end]
        return (event(harness, *LOADS[harness](name)) + "\n" if name else "") + output, code

    def run_with(self, harness, choice, *args, ends=None, probes=None):
        """Run the runner with a stand-in that chooses choice(row) for each request; return the finished process.

        ends gives the ending of a request by its index, and probes the two proving sessions; the rest finish."""
        table = {run_triggers.PROBE_YES[harness]: self.session(harness, OURS),
                 run_triggers.PROBE_NO: self.session(harness, None)} | (probes or {})
        for i, row in enumerate(self.rows):
            table[row["query"]] = self.session(harness, choice(i, row), (ends or {}).get(i, "finished"))
        (self.tmp / "table.json").write_text(json.dumps(table), encoding="utf-8")
        return subprocess.run([sys.executable, str(RUNNER), "--harness", harness, *args], env=self.env,
                              capture_output=True, text=True, timeout=120, cwd=self.tmp)

    def calls(self):
        log = self.tmp / "table.json.log"
        return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []

    @staticmethod
    def right(_, row):
        return OURS if row["should_trigger"] else row.get("belongs_to")

    def test_every_choice_right_in_each_harness(self):
        for harness in HARNESSES:
            with self.subTest(harness=harness):
                self.install(harness, OURS, THEIRS, *(f"other-{i}" for i in range(10)))
                proc = self.run_with(harness, self.right)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertIn("chose agent-identity where it should: 10 of 10; at least 8: yes", proc.stdout)
                self.assertIn("chose agent-identity where it should not: 0 of 10; at most 1: yes", proc.stdout)
                self.assertIn("chose persona-judge for its own requests: 5 of 5; at least 4: yes", proc.stdout)
                calls = [call for call in self.calls() if call[0] == harness]
                # The two probes and the 20 requests, each in a folder of its own.
                self.assertEqual((len(calls), len({call[2] for call in calls})), (22, 22))

    def test_each_rate_alone_can_miss(self):
        self.install("claude", OURS, THEIRS, *(f"other-{i}" for i in range(10)))
        yes = [i for i, row in enumerate(self.rows) if row["should_trigger"]]
        no = [i for i, row in enumerate(self.rows) if not row["should_trigger"] and not row.get("belongs_to")]
        theirs = [i for i, row in enumerate(self.rows) if row.get("belongs_to")]
        for wrong, code, line in (
            ({i: None for i in yes[:2]}, 0, "where it should: 8 of 10; at least 8: yes"),
            ({i: None for i in yes[:3]}, 1, "where it should: 7 of 10; at least 8: no"),
            ({no[0]: OURS}, 0, "where it should not: 1 of 10; at most 1: yes"),
            ({i: OURS for i in no[:2]}, 1, "where it should not: 2 of 10; at most 1: no"),
            ({theirs[0]: None}, 0, "for its own requests: 4 of 5; at least 4: yes"),
            ({i: None for i in theirs[:2]}, 1, "for its own requests: 3 of 5; at least 4: no"),
        ):
            with self.subTest(line=line):
                proc = self.run_with("claude", lambda i, row: wrong[i] if i in wrong else self.right(i, row))
                self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
                self.assertIn(line, proc.stdout)

    def test_each_request_is_listed_with_what_it_chose(self):
        self.install("claude", OURS, THEIRS, *(f"other-{i}" for i in range(10)))
        proc = self.run_with("claude", self.right)
        for i, row in enumerate(self.rows, 1):
            line = next(line for line in proc.stdout.splitlines() if line.startswith(f"{i:2d} "))
            self.assertIn(f"chose {self.right(i, row) or 'no skill'};", line)

    def test_what_must_be_installed(self):
        """No measure without the skill, without persona-judge, or with fewer than ten others beside the two."""
        others = [f"other-{i}" for i in range(10)]
        self.install("claude", *others[:9])
        for more, said in (((), "agent-identity is not installed"), ((OURS,), "persona-judge is not installed"),
                           ((THEIRS,), "9 other skills are installed")):
            self.install("claude", *more)
            proc = self.run_with("claude", self.right)
            self.assertEqual(proc.returncode, 3, proc.stdout)
            self.assertIn(said, proc.stdout)
        self.assertEqual(self.calls(), [])
        self.install("claude", others[9])
        self.assertEqual(self.run_with("claude", self.right).returncode, 0)

    def test_a_detector_that_is_not_proven(self):
        """A harness that loads the skill for the control question, or not for the named one, is not measured."""
        self.install("codex", OURS, THEIRS, *(f"other-{i}" for i in range(10)))
        for probe, name in ((run_triggers.PROBE_NO, OURS), (run_triggers.PROBE_YES["codex"], None)):
            proc = self.run_with("codex", self.right, probes={probe: self.session("codex", name)})
            self.assertEqual(proc.returncode, 3, proc.stdout)
            self.assertIn("not measured: the detector", proc.stdout)
            self.assertNotIn(" 1 ", proc.stdout.split("detector proof:")[1])

    def assertNotMeasured(self, proc, *numbers):
        """Exit code 3, no rate, and each request by number that gave no answer, in its own line and in the last."""
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        self.assertNotRegex(proc.stdout, r"(?m)at (least|most) \d|: (yes|no)$")
        said = proc.stdout.splitlines()
        silent = [line for line in said if line[2:].startswith(" gave no answer: ")]
        self.assertEqual([int(line[:2]) for line in silent], list(numbers), proc.stdout)
        self.assertRegex(said[-1], rf"^not measured: .*\b{', '.join(map(str, numbers))}\b")

    def test_a_failed_session_is_no_answer(self):
        """In a request that should choose the skill, and in one that should not, where choosing nothing looks right.
        The rest are all as wanted, so either would have been counted as a rate that is met."""
        yes = next(i for i, row in enumerate(self.rows) if row["should_trigger"])
        no = next(i for i, row in enumerate(self.rows) if not row["should_trigger"] and not row.get("belongs_to"))
        for harness in HARNESSES:
            self.install(harness, OURS, THEIRS, *(f"other-{i}" for i in range(10)))
            for at, name in ((yes, None), (yes, OURS), (no, None)):
                with self.subTest(harness=harness, request=at + 1, chose=name):
                    proc = self.run_with(harness, lambda i, row: name if i == at else self.right(i, row),
                                         ends={at: "failed"})
                    self.assertNotMeasured(proc, at + 1)
                    self.assertIn(LIMIT, proc.stdout)

    def test_a_session_stopped_at_a_limit(self):
        """It counts as what it had chosen by then. Where that is nothing, a line after the rates says how many."""
        yes = [i for i, row in enumerate(self.rows) if row["should_trigger"]]
        no = [i for i, row in enumerate(self.rows) if not row["should_trigger"] and not row.get("belongs_to")]
        theirs = next(i for i, row in enumerate(self.rows) if row.get("belongs_to"))
        for harness in STOPPED_AT_A_LIMIT:
            self.install(harness, OURS, THEIRS, *(f"other-{i}" for i in range(10)))
            with self.subTest(harness=harness, chose="a skill"):
                proc = self.run_with(harness, self.right, ends={yes[0]: "limit", theirs: "limit"})
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertIn("where it should: 10 of 10; at least 8: yes", proc.stdout)
                self.assertIn("for its own requests: 5 of 5; at least 4: yes", proc.stdout)
                self.assertEqual(proc.stdout.count(" before it was stopped ("), 2)
                self.assertNotIn(self.STOPPED_EARLY, proc.stdout)
            # For a request that should choose the skill it is a miss, and three are one too many.
            for silent, code, rate, counts in (
                ((yes[0], *no[:2]), 0, "where it should: 9 of 10; at least 8: yes",
                 "3 of the 20 requests, 1 that should choose agent-identity and 2 that should not"),
                (yes[:3], 1, "where it should: 7 of 10; at least 8: no",
                 "3 of the 20 requests, 3 that should choose agent-identity and 0 that should not"),
            ):
                with self.subTest(harness=harness, chose="no skill", code=code):
                    proc = self.run_with(harness, lambda i, row: None if i in silent else self.right(i, row),
                                         ends=dict.fromkeys(silent, "limit"))
                    self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
                    self.assertIn(rate, proc.stdout)
                    self.assertIn("where it should not: 0 of 10; at most 1: yes", proc.stdout)
                    self.assertEqual(proc.stdout.count(" chose no skill before it was stopped ("), 3)
                    self.assertEqual(proc.stdout.splitlines()[-1],
                                     f"{self.STOPPED_EARLY}: {counts}; a longer session might have chosen one")

    def test_no_line_on_stopped_sessions_without_one(self):
        """Not where every session finished, though five chose no skill; and not where no rate is given."""
        self.install("claude", OURS, THEIRS, *(f"other-{i}" for i in range(10)))
        proc = self.run_with("claude", self.right)
        self.assertEqual(proc.stdout.count(" chose no skill; expected"), 5)
        self.assertNotIn(self.STOPPED_EARLY, proc.stdout)
        proc = self.run_with("claude", lambda i, row: None, ends={0: "limit", 1: "failed"})
        self.assertNotMeasured(proc, 2)
        self.assertNotIn(self.STOPPED_EARLY, proc.stdout)

    def test_a_proving_session_that_fails(self):
        """The 20 requests are not started, and the detector is not blamed."""
        self.install("claude", OURS, THEIRS, *(f"other-{i}" for i in range(10)))
        for probe, name in ((run_triggers.PROBE_NO, None), (run_triggers.PROBE_YES["claude"], OURS)):
            for args in ((), ("--probe",)):
                with self.subTest(probe=probe, args=args):
                    before = len(self.calls())
                    proc = self.run_with("claude", self.right, *args,
                                         probes={probe: self.session("claude", name, "failed")})
                    self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
                    self.assertIn(f"gave no answer: failed, {LIMIT}", proc.stdout)
                    self.assertNotIn("detector for", proc.stdout)
                    self.assertNotIn("detector proven", proc.stdout)
                    self.assertEqual(len(self.calls()) - before, 2)

    def test_a_proving_session_stopped_at_a_limit(self):
        """It counts as what it had chosen by then. The one that names the skill starts a whole review, so it can reach
        the turn limit."""
        self.install("claude", OURS)
        for probe, name, code, last in (
            (run_triggers.PROBE_YES["claude"], OURS, 0, "detector proven"),
            (run_triggers.PROBE_NO, None, 0, "detector proven"),
            (run_triggers.PROBE_YES["claude"], None, 3, "not measured: the detector for claude was not shown to tell "
             "the two apart"),
        ):
            with self.subTest(probe=probe, chose=name):
                proc = self.run_with("claude", self.right, "--probe", probes={
                    probe: self.session("claude", name, "limit")})
                self.assertEqual((proc.returncode, proc.stdout.splitlines()[-1]), (code, last))
                self.assertIn(f"chose {name or 'no skill'} before it was stopped (", proc.stdout)

    def test_a_session_that_runs_out_of_time(self):
        """A session is stopped at the time limit. It is no answer, even where it had chosen the skill."""
        self.install("claude", OURS)
        (self.bin / "claude").write_text(f"#!{sys.executable}\nimport time\nprint({self.session('claude', OURS)[0]!r}, "
                                         "flush=True)\ntime.sleep(30)\n", encoding="utf-8")
        proc = self.run_with("claude", self.right, "--probe", "--timeout", "1")
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        self.assertIn("gave no answer: failed, timed out; ", proc.stdout)

    def test_dry_run_starts_nothing(self):
        self.install("opencode", OURS, THEIRS)
        before = sorted(self.tmp.iterdir())
        proc = self.run_with("opencode", self.right, "--dry-run")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stdout.count("would run"), 22)
        self.assertEqual(self.calls(), [])
        self.assertEqual(sorted(self.tmp.iterdir()), sorted([*before, self.tmp / "table.json"]))

    def test_the_harness_may_not_edit(self):
        """What each command says to keep the session from changing a file."""
        for harness, mark in (("claude", "Edit,Write,NotebookEdit"), ("codex", "read-only")):
            self.assertIn(mark, run_triggers.command(harness, "x", 6)[0])
        self.assertEqual(json.loads(run_triggers.command("opencode", "x", 6)[1]["OPENCODE_PERMISSION"]),
                         {"edit": "deny", "bash": "deny"})
        self.install("opencode", OURS, THEIRS, *(f"other-{i}" for i in range(10)))
        self.run_with("opencode", self.right, "--probe")
        self.assertEqual({call[3] for call in self.calls()}, {'{"edit": "deny", "bash": "deny"}'})

    def test_exit_codes_of_a_wrong_call(self):
        for args, code in ((["--harness", "copilot"], 2), ([], 2), (["--help"], 0),
                           (["--harness", "claude", "--triggers", str(self.tmp / "none.json")], 2)):
            proc = subprocess.run([sys.executable, str(RUNNER), *args], env=self.env, capture_output=True, text=True,
                                  timeout=60)
            self.assertEqual(proc.returncode, code, args)
        (self.bin / "gemini").unlink()
        proc = self.run_with("gemini", self.right)
        self.assertEqual((proc.returncode, proc.stdout), (3, "not measured: gemini is not installed\n"))


if __name__ == "__main__":
    unittest.main()
