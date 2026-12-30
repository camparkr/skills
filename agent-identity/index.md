---
type: index
title: Agent-identity skill folder
description: One line per file in the agent-identity skill's folder, saying what each file holds.
tags: [index, skill, agent-identity]
---

# Agent-identity skill folder

The folder holds these files:

- `README.md`: what the skill does, its limits and how to install and use it;
- `images/`: the four images the README shows;
- `.claude-plugin/plugin.json`: the manifest that makes this folder a Claude Code plugin;
- `plugin/agents/agent-identity-reviewer.md`: the reviewer as a Claude Code agent, generated from `skill/reviewer.md`;
- `plugin/hooks/hooks.json`: the plugin hook that runs `skill/scripts/guard.py` before each shell command;
- `plugin/harness-agents/codex/agent-identity-reviewer.toml` and
  `plugin/harness-agents/opencode/agent-identity-reviewer.md`: the reviewer as a Codex agent and an OpenCode agent,
  generated from `skill/reviewer.md`, which `setup.sh` links;
- `plugin/harness-agents/gemini/`: the Gemini CLI extension that `setup.sh` links, with the reviewer generated from
  `skill/reviewer.md`, a link to `skill/` and the policy that limits the reviewer's shell;
- `setup.sh`: the installer for macOS and Linux, for Claude Code, Codex, Gemini CLI and OpenCode;
- `setup.ps1`: the installer for Windows, for Claude Code;
- `tools/make_agents.py`: writes the four agent files from `skill/reviewer.md`;
- `skill/SKILL.md`: the skill's entry point, with the steps for the agent that starts the reviewer;
- `skill/reviewer.md`: the rules and steps of the agent that runs a review;
- `skill/references/questions.md`: the nine questions, when each applies and what earns its point;
- `skill/references/grounding.md`: the published passage and address behind each question;
- `skill/references/harness-access.tsv`: what each harness does with each setting, with the source and the date read;
- `skill/scripts/find.py`: sorts a project's files into agent files and those set aside;
- `skill/scripts/show.py`: prints one file with its lines numbered and its secrets masked;
- `skill/scripts/access.py`: states what one agent file gives its agent;
- `skill/scripts/check.py`: says which questions apply to one agent file, and answers two of them;
- `skill/scripts/report.py`: checks the reviewer's record and prints the report;
- `skill/scripts/guard.py`: the hook's check, which refuses any shell command of the reviewer's but the skill's scripts;
- `skill/scripts/agentfile.py`: reads an agent file for the other scripts;
- `skill/scripts/secrets_mask.py`: masks known forms of secret for the other scripts;
- `tests/`: the scripts' tests, the made-up agent files with their expected answers and the requests in
  `tests/triggers.json`.
