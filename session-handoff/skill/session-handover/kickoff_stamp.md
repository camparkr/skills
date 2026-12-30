---
type: reference
title: kickoff_stamp.py
description: 'Writes the kickoff for each handoff-to item with kickoff: true, every part from the parent''s input or the facts, checked before and after it is written.'
tags:
- reference
- session-close
- scripts
---

# kickoff_stamp.py

**Purpose.** Writes the kickoff file for each `handoff-to` item with `kickoff: true`. No model runs here: every part
that has to be composed arrives in the parent's input.

**How it is run.** `python3 kickoff_stamp.py`, first of the four postbox and kickoff scripts in Finish. `--clock` pins
the time for tests only (`CLOSE_TOOLS_TEST=1`).

**Several items.** `handoff_items.py` reads each item. Its kickoff is for its own task, under its own role and
`kickoff-home`, from its own `kickoff-parts`, `read-order`, `kickoff-task-line` and `kickoff-goal`. Its `Branch:` line
is its own task's branch (a follow-on's, its source's), as `close_common.checked_branch` rewrites it from this close's
checkout facts, the same as the queue's `branch:`. Every kickoff is composed and linted before any is written. A
refusal names the item and leaves none of this run's kickoffs on disk.

**Inputs.**

- `close-facts.yaml`: `session-date`, the primary held task's `branch` and each task's `next-uncertainty-id`
  (`succession.next-uncertainty-id` for a successor).
- `close-input.yaml`: `invoking-figure` (the role that is closing), `handoff-to`, `held-task-ids`,
  `follow-on-task-id`, `read-order`, `task-line`, `flagged-uncertainties`, `kickoff-parts` and `kickoff-goal`, the
  kickoff's goal, refused where absent. `kickoff-task-line`, where given, takes the place of `task-line`. It is read
  through `close_common.merged`, so `description`, `task-title` and `ground-truth` in `kickoff-parts` may be filled
  from `kickoff-goal`, `kickoff-task-line` and `read-order`, and `task-line` and `invoking-figure` read from the
  records.
- The clock.

**Output.** One file for each item, at the path `handoff_items.kickoff_path()` gives, so the queue's pointer and the
file agree:

| Where the task belongs | The kickoff's folder |
|---|---|
| this repository, `roles-dir` named | `<roles-dir>/<group>/<role>/kickoff/` |
| this repository, no `roles-dir` | the folder `kickoffs-dir` names |
| a project | `<kickoff-home>/<project-records-dir>/kickoffs/`, under the workspace root |

The file is `<session-date>-<task-id>-for-<role>.md`. Its body holds, in order:

1. the holder line, with the triage track
2. `Branch:`
3. `Read in order:`
4. the task in one line
5. the goal
6. Technical Ground Truth, for the roles `ground-truth-roles` names, or for every role where it names none; `- None`
   where empty
7. Flagged Uncertainties, numbered on from the facts' next id, or from U1 where the task has no envelope; `None` where
   empty
8. the stopping conditions
9. the output shape
10. the two lists of tools and skills, required and excluded

A blank line follows each label, and a list keeps one item to a line.

**Checks before the write.**

- Each stopping line reads `Stop and ask <user> when ….`, `<user>` being the setting `user`, and holds none of `do
  not`, `don't`, `watch out`, `be careful` and `would be a mistake`.
- The goal is prose.
- Each uncertainty line reads `- <task-id>-U<n> — <claim>`, the task one of the close's own.
- The input's tags hold neither `kickoff` nor the role, which the script adds itself.

**Check after the write.** Where `okf-validate` is named, `okf_validate.py` runs on the file, and a file it refuses is
removed.

**A run again.** A file already at the path that differs only in its `timestamp` is left as it is.

**A kickoff written before the close.** Another kickoff may already be at the path, such as one the parent wrote, with
the user's approval, before the close. The close's own replaces it only where git holds it as it stands: the
repository's `HEAD` commit has the file byte for byte. So the earlier version is never lost, and the script prints the
commit that keeps it. Where the file is untracked, or changed since its commit, the script refuses and leaves it:
commit it so the close may replace it, or take it out. Where a later refusal undoes the run, a replaced file is put
back as it was. The close ends with one kickoff, the script's.

**A second repository.** The `Branch:` line is the held task's `branch:` in the queue, with the parts the item's own
`branch` names for repositories the queue's value leaves out. So a task worked in two repositories names both, and so
does the session-start prompt, which reads its branch from this line.

**The input's rules, checked early.** `check_input` runs every rule that reads the input alone, for each item with
`kickoff: true`: the role and task, `kickoff-parts`, the tags, `read-order`, the task line, the goal and the stopping
lines. It lists every fault of every item together. The tags and the stopping lines wait where the role or
`kickoff-parts` do not read. `close_input_check.py` calls it at the input check, and the run calls the same functions.
The pointer, the file and the uncertainty lines need the facts or the disk, and stay with the run.

**Exit codes.**

- 0: written; nothing asked for; or already there.
- 1: refused, nothing left on disk: a `handoff-to` list `handoff_items.py` refuses; `triage` with `kickoff: true`; a
  part missing, empty or of the wrong shape; a failed check; a `kickoff-home` that is not the top of a repository;
  another kickoff at the path that git does not hold; or `--clock` outside a test.
- 2: cannot run: no git repository, no `close-facts.yaml` or `close-input.yaml`, or an unexpected error, as one line
  with no traceback.
- 3: no session id.

**Run time.** Each run writes one row to `run-times.jsonl` through `run_record.py`, `wrote` naming each kickoff
written.
