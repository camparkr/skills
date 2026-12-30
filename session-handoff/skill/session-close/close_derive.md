---
type: reference
title: close_derive.py
description: "Reads from the system the close-input fields a script can read, and writes each with its source, or why it could not be read, to close-derived.yaml, which every reader lays over the input."
tags:
- reference
- session-close
- scripts
---

# close_derive.py

**Purpose.** A field the parent types can be wrong or missing, and then a later script stops on it. So whatever a
script can read, this one reads. Where the system does not answer, the field stays the input's, and the script says why
it could not read it. It never guesses.

**How it is run.** `python3 close_derive.py [--clock <ISO 8601>]`. `close_prepare.py` runs it after the close's start
stamp and before `close_facts.py`. `close_finish.py` runs it again first, because `commit-message` can be read only
once the `reviewer-manifest` is in the input, where memory files are named. `close_input_check.py` runs the same
derivation in memory at the input check, before anything is stamped, and prints what it read.

## What it reads

It reads the queue; git, in every working tree the close looks in; the pipeline register through the records tool;
`close-stamps.yaml` and `close-facts.yaml` where this close has written them; and `close-input.yaml`, to know which
fields the parent gave. A field the input gives is used as given.

| Field | Read from |
|---|---|
| `held-task-ids` | The queue: each entry whose latest custody postscript shows this session holding it, or this session's own completion or re-hand stamped since the close began (a re-run). Once this close's `close-facts.yaml` exists, its `held`, which `close_facts.py` checked against the queue. Two or more held tasks stay the input's: which is primary is judgement. |
| `kickoff-home`, per `handoff-to` item | The item's task's queue entry `branch:`. A branch on this repository alone gives this repository's name. One project repository gives the one working tree under the workspace root checked out on that branch, as a path from the workspace root. Several project repositories, or no such tree, or several, stay the input's. |
| `stage-output`, `artifact`, `phase-artifacts` | The primary held task's commits on its own branch, from this session's latest `picked up by` or `opened and held by` to the close's start (or now, before the close starts), less every commit another branch holds, local or remote. These stay the input's where another queue entry names the same branch, where the entry names several project repositories or where no such commit exists. `phase-artifacts` maps the envelope phase the register gives the invoking role, or the input's `envelope-phase`, to the artefact. |
| `invoking-figure` | The queue: the role named in this session's latest `picked up by` or `opened and held by` postscript on the primary held task. No queued task, or no such postscript, stays the input's. |
| `task-line` | The kickoff this session picked up, named by the primary held task's queue `kickoff:` field: the line after `Task in one line:`. Once this close's `close-facts.yaml` exists, the kickoff its held task recorded, so a re-run after `queue_upsert.py` names the next kickoff still reads this one. No kickoff, or none carried, stays the input's. |
| `commit-message` | A template filled from the held tasks, the `handoff-to` items and the reviewer dispatch's claimed paths. Its attribution is the `Co-Authored-By` lines of the commits above. Where no such commit carries an attribution it stays the input's, and the first run says so: `give commit-message in the input`. Otherwise it is read once `reviewer-manifest` is in the input, or at once where no memory files are named. |

A branch cut after the pickup carries other sessions' work, which is why commits another branch holds are left out.

## The next step, said once

The parent writes the next step as `kickoff-goal` and `kickoff-task-line`: at the top of the input, or on each
`handoff-to` item where the close hands on more than one piece of work. The script fills the other places from them,
where the input does not give them, and records each fill with its source under `filled`:

| Place | Filled from |
|---|---|
| `kickoff-parts.description` | `kickoff-goal`'s first sentence |
| `kickoff-parts.task-title` | `kickoff-task-line` |
| `kickoff-parts.ground-truth` | `read-order` |
| `postbox-heading.brief` | `kickoff-task-line` |
| `postbox-body` | `kickoff-goal` |
| `queue-notes`, per held task | `kickoff-task-line` |
| `close-out`, each item's `outcome` | `kickoff-task-line` |

A value the input gives still wins. `kickoff-parts` and `postbox-heading` are filled only where the input gives the
mapping, since their other keys are judgement. A `close-out` outcome is filled only for a held task's item.

## The queue's branch

`close_common.checked_branch(value, given)` rewrites a queue `branch:` value from the same checkout facts as
`kickoff-home`: each `<branch> on <repo>` it names, with the one worktree on that branch where it is not the main
clone, and no other words. A value with a part that does not read `<branch> on <repo>`, such as
`a new branch on example/notes`, stays as it is. `queue_upsert.py` writes it to each task taking a new kickoff
pointer, and `kickoff_stamp.py` puts it in the `Branch:` line.

`given` is the `handoff-to` item's `branch`. Each `<branch> on <repo>` part it names for a repository the value does
not is added after the value's parts, checked out the same way; a repository the value already names keeps the value's
part. Where the value cannot be rewritten, it stands as it is and the added parts follow. So a task working in more
than one repository keeps them all.

## What it reports and never writes

- `stage` and `envelope-phase`: `records_common.py` reads them from the register. The input needs them only where the
  register gives the role no row. Where no task records are kept, there is no stage.
- `totals`: `task_totals.py` reduces the counts from the envelope. The input gives only `outcome`, `shipping-status` and
  `outcome-notes`, which are judgement.

`injection-context` is neither read nor reported: no harness records what it put into the session's context, and the
records say `unrecorded (no harness records it)`.

## The file and its readers

`close-derived.yaml` in the close's scratch folder holds `read` (each value with its source), `unread` (each reason),
`kickoff-homes` (one record per item), `filled` (each fill with its place and source), `reported`, `input-given` and the
input's sha256. `close_common.merged(folder, data)` lays it over the input for every reader. A field the input gives
wins, so the input stays the override. A file read from another version of the input is refused, exit 2, so a
corrected input is never read through stale values.

## Exit codes

| Exit | Meaning |
|---|---|
| 0 | written |
| 1 | refused: the file not parsing back, `--clock` without `CLOSE_TOOLS_TEST=1` or an argument refused |
| 2 | cannot run: no input, an input that is not a YAML mapping, a stale file for a reader or an unexpected error |
| 3 | no session id |

Its run-time row's `wrote` is empty: the file is scratch.
