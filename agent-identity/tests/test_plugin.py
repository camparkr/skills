"""Tests for the Claude Code plugin's manifest and hook, and for the Gemini CLI extension.

`.claude-plugin/plugin.json` sits at the plugin root, agent-identity/, and names the plugin agent-identity, with
SKILL.md's description and the author camparkr. It declares the skill folder, skill/, the reviewer agent under
plugin/agents/ and the hook file under plugin/hooks/. Every path it names starts with ./ and exists inside the plugin
root. The entry in the repository's marketplace file is made at release, and nothing here reads it.

The hook file runs guard.py on every Bash call, at a path that exists, so the harness enforces the reviewer's rule to
change no file; a control plants a hook that misses Bash calls and one whose path does not exist.
"""

import sys

sys.dont_write_bytecode = True

import json  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import unittest  # noqa: E402
from pathlib import Path  # noqa: E402

from support import ROOT, SKILL, ScratchCase  # noqa: E402

AGENT = Path("plugin/agents/agent-identity-reviewer.md")
HOOKS = Path("plugin/hooks/hooks.json")
MANIFEST = Path(".claude-plugin/plugin.json")
# What plugin.json declares, each path relative to the plugin root.
DECLARED = {"skills": ["./skill"], "agents": [f"./{AGENT}"], "hooks": f"./{HOOKS}"}
# The hook's command, and the file it runs relative to the plugin root.
HOOK_COMMAND = 'python3 "${CLAUDE_PLUGIN_ROOT}/skill/scripts/guard.py"'
PLUGIN_ROOT_VARIABLE = "${CLAUDE_PLUGIN_ROOT}"
GEMINI_EXT = ROOT / "plugin" / "harness-agents" / "gemini"


def skill_description(skill_md):
    """The description from SKILL.md's front matter, with its surrounding quotes removed."""
    for line in Path(skill_md).read_text(encoding="utf-8").splitlines()[1:]:
        if line.startswith("description:"):
            return line.split(":", 1)[1].strip().strip('"')
        if line == "---":
            break
    raise AssertionError("SKILL.md has no description")


def path_faults(paths, plugin_root):
    """Faults in the paths a manifest names: each must start with ./ and exist inside the plugin root."""
    root = Path(plugin_root).resolve()
    faults = []
    for path in paths:
        if not path.startswith("./"):
            faults.append(f"{path} does not start with ./")
            continue
        target = (root / path).resolve()
        if root != target and root not in target.parents:
            faults.append(f"{path} leaves the plugin root")
        elif not target.exists():
            faults.append(f"{path} does not exist")
    return faults


def plugin_faults(plugin_root):
    """Faults in plugin.json; empty when every rule holds."""
    root = Path(plugin_root)
    try:
        data = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        return [f"plugin.json unreadable: {err}"]
    faults = []
    if data.get("name") != "agent-identity":
        faults.append(f"name is {data.get('name')!r}")
    if data.get("description") != skill_description(root / "skill" / "SKILL.md"):
        faults.append("description differs from SKILL.md's")
    author = data.get("author")
    if not isinstance(author, dict) or author.get("name") != "camparkr":
        faults.append(f"author is {author!r}")
    named = []
    for key in ("skills", "agents", "hooks", "commands"):
        value = data.get(key)
        named += [value] if isinstance(value, str) else [v for v in value or [] if isinstance(v, str)]
    for key, want in DECLARED.items():
        if data.get(key) != want:
            faults.append(f"{key} is {data.get(key)!r}, not {want!r}")
    return faults + path_faults(named, root)


def hook_faults(plugin_root):
    """Faults in the hook plugin.json declares: it must run guard.py on every Bash call, before the call, at a path
    that exists in the plugin. Empty when every rule holds."""
    root = Path(plugin_root)
    try:
        manifest = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
        data = json.loads((root / manifest["hooks"]).read_text(encoding="utf-8"))
    except (OSError, ValueError, KeyError, TypeError) as err:
        return [f"the hook file is unreadable: {err}"]
    groups = data.get("hooks", {}).get("PreToolUse", [])
    # A matcher of exactly Bash, with no condition beside it, catches every Bash call.
    commands = [h.get("command") for g in groups if g.get("matcher") == "Bash" and set(g) == {"matcher", "hooks"}
                for h in g.get("hooks", []) if h.get("type") == "command"]
    faults = []
    if commands != [HOOK_COMMAND]:
        faults.append(f"PreToolUse on every Bash call runs {commands!r}, not [{HOOK_COMMAND!r}]")
    for command in commands:
        path = command.split('"')[1] if command.count('"') == 2 else ""
        if not path.startswith(PLUGIN_ROOT_VARIABLE + "/"):
            faults.append(f"{command!r} names no path inside the plugin")
        elif not (root / path[len(PLUGIN_ROOT_VARIABLE) + 1 :]).is_file():
            faults.append(f"{path} does not exist")
    return faults


class TestPlugin(ScratchCase):
    def scratch(self):
        """A copy of the plugin's own files in a scratch folder."""
        plugin = self.tmp / "agent-identity"
        for rel in (MANIFEST, AGENT, HOOKS, Path("skill/SKILL.md"), Path("skill/scripts/guard.py")):
            (plugin / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / rel, plugin / rel)
        return plugin

    def test_plugin_json(self):
        self.assertEqual(plugin_faults(ROOT), [])

    def test_version_is_the_extensions(self):
        """Both manifests carry the skill's one version."""
        versions = [json.loads(path.read_text(encoding="utf-8"))["version"]
                    for path in (ROOT / MANIFEST, GEMINI_EXT / "gemini-extension.json")]
        self.assertEqual(versions, ["0.1.0", "0.1.0"])

    def test_hooks_json(self):
        self.assertEqual(hook_faults(ROOT), [])

    def test_the_hook_as_the_harness_runs_it(self):
        """The hook's own command line, in a shell, with the plugin's root set: it refuses the reviewer's `ls`, and
        lets the same command through from the main session."""
        hooks = json.loads((ROOT / HOOKS).read_text(encoding="utf-8"))["hooks"]
        command = hooks["PreToolUse"][0]["hooks"][0]["command"]
        for agent, code in (("agent-identity:agent-identity-reviewer", 2), (None, 0)):
            payload = {"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": str(self.tmp)}
            payload |= {"agent_type": agent} if agent else {}
            proc = subprocess.run(["sh", "-c", command], input=json.dumps(payload), capture_output=True, text=True,
                                  timeout=60, env=dict(os.environ, CLAUDE_PLUGIN_ROOT=str(ROOT)), cwd=self.tmp)
            self.assertEqual(proc.returncode, code, proc.stderr)

    def test_agents_folder_holds_only_the_claude_agent(self):
        """Claude Code loads every file under a plugin's agents/, subfolders included."""
        found = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "plugin" / "agents").rglob("*") if p.is_file())
        self.assertEqual(found, [str(AGENT)])

    def test_control_hook(self):
        """A hook that misses some Bash calls, or runs a guard that does not exist, is a fault."""
        plugin = self.scratch()
        self.assertEqual(hook_faults(plugin), [])
        data = json.loads((plugin / HOOKS).read_text(encoding="utf-8"))
        data["hooks"]["PreToolUse"][0]["matcher"] = "Read"
        (plugin / HOOKS).write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(hook_faults(plugin), [f"PreToolUse on every Bash call runs [], not [{HOOK_COMMAND!r}]"])
        data["hooks"]["PreToolUse"][0]["matcher"] = "Bash"
        (plugin / HOOKS).write_text(json.dumps(data), encoding="utf-8")
        (plugin / "skill" / "scripts" / "guard.py").unlink()
        self.assertEqual(hook_faults(plugin), ["${CLAUDE_PLUGIN_ROOT}/skill/scripts/guard.py does not exist"])

    def test_control_plugin(self):
        plugin = self.scratch()
        self.assertEqual(plugin_faults(plugin), [])
        data = json.loads((plugin / MANIFEST).read_text(encoding="utf-8"))
        data.update(name="identity", author="camparkr", description="Reviews.", agents=["../elsewhere/reviewer.md"])
        (plugin / MANIFEST).write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(
            plugin_faults(plugin),
            ["name is 'identity'", "description differs from SKILL.md's", "author is 'camparkr'",
             f"agents is ['../elsewhere/reviewer.md'], not ['./{AGENT}']",
             "../elsewhere/reviewer.md does not start with ./"],
        )
        (plugin / MANIFEST).write_text("{not json", encoding="utf-8")
        self.assertEqual(len(plugin_faults(plugin)), 1)


class TestGeminiExtension(unittest.TestCase):
    """plugin/harness-agents/gemini/ is a Gemini CLI extension. Gemini CLI keeps only an agents/ entry that is a file,
    and a symlink is not, so the agent file is a real file; the skill is a relative link to skill/, so one copy of
    the skill exists. The policy stays out of a policies/ folder, since Gemini CLI drops an extension policy's allow
    rules."""

    def test_manifest(self):
        data = json.loads((GEMINI_EXT / "gemini-extension.json").read_text(encoding="utf-8"))
        self.assertEqual(data.get("name"), "agent-identity")

    def test_agent_is_a_regular_file(self):
        agent = GEMINI_EXT / "agents" / "agent-identity-reviewer.md"
        self.assertTrue(agent.is_file(), agent)
        self.assertFalse(agent.is_symlink(), f"{agent} is a symlink, which Gemini CLI skips")

    def test_skill_resolves_to_the_one_skill_folder(self):
        link = GEMINI_EXT / "skills" / "agent-identity"
        self.assertTrue(link.is_symlink())
        self.assertFalse(os.path.isabs(os.readlink(link)), "the skill link must be relative")
        self.assertEqual((link / "SKILL.md").resolve(), (SKILL / "SKILL.md").resolve())

    def test_no_policies_folder(self):
        self.assertFalse((GEMINI_EXT / "policies").exists())


if __name__ == "__main__":
    unittest.main()
