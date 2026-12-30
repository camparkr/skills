---
type: reference
title: queue_clear.py
description: 'Clears a finished task from the queue, its entry and its Contents line in one save, committed before the push.'
tags:
- reference
- session-close
- scripts
---

# queue_clear.py

**Purpose.** Takes a finished task out of the queue. Its record continues elsewhere: in its lifecycle, where the
workspace keeps task records, or in the session log and git's history of the queue, where it keeps none.

**How it is run.** `close_finish.py` runs `python3 queue_clear.py` after `backfill_sha.py` and before
`push_branch.py`, for two reasons:

- it needs this close's session-log entry, which `session_log_entry.py` writes and `backfill_sha.py` commits
- the clear must land after the close's own commits and ride the push.

**When it acts.** Only where the input's `close-status` is `completed` and it holds a task and, where task records are
kept, the input carries `survey-answers`. At any other close it prints that there is nothing to clear and exits 0. This
session's newest session-log entry must read `**Close status:** completed`; otherwise it refuses and writes nothing.

**Where task records are kept** (`task-records-tool` is named), it clears the primary held task. Each file is read
again before the write, written, parsed back and restored on a mismatch.

1. The lifecycle. This close's closing entry gains `queue-postscripts`, the queue entry's stamped postscripts word for
   word. Where the lifecycle carries them, the top-level `status` becomes `completed`, `summary.closed` the close's
   date and `summary.outcome` the input's `totals.outcome`.
2. The queue. The entry and its Contents line go in one save, by the Contents rule in [queue-rules.md](queue-rules.md).

Where the queue save fails, the lifecycle is restored, so both saves stand or neither does. The two files are then
committed by path, titled `Clear <task> from the queue after its task-close survey`.

**Where none are kept**, each held task the queue shows as Awaiting survey loses its entry and its Contents line, with
no survey to wait for. The queue is committed by path, titled `Clear <task> from the queue`.

**A run again.** The entry is gone, so nothing is written, and only what still differs from HEAD is committed. Where
task records are kept it also finds the postscripts copied, and prints `already cleared`.

**Exit codes.** 0 cleared, nothing to do, or already cleared; 1 refused, every save restored: the session-log entry
does not read completed, no lifecycle or no closing entry to carry the postscripts, no queue entry and no copied
postscripts, a failed proof, or `--clock` outside a test; 2 cannot run, as one line with no traceback; 3 no session id.
