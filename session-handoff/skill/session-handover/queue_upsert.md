---
type: reference
title: queue_upsert.py
description: 'Writes a close''s queue changes in one save: each held task''s re-hand or completion, a successor''s entry, completions on the user''s word and peer postscripts, with every Contents line moved in the same save.'
tags:
- reference
- session-close
- scripts
---

# queue_upsert.py

**Purpose.** Writes this close's queue changes, every entry and every Contents line, in one file save.

**How it is run.** `python3 queue_upsert.py [--clock <ISO 8601>]`, after `close_facts.py`. `--clock` pins the stamp for
a replay and is refused unless `CLOSE_TOOLS_TEST=1`.

**Inputs, and nothing else.**

- `close-facts.yaml`: `session-id`, `held`, `custody`, `succession`, `completed-on-ruling` and `session-date`. A
  missing or misshapen file exits 2.
- `close-input.yaml`: `invoking-figure` (the role that is closing), `handoff-to` (read by `handoff_items.py`, each item
  with its optional `kickoff-home`), `close-status`, `follow-on-task-id`, `source-task-disposition`,
  `completed-on-ruling` (which must equal the facts'), `queue-notes` and `peer-task-ids`. A successor's summary is
  `kickoff-task-line`, or `task-line` where that is absent. A missing file exits 2. `close-derived.yaml` is laid over
  the input (`close_common.merged`), so a field the input omits and `close_derive.py` read is used. A
  `close-derived.yaml` read from another version of the input exits 2.
- The clock, read once for the run.
- The queue, read fresh from disk. At a first close, where there is none, the script creates it and prints
  `queue: created session-handoff/queue.md`, or the path `queue` names.

The session id that names the close's folder comes from the harness, as in every close script. The holder check
compares the queue's holder with the facts' `session-id`, so its two sides come from different files.

**Two input checks, shared with `close_input_check.py`.** `check_status` refuses a `close-status` that is not `active`,
`completed` or `blocked`, absent included. `read_notes` refuses a `queue-notes` that is not a mapping of task id to one
line. The input check calls both, so either fault is listed there, not found here at Finish.

## What it writes

**Which entries.** The held tasks in `held-task-ids` order; then the `follow-on-task-id` entry where it differs from
the primary held task; then the `completed-on-ruling` tasks in input order; then a peer postscript on each
`peer-task-ids` entry. No other entry changes by a byte.

**By case.** `<id>` is the facts' session id and `<clock>` the run's clock. `<who>` is the item's handoff: `<role>
(<environment>)` where the item names a machine, and `<role>` alone where it names none. `<closing role>` is the
input's `invoking-figure`. A heading the table leaves unchanged keeps its machine as written.

| Case | Postscript appended | Heading | Kickoff | Contents line |
|---|---|---|---|---|
| held, `active` or `blocked` | `re-handed to <role> (<id>) @ <clock>` | struck, handoff `<who>`, tail kept | set | first in Awaiting pickup |
| held, `completed` | `completed by <closing role> (<id>) — awaiting survey @ <clock>` | struck, handoff `<who>`, tail kept | set | first in Awaiting survey |
| `completed-on-ruling` | `completed by <closing role> (<id>) — awaiting survey @ <clock> — <user>'s ruling: '<ruling>'` | struck, handoff unchanged | unchanged | first in Awaiting survey |
| peer | `peer-closed by <closing role> (<id>) @ <clock>` | unchanged | unchanged | not moved |

`self` stays `self` and `triage` stays `triage` in the heading, the Contents line and the postscript. A held task's
postscript gains ` — <note>` from `queue-notes`. Where the facts read an entry as on hold, the script prints
`on hold: <task-id>` and writes as usual; it adds, removes and edits no suffix.

**Several handoff targets.** Each `handoff-to` item names the task it hands on, and each task's entry is written to its
own item: the heading, the re-hand or `handed to` target, and the kickoff pointer from that item's role, `kickoff` and
`kickoff-home`. A single item with no `task-id` hands every held task on to its one target. An item naming a task that
is neither held nor the follow-on, two items naming one task, or a held task no item names, is refused.

**The Contents line.** `- <task-id> — <who> — <clock>`, then the tail the old line carried (a bracketed suffix such as
`[on hold — after the import]`), byte for byte. The line leaves its old category and goes first in its new one; several
lines moved into one category sit at its top in the order above. No category is sorted, and every other line keeps its
bytes and order. A line is found by its `- <task-id> — ` prefix, which must appear once. A category emptied keeps its
heading and one blank line; an empty category given a line gets the item and a blank line after it.

**The keys.** Only the queue's own keys are written; a write of any other exits 1. Another key already in a written
entry is kept and printed as `unlisted key kept: <task-id>: <key>`.

## The branch

Each task that takes a new kickoff pointer has its `branch:` rewritten from this close's checkout facts by
`close_common.checked_branch`: each `<branch> on <repository>` the entry names, in order, joined by `; `, with
` (worktree <path>)` where one working tree under the workspace root is on that branch and is not the repository's main
clone. Any other words, an earlier session's, go. A value naming no `<branch> on <repository>`, or with a `;` part that
does not read so, stays. A new successor's `branch:` is its source's, rewritten the same way. The item's own `branch`
adds each repository it names that the entry does not, so a task worked in more than one repository has them all.

**A project kickoff's checkout.** Before anything is written, where an item has `kickoff: true` and a project
`kickoff-home`, the checkout that home names is compared with the claimed records of the held and follow-on tasks. A
record in the same repository but another working tree is refused, naming both. `kickoff-home` names the checkout on the
task's own branch, the worktree where there is one.

**A project checkout's branch.** Before anything is written, each project checkout the close will write is compared
with the branch that task's queue entry names for its repository. In `branch:`, parts are separated by `;` or `and`,
and `X on A and B` reads as X on both; a repository is named by its main clone's folder or its path from the workspace
root. A different branch or a detached HEAD is refused, naming both. Where the entry names no branch for the
repository, the script prints `branch: <task>: the queue entry names no branch for <repository>; …; going on`. The
repository holding the queue is not checked.

Where memory files are named, both checks wait for the input to carry `reviewer-manifest`: until the dispatches return,
no record is claimed.

## The kickoff field

`handoff_items.py` gives the pointer: null for `triage`, and for an item with `kickoff: false`, since no file will
exist; otherwise the kickoff's path, as [kickoff_stamp.md](kickoff_stamp.md) sets it out. The memory brief, the queue
and the kickoff take it from the same functions, so they name one file. An item's `kickoff` must be true or false.

Only a task a kickoff is written for takes a new pointer: each item's task, which for a single item is the follow-on
where it differs from the primary held task, and otherwise the primary. Every other held task's `kickoff:` stays.

**When the script asks.** A kickoff may belong to a project: the entry's `kickoff:` points into a project's kickoffs
folder, or its `branch:` names another repository. Where the item then carries no `kickoff-home`, the script writes
nothing, exits 1 and asks: `Where does the kickoff for <task-id> go? Set kickoff-home on its handoff-to item:
<repository>, or the project repository.` Naming this repository writes the kickoff here. Naming a project, such as
`projects/shop`, writes it there, where that path is the top of a repository under the workspace root; any other folder
exits 1, naming it. With neither field naming a project and no `kickoff-home`, the kickoff is written here.

## A succession

A successor with no entry is created first in the body: a plain heading, `task-id`, `branch` (the primary's),
`kickoff`, `predecessor-task-id`, `opened`, `summary`, the postscript `opened by <closing role> (<id>) @ <clock>` and
`promoted_to_corpus: null`; its Contents line goes first in Awaiting pickup.

**Onto an existing successor.** Where the entry already exists, perhaps on hold, and no session holds it:

1. its heading takes the item's role and environment and keeps its tail
2. `predecessor-task-id` and `kickoff` are set
3. where an `on hold by` or `held by` postscript stands unlifted, `hold lifted by <closing role> (<id>) @ <clock>` is
   appended
4. `handed to <role> (<id>) @ <clock>` is appended, with any `queue-notes` line after ` — `
5. its Contents line moves first into Awaiting pickup, and a tail beginning `[on hold` is the hold and goes.

Refused, nothing written: a successor another session holds; one that reads Awaiting survey or retired, naming its
state, since only an open, awaiting-pickup or on-hold successor takes a succession; and one this session holds and has
not listed in `held-task-ids`.

**The source** takes the postscript its `source-task-disposition` names, with ` — source-task-disposition: <value>`
after the stamp. Its heading and kickoff stay as they are.

| Disposition | What the source takes |
|---|---|
| `completed` | the completion |
| `superseded` | `superseded by <closing role> (<id>) @ <clock>`, with `; folded into <follow-on-task-id>`; its Contents line is removed |
| `remains-active`, `blocked` | the re-hand |

Before the save the fields and the queue text are checked, by `succession.py` where `legacy-tools` is named and by the
skill's own check where it is not. Any finding exits 1.

## Who holds a task

**A held task.** Custody is read as `close_facts.py` reads it at Prepare, so one rule says who holds a task. The
holder's session id is the **last** parenthesised group before ` @ `: on `picked up by builder (laptop) (<id>)` the
holder is `<id>`, never `laptop`. Where the holder is not this session, a run again after this close's own re-hand or
completion is let through. Otherwise the script exits 1 with `Cannot amend entry <task-id>: entry held by <holder>,
this session is <id>` and writes nothing.

**A task completed on a ruling.** The entry exists, no session holds it, and it is Open or Awaiting pickup, or this
session's own completion is already its latest custody postscript.

**A peer that also holds tasks** writes its peer postscript on each peer task and its custody postscripts on each held
task, each on its own entry. A task both in `peer-task-ids` and held by this session exits 1.

## Run again

A custody postscript is already present only when the entry's latest custody postscript has the same verb, the same
session id in its last group and the same target (the role after the verb), and is stamped at or after the facts'
`close-started-at`. One written earlier, even by the same session, is a distinct act and never stops the write. A peer
postscript is already present when the entry holds one with this session's id; `peer close recorded by` counts as the
same verb.

Where it is present, the script prints
`<task-id>: Postscript already present (idempotent re-entry); skipped duplicate append.` and changes nothing in that
entry or its Contents line. It exits 1 if the Contents line is not in the category that postscript implies. A successor
this close opened or handed on is skipped before any holder check, so running a succession close again exits 0 and
changes no byte.

## The save

The bytes are read once, every change is built against them, and they are read again just before the write: a
difference exits 1 and writes nothing. After the write the file is parsed. It must hold the same entries, plus a
created successor, each untouched entry byte-identical, every untouched Contents line identical and in order, and each
written entry reading as its case promises. Otherwise the original bytes are restored and the script exits 1. The queue
is read and written as UTF-8 bytes, its line endings kept as found.

**Exit codes.** 0 written, or every change already present; 1 refused, nothing written; 2 cannot run, as one line with
no traceback: no git repository, no facts or input file, or a facts file it cannot read; 3 no session id. Every run
writes its run-time row through `run_record.py`, `wrote` naming the queue where it was saved.
