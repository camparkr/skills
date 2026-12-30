---
type: index
title: Skills
description: One line per skill in this repository, saying what each skill does.
tags: [index, skill]
---

# Skills

The repository holds these skills:

- `agent-ethics/`, which records an agent's failures as they happen and drafts an account of its conduct for you to
  confirm or reject, with the skill's files listed in `agent-ethics/index.md`;
- `dry-run/`, which tests a planned change before the change is merged, published or put to use, to find
  what the change would break, with the skill's files listed in `dry-run/index.md`;
- `persona-judge/`, which reviews dedicated agent personas and scores each out of five stars, quoting every
  line that lowered the score, with the skill's files listed in `persona-judge/index.md`;
- `agent-identity/`, which shows what an agent may reach and who answers for it, from the agent's definition file, with
  the skill's files listed in `agent-identity/index.md`;
- `session-handoff/`, which starts an agent's working session and, when you ask, closes it, so that the next one
  begins from a written brief, with the skill's files listed in `session-handoff/index.md`;
- `subagent-ledger/`, which keeps a record of every call a session makes to a subagent or another model, written by
  hooks rather than the agent, with the skill's files listed in `subagent-ledger/index.md`;
- `subagent-triage/`, which plans a team of subagents before any is sent, choosing for each part who takes it, on which
  harness and model and at what effort, with the skill's files listed in `subagent-triage/index.md`; and
- `subagent-return/`, which checks each subagent's report as it comes back, before the session acts on it, with the
  skill's files listed in `subagent-return/index.md`.

`.claude-plugin/marketplace.json` lists the skills that also install as Claude Code plugins: `persona-judge` and
`agent-identity`.
