---
type: index
title: "The ledger step: scripts and documents"
description: "One row per script and each procedure of the ledger step in session-ledger/, with what each does."
tags:
- index
- session-close
- scripts
---

# The ledger step: scripts and documents

The ledger step writes the session's records: the session-log entry, the task records, the envelope, the cost keys and
the subagent ledger's prune.

| Script | One job | Document |
|---|---|---|
| `session_log_entry.py` | adds the close's entry at the top of the session log, every determined field read from its source | [session_log_entry.md](session_log_entry.md) |
| `task_records_create.py` | where the primary held task has no records, creates them through the tool `task-records-tool` names, and nothing else | [task_records_create.md](task_records_create.md) |
| `records_write.py` | runs the records parts in one process on one copy of each record, then writes each changed file once and proves it; a part's refusal writes nothing | [records_write.md](records_write.md) |
| `envelope_migrate.py` | brings the primary held task's envelope to schema 0.8.0, where it is below it | [envelope_migrate.md](envelope_migrate.md) |
| `invocation_records.py` | writes this session's lifecycle entry, figure-log entry and envelope phase-block fields, once; a repeat at a register-given stage is recorded as a rework | [invocation_records.md](invocation_records.md) |
| `envelope_uncertainties.py` | puts the session's flagged uncertainties and dispositions in the envelope, keyed on `u_id` | [envelope_uncertainties.md](envelope_uncertainties.md) |
| `envelope_calls.py` | copies the session's call blocks into the envelope as the ledger adapter prints them, and puts the uncertain list in the close's output | [envelope_calls.md](envelope_calls.md) |
| `envelope_sensitive.py` | puts this session's `sensitive_material` entry in each held task's envelope | [envelope_sensitive.md](envelope_sensitive.md) |
| `lifecycle_survey.py` | writes the input's survey answers into this close's own lifecycle entry | [lifecycle_survey.md](lifecycle_survey.md) |
| `task_totals.py` | on completion, writes the envelope's totals and the task-ledger row | [task_totals.md](task_totals.md) |
| `cost_block.py` | writes the close's cost keys, once, into the closing entry's `handoff-cost`, from one bounded reading of the cost tool | [cost_block.md](cost_block.md) |
| `ledger_prune.py` | runs the subagent ledger's prune of this session's copies, and records what it did | [ledger_prune.md](ledger_prune.md) |

| Document | What it holds |
|---|---|
| [session-ledger.md](session-ledger.md) | Which script writes each of the session's records, and what to do when one stops. |
