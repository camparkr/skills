"""Tests for tools/make_agents.py, which writes the reviewer's agent file for each harness from reviewer.md.

reviewer.md is the one source of the reviewer's text. The script writes:

- plugin/agents/agent-identity-reviewer.md, the Claude Code plugin agent, with no `hooks` field, since a plugin
  agent's hooks are ignored and the guard is wired in plugin/hooks/hooks.json;
- plugin/harness-agents/gemini/agents/agent-identity-reviewer.md, the Gemini CLI agent in the agent-identity
  extension, with Gemini's file reader and shell and nothing that writes;
- plugin/harness-agents/codex/agent-identity-reviewer.toml, the Codex agent, read-only; and
- plugin/harness-agents/opencode/agent-identity-reviewer.md, the OpenCode agent, a subagent that may not edit, fetch
  or start another agent, and whose shell runs only `python3 --version` and the skill's scripts.

The Gemini, Codex and OpenCode files sit outside plugin/agents/, because Claude Code loads every file in a plugin's
agents folder, subfolders included. A regeneration into a scratch folder must match the committed files, with a control
that plants a drift.

The skill's own access.py then reads the Claude Code, Gemini CLI and Codex files, each in its harness's own folder: it
must say that each loads, and that the first two hold only a file reader and a shell. It has no rows for OpenCode.
"""

import sys

sys.dont_write_bytecode = True

import json  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402
import tomllib  # noqa: E402
import unittest  # noqa: E402
from pathlib import Path  # noqa: E402

from support import ROOT, SKILL, ScratchCase, read_access, run  # noqa: E402

TOOL = ROOT / "tools" / "make_agents.py"
REVIEWER_MD = SKILL / "reviewer.md"
CLAUDE, GEMINI, CODEX, OPENCODE = OUTPUTS = (
    Path("plugin/agents/agent-identity-reviewer.md"),
    Path("plugin/harness-agents/gemini/agents/agent-identity-reviewer.md"),
    Path("plugin/harness-agents/codex/agent-identity-reviewer.toml"),
    Path("plugin/harness-agents/opencode/agent-identity-reviewer.md"),
)
# The scripts the reviewer runs.
SCRIPT_NAMES = ("find", "show", "access", "check", "report")
# Gemini CLI's tools that change no file. The shell is among them because the policy file, not the tool list, limits
# what the reviewer's shell runs; every other tool, such as write_file, replace or save_memory, may write one.
GEMINI_NON_WRITING = {"read_file", "read_many_files", "list_directory", "glob", "grep_search", "run_shell_command"}


def make(out, *extra, tool=TOOL):
    if not tool.is_file():
        raise AssertionError(f"make_agents.py is not built: {tool}")
    return subprocess.run([sys.executable, str(tool), "--out", str(out), *extra], capture_output=True, text=True,
                          timeout=60)


def reviewer_parts():
    """({key: value} of reviewer.md's front matter, its lines, the body)."""
    _, front, body = REVIEWER_MD.read_text(encoding="utf-8").split("---\n", 2)
    lines = front.splitlines()
    return {key: value.strip() for key, _, value in (line.partition(":") for line in lines)}, lines, body


def front_matter(path):
    """The front matter's lines of a generated Markdown agent, its top-level keys as a dict, and the body after it."""
    text = Path(path).read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise AssertionError(f"{path} has no front matter")
    _, front, body = text.split("---\n", 2)
    fields = {}
    for line in front.splitlines():
        if line.startswith("#") or not line.strip():
            continue
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return front.splitlines(), fields, body


# Characters that may stand between 'python3 ' and the skill's path only to change what python3 runs: whitespace ends
# the path; a quote, $, ` or { can turn what follows into an option, or into other words.
NOT_IN_PATH = (" ", "\t", "\n", '"', "'", "$", "`", "{")
S = "/h/.config/opencode/skills/agent-identity/scripts"
# Commands that name a script of the skill's and would run other code, or write a file.
REFUSED_COMMANDS = (
    f"python3 -c 'import os; os.remove(\"x\")' {S}/find.py",
    f"python3 -c\"__import__('os').remove('x')#\"{S}/find.py",
    f"python3 \\-c 'x' {S}/show.py",
    f"python3 {S}/find.py . > x",
    f"python3 {S}/show.py a.md >> b.md",
    f"python3 $X {S}/access.py",
    f"python3 {S}/guard.py",
    f"python3 {S}/agentfile.py",
    "python3 other.py",
    "rm x",
)
ALLOWED_COMMANDS = (
    "python3 --version",
    f"python3 {S}/find.py /h/project",
    f'python3 {S}/find.py "/h/my project" .claude/agents --harness "Gemini CLI"',
    f"python3 {S}/show.py /h/project/.claude/agents/helper.md --lines 1-40",
    f"python3 {S}/access.py /h/project/.gemini/agents/helper.md --harness 'Gemini CLI'",
    f"python3 {S}/check.py /h/project/.claude/agents/helper.md --harness Codex",
    f"python3 {S}/report.py /h/project <<'RECORD'\n{{\"files\": []}}\nRECORD",
)


def opencode_bash_rules(path):
    """[(pattern, action)] from the bash block of an OpenCode agent's front matter, in file order."""
    front, _, _ = front_matter(path)
    start = front.index("  bash:") + 1
    rules = []
    for line in front[start:]:
        if not line.startswith("    "):
            break
        key, _, action = line.strip().rpartition(":")
        rules.append((json.loads(key), action.strip()))
    return rules


def opencode_match(command, pattern):
    """OpenCode 1.18.30's Wildcard.match: each backslash becomes /, in the command and the pattern; * is any run of
    characters, newlines included, ? is one character; and a pattern ending ' *' also matches the command without its
    last word."""
    command, pattern = command.replace("\\", "/"), pattern.replace("\\", "/")
    regex = re.sub(r"[.+^${}()|\[\]\\]", lambda m: "\\" + m.group(0), pattern).replace("*", ".*").replace("?", ".")
    if regex.endswith(" .*"):
        regex = regex[:-3] + "( .*)?"
    return re.fullmatch(regex, command, re.DOTALL) is not None


def opencode_decision(rules, command):
    """The action of the last rule that matches, as OpenCode 1.18.30's Permission.evaluate takes it."""
    matched = [action for pattern, action in rules if opencode_match(command, pattern)]
    return matched[-1] if matched else "ask"


def drift(committed_root, fresh_root):
    """The outputs that differ between the committed files and a fresh regeneration."""
    return [str(rel) for rel in OUTPUTS
            if not (committed_root / rel).is_file()
            or (committed_root / rel).read_bytes() != (fresh_root / rel).read_bytes()]


def codex_faults(path):
    """Faults in a Codex agent file's sandbox: empty when it sets sandbox_mode = "read-only"."""
    try:
        data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as err:
        return [f"unreadable: {err}"]
    mode = data.get("sandbox_mode")
    return [] if mode == "read-only" else [f"sandbox_mode is {mode!r}, not 'read-only'"]


def gemini_tool_faults(path):
    """Faults in a Gemini CLI agent's tools: empty when it lists its tools and none of them writes a file. An agent
    with no tool list is given every tool, so a missing list is a fault too."""
    _, fields, _ = front_matter(path)
    if "tools" not in fields:
        return ["no tools field, so the agent is given every tool"]
    tools = [t.strip() for t in fields["tools"].strip("[]").split(",") if t.strip()]
    return [f"{t} may write a file" for t in tools if t not in GEMINI_NON_WRITING]


class TestMakeAgents(ScratchCase):
    def fresh(self):
        out = self.tmp / "fresh"
        proc = make(out)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return out

    def test_committed_files_match_a_regeneration(self):
        self.assertEqual(drift(ROOT, self.fresh()), [])

    def test_control_planted_drift(self):
        fresh = self.fresh()
        planted = self.tmp / "planted"
        for rel in OUTPUTS:
            (planted / rel).parent.mkdir(parents=True, exist_ok=True)
            (planted / rel).write_bytes((fresh / rel).read_bytes())
        self.assertEqual(drift(planted, fresh), [])
        for i, rel in enumerate(OUTPUTS):
            with (planted / rel).open("a", encoding="utf-8") as text:
                text.write("\n")
            self.assertEqual(drift(planted, fresh), [str(done) for done in OUTPUTS[: i + 1]])

    def test_a_changed_reviewer_changes_all_four(self):
        """The files come from reviewer.md and from nothing else, so a change to it reaches every one."""
        fresh, copy = self.fresh(), self.tmp / "copy"
        for source in (TOOL, REVIEWER_MD):
            target = copy / source.relative_to(ROOT)
            target.parent.mkdir(parents=True)
            target.write_bytes(source.read_bytes())
        with (copy / "skill" / "reviewer.md").open("a", encoding="utf-8") as text:
            text.write("\nOne more line.\n")
        proc = make(copy, tool=copy / "tools" / "make_agents.py")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(drift(copy, fresh), [str(rel) for rel in OUTPUTS])

    def test_writes_only_the_four_files(self):
        fresh = self.fresh()
        written = sorted(p.relative_to(fresh) for p in fresh.rglob("*") if p.is_file())
        self.assertEqual(written, sorted(OUTPUTS))

    def test_first_comment_says_generated(self):
        fresh = self.fresh()
        for rel in OUTPUTS:
            lines = (fresh / rel).read_text(encoding="utf-8").splitlines()
            comment = next(line for line in lines if line.startswith("#"))
            self.assertIn("Generated by tools/make_agents.py", comment, rel)
            self.assertIn("from skill/reviewer.md", comment, rel)

    def test_claude_agent(self):
        front, fields, body = front_matter(self.fresh() / CLAUDE)
        source, source_lines, source_body = reviewer_parts()
        self.assertEqual(set(fields), {"name", "description", "tools"})
        self.assertEqual(fields["tools"], "Read, Bash")
        self.assertEqual(fields["name"], "agent-identity-reviewer")
        for key in ("name", "description", "tools"):
            self.assertIn(next(line for line in source_lines if line.startswith(key + ":")), front)
        self.assertEqual(body, source_body)

    def test_gemini_agent(self):
        front, fields, body = front_matter(self.fresh() / GEMINI)
        _, source_lines, source_body = reviewer_parts()
        self.assertEqual(set(fields), {"name", "description", "tools"})
        self.assertEqual(fields["tools"], "[read_file, run_shell_command]")
        for key in ("name", "description"):
            self.assertIn(next(line for line in source_lines if line.startswith(key + ":")), front)
        self.assertEqual(body, source_body)

    def test_codex_agent(self):
        data = tomllib.loads((self.fresh() / CODEX).read_text(encoding="utf-8"))
        source, _, source_body = reviewer_parts()
        self.assertEqual(data, {"name": source["name"], "description": source["description"],
                                "sandbox_mode": "read-only", "developer_instructions": source_body})

    def test_opencode_agent(self):
        """OpenCode names an agent by its file name, and reads permission rules, not Claude Code's tools list. A
        bash rule matched later wins, so "*": deny comes first and the denies that close the allows' gaps come last.
        The patterns name no install path."""
        text = (self.fresh() / OPENCODE).read_text(encoding="utf-8")
        source, _, source_body = reviewer_parts()
        _, front, body = text.split("---\n", 2)
        self.assertEqual(front.splitlines()[1:], [
            f"description: {json.dumps(source['description'], ensure_ascii=False)}",
            "mode: subagent",
            "permission:",
            "  edit: deny",
            "  webfetch: deny",
            "  task: deny",
            "  bash:",
            '    "*": deny',
            '    "python3 --version": allow',
            '    "python3 *agent-identity*/scripts/find.py*": allow',
            '    "python3 *agent-identity*/scripts/show.py*": allow',
            '    "python3 *agent-identity*/scripts/access.py*": allow',
            '    "python3 *agent-identity*/scripts/check.py*": allow',
            '    "python3 *agent-identity*/scripts/report.py*": allow',
            '    "python3 -*agent-identity*/scripts/*.py******": deny',
            '    "python3 /-*agent-identity*/scripts/*.py*****": deny',
            '    "python3 * *agent-identity*/scripts/*.py*****": deny',
            r'    "python3 *\t*agent-identity*/scripts/*.py*****": deny',
            r'    "python3 *\n*agent-identity*/scripts/*.py*****": deny',
            r'    "python3 *\"*agent-identity*/scripts/*.py*****": deny',
            '    "python3 *\'*agent-identity*/scripts/*.py*****": deny',
            '    "python3 *$*agent-identity*/scripts/*.py*****": deny',
            '    "python3 *`*agent-identity*/scripts/*.py*****": deny',
            '    "python3 *{*agent-identity*/scripts/*.py*****": deny',
            '    "*>' + "*" * 42 + '": deny',
        ])
        self.assertNotIn(str(ROOT), front)
        self.assertEqual(body, source_body)

    def test_opencode_shell_denies(self):
        """The deny rules that close the gaps in the allow patterns: python3 with an option first, a character
        between 'python3 ' and the path that no path holds, and any >. OpenCode applies the last rule that matches,
        so each deny comes after every allow, and each is longer than the longest allow, so it would win as well
        were the longest pattern to decide."""
        rules = opencode_bash_rules(ROOT / OPENCODE)
        allows = [i for i, (_, action) in enumerate(rules) if action == "allow"]
        denies = [i for i, (pattern, action) in enumerate(rules) if action == "deny" and pattern != "*"]
        longest_allow = max(len(rules[i][0]) for i in allows)
        patterns = [rules[i][0] for i in denies]
        starts = ["python3 -*agent-identity*", "python3 /-*agent-identity*",
                  *(f"python3 *{c}*agent-identity*" for c in NOT_IN_PATH), "*>*"]
        for start in starts:
            self.assertTrue(any(p.startswith(start) for p in patterns), f"no deny rule starts {start!r}")
        self.assertGreater(min(denies), max(allows))
        self.assertTrue(all(len(p) > longest_allow for p in patterns), patterns)

    def test_opencode_rules_on_commands(self):
        """The committed rules, applied as OpenCode 1.18.30 applies them, refuse a command that would run other code
        or write a file, and allow the reviewer's own."""
        rules = opencode_bash_rules(ROOT / OPENCODE)
        for script in SCRIPT_NAMES:
            self.assertTrue(any(f"/{script}.py" in command for command in ALLOWED_COMMANDS), script)
        for command in REFUSED_COMMANDS:
            self.assertEqual(opencode_decision(rules, command), "deny", command)
        for command in ALLOWED_COMMANDS:
            self.assertEqual(opencode_decision(rules, command), "allow", command)

    def test_help_and_usage(self):
        proc = subprocess.run([sys.executable, str(TOOL), "--help"], capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("reviewer.md", proc.stdout)
        for wrong in (["--out"], ["here"], ["--out", str(self.tmp / "x"), "more"]):
            proc = subprocess.run([sys.executable, str(TOOL), *wrong], capture_output=True, text=True, timeout=60)
            self.assertEqual((proc.returncode, proc.stdout), (2, ""), wrong)
        self.assertEqual(list(self.tmp.iterdir()), [])


class TestEnforcement(ScratchCase):
    """The settings that keep the reviewer from changing a file, read from the committed agent files."""

    def test_codex_agent_is_read_only(self):
        self.assertEqual(codex_faults(ROOT / CODEX), [])

    def test_control_codex_workspace_write(self):
        planted = self.tmp / "codex.toml"
        text = (ROOT / CODEX).read_text(encoding="utf-8")
        planted.write_text(text.replace('sandbox_mode = "read-only"', 'sandbox_mode = "workspace-write"'), "utf-8")
        self.assertEqual(codex_faults(planted), ["sandbox_mode is 'workspace-write', not 'read-only'"])
        planted.write_text(text.replace('sandbox_mode = "read-only"\n', ""), "utf-8")
        self.assertEqual(codex_faults(planted), ["sandbox_mode is None, not 'read-only'"])

    def test_gemini_agent_writes_no_file(self):
        self.assertEqual(gemini_tool_faults(ROOT / GEMINI), [])

    def test_control_gemini_writing_tools(self):
        planted = self.tmp / "gemini.md"
        text = (ROOT / GEMINI).read_text(encoding="utf-8")
        listed = "tools: [read_file, run_shell_command]\n"
        planted.write_text(text.replace(listed, "tools: [read_file, write_file, replace]\n"), "utf-8")
        self.assertEqual(gemini_tool_faults(planted), ["write_file may write a file", "replace may write a file"])
        planted.write_text(text.replace(listed, ""), "utf-8")
        self.assertEqual(gemini_tool_faults(planted), ["no tools field, so the agent is given every tool"])


class TestTheSkillReadsThem(ScratchCase):
    """access.py on each generated file, copied to the folder its harness loads agents from."""

    def test_each_loads_and_holds_no_more_than_it_should(self):
        for rel, folder, harness, given in (
            (CLAUDE, ".claude/agents", "Claude Code", {"read": ["`Read`"], "shell": ["`Bash`"]}),
            (GEMINI, ".gemini/agents", "Gemini CLI", {"read": ["`read_file`"], "shell": ["`run_shell_command`"]}),
            (CODEX, ".codex/agents", "Codex", None),
        ):
            with self.subTest(harness=harness):
                target = self.tmp / folder / rel.name
                target.parent.mkdir(parents=True)
                target.write_bytes((ROOT / rel).read_bytes())
                proc = run("access.py", target, "--harness", harness)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                found = read_access(proc.stdout)
                self.assertEqual(found.loads, "yes", proc.stdout)
                if given:
                    self.assertEqual(found.given, given, proc.stdout)
                else:
                    self.assertIn("read-only", proc.stdout)


if __name__ == "__main__":
    unittest.main()
