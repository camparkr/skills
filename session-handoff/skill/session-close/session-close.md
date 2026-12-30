---
type: protocol
title: 'Session close'
description: 'The order of the whole close, and how the parent runs its scripted steps.'
tags: [protocol, session, close]
---

# Session close

**Trigger.** The parent reads this in full at every close.

This file holds the order of the whole close, and the parts that belong to its spine. The other parts are in the files
the table names; read each when you reach it.

## How to run a command

Run every command with the working folder at `<root>`: the repository, or the close's worktree where the close runs in
one. `<skill>` is this skill's folder, as an absolute path. `<temp>` is the temporary folder the scripts use, which
`python3 -c "import tempfile; print(tempfile.gettempdir())"` prints.

Where your session id comes from `SESSION_HANDOFF_ID`, set it in every command that runs a close script: a harness that
starts each command in a fresh shell keeps no variable between them.

## The close, in order

| Part | Where it is set out |
|---|---|
| Open the close | below |
| In parallel: ask who takes the work on; reflect | `../session-handover/session-handover.md`, 'Ask who takes the work on'; `../session-reflection/session-reflection.md` |
| Write the input | below |
| Check the input, and show the user its plan | below |
| Have the authored prose reviewed before the user reads it | `../session-review/session-review.md` |
| Task close survey, only when the user says the task is closing for good, in the same message as the reviewed reflection | `../session-handover/session-handover.md`, 'Task close survey' |
| Ask for the push | below |
| Prepare | below |
| Dispatch the reviewer, only where Prepare stamped a brief | `../session-review/session-review.md`, 'Dispatch the reviewer' |
| Finish, which also runs the ledger step and writes the handover | below; `../session-ledger/session-ledger.md` for which script writes a record |
| Report, sync and hand over | `../session-handover/session-handover.md`, 'Report, sync and hand over' |

- Do the parts in order. What is marked **in parallel** may run together.
- Show the list in chat as you go, each part with its state: done, in hand or waiting on the user.
- Record each refusal, error, halt, workaround or step done by hand in this close's report as it happens
  (`datum-destinations.md`). Where `failure-rows` or `failure-ledger` is named, a failure that changed a result also
  goes there.

## Open the close

Before anything else, commit the session's own work by path, in each repository it changed, asking first where your
instructions say to. The close commits only its own records: work left uncommitted is not pushed. Where a file is not
ready to commit, say so in the close report and in the handoff.

Then read your session id from your harness's runtime; never from a task record. The scripts read it from the tool
`harness-contract` names. Where none is named, they read `SESSION_HANDOFF_ID` or, where that is not set, whichever of
`CLAUDE_CODE_SESSION_ID` and `CODEX_THREAD_ID` is. Where they find none, or both of those two, they exit 3 and say what
to set.

Then, on its own: `python3 <skill>/session-close/commit_session_records.py`, then
`python3 <skill>/session-close/merge_origin.py`, with `--repo <folder>` for each other repository you wrote to. To find
them, run `git -C <folder> rev-parse --show-toplevel` on the folder of each file you wrote outside this repository, and
pass each path it prints; a nested repository gives its own. Leave out a repository outside the folder that holds this
one, and name it in the handover. Read this file again if the script says so. Where the first script prints
`read next: <path>`, read that file in full before you go on.

Where either script does not exit 0:

| Exit | It names | What you do |
|---|---|---|
| 1 | a merge conflict | the script has aborted the merge. Name the paths to the user and wait: the other side may be another session's work |
| 1 | a path this session cannot write | ask the user to run the merge in their own terminal; do not merge by hand |
| 1 | work another session holds in the main checkout, staged, uncommitted or in an unfinished merge, even in a file that also holds yours | leave that work alone and open the close from a worktree, as `session-close-worktree.md` sets out |
| 1 | your own pickup, or the entry you wrote for a task the user opened directly, uncommitted in the queue | commit that file by path and run the script once more |
| 1 | anything else | where it is your own, correct it and run the script once more. Otherwise, or where it refuses again, ask the user |
| 3 | no session id | use the id in your own postscript in the queue. Where you have none, choose one value for the whole session, such as a new UUID, set it as `SESSION_HANDOFF_ID` in every command, and run it again |
| 2 or 3 | why it cannot run | stop, and give the user the line it printed |

Where both exit 0, look for another session's lines in the files the close will write: it commits each one whole. Run
`git status --short` in the main checkout and in each folder you passed as `--repo`; it prints paths from that
repository's root. For each file it lists that the close writes, read `git diff HEAD -- <path>`. The close writes every
destination `datum-destinations.md` names; where `task-records-tool` is named, every record
`../session-ledger/session-ledger.md` lists; and, where `roles-dir` is named, your own role's `postbox/open.md` and
`postbox/archive.md`. A line is another session's where you did not write it, such as a postscript naming another
session id. Where you find one in this repository, treat it as the third row above. Where it is in another repository,
stop and ask the user: a worktree of this repository leaves that file shared.

**To open the close from a worktree,** where the table or the look above sends you there: read
`session-close-worktree.md` in full and follow it, then come back to 'Then, in parallel'.

Then, in parallel:

- Read the date and time from the system clock.
- Stamp that you read this file at its version on disk: `python3 <skill>/scripts/close_stamp.py procedure-read`.
- Start the close report where `datum-destinations.md` says, with the front matter it gives. List in the close report
  the id of each commit this session made. A close that meets nothing says so in one line. The review brief is refused
  while there is no report.

## Write the input

Write `<temp>/close-<session-id>/close-input.yaml` with `yaml.safe_dump`, never by hand. It holds your judgement only:
`close_derive.py` reads the facts and says which it could not read. The shape of every field is in
`../close_input_example.yaml`. Leave out what `close_derive.py` reads, including `invoking-figure` and `task-line`; give
one only where it reports the field unread. Where the task's branch is in another repository, those can include
`kickoff-home`, `artifact` and `stage-output`.

Before you write it, run `python3 <skill>/session-close/input_lookups.py --task <task-id> --figure <role>`, with
`--branch <value>` where the task's queue entry names another repository. Take the kinds of work, the task's open
uncertainty ids and the last recorded stage from what it prints. Do not look them up by reading files, but for one case:
where it prints `skipped, no tool named: task records`, take the uncertainty ids from the kickoff you picked up, if any.

- **Who takes the work on:** `handoff-to`, one item per piece of work that needs its own next session
  (`../scripts/handoff_items.md`). An item's `figure` is the role. Write the next step once, as `kickoff-goal` and
  `kickoff-task-line`; the scripts fill the kickoff, the postbox entry, the queue note and the close-out from them.
  Before you write it, ask what the next session would get wrong from the record alone: what was tried and dropped, what
  is half done, and what to do first. What a kickoff's other parts must hold is in
  `../session-handover/kickoff_stamp.md`.
- **How the task stands:** `close-status` (ask the user where they have not said), `phase-complete` and `escalations`;
  `follow-on-task-id` and `source-task-disposition` where the work passes to another task; `totals` when it completes.
  Where task records are kept and the register gives your role no stage, give `stage` and `envelope-phase`: the
  lifecycle stage (often `null`)
  and the envelope phase block your task's entries already sit under.
- **What kind of work the session did:** `work-kind`, at every close where `work-kinds-dir` is named: the character your
  work took on, named by the one file in that folder, other than `index.md` and `about.md`, whose **Test** your work
  answers yes to. It is your judgement and may differ from your group's own.
- **What you learned and flag:** `flagged-uncertainties` with their dispositions, `decisions`, `sensitive-material`,
  `directions` for the memory write, and `reflection`.
- **At a task's first close, where `task-records-tool` is named:** `figure-specific`, and `task-records` from the brief
  or vision that opened the task.
- **No queued task:** `held-task-ids: []`, handing off to `triage` alone. **A task another session holds:**
  `peer-task-ids`, handing off to `triage` alone, and tell the holder.
- **A hollow artefact found or reported this session,** one certified or passed, then found to fail its intent:
  `m7-discovered: true` and `m7-artefact`. Where `gotchas` and `stamper` are named, the reviewer makes the correction,
  from the brief Prepare stamps.

## Check the input, and show the user its plan

Run `python3 <skill>/session-close/close_input_check.py`. Correct every problem it names and run it again. A plan that
is not what you meant is a wrong input: correct it now. Where the check ends `complete`, an `unread:` line needs no
answer. The exception is `commit-message`: give it where it is unread. Give any other field where you know its value.

## Ask for the push

Once the review is on file, put all of this to the user in one message, so there is one wait:

1. the prose, as reviewed: the reflection, the handoff's authored fields and the close report;
2. beneath the reflection, its `sensitive-material` line (`../session-reflection/session-reflection.md`, 'Once the
   reflection is written');
3. the review, unedited;
4. the task close survey, only where the user has said the task is closing for good
   (`../session-handover/session-handover.md`, 'Task close survey');
5. the push question, with the commits `merge_origin.py` and the check printed. Where the repository has no `origin`,
   leave out the question and `push-authorised`.

As you send it, run `python3 <skill>/scripts/close_stamp.py reflection-at-close surfaced`.

Write their words on the push as `push-authorised: {words: '<their words, quoted>', said-at: <the date>}`. They hold
only on the day they are said. Where the user has not said, leave the field out and the close holds the push.

When they answer, in this order:

1. put the reflection as confirmed in the input's `reflection`;
2. write `push-authorised`;
3. run `python3 <skill>/scripts/close_stamp.py reflection-at-close finished`; and
4. check the input again.

## Prepare

Run `python3 <skill>/session-close/close_prepare.py`. Exit 1: correct what it names and run it again. Exit 2 or 3: stop
and give the user the line it printed.

## Finish

Anything you add to the close report now is marked as written after the review. Where the folder of close reports holds
an `index.md`, add the report's line to it. Then look again, as 'Open the close' sets out, in the checkout the close
runs in: another session may have written since. Add each path in the `wrote` field of the rows in
`<temp>/close-<session-id>/run-times.jsonl` and, where `roles-dir` is named, the `postbox/open.md` and
`postbox/archive.md` of each role in `handoff-to`, now that you know them. What this close's scripts wrote, such as
Prepare's memory entries, is yours. Where you find another session's line, stop and ask the user; do not run Finish.
Where they say to include them, name the session whose lines they are, and the files, in the close report and in
`commit-message`: the close's later commits do not carry that message. Where you find none, run
`python3 <skill>/session-close/close_finish.py`. It stops at the first step that does not exit 0 and names it.

- **A conflict at the last merge before the push,** where it stops at `merge_origin.py`: the merge is aborted and
  nothing is pushed. Resolve the conflict and push by hand, as `push_branch.md` says. Do not run `close_finish.py`
  again.
- **Every other stop:** correct it and run `close_finish.py` again; done steps are skipped. Where a script that writes
  a record cannot be corrected, do its step by hand from its document, record it in the close report, and ask the user
  before you run `close_finish.py` again: it runs that script again. Where the fault is in the script itself, offer them
  the remaining steps one at a time, in the order `close_finish.md` lists. Never get past a refusal of
  `verify_claims.py` or `push_branch.py` by hand: where either still refuses once you have corrected what you can, stop
  and ask the user.

The catalogue and the link check never stop the close.

## What waits on what

| Depends on | Work |
|---|---|
| Neither the reflection nor the push word | committing the session's rows and merging; the handoff question; writing the input apart from the confirmed `reflection` and `push-authorised`; checking the input; reading the plan it prints |
| The review | showing the user the reflection, with the survey where it applies; their confirmation; `close_stamp.py reflection-at-close finished` |
| The reflection's confirmation | the confirmed `reflection`; Prepare; the dispatch Prepare asks for; Finish |
| The push word | `push-authorised` alone. Without it the close runs to the end and holds the push |

While the user reads the reflection, do everything in the first row. Then add the reflection and any survey answers, run
the check again, and go on.
