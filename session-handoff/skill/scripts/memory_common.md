---
type: reference
title: memory_common.py
description: "The reflection's entries, read and planned as memory_write.py writes them, for the scripts that check them first; imported, never run."
tags:
- reference
- session-close
- scripts
---

# memory_common.py

**Purpose.** How the reflection's entries are found, read and planned, in one place, so that `close_facts.py` can check
the input's `reflection-entries` and `stamp_review_brief.py` can find the entries file without importing the reflection
step's script. A module, not a script: it has no `main`, records no run time and does nothing at import.

**What it holds.**

- **The entries file.** `entries_file(session_id)` and `entries_source`, which says which config named it: the one
  `memory_write.py` is given as `--entries`; else the folder the config `AGENT_ETHICS_CONFIG` names gives; with the
  variable unset, the folder the config named as `ethics-config` gives; and where the config gives no folder or none is
  named, `ethics-entries-dir` (`.agent-ethics/`).
  With the variable unset and no entries file in the folder `ethics-config` names, `ethics-entries-dir` is looked in
  too, where *agent-ethics* writes without it. `file_name` gives the session's file name. `read_records` gives the
  file's whole records in order; a last line cut off is read as absent, so the file has one reader.
- **The reflection's digest.** `reflection_digest(session_id, data)`: the sha256 of the input's `reflection`,
  stripped, and the entries file's amendment records. `close_stamp.py` records it with `reflection-at-close finished`,
  and `close_prepare.py`, `close_finish.py` and `stamp_review_brief.py` compare it with the reflection as it is then.
  `reflection-entries` is left out, because the parent writes it once the user has confirmed.
- **The source's digest.** `source_digest(session_id, data)`: the sha256 of what `memory_write.py` writes from, the
  entries file or the input's `reflection-entries`, with the survey's answers; None where the close holds neither.
  `memory_write.py` records it in `memory-written.yaml`, whose name and keys are here (`WRITTEN_NAME`,
  `WRITTEN_SOURCE`, `WRITTEN_ENTRIES`), and `close_finish.py` compares it.
- **The input's entries.** `input_entries(data)`: the input's `reflection-entries`, numbered by their place in the
  list.
- **The plan.** `plan(confirmed, rejected, data)` maps each confirmed entry to its one target file and house form, and
  refuses, naming every fault at once, an entry whose destination maps to no file or that lacks what its form needs.
  `memory_write.py` writes what the plan gives; `close_facts.py` runs it on the input before the close starts.
- **The destinations.** `GOTCHA`, `LESSON`, `MEMORY`, `QUARANTINE`, `RULE`, `PROJECT` and `NONE`, what each form
  needs and the readers the plan uses (`target_of`, `gloss`, `unresolved_ids`, `rule_prefix`, `project_prefix`).

**Who reads it.** `memory_write.py`, `session_log_entry.py`, `close_facts.py`, `close_input_check.py`,
`close_stamp.py`, `close_prepare.py`, `close_finish.py` and `stamp_review_brief.py`.
