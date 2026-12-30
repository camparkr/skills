---
type: protocol
title: 'Session review'
description: 'The reviewer''s check of the close''s prose, and the dispatch Prepare stamps a brief for.'
tags: [protocol, session, close, review]
---

# Session review

**Trigger.** The parent reads this at every close, when the prose is written, and again where Prepare stamped a brief.

The reviewer serves a close in two ways: it reviews every close's prose, and it writes what no script can, where Prepare
asks for it. The parent dispatches it for each at its place in `../session-close/session-close.md`.

Run each command as 'How to run a command' in `../session-close/session-close.md` says.

## Have the authored prose reviewed before the user reads it

Once the reflection, the handoff's authored fields and the close report are written in full:

1. Put the reflection as drafted in the input's `reflection`, where the brief reads it.
2. Run `python3 <skill>/session-review/stamp_review_brief.py`, whichever skills you have: `close_stamp.py` finds the
   review by that run. It refuses while there is no close report.
3. Dispatch the reviewer as a subagent with the brief it prints, as 'How each dispatch is sent' says; without
   subagent-triage, on the harness's smallest model at medium effort, or on a stronger one where the session was long or
   its account rests on judgement that no commit shows.

   **Where you cannot start a subagent,** never review the prose yourself. Ask the user to open a new session in
   `<root>` and to give it these words, with the path the script printed after `brief:`

   `You are the reviewer at a session close. Do not run a session start. Read <brief path> in full and do only what it says.`

   Then wait, and change neither the prose nor the input. When the user says it is done, check that the review is at the
   path the script printed after `review:`, and go on. Where the user declines, stop the close there and tell them what
   is written and what is not committed.
4. Correct what it finds.
5. Go back to 'Ask for the push' in `../session-close/session-close.md`. It sets out the one message that shows the user
   the prose and the review, and what to do when they answer.

In a context of its own, the reviewer reads the prose against what the brief names: this session's commits and, where
the settings name them, its failure rows and the rules for prose. Where the brief names the transcript, the reviewer does
not read it through; it searches it only for the session's git commit commands. It writes its review to the path the
brief gives.

After the review the close report changes in two ways only: its findings are applied, and what happens later in the
close is added, marked as written after the review.

## Dispatch the reviewer

**Skip this section unless Prepare printed a brief.** It does so only where `gotchas` and `stamper` are named.

The reviewer is a subagent, with the brief Prepare printed, sent as 'How each dispatch is sent' says; without
subagent-triage, on the harness's middle model at medium effort. Add its manifest to the input as `reviewer-manifest`,
then run `python3 <skill>/session-close/close_input_check.py --after-reviewer`. The manifest's first line is `<reviewer>
manifest — <session-id>`, `<reviewer>` being the name the settings give, or `Reviewer`. Where a manifest's `notes:` line
names a hollow artefact and no `m7-routed:` line carries that text, set `m7-discovered: true` and `m7-artefact` and
dispatch the reviewer again; `close_finish.py` holds the commit until `hollow-pass:` reads made or deferred.

**What it is dispatched for.** A close dispatches the reviewer only for what no script writes: the memory delta, where
neither the agent-ethics skill's entries file nor the input's `reflection-entries` holds the confirmed reflection, and
the hollow-pass correction. Its procedure is the close sheet its brief embeds, from the folder `close-sheets-dir` names.
A dispatched reviewer follows the brief and does not read this file.

## How each dispatch is sent

The script's brief always says what the reviewer does. The rest depends on your list of available skills:

- **Without subagent-triage:** name the script's brief first in the reviewer's prompt, and pass the model and effort
  given above.
- **With subagent-triage:** take its path for a pipeline stage, with the reviewer as the fixed role, and pass the model
  and effort it gives. Its dispatch check refuses the script's brief, which names no member. So write the member's brief
  as that skill says, in the close's folder: its task is to do what the script's brief, named by its absolute path,
  says, and its write set is the files that brief has the reviewer write.
- **With subagent-return:** read its results before you act on what the reviewer returned. Where the reviewer ran in a
  worktree of its own, bring its files home as that skill says, before the next script runs.

Name the model on each dispatch call, never pin one in the environment, and check the model used from your harness's
own record of the reviewer's run, where it keeps one, never from the dispatch's own report. No dispatch carries a model
floor. The control is verification: `verify_claims.py` checks every path a reviewer manifest claims before anything commits.
