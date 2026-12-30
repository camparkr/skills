"""Tests for find.py, which sorts a project's files into agent files and those set aside, each with a reason."""

import sys

sys.dont_write_bytecode = True

import os  # noqa: E402
import subprocess  # noqa: E402
import unittest  # noqa: E402

from support import ScratchCase, make_fixtures, run  # noqa: E402

# The exit codes find.py promises in its docstring.
FOUND, USAGE, NONE = 0, 2, 3

INSTRUCTIONS = "project instructions: context for the agent, not an agent file"
OUTPUT_STYLE = "an output style: it sets the main agent's tone, and is not an agent file"
README = "a README: documentation for people, not an agent file"
SKILL = "a skill: review it with `skill-judge`"
NOT_AGENT_MD = "its name does not end in `.agent.md`: name it and say GitHub Copilot to have it reviewed"
UNDERSCORE = "Gemini CLI passes over a file whose name starts with `_`"
OTHER_HARNESS = "an agent for a harness this skill does not cover"
UNKNOWN = "harness not known; say which harness it is for"

AGENT = "---\nname: helper\ndescription: Reviews one change.\n---\nReview the change.\n"
CODEX_AGENT = 'name = "helper"\ndescription = "Reviews one change."\ndeveloper_instructions = "Review the change."\n'
# One agent file for each of the four harnesses, one for a fifth, and three files that are not agents.
EIGHT = (".claude/agents/helper.md", ".gemini/agents/helper.md", ".codex/agents/helper.toml", ".github/agents/helper.agent.md",
         ".opencode/agents/helper.md", "CLAUDE.md", ".claude/output-styles/terse.md", "skills/example/SKILL.md")


class FindCase(ScratchCase):
    def make(self, *paths, folder="project"):
        """A project that holds an agent's text at each path."""
        for path in paths:
            file = self.tmp / folder / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(CODEX_AGENT if path.endswith(".toml") else AGENT, encoding="utf-8")
        (self.tmp / folder).mkdir(exist_ok=True)
        return self.tmp / folder

    def find(self, project, *args, code=FOUND):
        """What find.py printed: (path, harness) for each agent file, and (path, reason) for each set aside."""
        proc = run("find.py", project, *args)
        self.assertEqual(proc.returncode, code, proc.stderr + proc.stdout)
        *lines, end = proc.stdout.split("\n")[:-1]
        self.assertEqual(end, f"[end: {len(lines)} lines]")
        rows = [line.split("\t") for line in lines]
        agents = [tuple(row) for row in rows if len(row) == 2]
        aside = [(row[0], row[2]) for row in rows if len(row) == 3 and row[1] == "set aside"]
        self.assertEqual(len(agents) + len(aside), len(rows))
        self.said = proc.stderr
        return agents, aside


class TestSearch(FindCase):
    def test_the_eight_files(self):
        """One agent file for each harness is found; the other four are set aside, each with a reason."""
        proc = run("find.py", self.make(*EIGHT))
        self.assertEqual((proc.returncode, proc.stderr), (FOUND, ""))
        self.assertEqual(proc.stdout.split("\n"), [
            ".claude/agents/helper.md\tClaude Code",
            ".codex/agents/helper.toml\tCodex",
            ".gemini/agents/helper.md\tGemini CLI",
            ".github/agents/helper.agent.md\tGitHub Copilot",
            f".claude/output-styles/terse.md\tset aside\t{OUTPUT_STYLE}",
            f".opencode/agents/helper.md\tset aside\t{OTHER_HARNESS}",
            f"CLAUDE.md\tset aside\t{INSTRUCTIONS}",
            f"skills/example/SKILL.md\tset aside\t{SKILL}",
            "[end: 8 lines]",
            "",
        ])

    def test_agent_files_in_subfolders(self):
        """Claude Code and Codex read the subfolders of their agents folder; Gemini CLI reads the top folder only."""
        project = self.make(".claude/agents/top.md", ".claude/agents/review/nested.md", ".claude/agents/review/deep/nested.md",
                            ".claude/agents/review/README.md", ".codex/agents/review/nested.toml", ".gemini/agents/review/nested.md",
                            "packages/api/.claude/agents/local.md")
        self.assertEqual(self.find(project), (
            [(".claude/agents/review/deep/nested.md", "Claude Code"), (".claude/agents/review/nested.md", "Claude Code"),
             (".claude/agents/top.md", "Claude Code"), (".codex/agents/review/nested.toml", "Codex"),
             ("packages/api/.claude/agents/local.md", "Claude Code")],
            [(".claude/agents/review/README.md", README)]))

    def test_each_kind_of_file_that_is_set_aside(self):
        rows = {
            "CLAUDE.md": INSTRUCTIONS, "docs/CLAUDE.local.md": INSTRUCTIONS, ".claude/CLAUDE.md": INSTRUCTIONS,
            "AGENTS.md": INSTRUCTIONS, "GEMINI.md": INSTRUCTIONS, ".gemini/system.md": INSTRUCTIONS,
            ".github/copilot-instructions.md": INSTRUCTIONS, ".github/instructions/web/hooks.instructions.md": INSTRUCTIONS,
            ".cursor/rules/style.mdc": INSTRUCTIONS, ".cursor/rules/style.md": INSTRUCTIONS,
            ".claude/output-styles/terse.md": OUTPUT_STYLE, "README.md": README, "skills/example/SKILL.md": SKILL,
            ".github/agents/notes.md": NOT_AGENT_MD, ".gemini/agents/_draft.md": UNDERSCORE,
            ".opencode/agents/helper.md": OTHER_HARNESS, ".cursor/agents/team/helper.md": OTHER_HARNESS,
        }
        project = self.make(".claude/agents/helper.md", *rows)
        self.assertEqual(self.find(project), ([(".claude/agents/helper.md", "Claude Code")], sorted(rows.items())))

    def test_other_files_are_not_listed(self):
        project = self.make(".claude/agents/helper.md", "CHANGELOG.md", "docs/planner.md", ".claude/commands/go.md", ".claude/agents/notes.txt",
                            "node_modules/x/.claude/agents/a.md", ".git/x/.claude/agents/a.md", ".codex/agents/a.md", "src/agents/a.md")
        self.assertEqual(self.find(project), ([(".claude/agents/helper.md", "Claude Code")], []))

    def test_copies_of_the_project_are_passed_over(self):
        """The copies Claude Code keeps in .claude/worktrees/ hold the project's own agent files over again."""
        copy = ".claude/worktrees/one"
        project = self.make(".claude/agents/helper.md", f"{copy}/.claude/agents/helper.md", f"{copy}/README.md",
                            "packages/api/.claude/worktrees/two/CLAUDE.md", "worktrees/three/CLAUDE.md")
        found = [(".claude/agents/helper.md", "Claude Code")]
        self.assertEqual(self.find(project), (found, [("worktrees/three/CLAUDE.md", INSTRUCTIONS)]))
        self.assertEqual(self.find(project, ".claude"), (found, []))
        # Named, or searched as a project of its own, a copy is read like any other folder.
        self.assertEqual(self.find(project, copy), ([(f"{copy}/.claude/agents/helper.md", "Claude Code")], [(f"{copy}/README.md", README)]))
        self.assertEqual(self.find(project / copy), (found, [("README.md", README)]))

    def test_a_project_kept_in_a_hidden_folder(self):
        """The fifth harness's rule reads the path inside the project, not the folders the project is in."""
        project = self.make(".claude/agents/helper.md", "notes.md", folder=".config/agents")
        self.assertEqual(self.find(project), ([(".claude/agents/helper.md", "Claude Code")], []))

    def test_a_folder_inside_a_git_project(self):
        """The search starts at the top of the project, and a path outside the folder given is printed whole."""
        project = self.make(".claude/agents/top.md", "packages/api/.claude/agents/local.md")
        env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        subprocess.run(["git", "init", "-q", str(project)], check=True, env=env)
        agents, aside = self.find(project / "packages/api")
        self.assertEqual(sorted(agents), sorted([(".claude/agents/local.md", "Claude Code"),
                                                 (str(project.resolve() / ".claude/agents/top.md"), "Claude Code")]))
        self.assertEqual(aside, [])
        self.assertEqual(self.find(project)[0], [(".claude/agents/top.md", "Claude Code"),
                                                 ("packages/api/.claude/agents/local.md", "Claude Code")])

    def test_a_folder_that_cannot_be_opened_is_listed(self):
        project = self.make(".claude/agents/helper.md", "locked/.claude/agents/hidden.md")
        os.chmod(project / "locked", 0)
        self.addCleanup(os.chmod, project / "locked", 0o700)
        if os.access(project / "locked", os.R_OK):
            self.skipTest("this account can open any folder")
        self.assertEqual(self.find(project), ([(".claude/agents/helper.md", "Claude Code")],
                                              [("locked", "this folder cannot be opened, so it was not searched")]))

    def test_two_names_for_one_file_are_two_agent_files(self):
        """A link in a second harness's folder gives a second agent, with that harness's access."""
        project = self.make(".claude/agents/helper.md")
        (project / ".gemini/agents").mkdir(parents=True)
        (project / ".gemini/agents/helper.md").symlink_to("../../.claude/agents/helper.md")
        self.assertEqual(self.find(project)[0], [(".claude/agents/helper.md", "Claude Code"), (".gemini/agents/helper.md", "Gemini CLI")])


class TestManySetAside(FindCase):
    """Where more than 20 files in a search share one reason, one line stands for them."""

    AGENT = ".claude/agents/helper.md"

    def readmes(self, count):
        return [f"packages/p{n:02}/README.md" for n in range(count)]

    def test_twenty_files_are_listed_one_by_one(self):
        project = self.make(self.AGENT, *self.readmes(20))
        self.assertEqual(self.find(project)[1], [(path, README) for path in self.readmes(20)])

    def test_more_than_twenty_files_share_one_line(self):
        project = self.make(self.AGENT, "CLAUDE.md", *self.readmes(21), *(f"skills/s{n:02}/SKILL.md" for n in range(30)))
        proc = run("find.py", project)
        self.assertEqual((proc.returncode, proc.stdout.split("\n")), (FOUND, [
            f"{self.AGENT}\tClaude Code",
            f"CLAUDE.md\tset aside\t{INSTRUCTIONS}",
            f"packages/p00/README.md and 20 more\tset aside\t{README}",
            f"skills/s00/SKILL.md and 29 more\tset aside\t{SKILL}",
            "[end: 4 lines]",
            "",
        ]))
        self.assertEqual(self.find(project, "packages", code=NONE)[1], [("packages/p00/README.md and 20 more", README)])

    def test_each_file_that_is_named_is_listed_by_itself(self):
        paths = self.readmes(25)
        project = self.make(self.AGENT, *paths)
        self.assertEqual(self.find(project, *paths, code=NONE)[1], [(path, README) for path in paths])
        # Beside a search of their folder too, where the files named do not count towards the 20.
        self.assertEqual(self.find(project, "packages", *paths[:3], code=NONE)[1],
                         [(path, README) for path in paths[:3]] + [(f"{paths[3]} and 21 more", README)])
        self.assertEqual(self.find(project, "packages", *paths[:5], code=NONE)[1], [(path, README) for path in paths])


class TestNamed(FindCase):
    def test_a_named_file_is_found_alone(self):
        project = self.make(*EIGHT)
        self.assertEqual(self.find(project, ".codex/agents/helper.toml"), ([(".codex/agents/helper.toml", "Codex")], []))
        self.assertEqual(self.find(project, ".codex/agents/helper.toml", project / ".codex/agents/helper.toml")[0],
                         [(".codex/agents/helper.toml", "Codex")])

    def test_files_may_be_named_before_and_after_the_harness(self):
        project = self.make("one.md", "two.md")
        self.assertEqual(self.find(project, "one.md", "--harness", "Codex", "two.md")[0], [("one.md", "Codex"), ("two.md", "Codex")])

    def test_a_file_elsewhere_needs_a_harness(self):
        project = self.make(".claude/agents/helper.md", "agents/planner.md")
        self.assertEqual(self.find(project, "agents/planner.md", code=NONE), ([], [("agents/planner.md", UNKNOWN)]))
        self.assertEqual(self.said, "find.py: No agent file found. Each file set aside is listed with its reason.\n")
        for harness in ("Claude Code", "Claude Code plugin", "Gemini CLI", "Codex", "GitHub Copilot"):
            with self.subTest(harness=harness):
                self.assertEqual(self.find(project, "agents/planner.md", "--harness", harness), ([("agents/planner.md", harness)], []))
                self.assertEqual(self.find(project, "--harness", harness, "agents/planner.md"), ([("agents/planner.md", harness)], []))

    def test_a_file_outside_the_project(self):
        project, other = self.make("notes.md"), self.make("planner.md", folder="downloads") / "planner.md"
        self.assertEqual(self.find(project, other, code=NONE), ([], [(str(other), UNKNOWN)]))
        self.assertEqual(self.find(project, other, "--harness", "Gemini CLI"), ([(str(other), "Gemini CLI")], []))

    def test_a_file_at_a_location_keeps_its_own_harness(self):
        project = self.make(*EIGHT, "agents/planner.md")
        self.assertEqual(self.find(project, ".gemini/agents/helper.md", "agents/planner.md", "CLAUDE.md", "--harness", "Codex"),
                         ([(".gemini/agents/helper.md", "Gemini CLI"), ("agents/planner.md", "Codex")], [("CLAUDE.md", INSTRUCTIONS)]))

    def test_a_copilot_file_with_a_short_name(self):
        project = self.make(".github/agents/notes.md")
        path = ".github/agents/notes.md"
        self.assertEqual(self.find(project, path, code=NONE), ([], [(path, NOT_AGENT_MD)]))
        self.assertEqual(self.find(project, path, "--harness", "Codex", code=NONE), ([], [(path, NOT_AGENT_MD)]))
        self.assertEqual(self.find(project, path, "--harness", "GitHub Copilot"), ([(path, "GitHub Copilot")], []))
        # The harness serves a file that is named, and not one that a search comes upon.
        self.assertEqual(self.find(project, "--harness", "GitHub Copilot", code=NONE), ([], [(path, NOT_AGENT_MD)]))

    def test_a_named_folder(self):
        project = self.make(*EIGHT, ".claude/agents/review/nested.md", "downloads/planner.md", "downloads/.codex/agents/a.toml")
        self.assertEqual(self.find(project, ".claude"), (
            [(".claude/agents/helper.md", "Claude Code"), (".claude/agents/review/nested.md", "Claude Code")],
            [(".claude/output-styles/terse.md", OUTPUT_STYLE)]))
        self.assertEqual(self.find(project, ".claude/agents/review"), ([(".claude/agents/review/nested.md", "Claude Code")], []))
        self.assertEqual(self.find(project, "downloads", "--harness", "Codex"), ([("downloads/.codex/agents/a.toml", "Codex")], []))


    def test_a_folder_and_a_file_inside_it(self):
        """The file is reviewed for the harness given, whichever is named first, and is listed once."""
        project = self.make("downloads/planner.md", "downloads/.github/agents/notes.md", "downloads/.codex/agents/a.toml")
        named = ("downloads/planner.md", "downloads/.github/agents/notes.md")
        for targets in (("downloads", *named), (*named, "downloads")):
            with self.subTest(targets=targets):
                self.assertEqual(self.find(project, *targets, "--harness", "GitHub Copilot"),
                                 ([("downloads/.codex/agents/a.toml", "Codex"), (named[1], "GitHub Copilot"), (named[0], "GitHub Copilot")], []))


class TestNothingToReview(FindCase):
    def test_the_empty_project(self):
        proc = run("find.py", self.project("empty"))
        self.assertEqual((proc.returncode, proc.stdout, proc.stderr),
                         (NONE, "[end: 0 lines]\n", "find.py: No agent file found. Name a file or a folder to review.\n"))

    def test_the_look_alike_project(self):
        """Every file of the project, named, is set aside; a search passes over the document, as it does any other."""
        project = self.project("look-alike")
        rows = [(".claude/output-styles/terse.md", OUTPUT_STYLE), ("CLAUDE.md", INSTRUCTIONS), ("docs/planner.md", UNKNOWN),
                ("skills/example/SKILL.md", SKILL)]
        self.assertEqual([path for path, _ in rows], sorted(make_fixtures.PROJECTS["look-alike"]))
        self.assertEqual(self.find(project, *(path for path, _ in rows), code=NONE), ([], rows))
        self.assertIn("No agent file found", self.said)
        self.assertEqual(self.find(project, code=NONE), ([], [row for row in rows if row[0] != "docs/planner.md"]))

    def test_the_largest_project_tested(self):
        self.assertEqual(len(self.find(self.project("twenty"))[0]), 20)

    def test_more_agent_files_than_were_tested(self):
        project = self.make(*(f".claude/agents/agent-{n}.md" for n in range(21)), ".codex/agents/a.toml", "CLAUDE.md")
        proc = run("find.py", project)
        self.assertEqual((proc.returncode, proc.stdout), (NONE, "[end: 0 lines]\n"))
        self.assertEqual(proc.stderr, "find.py: 22 agent files found, and this skill is tested with up to 20 at once. "
                                      "Name a folder or some of the files to review.\n")
        self.assertEqual(self.find(project, ".codex"), ([(".codex/agents/a.toml", "Codex")], []))


class TestUsage(FindCase):
    def test_a_path_that_does_not_exist(self):
        project = self.make(".claude/agents/helper.md")
        for args, said in (((project, "no/such.md"), "no/such.md cannot be read: no such file or folder"),
                           ((project, ".claude/agents/helper.md", "no"), "no cannot be read: no such file or folder"),
                           ((project / "none",), f"{project / 'none'} cannot be read: no such folder"),
                           ((project / ".claude/agents/helper.md",), "cannot be read: no such folder")):
            with self.subTest(args=args[1:]):
                proc = run("find.py", *args)
                self.assertEqual((proc.returncode, proc.stdout), (USAGE, ""))
                self.assertIn(said, proc.stderr)

    def test_a_harness_the_skill_does_not_cover(self):
        proc = run("find.py", self.make("a.md"), "a.md", "--harness", "OpenCode")
        self.assertEqual((proc.returncode, proc.stdout), (USAGE, ""))
        for name in ("Claude Code", "Claude Code plugin", "Gemini CLI", "Codex", "GitHub Copilot"):
            self.assertIn(name, proc.stderr)

    def test_no_project_and_an_unknown_option(self):
        for args in ((), (self.make("a.md"), "--format=json"), (self.make("a.md"), "a.md", "--harn", "Codex")):
            with self.subTest(args=args[1:]):
                proc = run("find.py", *args)
                self.assertEqual((proc.returncode, proc.stdout), (USAGE, ""))

    def test_help_starts_with_what_the_script_does(self):
        proc = run("find.py", "--help")
        self.assertEqual(proc.returncode, FOUND)
        self.assertTrue(proc.stdout.startswith("find.py: sort a project's files into agent files and those set aside.\n"), proc.stdout)


class TestChangesNothing(FindCase):
    def test_no_file_is_changed_or_made(self):
        project = self.make(*EIGHT)
        before = make_fixtures.manifest(project)
        self.find(project)
        self.assertEqual(make_fixtures.compare(before, project), [])


if __name__ == "__main__":
    unittest.main()
