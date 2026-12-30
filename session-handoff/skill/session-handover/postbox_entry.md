---
type: reference
title: postbox_entry.py
description: Adds the entry for each handoff-to item naming a role at the top of that role's postbox.
tags:
- reference
- session-close
- scripts
---

# postbox_entry.py

**Purpose.** Adds an entry to the postbox of each role a `handoff-to` item names. An item naming `triage` or the user
takes none. Postboxes are kept only where `roles-dir` is named.

**How it is run.** `python3 postbox_entry.py`, after `kickoff_stamp.py`.

**Several items.** `handoff_items.py` reads each item, and each gives its own entry: its own task, role, environment,
kickoff pointer, `postbox-heading` and `postbox-body`. Entries for one postbox go in at its top in item order, in one
save.

**Inputs.** `close-input.yaml`: `invoking-figure` (the role that is closing), `handoff-to`, `held-task-ids`,
`follow-on-task-id`, `postbox-heading` and `postbox-body`. `close-facts.yaml`: `session-date` and `close-started-at`.
The clock. The postbox file, read twice.

**Output.** In the role's `<roles-dir>/<group>/<role>/postbox/open.md` (the closing role's, for `self`), immediately
before the first entry, or at the end of a file holding none:

```
## From <Closing role> (<context>) — <brief>

**Status:** open
**Date:** <clock>
**Task-id:** <task-id>
**For:** <role>[ (<environment>)]

Kickoff: `<kickoff path>`

<postbox-body>

---
```

`<context>` and `<brief>` come from `postbox-heading`. The `Kickoff:` line appears only where the item has `kickoff:
true`. The proof is the parse: the new entry, then every entry before it, byte for byte. An entry is a `## ` heading
with a `**Status:**` line before the next `## ` heading.

**A run again.** An open entry anywhere in the file whose heading, `Task-id` and `For` equal this run's, dated no
earlier than `close-started-at`, is this close's own. It is skipped.

**An entry written before the close.** An open entry from the same role, for the same task and the same `For` role,
dated before `close-started-at`, is one the parent wrote ahead of the close. This close's entry replaces it, so the
close ends with one. It is replaced only where git holds it: the file as its repository's `HEAD` commit holds it
contains the entry's text. So nothing is lost, and the script prints the commit that keeps it. Where it is not
committed, the script refuses and writes nothing: commit it so the close's entry may replace it, or take it out. An
entry from another role, or for another task, stays.

**The input's rules, checked early.** `check_input` runs, for each item but one naming `triage` or the user, the
rules that read the input alone: the role, `postbox-heading`, `postbox-body` and the task. It lists every fault of every item
together. `close_input_check.py` calls it at the input check, and the run calls the same functions. Whether the postbox
file exists is left to the run.

**Exit codes.**

- 0: written; nothing to write; or this close's entry already there.
- 1: refused, nothing written: a `handoff-to` list `handoff_items.py` refuses; no postbox file for the role, since a
  new one is not this script's to create; no heading or body; an earlier entry not committed; a file changed while the
  script ran, or a failed proof, the original bytes restored; or `--clock` outside a test.
- 2: cannot run, as one line with no traceback.
- 3: no session id.
