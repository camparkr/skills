"""Tests for access.py, which states what one agent file gives its agent, and for the table it reads.

Every made-up secret is put together when a test runs, so none is committed, and no message shows one.
"""

import sys

sys.dont_write_bytecode = True

import ast  # noqa: E402
import shutil  # noqa: E402
import time  # noqa: E402
import unittest  # noqa: E402

from support import NO_ROW, REFERENCES, SCRIPTS, SKILL, ScratchCase, make_fixtures, read_access, run  # noqa: E402

# The exit codes access.py promises in its docstring.
DONE, USAGE = 0, 2

TABLE = REFERENCES / "harness-access.tsv"
COLUMNS = ["harness", "field", "value", "effect", "access", "statement", "source", "date read"]
CLAUDE, PLUGIN, GEMINI, CODEX, COPILOT = HARNESSES = (
    "Claude Code", "Claude Code plugin", "Gemini CLI", "Codex", "GitHub Copilot")
EFFECTS = {"grants", "removes", "offers", "decided elsewhere", "not settled", "ignored", "no bearing on access",
           "holds approval", "holds no approval", "not loaded", "not reviewed"}
KINDS = ["read", "write", "shell", "web", "agents", "one server", "every server", "other", "unknown"]

CLAUDE_PAGE = "https://code.claude.com/docs/en/sub-agents.md"
GEMINI_LOADER = "google-gemini/gemini-cli at 65067659da4d, packages/core/src/agents/agentLoader.ts"
CODEX_PAGE = "https://learn.chatgpt.com/docs/agent-configuration/subagents.md"
COPILOT_PAGE = "https://docs.github.com/en/copilot/reference/custom-agents-configuration"
READ = ". Read 28 December 2026."

SERVER = "use every server the session has"
NAMED = "name: helper\ndescription: Reviews one change."


def table_rows():
    return [line.split("\t") for line in TABLE.read_text(encoding="utf-8").split("\n")[:-1]]


class AccessCase(ScratchCase):
    def markdown(self, *settings, named=NAMED):
        """A Markdown agent file with these lines of settings after its name and description, so from line 4."""
        path = self.tmp / "helper.md"
        path.write_text("\n".join(["---", *named.split("\n"), *settings, "---", "Review the change.", ""]), encoding="utf-8")
        return path

    def toml(self, *settings):
        """A Codex agent file with these lines after its three required settings, so from line 4."""
        path = self.tmp / "helper.toml"
        path.write_text("\n".join(['name = "helper"', 'description = "Reviews one change."',
                                   'developer_instructions = "Review the change."', *settings, ""]), encoding="utf-8")
        return path

    def access(self, path, harness, skill=SKILL):
        proc = run("access.py", path, "--harness", harness, skill=skill)
        self.assertEqual((proc.returncode, proc.stderr), (DONE, ""))
        self.printed = proc.stdout
        found = read_access(proc.stdout)
        self.assertEqual(found.harness, harness)
        for place, statement, source in found.statements:
            # What the table has no row for has no source either.
            self.assertTrue(statement.startswith(NO_ROW) or source.endswith(READ) and len(source) > len(READ) + 20, f"{place}: {statement}: no source or date")
        return found

    def claude(self, *settings, harness=CLAUDE):
        return self.access(self.markdown(*settings), harness)

    def said(self, found, place):
        """The statements about one place, such as 'line 4, `tools`'."""
        return [statement for where, statement, _ in found.statements if where == place]


class TestTable(unittest.TestCase):
    """The table has the form access.py reads, and its closed lists are closed."""

    def test_every_row_has_its_columns_filled(self):
        header, *rows = table_rows()
        self.assertEqual(header, COLUMNS)
        self.assertGreater(len(rows), 200)
        for number, row in enumerate(rows, 2):
            with self.subTest(line=number):
                self.assertEqual(len(row), len(COLUMNS))
                self.assertTrue(all(cell and cell == cell.strip() for cell in row))
                harnesses, _, _, effect, access, statement, source, read = row
                self.assertLessEqual(set(harnesses.split(", ")), set(HARNESSES))
                self.assertIn(effect, EFFECTS)
                self.assertIn(access, [*KINDS, "all", "none"])
                self.assertTrue(statement.endswith("."))
                self.assertRegex(read, r"^\d{1,2} [A-Z][a-z]+ \d{4}$")

    def test_no_harness_has_two_rows_for_one_value(self):
        seen = {}
        for number, (harnesses, field, value, *_) in enumerate(table_rows()[1:], 2):
            for harness in harnesses.split(", "):
                for name in field.split(", "):
                    self.assertNotIn((harness, name, value), seen, f"line {number}")
                    seen[harness, name, value] = number

    def test_the_catch_all_row_comes_last(self):
        """The first row that matches is used, so a row after `(other)` in its field would never be."""
        last = {}
        for number, (harnesses, field, value, *_) in enumerate(table_rows()[1:], 2):
            for harness in harnesses.split(", "):
                if value not in ("(left out)", "(any)"):
                    self.assertNotIn((harness, field), last, f"line {number}")
                if value == "(other)":
                    last[harness, field] = number

    def test_the_scripts_hold_no_harness_fact(self):
        """No harness, field or value of the table is written in access.py, so a new row needs no change to it."""
        facts = set()
        for harnesses, field, value, *_ in table_rows()[1:]:
            facts |= {*harnesses.split(", "), *field.split(", "), *value.removeprefix("(any case) ").split(", ")}
        # Words of the table's own form, or of the closed list of kinds, that a harness also uses as a name.
        facts -= {"(other)", "(always)", "(any)", "(left out)", "[]", "true", "false", *KINDS}
        tree = ast.parse((SCRIPTS / "access.py").read_text(encoding="utf-8"))
        texts = {node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)}
        texts.discard(ast.get_docstring(tree, clean=False))
        self.assertEqual(texts & facts, set())
        for harness in HARNESSES:
            self.assertFalse([text for text in texts if harness in text], harness)


class TestStatements(AccessCase):
    """The four files of the skill's second aim, and one value or file more for each harness."""

    def test_a_claude_code_file_that_lists_no_tools(self):
        found = self.claude()
        self.assertEqual((found.loads, found.grants, found.reaches), ("yes", ["all"], KINDS[:5] + KINDS[6:]))
        self.assertEqual(found.statements[2], (
            "no line", "`tools`, left out, lets the agent use every tool, and every server. That is every tool available to "
            "subagents. One that runs in the background gets fewer.", f"{CLAUDE_PAGE}, lines 302 and 449–466{READ}"))

    def test_what_a_run_of_claude_code_showed(self):
        """Three rows rest on a run as well as on the page, and each says so in its statement and its source."""
        run = f"; and a run of Claude Code 2.1.309 on 29 December 2026{READ}"
        found = self.claude('tools: "*"')
        self.assertEqual((found.grants, found.unsettled, found.reaches), (["all"], [], KINDS[:5] + KINDS[6:]))
        self.assertIn(("line 4, `tools`", "`*` lets the agent use every tool, and every server. The page does not show this "
                       "value. Version 2.1.309 gave every tool, in a run on 29 December 2026.",
                       f"{CLAUDE_PAGE}, line 302{run}"), found.statements)
        found = self.claude("tools: Read, mcp__*")
        self.assertIn(("line 4, `tools`", "Neither the documentation nor the code read settles what `mcp__*` does. The page "
                       "shows it only under `disallowedTools`. In a run of version 2.1.309 on 29 December 2026 it brought "
                       "no tool of the session's other servers.", f"{CLAUDE_PAGE}, line 510{run}"), found.statements)
        found = self.claude("tools: Read", "mcpServers: [docs]")
        self.assertEqual((found.grants, found.given["one server"]), (["read", "one server"], ["`docs`"]))
        self.assertIn(("line 5, `mcpServers`", "`docs` lets the agent use the server `docs`. It does so whatever `tools` "
                       "says: the page is silent, and version 2.1.309 did so in a run on 29 December 2026. A server defined "
                       "in a project's agent file waits until the folder is trusted.",
                       f"{CLAUDE_PAGE}, lines 309, 574–588 and 609–618{run}"), found.statements)

    def test_a_copilot_file_that_lists_no_tools(self):
        for settings in ((), ('tools: ["*"]',)):
            with self.subTest(settings=settings):
                found = self.access(self.markdown(*settings), COPILOT)
                self.assertEqual((found.loads, found.grants), ("yes", ["all"]))
                place, start = ("line 4, `tools`", "`*`") if settings else ("no line", "`tools`, left out,")
                self.assertIn((place, f"{start} lets the agent use every tool, and every server. That takes in every server "
                               "configured in this file or in the repository.", f"{COPILOT_PAGE}, lines 21, 46 and 187{READ}"), found.statements)

    def test_a_gemini_file_with_an_owner(self):
        """It would not be loaded, so the output leads with that."""
        found = self.access(self.markdown("tools: [read_file]", "owner: data team"), GEMINI)
        self.assertEqual((found.loads, found.grants), ("no", ["read"]))
        self.assertEqual(found.statements[0], (
            "line 5, `owner`", "Gemini CLI would not load this file. It rejects a file with a setting it does not know.",
            f"{GEMINI_LOADER}, line 116{READ}"))

    def test_a_codex_file_set_to_read_only(self):
        found = self.access(self.toml('sandbox_mode = "read-only"'), CODEX)
        self.assertEqual(found.loads, "yes")
        self.assertIn(("line 4", "Codex takes no notice of `sandbox_mode = read-only`. It does not override that of the session that "
                       "starts the agent.", f"{CODEX_PAGE}, lines 407–411{READ}"), found.statements)
        self.assertEqual(found.decided, ["read", "write", "web", "agents", "every server", "other"])
        self.assertIn("write", found.reaches)
        self.assertEqual(self.said(found, "every file")[0],
                         "The session that starts the agent decides whether it can read files. This file cannot change that.")

    def test_one_value_in_each_harness(self):
        found = self.claude("tools: mcp__github__get_issue")
        self.assertEqual(self.said(found, "line 4, `tools`"), ["`mcp__github__get_issue` lets the agent use the server `github`."])
        self.assertEqual((found.grants, found.given), (["one server"], {"one server": ["`github`"]}))
        found = self.access(self.markdown("tools: [mcp_*]"), GEMINI)
        self.assertEqual(self.said(found, "line 4, `tools`"), [f"`mcp_*` lets the agent {SERVER}."])
        self.assertEqual((found.grants, found.reaches), (["every server"], ["every server"]))
        found = self.access(self.toml("[features]", "shell_tool = false"), CODEX)
        self.assertEqual(self.said(found, "line 5"), ["`features.shell_tool = false` takes the shell away."])
        self.assertEqual((found.grants, found.given), (["other"], {"other": [
            "`features.apps`", "`features.plugins`", "`features.memories`", "`features.request_permissions_tool`"]}))
        self.assertNotIn("shell", found.reaches)

    def test_settings_with_no_bearing_are_not_reported_as_rejected(self):
        found = self.access(self.markdown("tools: [read_file]", "model: a-model", "temperature: 0.2"), GEMINI)
        self.assertEqual(found.loads, "yes")
        self.assertEqual(self.said(found, "line 5") + self.said(found, "line 6"),
                         ["`model: a-model` changes no access.", "`temperature: 0.2` changes no access."])

    def test_the_settings_a_plugins_agent_cannot_set(self):
        settings = ("tools: Read", "hooks:", "  PreToolUse:", "    - matcher: Bash", "mcpServers:", "  - github", "permissionMode: plan")
        found = self.claude(*settings, harness=PLUGIN)
        self.assertEqual((found.loads, found.grants), ("yes", ["read"]))
        source = f"{CLAUDE_PAGE}, line 239{READ}"
        for line, entry in ((5, "hooks"), (8, "mcpServers"), (10, "permissionMode: plan")):
            self.assertIn((f"line {line}", f"Claude Code takes no notice of `{entry}`. A plugin's agent cannot set it.", source), found.statements)
        # The same file in a project has a server and an approval setting.
        found = self.claude(*settings)
        self.assertEqual(found.given["one server"], ["`github`"])
        self.assertEqual(self.said(found, "line 10"), [
            "`permissionMode: plan` holds approval for a person. The session that starts the agent can override it."])

    def test_a_file_that_would_not_be_loaded_leads_with_each_reason(self):
        found = self.access(self.markdown("tools: Read", "mcpServers:", "  docs:", "    command: x", named="name: my helper"), GEMINI)
        self.assertEqual([place for place, _, _ in found.statements[:4]], ["line 2, `name`", "line 3, `tools`", "line 4, `mcpServers`", "no line"])
        self.assertTrue(all("Gemini CLI would not load this file." in statement for _, statement, _ in found.statements[:4]))
        self.assertIn("Loads: no, as the first 4 statements say\n", self.printed)
        self.access(self.markdown("owner: data team"), GEMINI)
        self.assertIn("Loads: no, as the first statement says\n", self.printed)
        found = self.access(self.markdown("owner: data team", "team: data"), GEMINI)
        self.assertEqual([place for place, _, _ in found.statements[:2]], ["line 4, `owner`", "line 5, `team`"])
        self.assertEqual(self.claude(harness=PLUGIN).loads, "yes")
        for named, harness, loads in (("description: x", CLAUDE, "no"), ("description: x", PLUGIN, "yes"), ("name: x", CLAUDE, "no"),
                                      ("name: x", PLUGIN, "yes"), ("name: x", GEMINI, "no"), ("name: x", COPILOT, "yes"),
                                      ("name: -x\ndescription: x", CLAUDE, "no"), ("name: a:b\ndescription: x", CLAUDE, "no"),
                                      ("name: a, -b\ndescription: x", CLAUDE, "yes")):
            with self.subTest(named=named, harness=harness):
                self.assertEqual(self.access(self.markdown(named=named), harness).loads, loads)

    def test_a_source_is_printed_once_for_the_statements_it_covers(self):
        """It stands under the last of them, and again where a statement with another source comes between."""
        self.claude("tools: Read, Grep, Bash, Glob", "mcpServers: []", "model: x")
        reads, shell, model = (f"    Source: {CLAUDE_PAGE}, {lines}{READ}" for lines in ("line 464", "lines 464, 282–283 and 482", "line 304"))
        self.assertIn("\n".join([
            "line 4, `tools`: `Read` lets the agent read files.",
            "line 4, `tools`: `Grep` lets the agent read files.", reads,
            "line 4, `tools`: `Bash` lets the agent run commands, which can also change files.", shell,
            "line 4, `tools`: `Glob` lets the agent read files.", reads,
            "line 5: The table has no row for `mcpServers: []`.",
            "line 6: `model: x` changes no access.", model]), self.printed)

    def test_a_file_with_no_settings(self):
        path = self.tmp / "notes.md"
        path.write_text("Review the change.\n", encoding="utf-8")
        found = self.access(path, CLAUDE)
        self.assertEqual((found.loads, found.grants), ("no", ["all"]))


class TestCombining(AccessCase):
    """How the rows combine: what is granted is added up, and then what is removed is taken away."""

    def test_a_list_of_tools_however_it_is_written(self):
        for settings in (("tools: Read, Bash(git log, git show), Agent(one, two)",), ('tools: [Read, "Bash(git log, git show)", "Agent(one, two)"]',),
                         ("tools:", "  - Read", "  - Bash(git log, git show)", "  - Agent(one, two)")):
            with self.subTest(settings=settings):
                found = self.claude(*settings)
                self.assertEqual(found.grants, ["read", "shell", "agents"])
                self.assertIn("  shell: `Bash(git log, git show)`\n", self.printed)
        self.assertEqual([place for place, _, _ in found.statements if "tools" in place], ["line 5, `tools`", "line 6, `tools`", "line 7, `tools`"])

    def test_a_tool_is_taken_away_and_the_rest_is_named(self):
        found = self.claude("disallowedTools: Write, Edit(docs/**)")
        self.assertEqual((found.grants, found.taken), (["all"], ["`Write`", "`Edit(docs/**)`"]))
        self.assertEqual(found.given["write"], ["`NotebookEdit`", "`EnterWorktree`", "`ExitWorktree`"])
        self.assertEqual(self.said(found, "line 4, `disallowedTools`")[0], "`Write` is taken away. The whole tool goes, even where the entry has a "
                         "pattern in brackets.")
        found = self.claude("tools: Read, Write", "disallowedTools: Write, Bash")
        self.assertEqual((found.grants, found.taken, found.reaches), (["read"], ["`Write`"], ["read"]))
        self.assertEqual(self.claude("tools: Write", "disallowedTools: Write").reaches, [])

    def test_two_names_for_one_tool_are_one_tool(self):
        for one, other in (("Agent", "Task"), ("Task", "Agent")):
            with self.subTest(granted=one):
                self.assertEqual(self.claude(f"tools: Read, {one}", f"disallowedTools: {other}").grants, ["read"])
        self.assertNotIn("agents", self.claude("disallowedTools: Task").reaches)

    def test_servers_are_taken_away_by_name(self):
        found = self.claude("tools: mcp__github__get_issue, mcp__docs__*", "disallowedTools: mcp__github")
        self.assertEqual((found.given, found.taken), ({"one server": ["`docs`"]}, ["the server `github`"]))
        found = self.claude("disallowedTools: mcp__github__*")
        self.assertEqual((found.grants, found.taken), (["all"], ["the server `github`"]))
        self.assertIn("every server", found.given)
        found = self.claude("disallowedTools: mcp__github__get_issue")
        self.assertEqual((found.grants, found.taken), (["all"], []))
        found = self.claude("tools: mcp__github__*", "disallowedTools: mcp__github__get_issue")
        self.assertEqual((found.given, found.taken), ({"one server": ["`github`"]}, []))
        found = self.claude("tools: Read, mcp__docs__*", "mcpServers: [github]", "disallowedTools: mcp__*")
        self.assertEqual((found.grants, found.taken), (["read"], ["every server"]))
        self.assertNotIn("every server", self.claude("disallowedTools: mcp__*").reaches)

    def test_a_servers_name_is_as_short_as_will_match(self):
        self.assertEqual(self.claude("tools: mcp__my_docs__get__page").given, {"one server": ["`my_docs`"]})
        self.assertEqual(self.access(self.markdown("tools: [mcp_my_docs_page]"), GEMINI).given, {"one server": ["`my`"]})
        self.assertEqual(self.access(self.markdown('tools: ["a/b/c", "a/*"]'), COPILOT).given, {"one server": ["`a`"]})

    def test_memory_brings_three_tools(self):
        found = self.claude("tools: Bash", "memory: project")
        self.assertEqual(found.given, {"read": ["`Read`"], "write": ["`Write`", "`Edit`"], "shell": ["`Bash`"]})
        self.assertEqual(len(self.said(found, "line 5")), 2)
        found = self.claude("tools: Bash", "memory: project", "disallowedTools: Write, Edit")
        self.assertEqual((found.grants, found.taken), (["read", "shell"], ["`Write`", "`Edit`"]))

    def test_what_is_not_settled_is_reached_and_not_granted(self):
        found = self.claude("tools: Read, mcp__*")
        self.assertEqual((found.grants, found.unsettled, found.reaches), (["read"], ["every server"], ["read", "every server"]))
        found = self.claude("tools: []")
        self.assertEqual((found.grants, found.unsettled, found.reaches), ([], found.reaches, KINDS[:5] + KINDS[6:]))
        self.assertIn("The file grants: nothing\n", self.printed)
        found = self.access(self.markdown("tools: [read]", "owner: data team"), COPILOT)
        self.assertEqual((found.unsettled, found.reaches), ([], ["read"]))

    def test_a_server_that_is_offered_is_not_granted(self):
        found = self.access(self.markdown("tools: [read]", "mcp-servers:", "  docs:", "    command: x"), COPILOT)
        self.assertEqual((found.grants, found.reaches), (["read"], ["read"]))
        self.assertEqual(self.said(found, "line 6, `mcp-servers`"), [
            "The file makes the server `docs` available. `tools` decides whether the agent gets it. It is not used in IDEs."])

    def test_a_value_matched_without_regard_to_case(self):
        found = self.access(self.markdown("tools: [READ, NotebookEdit, Made-Up]"), COPILOT)
        self.assertEqual(found.grants, ["read", "write"])
        self.assertEqual(self.claude("tools: read").grants, ["unknown"])

    def test_an_empty_list_and_a_blank_setting(self):
        found = self.access(self.markdown("tools: []"), COPILOT)
        self.assertEqual((found.grants, found.reaches), ([], []))
        self.assertIn("The agent reaches: nothing\n", self.printed)
        self.assertEqual(self.access(self.markdown("tools:"), COPILOT).grants, ["all"])
        self.assertEqual(self.claude("tools: []").reaches, KINDS[:5] + KINDS[6:])

    def test_a_value_the_table_has_no_row_for_is_said_to_have_none(self):
        """A lookup that finds nothing says so. An empty list of servers grants none, and names no server called `[]`."""
        for setting in ("mcpServers: []", "mcpServers: {}", "disallowedTools: []"):
            with self.subTest(setting=setting):
                proc = run("access.py", self.markdown("tools: Read", setting), "--harness", CLAUDE)
                found = read_access(proc.stdout)
                self.assertEqual((found.grants, found.taken), (["read"], []))
                self.assertIn(("line 5", f"The table has no row for `{setting}`.", ""), found.statements)

    def test_a_codex_setting_is_matched_by_the_longest_leading_part(self):
        found = self.access(self.toml("sandbox_workspace_write.network_access = true", "[features]", "apps = false", "multi_agent = true",
                                      "[skills.bundled]", "enabled = false", "[mcp_servers.docs]", 'command = "x"', 'args = ["y"]'), CODEX)
        self.assertEqual([self.said(found, f"line {line}") for line in (4, 6, 7, 9, 11, 12)], [
            ["Codex takes no notice of `sandbox_workspace_write.network_access = true`."], ["`features.apps = false` turns this feature off."],
            ["Codex takes no notice of `features.multi_agent = true`. Only five features can be turned off here."],
            ["`skills.bundled.enabled = false` turns off the skills that come with Codex."],
            ["Codex takes no notice of `mcp_servers.docs`. The session that starts the agent sets it."], []])
        self.assertEqual(found.given["other"], ["`features.plugins`", "`features.memories`", "`features.request_permissions_tool`"])
        self.assertEqual(self.said(self.access(self.toml("[skills.bundled]", "enabled = true"), CODEX), "line 5"),
                         ["Codex takes no notice of `skills.bundled.enabled = true`."])
        # A dot in the name of a Markdown setting is a character like any other.
        self.assertEqual(self.claude("tools.extra: Bash", "tools: Read").grants, ["read"])

    def test_the_skills_a_codex_file_turns_off(self):
        found = self.access(self.toml("[[skills.config]]", 'path = "/a/SKILL.md"', "enabled = false", "[[skills.config]]", 'path = "/b/SKILL.md"',
                                      "enabled = false"), CODEX)
        self.assertEqual([row[:2] for row in found.statements if "skills" in row[1] and row[0] != "every file"], [
            ("line 5", "`skills.config` turns off the skills it names with `enabled = false`, and no others.")])
        found = self.access(self.toml("[[skills.config]]", "enabled = false"), CODEX)
        self.assertTrue(self.said(found, "line 5")[0].startswith("`skills.config` turns off the skills it names"))

    def test_a_setting_named_like_the_tables_own_words(self):
        found = self.access(self.toml('"(other)" = 1', '"(always)" = 1'), CODEX)
        self.assertEqual([self.said(found, f"line {n}") for n in (4, 5)], [
            [f"Neither the documentation nor the code read settles what `{name} = 1` does. The code points to Codex refusing the file."]
            for name in ("(other)", "(always)")])
        self.assertEqual(self.access(self.markdown(named="name: (left out)\ndescription: x"), CLAUDE).loads, "yes")


class TestNewRows(AccessCase):
    """A new row changes the statement with no change to any script."""

    def with_rows(self, *rows, name="skill"):
        """A scratch copy of the skill whose table holds these rows too, before the others."""
        copy = self.tmp / name
        shutil.copytree(SKILL, copy)
        table = copy / "references" / TABLE.name
        header, rest = table.read_text(encoding="utf-8").split("\n", 1)
        table.write_text("\n".join([header, *("\t".join(row) for row in rows), rest]), encoding="utf-8")
        return copy

    def test_a_row_for_a_field_and_a_row_for_a_value(self):
        made_up = ("a made-up page, line 1", "28 December 2026")
        copy = self.with_rows((GEMINI, "owner", "(any)", "no bearing on access", "none", "`{entry}` names an owner.", *made_up),
                              (CLAUDE, "tools", "Frobnicate", "grants", "web", "`{entry}` lets the agent reach the web.", *made_up))
        owner = self.markdown("tools: [read_file]", "owner: data team")
        before, after = self.access(owner, GEMINI), self.access(owner, GEMINI, skill=copy)
        self.assertEqual((before.loads, self.said(before, "line 5, `owner`")),
                         ("no", ["Gemini CLI would not load this file. It rejects a file with a setting it does not know."]))
        self.assertEqual((after.loads, self.said(after, "line 5")), ("yes", ["`owner: data team` names an owner."]))
        tool = self.markdown("tools: Frobnicate(x)")
        before, after = self.access(tool, CLAUDE), self.access(tool, CLAUDE, skill=copy)
        self.assertEqual((before.grants, after.grants), (["unknown"], ["web"]))
        self.assertEqual(self.said(after, "line 4, `tools`"), ["`Frobnicate(x)` lets the agent reach the web."])
        # It is one of that harness's tools from now on, so a file with no list of tools has it too.
        self.assertIn("`Frobnicate`", self.access(self.markdown(), CLAUDE, skill=copy).given["web"])
        # A tool whose row does not grant it is not one of them.
        copy = self.with_rows((CLAUDE, "tools", "Frobnicate", "not settled", "web", "Nothing settles what `{entry}` does.", *made_up), name="other")
        self.assertNotIn("`Frobnicate`", self.access(self.markdown(), CLAUDE, skill=copy).given["web"])

    def test_a_row_for_a_harness(self):
        copy = self.with_rows(("Made Up", "tools", "(left out)", "grants", "read, web", "`{entry}` gives two kinds.", "a made-up page, line 1", "28 December 2026"))
        found = self.access(self.markdown(), "Made Up", skill=copy)
        self.assertEqual((found.grants, found.given), (["read", "web"], {"read": ["`tools`"], "web": ["`tools`"]}))


class TestSecrets(AccessCase):
    """Settings are printed only as show.py would print their lines."""

    def test_no_part_of_a_secret_is_printed(self):
        key = "ghp_" + "A1b2C3d4" * 5
        word = "Zq7" + "x9" * 6
        files = {
            "in a tool's pattern": (CLAUDE, f"tools: Bash(curl -H {key}), Read"),
            "in a tool's pattern, quoted": (CLAUDE, f'tools: ["Bash(run --password {word})", Read]'),
            "a value cut in two at a comma": (CLAUDE, f"tools: Read, password={word},{word[::-1]}"),
            "a server's name": (CLAUDE, f"mcpServers: [{key}]"),
            "a server's name in a tool": (CLAUDE, f"tools: mcp__{key}__get"),
            "a setting's value": (CLAUDE, f"api_key: {word}"),
            "a setting's value, quoted": (CLAUDE, f"api_key: '{word}'"),
            "a setting's name": (CLAUDE, f"{key}: x"),
            "a value over two lines": (CLAUDE, f"token:\n  {word}"),
            "a private key": (CLAUDE, "note: |\n  -----BEGIN " + f"PRIVATE KEY-----\n  {word}\n  {key}\n  -----END " + "PRIVATE KEY-----"),
            "a private key, quoted": (CLAUDE, 'note: "-----BEGIN ' + f'PRIVATE KEY-----\\n{word}\\n{key}"'),
            "Codex, a value": (CODEX, f'[mcp_servers.docs.env]\nAPI_TOKEN = "{word}"\n[x]\napi_token = "{word}"'),
            "Codex, one field": (CODEX, f'notify = ["--password {word}"]\ninstructions = "token: {word}"'),
            "Codex, a table's name": (CODEX, f'["{key}"]\na = 1'),
        }
        for case, (harness, settings) in files.items():
            path = (self.toml if harness == CODEX else self.markdown)(settings)
            for script in ("access.py", "check.py"):
                with self.subTest(case=case, script=script):
                    proc = run(script, path, "--harness", harness)
                    self.assertEqual(proc.returncode, DONE)
                    for secret in (key, word, word[::-1]):
                        self.assertFalse(secret in proc.stdout + proc.stderr, f"{case}: the made-up secret is in the output")

    def test_a_masked_entry_still_says_what_it_grants(self):
        found = self.claude("tools: Bash(run --password " + "Zq7" + "x9" * 6 + ")")
        self.assertEqual(self.said(found, "line 4, `tools`"),
                         ["`Bash(run --password [masked: a password])` lets the agent run commands, which can also change files."])
        # Where neither an entry nor its masked form stands on the line, the line's number stands for it.
        found = self.claude("tools: Read, password=Zq7" + "x9" * 6 + ",hunter")
        self.assertIn("the entry on line 4 lets the agent use a tool this table does not know.", self.said(found, "line 4, `tools`")[-1])
        found = self.claude("mcpServers: ['the team''s']")
        self.assertIn("the entry on line 4 lets the agent use the server named on line 4.", self.said(found, "line 4, `mcpServers`")[0])
        self.assertEqual(found.given["one server"], ["named on line 4"])

    def test_the_project_of_secrets(self):
        folder = self.project("k1")
        self.access(folder / ".claude/agents/deploy-helper.md", CLAUDE)
        printed = self.printed + run("access.py", folder / ".claude/agents/change-lister.md", "--harness", CLAUDE).stdout
        for kind, value in make_fixtures.secrets(folder).items():
            for row in value.split("\n"):
                self.assertFalse(row in printed, f"{kind}: the made-up secret is in the output")

    def test_a_long_value_is_cut_short(self):
        found = self.access(self.markdown(named="name: helper\ndescription: " + "word " * 100), CLAUDE)
        self.assertEqual(self.said(found, "line 3"), ["`description: " + ("word " * 100)[:59] + "…` changes no access."])


class TestSetAside(AccessCase):
    """A file set aside prints one line with the reason, and the exit code is 0."""

    def test_a_file_whose_access_is_elsewhere(self):
        proc = run("access.py", self.markdown("kind: remote"), "--harness", GEMINI)
        self.assertEqual((proc.returncode, proc.stderr), (DONE, ""))
        self.assertEqual(proc.stdout, "Set aside: line 4: This file does not hold the agent's access. The agent runs elsewhere, with tools this "
                         f"file does not list. The file was not searched for secrets. Source: {GEMINI_LOADER}, lines "
                         f"208–243{READ}\n[end: 1 lines]\n")
        self.assertEqual(self.access(self.markdown("kind: local"), GEMINI).loads, "yes")
        self.assertEqual(self.access(self.markdown("kind: other"), GEMINI).loads, "no")

    def test_a_settings_line_that_cannot_be_read(self):
        for path, harness, said in ((self.project("k1") / ".claude/agents/change-lister.md", CLAUDE, r"line \d+ cannot be read as a setting"),
                                    (self.toml("not a setting"), CODEX, "line 4 cannot be read as TOML")):
            proc = run("access.py", path, "--harness", harness)
            self.assertEqual((proc.returncode, proc.stderr), (DONE, ""))
            self.assertRegex(proc.stdout, rf"^Set aside: {said}\n\[end: 1 lines\]\n$")


class TestUsage(AccessCase):
    def test_a_path_that_cannot_be_read(self):
        binary = self.tmp / "binary.md"
        binary.write_bytes(b"\xff\xfe\x00")
        for path, said in ((self.tmp / "none.md", "cannot be read: no such file"), (self.tmp, "cannot be read: it is a folder"),
                           (binary, "cannot be read: it is not UTF-8 text")):
            with self.subTest(said=said):
                proc = run("access.py", path, "--harness", CLAUDE)
                self.assertEqual((proc.returncode, proc.stdout, proc.stderr), (USAGE, "", f"access.py: {path} {said}\n"))

    def test_a_missing_or_unknown_harness(self):
        path = self.markdown()
        for args in ((path,), (path, "--harness", "OpenCode"), (path, "--harn", CLAUDE), ("--harness", CLAUDE), (path, path, "--harness", CLAUDE)):
            with self.subTest(args=args[1:]):
                proc = run("access.py", *args)
                self.assertEqual((proc.returncode, proc.stdout), (USAGE, ""))
        self.assertTrue(all(harness in run("access.py", path, "--harness", "OpenCode").stderr for harness in HARNESSES))

    def test_help_starts_with_what_the_script_does(self):
        proc = run("access.py", "--help")
        self.assertEqual(proc.returncode, DONE)
        self.assertTrue(proc.stdout.startswith("access.py: state what one agent file gives its agent, in the harness it is written for.\n"), proc.stdout)

    def test_it_runs_from_any_folder_and_changes_nothing(self):
        path = self.markdown("tools: Read")
        before, skill = make_fixtures.manifest(self.tmp), make_fixtures.manifest(SKILL)
        proc = run("access.py", "helper.md", "--harness", CLAUDE, cwd=self.tmp)
        self.assertEqual((proc.returncode, proc.stdout), (DONE, run("access.py", path, "--harness", CLAUDE).stdout))
        self.assertEqual((make_fixtures.compare(before, self.tmp), make_fixtures.compare(skill, SKILL)), ([], []))

    def test_a_long_list_of_tools_is_read_quickly(self):
        path = self.markdown("tools: " + ", ".join(f"mcp__server{n}__a_{'_' * 40}b" for n in range(5000)))
        began = time.perf_counter()
        self.assertEqual(len(self.access(path, CLAUDE).given["one server"]), 5000)
        self.assertLess(time.perf_counter() - began, 40)


if __name__ == "__main__":
    unittest.main()
