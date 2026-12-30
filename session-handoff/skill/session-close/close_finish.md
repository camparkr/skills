---
type: reference
title: close_finish.py
description: "Runs the half of a scripted close after the reviewer dispatch, from the records scripts to the session-start prompt, then commits the close's last run times, unpushed."
tags:
- reference
- session-close
- scripts
---

# close_finish.py

**Purpose.** Runs its half of the close's order, then makes the run-time commit.

**How it is run.** `python3 close_finish.py [--clock <ISO 8601>]`. `--clock` is for tests and needs
`CLOSE_TOOLS_TEST=1`; it is passed to every step.

**Before any step but `close_derive.py`** it refuses where `close-input.yaml` is missing, or lacks `reviewer-manifest`
(where memory files are named), or lacks `commit-message` and `close_derive.py` could not read it, naming the field.
The input is read with `close-derived.yaml` laid over it. The shapes are checked by the scripts that read them.

## The steps

A constant in the script, each run with `python3` as its own process, its exit code read from that process. A step
whose tool the settings do not name is skipped ([close_common.md](../scripts/close_common.md), What a close skips).

| Step |
|---|
| `close_derive.py`, before the input is read, since `commit-message` can be read only once `reviewer-manifest` is in it |
| `task_records_create.py`, then `records_write.py`, which runs the records parts in one process on one copy of each record: `envelope_migrate.py`, `invocation_records.py`, `envelope_uncertainties.py`, `envelope_calls.py`, `lifecycle_survey.py`, `task_totals.py` and `envelope_sensitive.py`; a refusal stops the close before the queue is written, and nothing of the records is written |
| `queue_upsert.py` |
| `close_stamp.py kickoff-authoring started` |
| `kickoff_stamp.py`, `postbox_entry.py`, `postbox_close_out.py`, `postbox_archive.py` |
| `close_stamp.py kickoff-authoring finished` |
| `verify_claims.py`, `remove_briefs.py` |
| `commit_paths.py`, the close commit |
| `close_stamp.py close finished` |
| `cost_block.py` |
| `session_log_entry.py` |
| `ledger_prune.py`, whose witness line rides the next commit |
| `catalogue.py`, then `link_check.py`, neither of which ever stops the close; the catalogue's two files ride the next commit |
| `backfill_sha.py`, the second commit and the close's last pushed one, with the session's subagent ledger |
| `queue_clear.py`, after a survey that closes a task |
| `commit_session_records.py`, this session's own failure rows and close report |
| `merge_origin.py --before-push`, where the push is authorised; nothing is run again after it. A conflict stops Finish here, nothing pushed: the parent resolves it, pushes by hand from [push_branch.md](push_branch.md) and does not run Finish again |
| `push_branch.py` |
| `session_start_prompt.py`, whether or not the push ran, since the next session needs its prompt either way; its refusals print and exit 0 |
| the run-time commit, not pushed |

The two commit guards, on the constitution and on hollow passes, sit in `verify_claims.py`
([verify_claims.md](verify_claims.md)), before the close commit: either refusal stops the run, so nothing is committed.

`close-completed-at` is the `close-finished` stamp. It falls after the close commit and before the cost reading, the
session-log entry, the backfill commit and the push, so the bounded readings, the session log and the session's
subagent ledger ride the backfill commit and no third pushed commit is needed.

The two `kickoff-authoring` stamps are taken only where a `handoff-to` item has `kickoff: true`. Otherwise each prints
`close_finish: kickoff-authoring <event> not stamped: the phase does not run at this close`, and
`session_log_entry.py` writes `kickoff-authoring: not applicable`.

## An amended reflection

After `close_derive.py`, and before any other step, two checks run:

1. The reflection must be the text `reflection-at-close finished` was taken on
   (`close_prepare.check_reflection_finished`). A reflection changed or first added since is refused until it has been
   reviewed, confirmed and finished again
   ([session-reflection-amendment.md](../session-reflection/session-reflection-amendment.md)), or put back as it was
   confirmed.
2. The digest of what `memory_write.py` would write from now is compared with the one it recorded in
   `memory-written.yaml`. Where they differ, Finish says so, runs `memory_write.py`, which takes back what it wrote and
   writes the entries as they are now, then runs `close_derive.py`, and reads the input again. Where there is no
   `memory-written.yaml`, the reviewer wrote the memory, and an input that has since gained `reflection-entries` is
   refused: the change goes in `reflection`, and the reviewer is dispatched again.

Once `close-finished` is stamped, the close commit is made and neither check stops the run. Where either finds a
change, Finish prints one line: no committed file holds the change, and an amendment goes in the close report, marked
as made after the review. It writes no memory and runs its remaining steps, of which `commit_session_records.py`
commits the report.

## A stop, and running again

The first non-zero exit stops the run, which prints `stopped at <script>: exit <code>` on standard error and exits with
that code. A `close_stamp.py` step whose key is already stamped prints
`<phase> <event> already stamped at <clock>; not stamped again` and the run goes on; every other step's re-entry is its
own. So a run stopped at a step that asks the parent something (a `close-out.date`, a question or a records script's
refusal) is run again whole once the parent has answered. The records scripts find the entries they already wrote and
add none twice.

## The run-time commit

After `push_branch.py`, this script appends its own row to `run-times.jsonl` with its elapsed time so far and
`complete: false`; writes every row of the file into the closing entry (`commit_paths.write_run_times`); and commits
that lifecycle alone, by path. The title is `Record the close's last run times in the <primary task-id> lifecycle`; the
body is `Adds the run-time rows written after the close's pushed commits: backfill_sha.py's, push_branch.py's and this
run's own, the last marked complete: false because it is written before this commit. It changes the run-times block
only.`, then a blank line and the `Co-Authored-By:` lines of `commit-message.body`. It is not pushed: the next push
carries it, the parent's at the report or the next close's. Its own complete row, written as the script ends, stays in
the scratch file. Where no row differs, nothing is committed.

At a close holding no task, or one whose held tasks have no records, the rows go into the session-log entry's
handoff-cost block instead and the session log alone is committed, titled
`Record the close's last run times in session <id's first 8>'s session-log entry`, with the same body.

## The sweep

After a run that exits 0, and after its own run-time row, it deletes the close's scratch folder `close-<session-id>/`
and prints `close_finish: swept <folder>`. Everything there is in use until then: the input, facts and stamps for a
rerun, and the run-time rows for the run-time commit. A run that stops keeps the folder, so the close can be run again.
After a push by hand the parent deletes it ([push_branch.md](push_branch.md)); until then a later close of the same
session is refused. A folder that cannot be deleted is named, and the exit code stands. For tests,
`CLOSE_TEST_KEEP_SCRATCH=1` keeps the folder, honoured only under `CLOSE_TOOLS_TEST=1`, so a real close always sweeps.

## Exit codes

| Exit | Meaning |
|---|---|
| 0 | every step exited 0, and the run-time commit is made or not needed |
| 1 | refused before any step (an amended reflection not finished again among the reasons) or in the run-time commit |
| 2 | cannot run: a step that could not be started, git failing or any unexpected error, as one line with no traceback |
| 3 | no session id |
| any other | the stopping step's own code |

Its run-time row's `wrote` holds the lifecycle or the session log where the run-time commit wrote it.
