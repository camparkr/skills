---
type: reference
title: postbox_close_out.py
description: Closes the postbox entry that commissioned each task the close completes or re-hands, and moves it below every open entry.
tags:
- reference
- session-close
- scripts
---

# postbox_close_out.py

**Purpose.** Closes the postbox entry that commissioned each task this close completes or re-hands, and moves it below
every open entry. Postboxes are kept only where `roles-dir` is named.

**How it is run.** `python3 postbox_close_out.py`, after `postbox_entry.py`.

**Which tasks and postboxes.**

- Each held task, in the `postbox/open.md` of the role that is closing, the input's `invoking-figure`.
- Each `completed-on-ruling` task, in the postbox of the role its queue heading hands to, from the facts. Where that
  heading hands to `self`, `triage` or the user, the item's `close-out.postbox` names it, or the script asks: `Whose postbox
  holds the entry that commissioned <task-id>? Set postbox on its close-out item.`
- Peer tasks are not closed out.

A role with no postbox is printed, `close-out: <task>: no postbox: <reason>` or `no postbox file <path>`, and passed
over.

**Which entry.** The candidates are the entries whose `Status:` is exactly `open`, whose `Task-id:` is the task's, and
which stood in the file at the close base too, with the same heading, `Date:` and `Task-id:`. So an entry a dispatch
wrote during the close is never one.

- A `close-out.date` always picks its entry. One matching no candidate exits 1.
- Without one, a single candidate is closed.
- Of several, the one whose text names the queue entry's `kickoff:` or a `commission:` path at the close base, each
  with any leading `<repository>/` removed. Where none or more than one names it, the script exits 1 and prints the
  candidates with `Which entry commissioned <task-id>? Set date on its close-out item.`

An open entry with no `Task-id:` that names a held task is reported, never matched.

**Nothing left to close.** Where an open entry carrying the task's id stood in the file at the close base and is gone
now, `postbox_entry.py` replaced it with this close's entry, as it replaces the role's own earlier entry for the task.
Without a `close-out.date`, the script prints `close-out: <task>: nothing left to close in <file>: this close's postbox
entry replaced '<heading>', the entry it would close`, closes nothing for the task and goes on.

**The write.** `**Status:**` becomes `closed`. `**Outcome:** <close-out.outcome>` goes after `**For:**`, or after
`**Task-id:**` where there is no `**For:**`; an outcome already there is kept, and the input's text printed. Then the
entry moves to just after the last open entry. Parsing the file proves every other entry kept its bytes and order. A
run again finds the entry already closed and skips it.

**A continuing task handed to triage or the user.** A held task's entry is closed on completion, or where this close writes a new
postbox entry for the next holder. A continuing task handed to either gets no new entry, so its entry stays open as
the next holder's, and the script prints `close-out: <task>: kept open: …` with the reason. Where the close hands on
more than one piece of work, each held task is judged by the `handoff-to` item handing it on.

**Exit codes.** 0 done, whatever was passed over printed; 1 refused, nothing written: a question above, a date matching
no candidate, a file changed while the script ran, a failed proof (the original bytes restored), or `--clock` outside
a test; 2 cannot run, as one line with no traceback: no close base, or git cannot read it; 3 no session id.
