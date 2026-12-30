---
type: protocol
title: 'Session ledger'
description: 'Which script writes each of the session''s records, and what to do when one stops.'
tags: [protocol, session, close, ledger]
---

# Session ledger

**Trigger.** Read this when a script here stops, or when you need to know which script writes a record.

`close_finish.py` runs this step; the parent runs nothing here by hand.

## Which script writes what

The session log is written at every close. The records in the table are kept only where `task-records-tool` is named;
without it, the session's entry in the session log holds the survey, the cost and the run times.
Before it writes the queue, `close_finish.py` runs the first script below, then `records_write.py`, which runs the
other six and `envelope_sensitive.py` as its parts.

| What is written | Script, in the order it runs |
|---|---|
| The records, where the task has none | `task_records_create.py` |
| The envelope migration: envelope schema 0.7.0 to 0.8.0 | `envelope_migrate.py` |
| This session's envelope phase fields, lifecycle entry and figure-log entry | `invocation_records.py` |
| The uncertainty flow: flagged uncertainties and their dispositions | `envelope_uncertainties.py` |
| The call blocks, from the subagent ledger | `envelope_calls.py` |
| The survey block | `lifecycle_survey.py` |
| On completion: the envelope's totals and the task-ledger row | `task_totals.py` |

After the close commit, `cost_block.py` writes the close's cost, `session_log_entry.py` the session-log entry, and
`ledger_prune.py` prunes the ledger. `../session-close/backfill_sha.py` then commits the session's ledger.

Each script's document, beside it here, states what it reads, what it writes and when it stops. `index.md` lists them
all.

## When a script stops

The close stops at that script and names the cause. What to do next is in
[session-close.md](../session-close/session-close.md), 'Finish', under 'Every other stop'.
