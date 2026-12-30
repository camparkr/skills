---
type: reference
title: close_input_check.py
description: "Checks the close input once, before any close script runs, and lists every problem the owning scripts would refuse, each by its owning script; it holds no copy of a rule, and one rule of its own."
tags:
- reference
- session-close
- scripts
---

# close_input_check.py

**Purpose.** Without it a close stops once for each fault, each found only when the script that needs the field runs.
This script reads the close input once and lists every problem the close scripts would refuse, so a close fails once with
the whole list.

**How it is run.** The parent runs it twice:

- at the input check, once `close-input.yaml` is written and before `close_prepare.py`: `python3 close_input_check.py`;
- once the dispatch manifests are in the input and before `close_finish.py`:
  `python3 close_input_check.py --after-reviewer`. An older name for the option is refused, naming this one.

`--clock` is for tests and needs `CLOSE_TOOLS_TEST=1`. It is a script of its own, not a runner step. Each script keeps
its own refusals, so it needs no new step in either runner and changes nothing in what the runners print or record.

## What it prints before the checks

**The fields a script reads.** Before any check it runs `close_derive.derive` in memory, with the stamps and facts as
they stand (none before `close_prepare.py`), prints each field it read with its source and each it could not read with
the reason, and checks the input with the fields read laid over it. So a field the parent left out because a script reads
it is not reported missing, and one the system cannot answer is reported with why.

**The commits a push carries.** The user's word to push covers the whole branch as it stands, so the parent shows the
count and the list before asking. For this repository and, where the held task's records home is a project's, that
repository too: one line with the branch and how many commits `HEAD` is ahead of `origin/<branch>` after
`git fetch origin <branch>`, then each commit's short id and subject, newest first, under a heading that says the
close's own commits come on top. A detached `HEAD`, a fetch that fails or a fetch that runs past 60 seconds is printed
as unknown, never a fault and never a stop. The parent quotes it.

**The close's plan.** A `plan:` block, one line per decision the close will make, each read by the function the owning
script uses:

- the reviewer's line: whether `close_prepare.py` runs `memory_write.py` alone or stamps the brief and dispatches the
  reviewer, with the entries file it looks for and the config it came from, and `m7-discovered`; where no memory files
  are named, `not dispatched after the review; the session log keeps the confirmed reflection`;
- `custody:` holder or peer for each task in `held-task-ids` and `peer-task-ids`, as the queue's custody gives it, or
  `no task`;
- `handoff <n>:` for each `handoff-to` item, its task, its role, whether a kickoff is written and whether a postbox entry
  is (none for `triage` or the user);
- `records:` whether this close creates the task's first records, and the records home; where no task records are kept,
  `records: session-handoff/session-log.md is the record of <task>`.

A decision that cannot be read without running its script is printed as `decided at run time by <script>`. The plan
refuses nothing, never changes the exit code and is written to no file.

**Skipped checks** are named, where the settings name no tool for them
([close_common.md](../scripts/close_common.md), What a close skips).

**A push word of an earlier day.** Where `push-authorised` holds the user's words and its `said-at` falls on an earlier
day than the run's clock, it prints `push: will be held; <user>'s word was given on <date>. Ask again today.` The input
still passes, since `push_branch.py` and `merge_origin.py` hold the push themselves; the line lets the parent ask before
Finish, not after.

## The checks

**No second copy of a rule.** It calls the owning scripts' check functions and collects each `Refused` they raise, so it
cannot disagree with them. **Every fault in one run:** each check it calls lists every fault it finds, not its first
([close_facts.md](close_facts.md), The input), and this script prints each on its own line. A check of one field names
its one fault.

- `close_facts.py`: `INPUT_CHECKS`, which `read_input` applies in the same order. Every field's shape is in
  [close_input_example.yaml](../close_input_example.yaml). Where `held-task-ids` is not a list, the checks after it wait,
  since they read it as one.
- `close_facts.py`: `check_held_custody`, the held tasks against the queue's custody, with the close-started stamp where
  there is one; `check_invoking_figure`, the invoking role against the queue; and, where a task is held,
  `check_succession`.
- `close_facts.py`: `check_ruled_and_peers`, the completed-on-ruling and peer tasks against the queue as read, naming the
  task and stopping at its first. It reads both fields as lists, so it waits where the check of either refuses; that
  refusal is listed.
- `records_common.check_home_branch`, where the held task's records home is a project's: the home's checkout must be on
  the branch the queue entry names for its repository. A refusal is listed under `task_records_create.py`.
- `task_records_create.py`, where the held task has no lifecycle yet, so this close creates its first records: its
  `INPUT_CHECKS` and `figure_payload`, the role's template keys.
- `stamp_memory_brief.py`: `directions_of` (where memory files are named) and `invoking_of`.
- `queue_upsert.py`: `check_status` (`close-status`) and `read_notes` (`queue-notes`, a mapping of task id to one line).
- `handoff_items.py`: `resolve`, for a single `handoff-to` item (a list for several pieces of work is
  `close_facts.py`'s to report, so it is not reported twice).
- Where the items read: `kickoff_stamp.py`'s and `postbox_entry.py`'s `check_input`, then this script's own rule.
- `envelope_sensitive.py`: `input_value` (`sensitive-material`).
- Where the review `stamp_review_brief.py` named is on file and `okf-validate` is named:
  `verify_claims.check_validation` on it, listed under `verify_claims.py` and headed with the review's path, so Finish
  does not stop on the review's front matter. Before the review is on file, nothing is checked.
- With `--after-reviewer`: `records_common.manifests` (the manifest's first line, the agent ids and the status) and
  `records_common.check_files_written`; then, where the manifests read, `verify_claims.hollow_pass_named`; and
  `close_common.message_of` (`commit-message`).

**Its own rule: the next session's line.** Where the input gives no `kickoff-task-line`, `kickoff_stamp.py` gives the
kickoff `task-line`, the closing session's own line, which tells the next session about work already done.
`check_next_line` refuses every `handoff-to` item with `kickoff: true` whose input has no `kickoff-task-line`, or no
`kickoff-goal`, since the kickoff's goal is `kickoff-goal` alone, naming the field, a follow-on handed to another role
included. `kickoff_stamp.py` does not refuse it, so a close already past this check runs.

**What it leaves to the scripts.** A check that needs a dispatch's output beyond the manifests, the facts
`close_facts.py` writes or the repositories' state after the dispatches stays with its script: for example whether the
postbox or kickoff file exists, the kickoff's uncertainty lines, the queue's categories, the records' contents and the
claimed set. Each owning script still refuses when it runs.

## What it prints at the end

With nothing to refuse,
`input check (<before or after> the <reviewer> dispatch): complete; no close script would refuse it`, exit 0. Otherwise
a count line and then one line per problem on standard error, `<owning script>: <its refusal>`, each refusal naming its
field, exit 1. It writes nothing but its run-time row, apart from the remote-tracking ref `git fetch` updates.

## Exit codes

| Exit | Meaning |
|---|---|
| 0 | complete |
| 1 | one or more problems, an argument refused or `--clock` without `CLOSE_TOOLS_TEST=1` |
| 2 | cannot run: no `close-input.yaml`, a check that cannot run or an unexpected error |
| 3 | no session id |
