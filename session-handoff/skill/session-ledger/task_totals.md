---
type: reference
title: task_totals.py
description: On completion, writes the envelope's totals and the task's row in the task ledger.
tags:
- reference
- session-close
- scripts
---

# task_totals.py

**Purpose.** Records, when a task is finished, how it came out.

**How it is run.** As a part of [records_write.py](records_write.md), after `lifecycle_survey.py`.
`python3 task_totals.py` runs it alone.

**What it writes.** Only where the input's `close-status` is `completed`:

- The envelope's `totals`: `outcome`, `shipping_status` and `outcome_notes` from the input, and the counts read from the
  envelope. A count the envelope does not hold is written as absent, with the reason, never as zero: a zero would say
  the work was looked at and nothing found.
- The task's row at the end of the file `task-ledger` names. Its project cell is the key the records tool has for the
  task's records home, and each absence is `—`. A row with the same cells is skipped; one with other cells is refused.

**Exit codes.** 0 written, already there, or nothing to write; 1 refused, both files restored; 2 cannot run, as one
line with no traceback; 3 no session id. `wrote` holds the envelope, then the ledger.
