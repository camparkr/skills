---
type: reference
title: queue_common.py
description: "The work queue as every step reads it: its entries, the postscript verb table and each entry's custody; imported, never run."
tags:
- reference
- session-close
- scripts
---

# queue_common.py

**Purpose.** The work queue read one way for every step, so that the handover and review steps read it without
importing a script of the close step. A module, not a script: it has no `main`, records no run time and does nothing
at import.

**What it holds.**

- **The file.** `queue_text()` gives the queue as it stands, or `empty_queue()` where the repository has none yet. The
  empty queue's Contents lists the categories `Open`, `Awaiting pickup`, `Held` and `Awaiting survey`, in that order.
- **The entries.** `queue_entries(text)`: every `###` heading whose block carries `task-id:`, in file order, with its
  fields and its postscript lines.
- **The verb table.** `VERBS`, 33 verbs in eight classes; `classify` matches the longest verb first. A line under
  `postscripts:` is a postscript only when it carries ` @ ` and a date; any other line is a note.
- **Custody.** `read_custody(items)` walks an entry's lines in order and returns the holder, the category, the hold and
  the peers. `last_group` reads a postscript's session id, the last parenthesised group before ` @ `; `figure_of` its
  role. `own_completion` and `closed_this_close` say whether the latest custody postscript is this session's own
  completion, or its completion or re-hand stamped at or after this close's start. `unread_taking` gives this session's
  own `picked up by` or `opened and held by` line that `read_custody` did not read as its own: one with no time, or with
  a note between the session id and the time.
- **Values.** `unquote` gives a field's value without quotes, or None for an empty one; `queue_goal(held)` the primary
  held task's queue `summary:`, or `none (no queued task)`.
- **Succession.** `load_succession()` gives the two questions of a succession: `kind(task, follow_on)` and
  `check(fields, queue_text)`, which returns a list of findings. Where `legacy-tools` is named, they are
  `succession.py` there, which must give both. With none, the module answers them itself: a disposition is one of
  `remains-active`, `completed`, `superseded` and `blocked`, and is given where, and only where, the follow-on is another task.

**Who reads it.** `close_facts.py`, `close_derive.py`, `verify_claims.py`, `close_input_check.py`, `queue_upsert.py`,
`postbox_close_out.py`, `session_log_entry.py`, both brief stampers and the shared modules `close_common.py` (the held
tasks and the invoking role) and `records_common.py`.
