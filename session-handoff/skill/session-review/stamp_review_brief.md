---
type: reference
title: stamp_review_brief.py
description: Stamps the brief the parent hands the reviewer to review the close's authored prose.
tags:
- reference
- session-close
- scripts
---

# stamp_review_brief.py

**Purpose.** Stamps the brief the parent hands the reviewer to review the close's authored prose, and nothing else. The
brief gives the reviewer what the review needs, and nothing that judges for them.

**How it is run.** `python3 stamp_review_brief.py`, at the step 'Have the authored prose reviewed before the user reads
it' in [session-review.md](session-review.md): after the input check, and before the reflection is shown to the user and
before Prepare. The parent dispatches the reviewer as a subagent with the brief.

**What the brief holds.** Each value is read from the close as it stands, never composed. The close has not started
then, so there is no close-started stamp and no `close-facts.yaml`. Where a value cannot be read, the brief says
`unread:` and why. It names the prose by path, quotes none of it, and carries no verdict.

| Value | Read from |
|---|---|
| the session id | the harness, through `close_stamp.read_session_id` |
| the role | the input's `invoking-figure`, else the primary held task's queue entry: this session's latest `picked up by` or `opened and held by` postscript, as `close_derive.py` reads it. Where neither gives it, the script refuses and says why |
| the close's date | the day of the `procedure-read` stamp |
| the reflection | the input's `reflection` and `reflection-entries` where it holds them, and the *agent-ethics* entries file where there is one. The parent puts the reflection as drafted in `reflection` before this step, and the text the user confirms replaces it |
| the handoff's authored fields | the path of `close-input.yaml`, and those it holds of `handoff-to`, `flagged-uncertainties`, `read-order`, `task-line`, `kickoff-parts`, `kickoff-goal`, `kickoff-task-line`, `postbox-heading`, `postbox-body`, `close-out` and `queue-notes` |
| the close report | each file in the folder `close-reports` names whose `generated.by` ends `/<session-id>`, reviews left out. Where there is none the script refuses: the close report is written in full before the review |
| the task's goal | the primary held task's `summary:` in the queue; where none is held, the first peer task's; else `none (no queued task)` |
| the session's failure rows | where `failure-rows` and `failure-ledger` are both named: each of the session's files in the first, cited whole by its path and its count of rows, then its rows in the second, by line number. With no row in either, one line says so and names both |
| the transcript | where `harnesses-dir` is named: the one file the harness declares for this session. It is named only as the place to search for the session's git commit commands, and the brief tells the reviewer not to read it through, which would cost more than the rest of the review |
| the commits read for you | each held task's commits in turn, or `unread:` and why, so no task is left out silently; then a line saying that only the held tasks' own branches were read |
| the rules for prose | the files `plain-writing` and `australian-english` name |
| the review's path | `<close-reports>/<date>-<role>-<first 8 of the session id>-close-review.md` |

**The other commits.** The list is never every commit. Where the transcript can be named, the brief tells the reviewer to
find the rest by searching it for git commit commands, to read each one, and to say in the review which commits were
read and how they were found.

**The review's front matter.** Where `okf-validate` is named, the brief tells the reviewer to run `okf_validate.py` on
the review before returning, and to correct what it names. Finish refuses a review whose front matter the validator
refuses, such as one with an unquoted value holding `: `.

**Where the brief goes.** `<date>-<reviewer>-<primary task, or none>-close-brief-review.md`, in the `delegation/` folder
of the reviewer's own folder where `roles-dir` is named, else in the close's scratch folder. A second run replaces it.
`remove_briefs.py` deletes a brief of that name at Finish, and `verify_claims.py` never claims it.

**Each close has a review of its own.** Two closes of one session on one day would otherwise share a path, and the
second could finish on the first one's review. So:

- the path this close's own run-time row names is kept, and stamping the brief again keeps it
- where no row names one, the review takes the first name no file holds: the pattern above, then
  `<date>-<role>-<id>-2-close-review.md`, `-3-` and so on
- where the reflection was finished on the review the row names and has changed since, the next free name is given and
  the first review is kept.

Every name ends `-close-review.md`, by which every reader finds a review. Both reviews are committed. In the folder of a
close that has ended no brief is stamped: it would name a review nobody has written, and Finish would stop for want of
it.

**How the review reaches the close's records.** The run-time row's `wrote` holds the brief and then the review's path.
That puts the review in the claimed set, so `commit_paths.py` commits it with the close's records; the brief is left out
by its name. While the review is absent, `verify_claims.py` refuses the close, naming this script.

**The review's path, read back.** `review_named` gives the last path ending `-close-review.md` in this script's latest
exit-0 run-time row, or none where the script has not run. The path is never built again from the date and role.
`close_input_check.py` reads it, and where the review is on file checks its front matter as Finish will.
`close_stamp.review_on_file` reads the same row itself.

**Output.** `brief: <path>` and `review: <path>`.

**Exit codes.**

- 0: stamped.
- 1: refused, nothing written: no role, in the input or the queue; no `procedure-read` stamp; no close report of this
  session; the folder of a close that has ended; or `--clock` outside a test.
- 2: cannot run, as one line with no traceback: no git repository or no `close-input.yaml`.
- 3: no session id.

Each run writes one row to `run-times.jsonl` through `run_record.py`, whatever the exit code.

**Known limits.**

- The commits listed are those on each held task's own branch since this session took it. On a branch other tasks'
  entries also name, none is read for that task, and the brief says so.
- At a close holding no task, `remove_briefs.py` deletes the brief only where its date is the close-started stamp's. A
  close that crosses midnight between the two leaves the brief behind. It is never claimed, so it is never committed.
