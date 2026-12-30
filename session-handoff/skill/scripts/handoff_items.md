---
type: reference
title: handoff_items.py
description: "Reads the input's handoff-to list, each item to the task it hands on, so a close can hand on more than one piece of work, each to its own next session; imported, never run."
tags:
- reference
- session-close
- scripts
---

# handoff_items.py

**Purpose.** A session sometimes hands on more than one piece of work. This module reads the input's `handoff-to` list
one way for every script. A module, not a script: it has no `main`, records no run time and does nothing at import.

## One item

An item with no `task-id` hands on the follow-on where it differs from the primary held task, else the primary, else
no task (a close to triage holding none). Every held task is handed to it.

## Several items

Where the list holds more than one item, or any item names `task-id`:

- every item names its own `task-id`, each task once;
- each is a held task or the follow-on. A task with no queue entry is opened first, on the user's word, so the session
  holds it ([queue-rules.md](../session-handover/queue-rules.md));
- every held task and the follow-on is named. The exception is a succession's source whose disposition is `completed`
  or `superseded`, which hands to nobody and may not be named;
- each item carries its own composed parts: `kickoff-parts`, `read-order`, `kickoff-task-line` and `kickoff-goal` where
  it writes a kickoff, and `postbox-heading` and `postbox-body` where it names a role that has a postbox. A single item
  keeps these at the top of the input.

A role has a postbox where `roles-dir` is named. `triage` and the user have none.

## An item's keys

An item takes `task-id`, `figure`, `environment`, `kickoff`, `kickoff-home`, `branch` and the composed parts above, and
no other. `geography`, an older key, is refused, naming `environment`.

- **`figure`** is one word, the role the work goes to. `user`, and the settings' name in any case, mean the person who
  decides: the records give their name as one word, or `user` where the settings give none. The input's key stays
  `figure`, and elsewhere these documents say role.
- **`kickoff`** is `true` or `false`.
- **`kickoff-home`** is optional and one word: this repository or the project repository where the kickoff goes.
- **`branch`** is optional: the repositories the item's task works in that its queue entry's `branch:` does not name,
  as `<branch> on <repo>` parts joined by `; `, such as `main on example/notes`. Each part must read so, or the item is
  refused, naming it. `close_common.checked_branch` adds them to the kickoff's `Branch:` line and the queue's
  `branch:`; a repository the queue already names keeps the queue's part.
- **`environment`** is optional: the machine the next act should run on, which
  `close_common.declared_environment` must accept, or the item is refused. The who-part is `<role> (<environment>)`,
  or `<role>` alone. Where `environment-dir` is named, a group's name
  or an undeclared spelling is no machine.

`resolve` and `check` test every item and raise one refusal listing every fault, each naming its item; the rules for
several items wait until every item reads.

## The kickoff pointer

A close writes null for an item with `kickoff: false` and for `triage`. Otherwise the pointer is
`<date>-<task-id>-for-<role>.md` in the role's kickoff folder, or `kickoffs-dir` where no role has a folder; for
`self`, the invoking role's. For a project `kickoff-home` it is in that repository's own records,
`<kickoff-home>/<project-records-dir>/kickoffs/`. The named `kickoff-home` must be the top of a repository under the
workspace root. Where the entry points to a project and no `kickoff-home` is given, the script exits 1 asking:
`Where does the kickoff for <task> go? Set kickoff-home on its handoff-to item: <repository>, or the project
repository.`

## What it gives

| Function | What it gives |
|---|---|
| `resolve(data)` | every item, each with its task, role, environment, who-part, kickoff flag, `kickoff-home` and `branch` |
| `for_task(items, task)` | the item handing a task on |
| `check(data)` | the rules above, for `close_facts.py`'s input checks and so for `close_input_check.py` |
| `Item.view(data)` | the input as that item sees it: in a several-item close the item's own parts replace the top-level ones, so a part the item lacks is absent and the script that needs it refuses, naming the item |
| `named_branches`, `repository_names`, `without_notes` | the `<branch> on <repo>` parts a `branch:` value names |
| `kickoff_pointer`, `kickoff_path`, `pointer_file`, `handoff_who` | the pointer a close writes and the file it names |
| `kickoff_home_of(data, task)` | the `kickoff-home` of the item handing `task` on |

## Who reads it

| Script | What it does with the list |
|---|---|
| `queue_upsert.py` | writes each task's entry to its own item, with its own kickoff pointer |
| `kickoff_stamp.py` | one kickoff for each item with `kickoff: true` |
| `postbox_entry.py` | one entry for each item naming a role with a postbox |
| `session_start_prompt.py` | one prompt for each item |
| `stamp_memory_brief.py` | the brief carries the item handing on the kickoff's task, since the stamper takes one |
| `session_log_entry.py` | every item in the Handoff line |
| `postbox_close_out.py` | each held task's commissioning entry, by its own item |

`verify_claims.py`, `records_common.py`, `close_common.py`, `close_facts.py`, `close_input_check.py`,
`close_derive.py`, `input_lookups.py` and `push_branch.py` import it too.
