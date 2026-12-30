---
type: concept
title: The session-handoff skill
description: "What the session-handoff skill is: who does what in a session's start and close, how its folders are laid out, and where it runs."
tags:
- concept
- session-close
---

# The session-handoff skill

**Trigger.** Read it when asked what the skill is, or who does what in a close. A start or a close does not need it:
`SKILL.md` routes both.

**What it is:** the start every session runs, and the steps that end a session so the next one can start from the
record, not from memory. Scripts compute what has one right answer. The parent, the agent whose session is closing,
reasons where reasoning is needed. The reviewer checks the close's prose and writes what no script can. The user
decides.

**How it is laid out:** six step folders, each holding its step's procedure and the scripts that serve it, and
`scripts/` for the modules several steps share. `index.md` lists them. The close's order is in
`session-close/session-close.md`; what `close_finish.py` runs, in order, is in `session-close/close_finish.md`.

## Where it runs

On any machine with Python 3, PyYAML and git, in a harness that can run a command. Run each script with the working
folder at the repository, or at the close's worktree where the close runs in one. Only the review and the dispatch
Prepare asks for need a second agent.
