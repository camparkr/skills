---
type: reference
title: envelope_uncertainties.py
description: Puts the session's flagged uncertainties and their dispositions in the envelope, keyed on u_id.
tags:
- reference
- session-close
- scripts
---

# envelope_uncertainties.py

**Purpose.** Records in the task's envelope what this session could not verify, and what became of each uncertainty it
was handed.

**How it is run.** As a part of [records_write.py](records_write.md), after `invocation_records.py`.
`python3 envelope_uncertainties.py` runs it alone.

**The uncertainties.** Each item of `close_common.numbered_uncertainties`, the one numbering the kickoff and the session
log take. A block that already holds its `u_id` takes the new wording. Otherwise the item is added to the current phase
block with `disposition` and `disposition_by` null.

**The dispositions.** For each `{u-id, disposition, basis}` in the input:

- a null disposition is filled, with the closing role in `disposition_by`
- the same value is skipped
- another value is never overwritten: the entry gains a note of the conflict, on its own line after any note already
  there, and is skipped where that line is there already
- a `u-id` in no block is added, with a note that it is another task's.

`basis` goes to the session log only.

**Exit codes.** 0 written, already there, or nothing to write; 1 refused, nothing written: the current block's list
reads `unrecorded-pre-0.8.0`, or the block or the envelope is absent; 2 cannot run, as one line with no traceback; 3 no
session id.
