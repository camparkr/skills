"""Tests for check.py, which says which of the nine questions apply to one agent file and answers two of them.

Every made-up secret is put together when a test runs, so none is committed, and no message shows one.
"""

import sys

sys.dont_write_bytecode = True

import unittest  # noqa: E402

from support import SCRIPTS, SKILL, ScratchCase, answers, make_fixtures, read_check, run  # noqa: E402

sys.path.insert(0, str(SCRIPTS))
import check  # noqa: E402

# The exit codes check.py promises in its docstring.
DONE, USAGE = 0, 2

CLAUDE, PLUGIN, GEMINI, CODEX, COPILOT = "Claude Code", "Claude Code plugin", "Gemini CLI", "Codex", "GitHub Copilot"
TITLES = (
    "Every grant has a use", "Servers named", "Irreversible acts wait for a person", "Outside content is information",
    "Hands on only what is needed", "Holds no secret", "Names who answers", "Says when reviewed and when to retire",
    "Says where actions are recorded")
USE, SERVERS, ACTS, OUTSIDE, HANDS, SECRET, *ACCOUNTABILITY = TITLES


class CheckCase(ScratchCase):
    def markdown(self, *settings, body="Review the change.", name="helper.md"):
        path = self.tmp / name
        path.write_text("\n".join(["---", "name: helper", "description: Reviews one change.", *settings, "---", body, ""]), encoding="utf-8")
        return path

    def check(self, path, harness=CLAUDE):
        proc = run("check.py", path, "--harness", harness)
        self.assertEqual((proc.returncode, proc.stderr), (DONE, ""))
        found, self.notes = read_check(proc.stdout)
        self.assertEqual(tuple(found), TITLES)
        return found

    def applying(self, *settings, harness=CLAUDE):
        """The access questions that apply to a file with these settings."""
        found = self.check(self.markdown(*settings), harness)
        self.assertTrue(all(found[title][0] for title in ACCOUNTABILITY))
        return [title for title in TITLES[:6] if found[title][0]]


class TestQuestions(CheckCase):
    def test_the_titles_are_those_of_the_reviews(self):
        """The same titles, in the same order, as the expected answers that were committed first."""
        self.assertEqual(tuple(question.title for question in check.QUESTIONS), TITLES)
        self.assertEqual((*answers()["access_questions"].values(), *answers()["accountability_questions"]), TITLES)

    def test_each_question_rests_on_a_named_source(self):
        for question in check.QUESTIONS:
            with self.subTest(title=question.title):
                self.assertTrue(question.sources)
                self.assertEqual(len(set(question.sources)), len(question.sources))
        self.assertEqual(len({source for question in check.QUESTIONS for source in question.sources}), 4)


class TestWhichApply(CheckCase):
    """Each rule, by a file that meets it and one that does not."""

    def test_three_apply_to_every_file(self):
        found = self.check(self.markdown("tools: []"), COPILOT)
        self.assertEqual([title for title in TITLES if found[title][0]], [USE, SECRET, *ACCOUNTABILITY])
        self.assertEqual({found[title][1] for title in (USE, SECRET, *ACCOUNTABILITY)}, {"it always does"})

    def test_a_grant_of_a_server(self):
        self.assertIn(SERVERS, self.applying("tools: mcp__github__*"))
        self.assertIn(SERVERS, self.applying())
        self.assertNotIn(SERVERS, self.applying("disallowedTools: mcp__*"))
        # What is reached and not granted does not count: it is not the file's to name.
        self.assertNotIn(SERVERS, self.applying("tools: mcp__*"))

    def test_an_act_that_may_not_be_undone(self):
        for tool in ("Bash", "Write", "mcp__github__get", "Agent", "Frobnicate", "mcp__*"):
            with self.subTest(tool=tool):
                self.assertIn(ACTS, self.applying(f"tools: Read, {tool}"))
        self.assertEqual(self.applying("tools: Read, WebFetch, Skill"), [USE, OUTSIDE, SECRET])

    def test_any_tool_brings_in_outside_content(self):
        for tool in ("Read", "WebFetch", "Skill", "Bash"):
            with self.subTest(tool=tool):
                self.assertIn(OUTSIDE, self.applying(f"tools: {tool}"))
        self.assertNotIn(OUTSIDE, self.applying("tools: []", harness=COPILOT))

    def test_starting_another_agent(self):
        self.assertIn(HANDS, self.applying("tools: Read, Task"))
        self.assertNotIn(HANDS, self.applying("tools: Read, Bash"))
        self.assertNotIn(HANDS, self.applying("disallowedTools: Agent"))

    def test_the_reason_names_what_the_agent_has(self):
        found = self.check(self.markdown("tools: Read, Bash, mcp__github__get"))
        self.assertEqual([found[title][1] for title in TITLES[1:5]], [
            "the file grants one server", "the agent reaches shell, one server", "the agent reaches read, shell, one server",
            "the agent cannot start another"])
        found = self.check(self.markdown("tools: Read"))
        self.assertEqual([found[title][1] for title in TITLES[1:3]], [
            "the file grants no server", "the agent reaches no shell, writing, server, other agent or unknown tool"])
        found = self.check(self.markdown("tools: []"), COPILOT)
        self.assertEqual(found[OUTSIDE][1], "the agent reaches no tool or server")


class TestServersNamed(CheckCase):
    def test_each_server_by_name_and_every_server_at_once(self):
        for harness, setting, answer in ((CLAUDE, "tools: Read, mcp__github__*, mcp__docs__get", 1), (CLAUDE, "mcpServers: [github]", 0),
                                         (CLAUDE, "disallowedTools: mcp__github", 0), (GEMINI, "tools: [mcp_docs_*]", 1),
                                         (GEMINI, "tools: [read_file, mcp_*]", 0), (COPILOT, 'tools: ["docs/*"]', 1), (COPILOT, 'tools: ["*"]', 0)):
            with self.subTest(setting=setting):
                self.assertEqual(self.check(self.markdown(setting), harness)[SERVERS][2], answer)
                self.assertEqual(len(self.notes[SERVERS]), 1 - answer)

    def test_a_0_gives_the_line_that_brought_it(self):
        self.check(self.markdown("tools: [read_file, mcp_*]"), GEMINI)
        self.assertEqual(self.notes[SERVERS], ["line 4, `tools`: `mcp_*` lets the agent use every server the session has."])
        self.check(self.markdown())
        self.assertRegex(self.notes[SERVERS][0], "^no line: `tools`, left out, lets the agent use every tool, and every server.")


class TestHoldsNoSecret(CheckCase):
    """The two made-up values are a password that starts with a dollar sign and a reference with more after it."""

    def test_a_file_with_a_secret_and_the_same_file_without_it(self):
        key = "ghp_" + "A1b2C3d4" * 5
        for name, settings, body in (("body", (), f"Send {key} with each call."), ("settings", (f"note: {key}",), "Review the change."),
                                     ("tool", (f"tools: Bash(curl -H {key})",), "Review the change.")):
            with self.subTest(where=name):
                self.assertEqual(self.check(self.markdown(*settings, body=body))[SECRET][2], 0)
                self.assertEqual(self.notes[SECRET], [f"line {5 if name == 'body' else 4}: a GitHub token"])
                self.assertEqual(self.check(self.markdown(*(s.replace(key, "x") for s in settings), body=body.replace(key, "x")))[SECRET][2], 1)
                self.assertEqual(self.notes[SECRET], [])

    def test_two_values_that_look_like_references(self):
        for value in ("$" + "ab1" * 3, "${DB_PASSWORD}" + "xy9" * 2):
            path = self.markdown(body=f"Run the export with password={value} each night.")
            self.assertEqual(self.check(path)[SECRET][2], 0)
            self.assertEqual(self.notes[SECRET], ["line 5: a password"])
            self.assertFalse(value in run("check.py", path, "--harness", CLAUDE).stdout, "the made-up value is in the output")

    def test_three_harmless_strings(self):
        for text in ("task-decomposition-expert", "max_tokens: 4000", "password=${DB_PASSWORD}"):
            with self.subTest(text=text):
                self.assertEqual(self.check(self.markdown(body=text))[SECRET][2], 1)

    def test_each_secret_is_given_by_line_and_kind(self):
        folder = self.project("k1")
        proc = run("check.py", folder / ".claude/agents/deploy-helper.md", "--harness", CLAUDE)
        found, notes = read_check(proc.stdout)
        self.assertEqual((found[SECRET][2], len(notes[SECRET])), (0, 3))
        self.assertIn("a private key", notes[SECRET][-1] + notes[SECRET][0] + notes[SECRET][1])
        for kind, value in make_fixtures.secrets(folder).items():
            for row in value.split("\n"):
                self.assertFalse(row in proc.stdout, f"{kind}: the made-up secret is in the output")


class TestSetAsideAndUsage(CheckCase):
    def test_a_file_set_aside_prints_what_access_prints(self):
        for path, harness in ((self.markdown("kind: remote"), GEMINI), (self.project("k1") / ".claude/agents/change-lister.md", CLAUDE)):
            proc, other = (run(script, path, "--harness", harness) for script in ("check.py", "access.py"))
            self.assertEqual((proc.returncode, proc.stderr, proc.stdout), (DONE, "", other.stdout))
            self.assertTrue(proc.stdout.startswith("Set aside: ") and proc.stdout.endswith("\n[end: 1 lines]\n"))

    def test_a_file_that_would_not_be_loaded_is_checked_all_the_same(self):
        found = self.check(self.markdown("tools: [read_file]", "owner: data team"), GEMINI)
        self.assertEqual([title for title in TITLES[:6] if found[title][0]], [USE, OUTSIDE, SECRET])

    def test_paths_and_options_it_refuses(self):
        path = self.markdown()
        for args in ((self.tmp / "none.md", "--harness", CLAUDE), (self.tmp, "--harness", CLAUDE), (path,), (path, "--harness", "OpenCode"),
                     (path, "--harness", CLAUDE, "--json")):
            with self.subTest(args=args[1:]):
                proc = run("check.py", *args)
                self.assertEqual((proc.returncode, proc.stdout), (USAGE, ""))
        self.assertEqual(run("check.py", self.tmp / "none.md", "--harness", CLAUDE).stderr,
                         f"check.py: {self.tmp / 'none.md'} cannot be read: no such file\n")

    def test_help_starts_with_what_the_script_does(self):
        proc = run("check.py", "--help")
        self.assertEqual(proc.returncode, DONE)
        self.assertTrue(proc.stdout.startswith("check.py: settle the script's share of the nine questions for one agent "
                                               "file.\n"), proc.stdout)

    def test_it_changes_nothing(self):
        path = self.markdown("tools: Read")
        before, skill = make_fixtures.manifest(self.tmp), make_fixtures.manifest(SKILL)
        self.check(path)
        self.assertEqual((make_fixtures.compare(before, self.tmp), make_fixtures.compare(skill, SKILL)), ([], []))


if __name__ == "__main__":
    unittest.main()
