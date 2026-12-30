"""Tests for agentfile.py, which reads an agent file into its settings, with their lines, and its body."""

import sys

sys.dont_write_bytecode = True

import time  # noqa: E402
import unittest  # noqa: E402

from support import SCRIPTS, ScratchCase, make_fixtures, worked_cases  # noqa: E402

sys.path.insert(0, str(SCRIPTS))
import agentfile  # noqa: E402


class ReadCase(ScratchCase):
    def read(self, text, name="agent.md"):
        path = self.tmp / name
        path.write_text(text, encoding="utf-8")
        return agentfile.read(path)

    def front(self, *settings, body="Do the work.\n"):
        """The settings of a Markdown agent file that holds these lines; the first of them is line 2."""
        return self.read("\n".join(["---", *settings, "---", body])).settings

    def refused(self, text, name="agent.md"):
        with self.assertRaises(agentfile.Unreadable) as caught:
            self.read(text, name)
        return caught.exception


def plain(settings):
    """Settings as tuples: name, line, value, and the items as (text, line, value)."""
    return [(s.name, s.line, s.value, [tuple(i) for i in s.items]) for s in settings]


class TestForms(ReadCase):
    """The six forms the design names, each with its value and line."""

    def test_a_quoted_key(self):
        self.assertEqual(plain(self.front("name: a", '"tools": Read', "'model': opus")),
                         [("name", 2, "a", []), ("tools", 3, "Read", []), ("model", 4, "opus", [])])

    def test_a_list_split_over_lines(self):
        self.assertEqual(plain(self.front("tools: [", '  "Read",  # to open a file', "  'Bash(git log, -1)',", "  Grep", "]", "name: a")),
                         [("tools", 2, "Read, Bash(git log, -1), Grep",
                           [("Read", 3, ""), ("Bash(git log, -1)", 4, ""), ("Grep", 5, "")]), ("name", 7, "a", [])])

    def test_a_nested_setting(self):
        self.assertEqual(
            plain(self.front("mcpServers:", "  docs:", "    command: node", "    tools: Bash", "  'my tracker':", "    url: x",
                             "experimental:", "  cacheTtl: 1h")),
            [("mcpServers", 2, "docs, my tracker", [("docs", 3, ""), ("my tracker", 6, "")]),
             ("experimental", 8, "cacheTtl", [("cacheTtl", 9, "1h")])])

    def test_a_dotted_codex_key(self):
        text = ('name = "a"\nfeatures.shell_tool = false\n"features".apps = true\n\n[skills]\n'
                'bundled.enabled = false\n\n[[skills.config]]\npath = "x"\nenabled = false\n')
        self.assertEqual(plain(self.read(text, "a.toml").settings),
                         [("name", 1, "a", []), ("features.shell_tool", 2, "false", []), ("features.apps", 3, "true", []),
                          ("skills.bundled.enabled", 6, "false", []), ("skills.config.path", 9, "x", []),
                          ("skills.config.enabled", 10, "false", [])])

    def test_a_description_written_as_a_block_of_text(self):
        got = plain(self.front("description: >-", "  Reviews one change.", "", "  tools: Bash is not a setting here.",
                               "  # nor is this a comment", "name: a", "notes: |  # kept", "  one", "    two", "", "model: x"))
        self.assertEqual(got, [
            ("description", 2, "Reviews one change.\ntools: Bash is not a setting here. # nor is this a comment", []),
            ("name", 7, "a", []), ("notes", 8, "one\n  two", []), ("model", 12, "x", [])])

    def test_a_note_at_the_left_edge_ends_a_block_of_text(self):
        self.assertEqual(plain(self.front("description: |", "  one", "# a note", "name: a")),
                         [("description", 2, "one", []), ("name", 5, "a", [])])

    def test_a_top_level_line_that_cannot_be_read_stops_it(self):
        for number, line in enumerate(("the site key is 1234", "tools Read", "https://example.com", "- Read", "  Read",
                                       "]", "{a: b}", ": Read", "tools:Read")):
            with self.subTest(line=line):
                error = self.refused(f"---\n{line}\nname: a\n---\nBody\n")
                self.assertEqual((error.line, str(error)), (2, "line 2 cannot be read as a setting"))

    def test_no_message_holds_the_line_it_is_about(self):
        value = "a1" + "b2" * 10
        for text, name in ((f"---\nname: a\nthe key is {value}\n---\n", "a.md"), (f"---\nname: [{value}\n---\n", "a.md"),
                           (f'---\nname: "{value}\n---\n', "a.md"), (f"---\nkey: {value}\n", "a.md"),
                           (f'name = "a"\nkey {value}\n', "a.toml"), (f'name = "{value}\n', "a.toml"),
                           (f"key = {value}\n", "a.toml"), (f'a = 1\na = "{value}"\n', "a.toml"),
                           (f'a = """{value}\n', "a.toml")):
            error = self.refused(text, name)
            with self.subTest(message=str(error)):
                self.assertFalse(value in str(error) or value in repr(error), "the message holds the line")
                self.assertFalse(value in repr(error.__cause__) or value in repr(error.__context__), "its cause does")


class TestSettings(ReadCase):
    """What the forms above leave open."""

    def test_a_blank_setting_is_left_out_and_an_empty_list_is_not(self):
        self.assertEqual(plain(self.front("tools:", "model: ''", "memory: ~", "hooks: null", "skills:  # none yet", "color: []",
                                          "mcpServers: {}")),
                         [("color", 7, "[]", []), ("mcpServers", 8, "{}", [])])

    def test_a_blank_setting_before_a_comment_and_a_blank_line(self):
        self.assertEqual(plain(self.front("tools:", "", "# a note", "  # an indented note", "name: a")), [("name", 6, "a", [])])

    def test_a_list_with_a_line_for_each_item(self):
        for indent in ("", "  "):
            with self.subTest(indent=indent):
                got = plain(self.front("tools:", f"{indent}- Read", f"{indent}# a note", f'{indent}- "mcp_*"  # all',
                                       f"{indent}- 'Agent(a, b)'", "name: a"))
                self.assertEqual(got, [("tools", 2, "Read, mcp_*, Agent(a, b)",
                                        [("Read", 3, ""), ("mcp_*", 5, ""), ("Agent(a, b)", 6, "")]), ("name", 7, "a", [])])

    def test_an_item_after_a_value_is_refused(self):
        self.assertEqual(self.refused("---\ntools: Read\n- Grep\n---\n").line, 3)

    def test_a_list_whose_items_hold_settings(self):
        got = plain(self.front("mcpServers:", "  # the first is defined here", "  - playwright:", "      type: stdio",
                               '      args: ["-y"]', "  - github", "hooks:", "  PreToolUse:", "    - matcher: Bash", "      hooks:",
                               "        - command: x", "  PostToolUse:", "    - matcher: Edit"))
        self.assertEqual(got, [("mcpServers", 2, "playwright, github", [("playwright", 4, ""), ("github", 7, "")]),
                               ("hooks", 8, "PreToolUse, PostToolUse", [("PreToolUse", 9, ""), ("PostToolUse", 13, "")])])

    def test_settings_in_braces(self):
        got = plain(self.front('mcpServers: {"docs": {command: x, args: [a, b]}, tracker: {url: y}}', "experimental: {cacheTtl: 1h}"))
        self.assertEqual(got, [("mcpServers", 2, "docs, tracker", [("docs", 2, "{command: x, args: [a, b]}"), ("tracker", 2, "{url: y}")]),
                               ("experimental", 3, "cacheTtl", [("cacheTtl", 3, "1h")])])

    def test_values_on_one_line(self):
        got = plain(self.front("tools: Read, Agent(a, b)  # a note", 'description: "Say \\"hi\\": #1"  # a note',
                               "color: 'it''s'", "name: a#b", "url: http://x.example/y", "count: 4", "model : opus"))
        self.assertEqual([(s[0], s[2]) for s in got], [
            ("tools", "Read, Agent(a, b)"), ("description", 'Say "hi": #1'), ("color", "it's"), ("name", "a#b"),
            ("url", "http://x.example/y"), ("count", "4"), ("model", "opus")])

    def test_a_value_that_runs_over_lines(self):
        got = plain(self.front("description: Reviews one change", "  and says: what it found.", 'model: "a', '  b"', "name: a"))
        self.assertEqual(got, [("description", 2, "Reviews one change and says: what it found.", []), ("model", 4, "a b", []),
                               ("name", 6, "a", [])])

    def test_a_value_that_starts_on_the_line_after_its_name(self):
        got = plain(self.front("tools:", "  Read, Grep", "skills:", "  [a,", "  b]", "name:", '  "a b"', "model: x"))
        self.assertEqual(got, [("tools", 2, "Read, Grep", []), ("skills", 4, "a, b", [("a", 5, ""), ("b", 6, "")]),
                               ("name", 7, "a b", []), ("model", 9, "x", [])])

    def test_less_common_ways_to_name_a_server(self):
        for lines, items in (
            (("mcpServers:", "  -", "    docs:", "      url: x", "  - tracker"), [("docs", 4, ""), ("tracker", 6, "")]),
            (("mcpServers:", "  - {docs: {url: x}}", "  - tracker"), [("docs", 3, "{url: x}"), ("tracker", 4, "")]),
            (('mcpServers: {"docs":{"command":"x"},', '  "tracker": {}', "}"), [("docs", 2, '{"command":"x"}'), ("tracker", 3, "{}")]),
        ):
            with self.subTest(lines=lines):
                self.assertEqual(plain(self.front(*lines)), [("mcpServers", 2, "docs, tracker", items)])

    def test_an_escaped_letter_is_read_as_the_letter(self):
        self.assertEqual(self.front('tools: ["R\\u0065ad", "B\\x61sh"]')[0].value, "Read, Bash")

    def test_what_is_never_closed_is_refused_at_its_first_line(self):
        for line in ("tools: [Read,", 'name: "a', "mcpServers: {a: b"):
            with self.subTest(line=line):
                self.assertEqual(self.refused(f"---\nmodel: x\n{line}\n---\nBody\n").line, 3)

    def test_text_after_a_closing_mark_is_refused(self):
        for line in ("tools: [Read] Bash", 'name: "a" b'):
            with self.subTest(line=line):
                self.assertEqual(self.refused(f"---\n{line}\n---\n").line, 2)

    def test_a_list_of_tools_is_split_at_its_commas(self):
        self.assertEqual(agentfile.split_commas("Read, Agent(a, b),Bash(git log:*, x) , [c, d], \"e, f\","),
                         ["Read", "Agent(a, b)", "Bash(git log:*, x)", "[c, d]", '"e, f"'])
        self.assertEqual(agentfile.split_commas("Bash(sed s/]/x/, y), A([b, c], d), e), f"),
                         ["Bash(sed s/]/x/, y)", "A([b, c], d)", "e)", "f"])

    def test_a_file_with_no_settings(self):
        for text in ("Do the work.\nThen stop.\n", "", "\n---\nname: a\n---\n"):
            with self.subTest(text=text):
                got = self.read(text)
                self.assertEqual((got.settings, got.body, got.body_line), ((), text, 1))

    def test_settings_that_never_close(self):
        self.assertEqual(str(self.refused("---\nname: a\nDo the work.\n")), "line 1 opens settings that no `---` closes")


class TestBody(ReadCase):
    def test_the_body_and_its_first_line(self):
        got = self.read("---\nname: a\n---\n\nDo the work.\n---\nname: b\n")
        self.assertEqual((got.body, got.body_line), ("\nDo the work.\n---\nname: b\n", 4))

    def test_windows_line_ends_and_a_byte_order_mark(self):
        path = self.tmp / "a.md"
        path.write_bytes(b"\xef\xbb\xbf---\r\nname: a\r\n---\r\nDo it.\r\n")
        got = agentfile.read(path)
        self.assertEqual((plain(got.settings), got.body, got.body_line), ([("name", 2, "a", [])], "Do it.\n", 4))

    def test_a_codex_body_is_its_instructions(self):
        for text, body, line in (('name = "a"\ndeveloper_instructions = """\nOne.\nmodel = "no"\n"""\n', 'One.\nmodel = "no"\n', 3),
                                 ('developer_instructions = "One."\n', "One.", 1),
                                 ('developer_instructions = """One."""\n', "One.", 1),
                                 ("name = 'a'\n\ndeveloper_instructions = '''One.\nTwo.'''\n", "One.\nTwo.", 3),
                                 ('name = "a"\n', "", 1)):
            with self.subTest(text=text):
                got = self.read(text, "a.toml")
                self.assertEqual((got.body, got.body_line), (body, line))
                self.assertNotIn("model", [s.name for s in got.settings])


class TestCodex(ReadCase):
    def test_values_come_with_the_line_they_start_on(self):
        text = ('# a note\nname = "a"  # b\nnickname_candidates = [\n  "x", # one\n  "y",\n]\nfeatures = { shell_tool = false, apps = true }\n'
                'temperature = 0.5\n[mcp_servers."my docs"]\ncommand = """\n[features]\nplugins = false\n"""\nargs = []\n[agents]\n')
        self.assertEqual(plain(self.read(text, "a.toml").settings),
                         [("name", 2, "a", []), ("nickname_candidates", 3, "x, y", [("x", 3, ""), ("y", 3, "")]),
                          ("features.shell_tool", 7, "false", []), ("features.apps", 7, "true", []), ("temperature", 8, "0.5", []),
                          ("mcp_servers.my docs.command", 10, "[features]\nplugins = false\n", []),
                          ("mcp_servers.my docs.args", 14, "[]", [])])

    def test_a_file_that_is_not_toml_is_refused_by_line(self):
        for text, line in (('name = "a"\nkey value\n', 2), ("a = 1\n\na = 2\n", 3), ('a = """\nx\n', 1), ("[a\n", 1)):
            with self.subTest(text=text):
                self.assertEqual(self.refused(text, "a.toml").line, line)


class TestFiles(ReadCase):
    def test_what_cannot_be_opened(self):
        for name, reason in (("missing.md", "cannot be read: no such file"), (".", "cannot be read: it is a folder")):
            with self.subTest(name=name), self.assertRaises(agentfile.Unreadable) as caught:
                agentfile.read(self.tmp / name)
            self.assertEqual((caught.exception.line, str(caught.exception)), (None, reason))

    def test_a_file_that_is_not_text(self):
        (self.tmp / "a.md").write_bytes(b"---\nname: \xff\xfe\n---\n")
        with self.assertRaises(agentfile.Unreadable) as caught:
            agentfile.read(self.tmp / "a.md")
        self.assertEqual(str(caught.exception), "cannot be read: it is not UTF-8 text")

    def test_the_lines_of_a_text(self):
        for text, lines in (("", []), ("a", ["a"]), ("a\n", ["a"]), ("a\n\n", ["a", ""]), ("a\x0cb\u2028c\nd", ["a\x0cb\u2028c", "d"])):
            with self.subTest(text=text):
                self.assertEqual(agentfile.lines_of(text), lines)


class TestSpeed(ReadCase):
    """No form of file stalls a review, at ten times the longest the skill is tested with."""

    SIZE = 300_000

    def test_long_files(self):
        rows = "see [a] and {b}\n" * (self.SIZE // 16)
        for case, text, name in (
            ("a long line with no colon", "---\na" + " " * self.SIZE + "\n---\n", "a.md"),
            ("a long list on one line", "---\ntools: [" + "Read, " * (self.SIZE // 6) + "]\n---\n", "a.md"),
            ("a long list over lines", "---\ntools:\n" + "  - Read\n" * (self.SIZE // 9) + "---\n", "a.md"),
            ("brackets never closed", "---\ntools: " + "[" * self.SIZE + "\n---\n", "a.md"),
            ("brackets inside brackets", "---\ntools: " + "[" * (self.SIZE // 2) + "]" * (self.SIZE // 2) + "\n---\n", "a.md"),
            ("a quotation never closed", "---\nname: \"" + "\\a" * (self.SIZE // 2) + "\n---\n", "a.md"),
            ("a Codex body with brackets", 'developer_instructions = """\n' + rows + '"""\n', "a.toml"),
            ("a Codex body never closed", 'developer_instructions = """\n' + rows, "a.toml"),
            ("a Codex name of many parts", "a" * self.SIZE + " x\n", "a.toml"),
        ):
            with self.subTest(case=case):
                began = time.perf_counter()
                try:
                    self.read(text, name)
                except agentfile.Unreadable:
                    pass
                self.assertLess(time.perf_counter() - began, 2)


class TestRealFiles(ReadCase):
    def test_the_examples_on_the_harness_pages(self):
        """Each of the 28 examples is read, and every setting is on the line that names it."""
        cases = worked_cases()[:28]
        self.assertTrue(all(case["page_lines"] for case in cases))
        for case in cases:
            with self.subTest(case=case["id"]):
                got = agentfile.read(self.worked_file(case))
                toml = case["path"].endswith(".toml")
                top = [line for line in case["file"][: got.body_line - 1] if line[:1].isalpha() and (":" in line or toml)]
                if not toml:
                    self.assertEqual([s.name for s in got.settings], [line.split(":")[0] for line in top])
                for setting in got.settings:
                    self.assertIn(setting.name.split(".")[-1], case["file"][setting.line - 1])
                    for item in setting.items:
                        self.assertIn(item.text, case["file"][item.line - 1])

    def test_the_settings_of_some_examples(self):
        want = {
            "coordinator": ("tools", 4, "Agent(worker, researcher), Read, Bash", []),
            "browser-tester": ("mcpServers", 4, "playwright, github", [("playwright", 6, ""), ("github", 11, "")]),
            "api-developer": ("skills", 4, "api-conventions, error-handling-patterns",
                              [("api-conventions", 5, ""), ("error-handling-patterns", 6, "")]),
            "repo-auditor": ("experimental", 4, "cacheTtl", [("cacheTtl", 5, "1h")]),
            "code-reviewer-hooks": ("hooks", 4, "PreToolUse, PostToolUse", [("PreToolUse", 5, ""), ("PostToolUse", 10, "")]),
            "my-isolated-agent": ("mcpServers", 6, "my-custom-server", [("my-custom-server", 7, "")]),
            "my-custom-agent-with-mcp": ("tools", 4, "tool-a, tool-b, custom-mcp/tool-1",
                                         [("tool-a", 4, ""), ("tool-b", 4, ""), ("custom-mcp/tool-1", 4, "")]),
            "ui_fixer": ("skills.config.enabled", 11, "false", []),
        }
        cases = {case["id"]: case for case in worked_cases()}
        for name, setting in want.items():
            with self.subTest(case=name):
                self.assertIn(setting, plain(agentfile.read(self.worked_file(cases[name])).settings))

    def test_every_worked_case_and_test_project_is_read_but_the_one_meant_not_to_be(self):
        refused = []
        for case in worked_cases():
            agentfile.read(self.worked_file(case))
        for project, texts in make_fixtures.PROJECTS.items():
            folder = self.project(project)
            for path in texts:
                try:
                    agentfile.read(folder / path)
                except agentfile.Unreadable as error:
                    refused.append((project, path, error.line))
        self.assertEqual(refused, [("k1", ".claude/agents/change-lister.md", 5)])


if __name__ == "__main__":
    unittest.main()
