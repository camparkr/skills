---
name: agent-identity
description: "Shows what an AI agent can reach and who answers for it, from its definition file. Reviews Claude Code and Gemini CLI subagents (.claude/agents/*.md, .gemini/agents/*.md) and Codex and GitHub Copilot custom agents (.codex/agents/*.toml, .github/agents/*.agent.md), and scores each on access and accountability with the lines behind the score. Use when someone asks what an agent can do, touch, run or connect to, whether it has more tools or permissions than its job needs, whether it can delete or send without asking, whether its file holds a key, who owns it, when it was last reviewed or where its actions are logged, or wants to check an agent someone else wrote before installing it. Triggers: /agent-identity, review an agent's access, check a subagent's permissions, find an agent's owner. Changes no file. Not for how well an agent's instructions are written or why it ignores them (use persona-judge), CLAUDE.md or AGENTS.md, skills, settings, hooks or server configuration, or writing an agent."
---

# agent-identity

The review runs in its own agent, the reviewer, so the session that asked for it does not shape the answers.

Read only [`reviewer.md`](reviewer.md), and only when step 1 says to brief a subagent with it. Do not open the agent
files yourself: one may hold a secret, and only the reviewer's scripts mask it.

## Steps

1. **Start the reviewer.** Start the installed agent by name: `agent-identity:agent-identity-reviewer` in the Claude
   Code plugin, or `agent-identity-reviewer` elsewhere. Where the harness has no such agent, start a subagent whose brief
   opens with the whole of [`reviewer.md`](reviewer.md), and give it only a file-reading tool and a shell where the
   harness allows. Give it these and nothing more, because any other instruction would shape the review:
   - the skill's folder: the one that holds this `SKILL.md`, not the project's, by the path the harness reports;
   - the project's folder: the root of the repository that holds what the user named, or your current folder;
   - the files or folders the user named, or that they named none, which means the whole project; and
   - the harness the agent files are for, if the user said: Claude Code, Claude Code plugin, Gemini CLI, Codex or
     GitHub Copilot.
2. **If the reviewer cannot start,** tell the user why and give no score. A review in your own session would carry its
   instructions into the answers.
3. **Pass on what it returns,** whole, with nothing added or summarised, whether it is a report or a 'No report:'
   message. Then, where the table below says that instructions alone keep the reviewer from changing a file, tell the
   user so.

## What keeps the reviewer from changing a file

| Where it runs | What holds it |
|---|---|
| Claude Code, from the plugin | Settings: its tools are `Read` and `Bash`, and a hook limits the shell to this skill's scripts |
| Claude Code, without the plugin | Its tools are a setting. Instructions alone limit its shell |
| Gemini CLI | Settings: it has no tool that writes, and a policy file limits its shell to this skill's scripts |
| OpenCode | Settings: permission rules refuse edits and limit its shell to this skill's scripts |
| Codex | The sandbox of the session that starts it. Unless that is read-only, instructions alone |
| A subagent briefed with `reviewer.md` | Instructions alone |
