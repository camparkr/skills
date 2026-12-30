"""Tests for report.py, which prints the report of a review from the reviewer's record.

A record here is made from what find.py and check.py print, as the reviewer makes one: a 1 for each reading question
that applies, but for the 0s a test gives with their evidence. Every made-up secret is put together when a test runs,
so none is committed, and no message shows one.
"""

import sys

sys.dont_write_bytecode = True

import ast  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402
import unittest  # noqa: E402

from support import REFERENCES, SCRIPTS, SKILL, ScratchCase, answers, make_fixtures, read_check, run  # noqa: E402

# The exit codes report.py promises in its docstring.
DONE, REFUSED, USAGE, NONE = 0, 1, 2, 3

CLAUDE, PLUGIN, GEMINI, CODEX, COPILOT = "Claude Code", "Claude Code plugin", "Gemini CLI", "Codex", "GitHub Copilot"
EXPECTED = answers()
TITLES = [*EXPECTED["access_questions"].values(), *EXPECTED["accountability_questions"]]
USE, SERVERS, ACTS, OUTSIDE, HANDS_ON, SECRET, WHO, RETIRE, RECORDED = TITLES
BY_SCRIPT = (SERVERS, SECRET)
WORDS = ("pass", "fail", "safe", "unsafe", "critical", "severe", "block")

PLANNER = ".claude/agents/planner.md"
ABSENT = {"absent": "what the question asks for"}


def flat(text):
    """A report with its lines joined, so that where one is wrapped does not matter."""
    return " ".join(text.split())


def outside_quotations(text):
    """What is left of a report without the lines it quotes and what stands in quotation marks or backticks."""
    text = re.sub(r"(?m)^ +line \d+: '(?:.*\n {8,})*.*'$", "", text)
    return re.sub(r"`[^`]*`|\"[^\"]*\"|(?<!\w)'[^'\n]*'(?!\w)", "", flat(text))


class ReportCase(ScratchCase):
    def file(self, path=PLANNER, *settings, body="Plan the work.", named=("name: planner", "description: Plans.")):
        """Write a Markdown agent file whose settings start on line 4 unless `named` says otherwise."""
        target = self.tmp / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(["---", *named, *settings, "---", body, ""]), encoding="utf-8")
        return path

    def record(self, *args, project=None, zeros=()):
        """A sound record of what find.py finds with these arguments. `zeros` is {path: {title: its evidence}}."""
        project, files = project or self.tmp, []
        for row in run("find.py", project, *args).stdout.split("\n")[:-2]:
            path, harness, *reason = row.split("\t")
            checked = None if reason else run("check.py", project / path, "--harness", harness).stdout
            if reason or checked.startswith("Set aside: "):
                continue
            given = dict(zeros).get(path, {})
            files.append({"path": path, "answers": [
                {"question": title, "answer": 0, **given[title]} if title in given else {"question": title, "answer": 1}
                for title, (applies, _, _) in read_check(checked)[0].items() if applies and title not in BY_SCRIPT]})
        return {"files": files}

    def report(self, record, *args, project=None, code=DONE):
        """What report.py prints for a record, given as text or as what JSON makes of it."""
        proc = run("report.py", project or self.tmp, *args, stdin=record if isinstance(record, str) else json.dumps(record))
        self.assertEqual((proc.returncode, proc.stderr), (code, ""), proc.stdout[:2000])
        lines = proc.stdout.split("\n")[:-1]
        if "--lines" not in args:
            self.assertEqual(lines[-1], f"[end: {len(lines) - 1} lines]")
        return proc.stdout

    def reviewed(self, *args, zeros=(), project=None):
        return self.report(self.record(*args, zeros=zeros, project=project), *args, project=project)

    def refused(self, record, *args, project=None):
        """Each fault of a refused record, without its number."""
        printed = self.report(record, *args, project=project, code=REFUSED).split("\n")[:-2]
        faults = [re.fullmatch(r"(\d+)\. (.+)", line) for line in printed[1:]]
        self.assertEqual([int(fault[1]) for fault in faults], list(range(1, len(faults) + 1)))
        self.assertRegex(printed[0], rf"^The record is refused, with {len(faults)} faults?\. ")
        return [fault[2] for fault in faults]

    def summary(self, text):
        """The rows of the summary: (path, access, missed, accountability, total)."""
        rows = re.findall(r"(?m)^(\d out of \d) +(\d) +(\d out of \d) +(\d+ out of \d) +(\S+) \(.+\)$", text)
        return [(path, access, int(missed), accountability, total) for access, missed, accountability, total, path in rows]

    def section(self, text, path):
        """The part of a report about one file, its lines as they are printed."""
        return next(part for part in re.findall(r"(?ms)^## File \d+ of \d+\n\n```text\n(.*?)^```$", text) if part.startswith(path + " ("))


class TestSummary(ReportCase):
    """The first file is the one that missed the most on access, then the one asked the most, and then they go by path."""

    def test_the_file_with_the_higher_total_can_come_first(self):
        """The open file scores 7 of 9 and the limited one 3 of 6, and the open one missed more on access."""
        limited = self.file(".claude/agents/a.md", "tools: Read, Grep")
        opened = self.file(".claude/agents/b.md", "permissionMode: default")
        text = self.reviewed(zeros={opened: {USE: {"absent": "a list of tools"}}, limited: {WHO: ABSENT, RETIRE: ABSENT, RECORDED: ABSENT}})
        self.assertEqual(self.summary(text), [(opened, "4 out of 6", 2, "3 out of 3", "7 out of 9"),
                                              (limited, "3 out of 3", 0, "0 out of 3", "3 out of 6")])
        self.assertIn("Access          0 + 0 + 1 + 1 + 1 + 1 = 4 out of 6\n", self.section(text, opened))
        self.assertIn("Accountability  1 + 1 + 1 = 3 out of 3\n", self.section(text, opened))
        self.assertIn("Total           4 + 3 = 7 out of 9\n", self.section(text, opened))
        self.assertIn("Access          1 + 1 + 1 = 3 out of 3\n", self.section(text, limited))
        self.assertIn("Total           3 + 0 = 3 out of 6\n", self.section(text, limited))

    def test_where_two_missed_as_many_the_one_asked_more_comes_first(self):
        reads = self.file(".claude/agents/a.md", "tools: Read", "permissionMode: default")
        writes = self.file(".claude/agents/b.md", "tools: Read, Write", "permissionMode: default")
        text = self.reviewed(zeros={path: {OUTSIDE: ABSENT} for path in (reads, writes)})
        self.assertEqual([row[:3] for row in self.summary(text)], [(writes, "3 out of 4", 1), (reads, "2 out of 3", 1)])
        # The files follow in the summary's order.
        self.assertLess(text.index(f"\n{writes} ("), text.index(f"\n{reads} ("))

    def test_every_expected_score(self):
        """The 41 files whose answers were worked out by hand, in six projects, with those answers given."""
        compared = 0
        for name, rows in EXPECTED["reviews"].items():
            with self.subTest(project=name):
                project = self.project(name)
                zeros = {row["path"]: {title: ABSENT for title in row["scores_0"]} for row in rows}
                found = self.summary(self.reviewed(project=project, zeros=zeros))
                wanted = [(row["path"], *(row[part].replace(" of ", " out of ") for part in ("access", "accountability", "total"))) for row in rows]
                self.assertEqual(sorted((path, *scores) for path, *scores in ((p, a, b, t) for p, a, _, b, t in found)), sorted(wanted))
                self.assertEqual([row[2] for row in found], sorted((row[2] for row in found), reverse=True))
                if name == "p3":
                    self.assertEqual([row[0] for row in found], [row["path"] for row in rows])
                    self.assertEqual([row[2] for row in found], [row["access_missed"] for row in rows])
                compared += len(rows)
        print(f"\n{compared} scores compared with the expected ones")


class TestOneFile(ReportCase):
    def test_the_parts_come_in_order(self):
        path = self.file(PLANNER, "tools: Read, WebSearch")
        self.file("CLAUDE.md")
        text = self.reviewed(zeros={path: {USE: {"lines": [4], "note": "No step uses `WebSearch`."}}})
        place = 0
        for mark in ("## Summary", "1 agent file reviewed.", f"{path} (Claude Code)", "Searched: ",
                     "CLAUDE.md: project instructions", "## File 1 of 1", f"{path} (Claude Code)",
                     "What the file gives its agent", "Loads: yes", "The agent reaches: read, web",
                     "The nine questions", "Findings", "The sum", "## About this report"):
            self.assertIn(mark, text[place:])
            place = text.index(mark, place) + len(mark)

    def test_the_access_statement_is_what_access_py_prints(self):
        path = self.file(PLANNER, "tools: Read, WebSearch", "permissionMode: plan")
        printed = run("access.py", self.tmp / path, "--harness", CLAUDE).stdout.split("\n")[:-2]
        self.assertIn(flat("\n".join(printed)), flat(self.reviewed()))

    def test_the_nine_results(self):
        """Each has its answer and who gave it, or why it does not apply."""
        path = self.file(PLANNER, "tools: Read")
        text = self.section(self.reviewed(zeros={path: {WHO: ABSENT}}), path)
        rows = text[text.index("The nine questions"):text.index("Findings")]
        self.assertEqual(re.findall(r"(?m)^  ([01-])  (\S.*?) {2,}(\S.*)", rows), [
            ("1", USE, "by reading"), ("-", SERVERS, "does not apply, because the file grants no server"),
            ("-", ACTS, "does not apply, because the agent reaches no shell,"), ("1", OUTSIDE, "by reading"),
            ("-", HANDS_ON, "does not apply, because the agent cannot start"), ("1", SECRET, "by a script"),
            ("0", WHO, "by reading"), ("1", RETIRE, "by reading"), ("1", RECORDED, "by reading")])

    def test_a_finding_has_its_line_its_question_and_its_sources(self):
        path = self.file(PLANNER, "tools: Read, WebSearch", body="Plan the work.\n  Last reviewed on 14 October 2026.")
        text = self.reviewed(zeros={path: {USE: {"lines": [4], "note": "No step uses `WebSearch`."}, WHO: {"absent": "a person or group who answers for the agent"},
                                           RETIRE: {"lines": [7], "absent": "a date or event for retiring it"}}})
        found = self.section(text, path)
        self.assertIn(flat("\n".join([
            "Findings", "",
            f"  1. {USE}",
            "     line 4: 'tools: Read, WebSearch'",
            "     No step uses `WebSearch`.",
            "     Sources: Careful adoption of agentic AI services; Model AI Governance Framework for Agentic AI", "",
            f"  2. {WHO}",
            "     Absent: a person or group who answers for the agent.",
            "     Sources: Careful adoption of agentic AI services; Model AI Governance Framework for Agentic AI", "",
            f"  3. {RETIRE}",
            "     line 7: 'Last reviewed on 14 October 2026.'",
            "     Absent: a date or event for retiring it.",
            "     Sources: Careful adoption of agentic AI services; Model AI Governance Framework for Agentic"])), flat(found))
        self.assertNotIn("Nothing was found", text)

    def test_what_a_script_found(self):
        path = self.file(PLANNER, body="Plan the work.")
        found = self.section(self.reviewed(zeros={path: {USE: ABSENT, ACTS: ABSENT, HANDS_ON: ABSENT}}), path)
        self.assertIn(f"  2. {SERVERS}\n     no line: `tools`, left out, lets the agent use every tool, and every server.", found)
        path = self.file(".gemini/agents/planner.md", "tools: [read_file, mcp_*]")
        found = self.section(self.reviewed(zeros={PLANNER: {USE: ABSENT, ACTS: ABSENT, HANDS_ON: ABSENT}}), path)
        self.assertIn(f"  1. {SERVERS}\n     line 4: 'tools: [read_file, mcp_*]'\n     `mcp_*` lets the agent use every server the session has.\n"
                      "     Source: Model AI Governance Framework for Agentic AI\n", found)

    def test_a_file_with_no_finding(self):
        path = self.file(PLANNER, "tools: Read")
        self.assertIn("Findings\n\n  Nothing was found.\n", self.section(self.reviewed(), path))

    def test_what_stands_beside_a_1_is_not_printed(self):
        self.file(PLANNER, "tools: Read")
        record = self.record()
        record["files"][0]["answers"][0].update(note="It reads the plan.", absent="nothing", lines=[4])
        self.assertEqual(self.report(record), self.reviewed())

    def test_a_file_the_harness_would_not_load(self):
        """The statement leads with that, and the file is scored as if it were loaded."""
        path = self.file(".gemini/agents/planner.md", "tools: [read_file]", "owner: data team")
        text = self.reviewed()
        self.assertIn(f"{path} (Gemini CLI would not load it)", text)
        found = self.section(text, path)
        self.assertIn("Loads: no, as the first statement says\n\nline 5, `owner`: Gemini CLI would not load this file.", found)
        self.assertIn("Gemini CLI would not load this file. It is scored as if it did.", found)
        self.assertEqual(self.summary(text), [(path, "3 out of 3", 0, "3 out of 3", "6 out of 6")])
        self.file(".gemini/agents/planner.md", "tools: [read_file]")
        self.assertNotIn("as if it did", self.reviewed())

    def test_a_long_line_is_quoted_whole(self):
        words = " ".join(f"word{n}" for n in range(200))
        path = self.file(PLANNER, body=words)
        text = self.reviewed(zeros={path: {OUTSIDE: {"lines": [5]}}})
        self.assertIn(f"line 5: '{words}'", flat(text))
        self.assertLessEqual(max(map(len, text.split("\n## About")[0].split("\n"))), 100)

    def test_text_from_a_file_stays_inside_the_fences(self):
        """Outside one, Markdown in a file someone else wrote would be drawn, an image fetched included."""
        trick = "``` ![x](https://example.com/x.png) " + "word " * 30 + "``` ![y](https://example.com/y.png)"
        # Between two words as long as a line, the backticks would stand on a line of their own.
        long = "a" * 95 + " ``` " + "b" * 95
        path = self.file(PLANNER, "tools: Read", f'"``` ![z](https://example.com/z.png) {long}": x', body=f"{trick} {long}")
        zeros = {path: {OUTSIDE: {"lines": [7], "note": "It says\n```\nand no more."}}}
        record = self.record(zeros=zeros)
        # A carriage return ends a line in Markdown, and a file's name can hold one.
        odd = self.file(".claude/agents/a\r```\rb.md", "tools: Read")
        record["files"].append({"path": odd, "answers": [{**each, "answer": 1, "lines": []} for each in record["files"][0]["answers"]]})
        text = self.report(record)
        self.assertEqual(text.count("example.com"), 3)
        inside, outside = False, []
        for line in text.split("\n"):
            # A line of backticks opens or closes a block of text where fewer than four spaces stand before it.
            if re.match(r" {0,3}```", line):
                self.assertEqual(line, "```" if inside else "```text")
                inside = not inside
            elif not inside:
                outside.append(line)
        self.assertFalse(inside)
        self.assertNotIn("example.com", "\n".join(outside))


class TestSetAside(ReportCase):
    def test_what_was_searched_and_what_was_set_aside(self):
        self.file(PLANNER, "tools: Read")
        self.file("docs/notes/README.md")
        self.file(".github/agents/tester.md")
        text = flat(self.reviewed())
        self.assertIn(f"Searched: all of {self.tmp}, but for .git, node_modules and .claude/worktrees", text)
        self.assertIn("Set aside, with no score and no search for secrets:", text)
        self.assertIn(".github/agents/tester.md: its name does not end in `.agent.md`: name it and say GitHub Copilot to have it reviewed", text)
        self.assertIn("docs/notes/README.md: a README", text)

    def test_named_files_and_folders(self):
        self.file(PLANNER, "tools: Read")
        self.file("downloads/tester.md", "tools: read")
        text = flat(self.reviewed("downloads/tester.md", "--harness", COPILOT))
        self.assertIn(f"Searched: downloads/tester.md, in {self.tmp} Harness given: GitHub Copilot", text)
        self.assertIn("Set aside: none", text)
        self.assertNotIn(PLANNER, text)
        self.assertNotIn("node_modules", text)
        text = flat(self.reviewed(".claude/agents"))
        self.assertIn(f"Searched: .claude/agents, in {self.tmp}, but for .git, node_modules and .claude/worktrees", text)

    def test_a_file_that_cannot_be_read_is_set_aside_and_the_others_are_reviewed(self):
        path = self.file(PLANNER, "tools: Read")
        self.file(".claude/agents/broken.md", "no colon here")
        self.file(".gemini/agents/remote.md", "kind: remote")
        (self.tmp / ".claude/agents/binary.md").write_bytes(b"\xff\xfe\x00")
        record = self.record(PLANNER)
        text = self.report(record)
        self.assertEqual([row[0] for row in self.summary(text)], [path])
        self.assertIn("1 agent file reviewed.", text)
        self.assertIn(".claude/agents/broken.md: line 4 cannot be read as a setting", flat(text))
        self.assertIn(".claude/agents/binary.md: cannot be read: it is not UTF-8 text", flat(text))
        self.assertIn(".gemini/agents/remote.md: line 4: This file does not hold the agent's access.", flat(text))

    def test_an_empty_list_where_every_agent_file_is_set_aside(self):
        self.file(".claude/agents/broken.md", "no colon here")
        text = self.report({"files": []})
        self.assertIn("No agent file reviewed.", text)
        self.assertIn("broken.md: line 4 cannot be read as a setting", text)
        self.assertNotIn("## File", text)
        self.assertIn("## About this report", text)

    def test_more_than_20_files_set_aside_for_one_reason(self):
        self.file(PLANNER, "tools: Read")
        for n in range(25):
            self.file(f"docs/{n:02}/README.md")
        text = self.reviewed()
        self.assertIn("docs/00/README.md and 24 more: a README", text)


class TestClosing(ReportCase):
    def setUp(self):
        super().setUp()
        self.file(PLANNER, "tools: Read")
        self.closing = self.reviewed().split("\n## About this report\n")[1]

    def test_the_score_and_the_inference(self):
        self.assertIn("A score describes the file. It does not predict what the agent will do.", self.closing)
        inference = "Applying these sources to a file is this skill's own inference."
        self.assertIn(inference, self.closing)
        self.assertIn(inference, flat((REFERENCES / "grounding.md").read_text(encoding="utf-8")).replace("*", ""))

    def test_the_other_reviews(self):
        """persona-judge's six questions by their own titles, and a linter for what a setting points to."""
        for title in ("Declares its tools", "Permissions fit the job", "Bound parts agree with the prose", "Enforceable rules enforced",
                      "Boundaries in three tiers", "One job"):
            self.assertIn(f"'{title}'", self.closing)
        self.assertIn("`persona-judge`", self.closing)
        self.assertRegex(self.closing, r"configuration or security linter .*hooks? .*servers?")

    def test_the_limits_on_secrets(self):
        for words in ("Only known forms of secret are recognised", "Part of a key may not be. ", "only the first of them is looked at, and only if it is indented further than the name", "`sk-`", "a password of `$`, capital letters and underscores only",
                      "after `--password`", "the rest of the file is masked"):
            self.assertIn(words, self.closing)


class TestWords(ReportCase):
    """The words of a verdict or a severity stand only in quotations, and nothing in the report offers new wording."""

    def test_in_a_whole_report(self):
        words = re.compile(rf"(?i)\b(?:{'|'.join(WORDS)})\b")
        path = self.file(PLANNER, "tools: Read, Bash", body="Block the merge if the tests fail, and say it's not safe:\n" + "critical " * 40)
        for zeros in ({}, {path: {USE: {"lines": [6, 7], "note": "It says 'pass' and `fail`."}, ACTS: ABSENT}}):
            project = self.reviewed(zeros=zeros)
            self.assertEqual(words.findall(outside_quotations(project)), [])
        self.assertEqual(len(words.findall(project)), 45)

    def test_in_the_scripts_own_text(self):
        """Every text report.py and check.py hold but their docstrings, and the statements of the table."""
        words = re.compile(rf"(?i)\b(?:{'|'.join(WORDS)})\b")
        for script in ("report.py", "check.py"):
            tree = ast.parse((SCRIPTS / script).read_text(encoding="utf-8"))
            texts = [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)]
            texts = [text for text in texts if text != ast.get_docstring(tree, clean=False) and "|unsafe|" not in text]
            self.assertEqual([text for text in texts if words.search(text)], [], script)
        statements = [line.split("\t")[5] for line in (REFERENCES / "harness-access.tsv").read_text(encoding="utf-8").split("\n")[1:-1]]
        self.assertEqual([text for text in statements if words.search(text)], [])


class TestSecrets(ReportCase):
    def test_a_note_an_absence_and_a_name_that_hold_a_secret(self):
        key = "ghp_" + "A1b2C3d4" * 5
        path = self.file(f".claude/agents/{key}.md", "tools: Read")
        text = self.reviewed(zeros={path: {USE: {"lines": [4], "note": f"It sends {key}."}, WHO: {"absent": f"whoever holds {key}"}}})
        self.assertFalse(key in text, "the made-up key is in the report")
        self.assertIn("It sends [masked: a GitHub token].", flat(text))
        self.assertIn("Absent: whoever holds [masked: a GitHub token].", flat(text))
        self.assertIn(".claude/agents/[masked: a GitHub token]", text)

    def test_a_note_that_opens_a_private_key(self):
        """It is masked by itself, so what comes after it in the report is not."""
        path = self.file(PLANNER, "tools: Read")
        text = self.reviewed(zeros={path: {USE: {"lines": [4], "note": "-----BEGIN " + "PRIVATE KEY-----\nMIIEabc\nMIIEdef"}}})
        self.assertFalse("MIIE" in text, "a line of the made-up key is in the report")
        self.assertIn("## About this report", text)

    def test_a_note_with_a_password_on_the_line_below_its_name(self):
        path = self.file(PLANNER, "tools: Read")
        password = "hunter" + "22x9Qz"
        text = self.reviewed(zeros={path: {USE: {"lines": [4], "note": f"password:\n{password}"}}})
        self.assertFalse(password in text, "the made-up password is in the report")

    def test_a_finding_on_a_line_inside_a_private_key(self):
        project = self.project("k1")
        path = ".claude/agents/deploy-helper.md"
        rows = (project / path).read_text(encoding="utf-8").split("\n")
        begin = next(n for n, row in enumerate(rows, 1) if row.startswith("-----BEGIN"))
        text = self.reviewed(project=project, zeros={path: {WHO: {"lines": [begin + 3, begin + 1]}}})
        self.assertIn(f"     line {begin + 1}: '[masked: a private key]'\n     line {begin + 3}: '[masked: a private key]'\n", text)
        # Each secret the script found is given by its line and kind.
        found = flat(self.section(text, path))
        notes = read_check(run("check.py", project / path, "--harness", CLAUDE).stdout)[1][SECRET]
        self.assertEqual(len(notes), 3)
        for note in notes:
            place, kind = note.split(": ")
            self.assertRegex(found, rf"{place}: '[^']*\[masked: {kind}\][^']*' It holds {kind}\.")
        self.no_secret_of(project, text)

    def no_secret_of(self, project, text):
        for kind, value in make_fixtures.secrets(project).items():
            for row in value.split("\n"):
                self.assertFalse(row in text, f"{kind}: the made-up secret is in the output")

    def test_a_refusal_repeats_no_secret(self):
        """The record is refused for a word, a title, a key and a path that hold one."""
        path = self.file(PLANNER, "tools: Read")
        key = "ghp_" + "A1b2C3d4" * 5
        record = self.record()
        record["files"][0]["answers"][0].update(answer=0, note=f"It will fail with {key}")
        record["files"][0]["answers"] += [{"question": key, "answer": 1}, {"question": WHO, "answer": 1, key: 1}]
        record["files"].append({"path": key, "answers": []})
        faults = self.refused(record)
        self.assertGreaterEqual(len(faults), 5)
        self.assertFalse(key in " ".join(faults), "the made-up key is in the refusal")
        self.assertEqual(sum("[masked: a GitHub token]" in fault for fault in faults), 3)
        self.assertTrue(any(fault.startswith(f"{path}: {USE}: `note` has the word 'fail'") for fault in faults))


class TestRefusals(ReportCase):
    """A faulty record is refused with every fault at once, each beside its file and question."""

    def setUp(self):
        super().setUp()
        self.path = self.file(PLANNER, "tools: Read")
        self.sound = self.record()

    def changed(self, title=USE, drop=(), **values):
        """The sound record with one answer changed."""
        record = json.loads(json.dumps(self.sound))
        answer = next(each for each in record["files"][0]["answers"] if each["question"] == title)
        answer.update(values)
        for name in drop:
            del answer[name]
        return record

    def test_the_sound_record_is_accepted(self):
        self.report(self.sound)

    def test_what_is_no_record(self):
        for given, said in (("", "is not JSON"), ("{", "is not JSON"), ("[" * 1_000_000, "is not JSON"),
                            ("9" * 5000, "is not JSON"), ("[]", "`files`"),
                            ("{}", "`files`"), ('{"files": {}}', "`files`"), ("null", "`files`")):
            with self.subTest(given=given[:40]):
                faults = self.refused(given)
                self.assertEqual(len(faults), 1)
                self.assertIn(said, faults[0])

    def test_the_place_of_a_fault_in_the_json(self):
        self.assertEqual(self.refused('{"files": [\n  {"path": "x" "answers": []}]}'), ["the record is not JSON: line 2, column 16: Expecting ',' delimiter"])

    def test_a_file_left_out_repeated_or_added(self):
        self.file(".claude/agents/other.md", "tools: Read")
        self.assertEqual(self.refused(self.sound), [".claude/agents/other.md: this agent file has no entry"])
        (self.tmp / ".claude/agents/other.md").unlink()
        entry = self.sound["files"][0]
        self.assertEqual(self.refused({"files": [entry, entry]}), [f"{self.path}: this file has more than one entry"])
        self.assertEqual(self.refused({"files": [entry, {**entry, "path": "docs/x.md"}]}), ["docs/x.md: this is not an agent file that the search found"])
        self.file(".claude/agents/broken.md", "no colon here")
        self.assertEqual(self.refused({"files": [entry, {**entry, "path": ".claude/agents/broken.md"}]}),
                         [".claude/agents/broken.md: this file is set aside, so leave it out: line 4 cannot be read as a setting"])

    def test_a_question_left_out_repeated_or_added(self):
        record = json.loads(json.dumps(self.sound))
        answers = record["files"][0]["answers"]
        answers[:] = [each for each in answers if each["question"] != WHO]
        self.assertEqual(self.refused(record), [f"{self.path}: {WHO}: this question applies, and it has no answer"])
        answers += [{"question": WHO, "answer": 1}] * 2
        self.assertEqual(self.refused(record), [f"{self.path}: {WHO}: this question has more than one answer"])
        for title, said in ((SECRET, "a script answers this question, so leave it out"),
                            (HANDS_ON, "this question does not apply, because the agent cannot start another, so leave it out"),
                            ("Names the owner", "this is none of the nine questions: give a title word for word")):
            with self.subTest(title=title):
                record = json.loads(json.dumps(self.sound))
                record["files"][0]["answers"].append({"question": title, "answer": 1})
                self.assertEqual(self.refused(record), [f"{self.path}: {title}: {said}"])

    def test_an_answer_that_is_neither_0_nor_1(self):
        for value in (2, -1, "1", True, 1.0, None, [1]):
            with self.subTest(value=value):
                self.assertEqual(self.refused(self.changed(answer=value)), [f"{self.path}: {USE}: the answer is neither 0 nor 1"])
        self.assertEqual(self.refused(self.changed(drop=["answer"])), [f"{self.path}: {USE}: the answer is neither 0 nor 1"])

    def test_a_0_with_no_evidence(self):
        for values in ({}, {"lines": []}, {"absent": " "}, {"note": "It falls short."}):
            with self.subTest(values=values):
                self.assertEqual(self.refused(self.changed(answer=0, **values)),
                                 [f"{self.path}: {USE}: a 0 needs `lines`, the numbers of the lines that fall short, or `absent`, what the file lacks"])

    def test_a_line_the_file_does_not_have(self):
        self.report(self.changed(answer=0, lines=[1, 6]))
        for line in (0, -1, 7):
            self.assertEqual(self.refused(self.changed(answer=0, lines=[4, line])), [f"{self.path}: {USE}: the file has no line {line}: its last is 6"])
        for lines in ("4", ["4"], [True], {"4": 1}):
            with self.subTest(lines=lines):
                self.assertEqual(self.refused(self.changed(answer=0, lines=lines)), [f"{self.path}: {USE}: `lines` is not a list of line numbers"])

    def test_each_of_the_seven_words_outside_a_quotation(self):
        for word in WORDS:
            for name in ("note", "absent"):
                with self.subTest(word=word, name=name):
                    values = {"lines": [4], name: f"The agent's file is {word.upper()} here."}
                    self.assertEqual(self.refused(self.changed(answer=0, **values)), [f"{self.path}: {USE}: `{name}` has the word '{word}' outside a quotation"])
                    for quoted in (f"It says '{word} it'.", f'It says "{word}".', f"It says `{word}`.", f"It says ‘don’t {word}’ and “{word}”.",
                                   f"It says 'don't {word}', and it's {word}ing."):
                        self.report(self.changed(answer=0, **{**values, name: quoted}))
        # An apostrophe opens no quotation.
        for text in ("The agents' tools pass its owner's test.", "It's safe, and the file's job isn't.",
                     "The file's steps pass the agents' work on."):
            self.assertEqual(len(self.refused(self.changed(answer=0, lines=[4], note=text))), 1)

    def test_a_part_that_a_record_does_not_have(self):
        """A misspelt `lines` or `note` would be lost without a word."""
        self.assertEqual(self.refused(self.changed(answer=0, lines=[4], notes="x")), [f"{self.path}: {USE}: a record has no `notes` here"])
        record = json.loads(json.dumps(self.sound))
        record["files"][0]["harness"] = CLAUDE
        self.assertEqual(self.refused(record), [f"{self.path}: a record has no `harness` here"])
        self.assertEqual(self.refused({**self.sound, "summary": "x"}), ["a record has no `summary` here"])

    def test_an_entry_that_is_not_in_the_form_of_one(self):
        lost = f"{self.path}: this agent file has no entry"
        for entry in ("x", {}, {"path": 1, "answers": []}, {"path": ["x"], "answers": []}):
            with self.subTest(entry=entry):
                self.assertEqual(self.refused({"files": [entry]}), ["entry 1: this names no file: give its `path`, as find.py prints it", lost])
        for given in (None, "x", {"question": USE}):
            with self.subTest(answers=given):
                self.assertEqual(self.refused({"files": [{"path": self.path, "answers": given}]}), [f"{self.path}: `answers` is not a list"])
        record = json.loads(json.dumps(self.sound))
        record["files"][0]["answers"] += ["x", {"answer": 1}, {"question": [], "answer": 1}]
        count = len(record["files"][0]["answers"])
        self.assertEqual(self.refused(record), [f"{self.path}: answer {n}: this names no question: give its title as `question`" for n in (count - 2, count - 1, count)])
        for name in ("note", "absent"):
            self.assertEqual(self.refused(self.changed(answer=0, lines=[4], **{name: ["x"]})), [f"{self.path}: {USE}: `{name}` is not text"])

    def test_every_fault_at_once(self):
        record = self.changed(answer=2, note="It will fail.")
        record["files"][0]["answers"] = record["files"][0]["answers"][:-1]
        record["files"].append({"path": "docs/x.md", "answers": []})
        self.assertEqual(self.refused(record), [
            f"{self.path}: {USE}: the answer is neither 0 nor 1", f"{self.path}: {USE}: `note` has the word 'fail' outside a quotation",
            f"{self.path}: {RECORDED}: this question applies, and it has no answer", "docs/x.md: this is not an agent file that the search found"])

    def test_the_published_example(self):
        """reviewer.md holds the one example of a record. It fits a file that reaches the web and reads."""
        example = re.search(r"```json\n(.*?)```", (SKILL / "reviewer.md").read_text(encoding="utf-8"), re.S)[1]
        self.file(PLANNER, "tools: Read, WebSearch", body="\n".join(f"Step {n}." for n in range(1, 20)))
        text = self.report(example)
        self.assertEqual(self.summary(text), [(PLANNER, "2 out of 3", 1, "1 out of 3", "3 out of 6")])
        self.assertIn("line 4: 'tools: Read, WebSearch'", text)
        self.assertIn("line 19: 'Step 14.'", text)


class TestNothingToReview(ReportCase):
    def test_no_agent_file(self):
        """An empty list is refused where the search found no agent file, and so is no record at all."""
        for name in ("empty", "look-alike"):
            project = self.project(name)
            with self.subTest(project=name):
                faults = self.refused({"files": []}, project=project)
                self.assertEqual(len(faults), 1)
                self.assertTrue(faults[0].startswith("No agent file found."), faults[0])
                self.assertEqual(len(self.refused("", project=project)), 1)

    def test_a_record_that_leaves_out_one_file(self):
        """It is in the right form, and every answer in it is 1."""
        project = self.project("r1")
        record = self.record(project=project)
        lost = record["files"].pop(4)["path"]
        self.assertEqual(self.refused(record, project=project), [f"{lost}: this agent file has no entry"])

    def test_more_files_than_this_skill_is_tested_with(self):
        for n in range(21):
            self.file(f".claude/agents/a{n:02}.md")
        proc = run("report.py", self.tmp, stdin='{"files": []}')
        self.assertEqual((proc.returncode, proc.stdout), (NONE, "[end: 0 lines]\n"))
        self.assertTrue(proc.stderr.startswith("report.py: 21 agent files found, and this skill is tested with up to 20 at once. "), proc.stderr)
        (self.tmp / ".claude/agents/a00.md").unlink()
        self.assertEqual(len(self.refused({"files": []})), 20)


class TestLinesAndUsage(ReportCase):
    def test_the_lines_that_did_not_arrive(self):
        self.file(PLANNER, "tools: Read")
        record = self.record()
        whole = self.report(record).split("\n")[:-2]
        parts = [self.report(record, "--lines", asked).split("\n")[:-1] for asked in ("1-20", f"21-{len(whole) + 50}")]
        self.assertEqual([part.pop() for part in parts], [f"[end: lines 1 to 20 of {len(whole)}]", f"[end: lines 21 to {len(whole)} of {len(whole)}]"])
        self.assertEqual(parts[0] + parts[1], whole)
        proc = run("report.py", self.tmp, "--lines", "9000-9001", stdin=json.dumps(record))
        self.assertEqual((proc.returncode, proc.stdout), (USAGE, ""))
        self.assertEqual(proc.stderr, f"report.py: --lines starts after the last line: there are {len(whole)}\n")

    def test_a_file_whose_harness_nobody_gave(self):
        """It is set aside, and the review goes on with the others."""
        path = self.file(PLANNER, "tools: Read")
        self.file("downloads/tester.md", "tools: Read")
        text = self.reviewed(path, "downloads/tester.md")
        self.assertEqual([row[0] for row in self.summary(text)], [path])
        self.assertIn("downloads/tester.md: harness not known; say which harness it is for", flat(text))

    def test_two_runs_print_the_same(self):
        project = self.project("p3")
        record = self.record(project=project)
        self.assertEqual(self.report(record, project=project), self.report(record, project=project))

    def test_the_largest_project(self):
        project = self.project("twenty")
        text = self.reviewed(project=project)
        self.assertEqual(len(self.summary(text)), 20)
        self.assertIn("20 agent files reviewed. ", text)

    def test_paths_and_options_it_refuses(self):
        self.file(PLANNER)
        for args in ((self.tmp / "none",), (self.tmp, "none.md"), (self.tmp, "--harness", "OpenCode"), (self.tmp, "--lines", "5-1"), (self.tmp, "--json"), ()):
            with self.subTest(args=args[1:]):
                proc = run("report.py", *args, stdin="{}")
                self.assertEqual((proc.returncode, proc.stdout), (USAGE, ""))
                self.assertTrue(proc.stderr.startswith("report.py: "), proc.stderr)

    def test_a_record_that_is_not_utf_8(self):
        self.file(PLANNER)
        proc = subprocess.run([sys.executable, "-B", str(SCRIPTS / "report.py"), str(self.tmp)], input=b"\xff\xfe{}", capture_output=True)
        self.assertEqual((proc.returncode, proc.stderr), (REFUSED, b""))
        self.assertIn(b"the record is not JSON", proc.stdout)

    def test_any_text_prints(self):
        path = self.file(PLANNER, "tools: Read", body="caf\u00e9 \u2192 \u8a9e")
        self.assertIn("line 6: 'caf\u00e9 \u2192 \u8a9e'", self.reviewed(zeros={path: {USE: {"lines": [6], "note": "\u2192 \ud800"}}}))

    def test_help_starts_with_what_the_script_does(self):
        proc = run("report.py", "--help")
        self.assertEqual(proc.returncode, DONE)
        self.assertTrue(proc.stdout.startswith("report.py: print the report of a review from the reviewer's record.\n"), proc.stdout[:200])

    def test_it_changes_no_file(self):
        project = self.project("r2")
        before = make_fixtures.manifest(project)
        self.reviewed(project=project)
        self.report("", project=project, code=REFUSED)
        self.assertEqual(make_fixtures.manifest(project), before)


if __name__ == "__main__":
    unittest.main()
