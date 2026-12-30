---
type: index
title: "The scripted close's shared scripts: scripts and documents"
description: "One row per shared script in scripts/, with what each does; imported or run by several steps."
tags:
- index
- session-close
- scripts
---

# The scripted close's shared scripts: scripts and documents

The shared scripts are the modules several steps import or run: the path table, the run-time row, the stamps and the
readers they share.

`session-handoff.json`, at a repository's root, names a workspace's tools, places and names. A step whose tool it does
not name is skipped. [paths.md](paths.md) lists its keys, and the other documents here name a tool or a place by its
key.

| Script | One job | Document |
|---|---|---|
| `paths.py` | finds the repository's root one way, reads the settings file and holds the one table every path is built from | [paths.md](paths.md) |
| `close_stamp.py` | stamps a close phase's start or finish from the clock into `close-stamps.yaml`, and the moment the reflection is put to the user; at the close's start it records the close base | [close_stamp.md](close_stamp.md) |
| `run_record.py` | writes one run-time row per run of a script to the close's `run-times.jsonl`; the scripts call it, it is not run alone | [run_record.md](run_record.md) |
| `close_common.py` | the module the close's scripts share: the close's files, the proved save, git with its own exit code, the postbox entry, the runners' step loop, the numbered uncertainties and the environment; imported, never run | [close_common.md](close_common.md) |
| `handoff_items.py` | reads the input's `handoff-to` list, each item to the task it hands on, so a close can hand on more than one piece of work; imported, never run | [handoff_items.md](handoff_items.md) |
| `records_common.py` | the module the records scripts share: the records home, a record's base, this close's own entry, the register row, the invocation, the model, the pointer and the text edits to records; imported, never run | [records_common.md](records_common.md) |
| `queue_common.py` | the work queue as every step reads it: its entries, the postscript verbs and each entry's custody; imported, never run | [queue_common.md](queue_common.md) |
| `memory_common.py` | the reflection's entries, read and planned as `memory_write.py` writes them; imported, never run | [memory_common.md](memory_common.md) |
| `session_log_cost.py` | the survey and handoff-cost blocks a close holding no task writes in its session-log entry, read and refreshed one way; imported, never run | [session_log_cost.md](session_log_cost.md) |
