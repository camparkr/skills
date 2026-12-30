---
type: reference
title: session_log_cost.py
description: "The survey and handoff-cost blocks a close holding no task writes in its session-log entry, read and refreshed one way by session_log_entry.py, backfill_sha.py, close_finish.py and close_facts.py."
tags:
- reference
- session-close
- scripts
---

# session_log_cost.py

**Purpose.** A close holding no task (`held-task-ids: []`) has no lifecycle, so what a lifecycle's closing entry would
carry, the survey, the cost keys and the run-time rows, goes to the close's own session-log entry. This module writes
and reads those blocks one way. A module, not a script: it has no `main`, records no run time and does nothing at
import.

**The blocks.** At the entry's end, after `**skills-fired:**` and its value, each a fenced `yaml` block under a bold
label:

- `**survey:**`: the input's `survey-answers` by `yaml.safe_dump`, absent where there are none;
- `**handoff-cost:**`: `handoff-cost:` holding `cost_block.composed`'s keys in its order, then `run-times:` with one
  flow mapping per row, as `commit_paths.row_text` writes them in a lifecycle.

**What it gives.** `survey_lines` and `cost_lines` build the blocks for `session_log_entry.py`; `cost_blocks` reads
every handoff-cost mapping in this session's entries, newest first, for `close_facts.calls_since`;
`refresh_run_times` replaces the newest block's `run-times:` with this session's rows, for `backfill_sha.py` and the
run-time commit in `close_finish.py`.

**Which entry.** One carrying `**Session:** <id> (`. The block is found once under its label: a second label is
refused. In the refresh, the file is read again before the write, and after it the block parses to its keys and the
rows, every line outside it unchanged, or the original bytes are restored.
