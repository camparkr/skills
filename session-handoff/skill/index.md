---
type: index
title: "session-handoff: its folders"
description: One row per folder of the skill, with its one job and a link to its index.
tags:
- index
- session-close
- scripts
---

# session-handoff: its folders

The scripts sit in seven folders: one for the session's start, one for each step of the close, and `scripts/` for
those that several steps import or run. Each folder's index has one row per script, with what it does and its document.

| Folder | One job | Index |
|---|---|---|
| `session-start/` | holds the start every session runs, and warns when the repository is not on the working branch | [session-start/index.md](session-start/index.md) |
| `session-reflection/` | holds the reflection's procedure, and writes the memory entries the reflection and the user's survey answers confirm | [session-reflection/index.md](session-reflection/index.md) |
| `session-review/` | holds the review's procedure, and stamps the reviewer's briefs | [session-review/index.md](session-review/index.md) |
| `session-ledger/` | writes the session's records: the session log, the task records, the envelope, the cost keys and the subagent ledger's prune; also holds the step's procedure | [session-ledger/index.md](session-ledger/index.md) |
| `session-handover/` | hands the work on: the queue entry, the kickoff, the postbox entries and the next session's prompt; also holds the step's procedure and the queue's rules | [session-handover/index.md](session-handover/index.md) |
| `session-close/` | holds the order of the whole close; checks the input, derives the facts, runs the steps before and after the review, commits and, on the user's word, pushes | [session-close/index.md](session-close/index.md) |
| `scripts/` | the modules several steps import or run: the path table, the run-time row, the stamps and the readers they share | [scripts/index.md](scripts/index.md) |
