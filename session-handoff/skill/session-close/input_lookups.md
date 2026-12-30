---
type: reference
title: input_lookups.py
description: "Prints what a parent looks up by hand before it writes the close's input: the names of the kinds of work, the task's open uncertainty ids and the role's last recorded stage."
tags:
- reference
- session-close
- scripts
---

# input_lookups.py

**Purpose.** Prints what a parent looks up by hand before it writes the close's input, so that it does not find these by
reading files. It reads and prints. It writes nothing and needs no close in progress.

**How it is run.** Before the input is written:
`python3 input_lookups.py --task <task-id> --figure <role>`, with `--branch <value>` where the task's queue entry names a
project repository, so its records are that project's. `--figure` takes the invoking role.

**What it prints,** one line each, with the file it read or why it could not read it:

- `work-kind`: the values the input's `work-kind` may take, as `close_facts.check_work_kind` reads them.
- `open uncertainties`: each `u_id` in the task's envelope with no disposition, for the input's
  `uncertainty-dispositions`.
- `last stage`: the `lifecycle_stage` of the role's newest entry in the task's lifecycle, with its session.

The envelope phase is not printed: no record holds it apart from the input that named it. A line for a tool the settings
do not name is left out and said; where no task records are kept, only `work-kind` is printed.

**Where the records are read from.** With no `--branch`, or a branch naming this repository alone, its own store. With a
branch naming one project repository, the checkout `close_derive.py` finds for `kickoff-home`
([close_derive.md](close_derive.md), What it reads): the one working tree on that branch, a worktree or the main clone.
Where it leaves it unread, as with no tree or several on the branch, the main clone is read, and the envelope and
lifecycle lines end `; kickoff-home unread: <why>; read from the main clone`.

A `--branch` value naming no repository, a bare branch such as `notes-update`, is refused, with the form to give: each
branch as `<branch> on <repo>`. A bare branch would read this repository's store, where a project task's records are not.

**Exit codes.** 0 printed; 1 an argument refused; 2 cannot run. Each run records its run time, filed to the close where
a session id can be read.
