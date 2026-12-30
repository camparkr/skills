---
type: protocol
title: 'Session handover'
description: 'Who takes the work on, the task close survey, and the report, sync and prompt that end a close.'
tags: [protocol, session, close, handover]
---

# Session handover

**Trigger.** The parent reads this at every close, when asking who takes the work on, and again after Finish. Where the
task is closing for good, the parent also reads it for the survey.

The parent does the three parts below, each at its place in `../session-close/session-close.md`. Between the second and
the third, `close_finish.py` runs this folder's scripts, which write the queue entry, the kickoff, the postbox entries
and the session-start prompt. What each does: `index.md`. The rules the queue keeps: `queue-rules.md`.

Run each command as 'How to run a command' in `../session-close/session-close.md` says.

## Ask who takes the work on

Ask the user: **"Who am I handing this off to?"** The answer is a role, `self`, `triage` or the user, never a host name.
It fills `handoff-to`. Where this session holds no task, give `triage` alone, whoever they name, and tell them so. If
the work needs its own next session, ask whether to open a task for it first (`queue-rules.md`), which can go to anyone.

## Task close survey

Only when the user says the task is closing for good, never at an ordinary session end. At a task close, put the survey
in the one message 'Ask for the push' in `../session-close/session-close.md` sets out.

> **Task close survey — [task_id]**
>
> - How successfully did this task achieve its stated objective? *(1 to 5)*
> - How well did [role] do its part of this task? *(1 to 5)*, once per role
> - What is the key learning from this task?

Write their answers into the input as `survey-answers`.

## Report, sync and hand over

In parallel:

- Report to the user what Finish printed: the commits, the push and its proof, anything held.
- Tell the user whether this close met anything. Where it did, name the close report, say which defects were repaired
  and which are open, and whether any open one would stop the next close. Where one would, name the task that owns it.
- After a close from a worktree, first take its last steps (`../session-close/session-close-worktree.md`). Run
  `git status` in every repository this session wrote to; commit this session's own files by path, and, where
  `failure-rows` is named, run `python3 <skill>/session-close/commit_session_records.py` for failure rows. Name any
  repository ahead of origin to the user and ask about its push. Where all it is ahead by is Finish's own run-time
  commit, do not ask: the next push carries it. When they say yes, run `git push origin <branch>` there, then check that
  `git ls-remote origin refs/heads/<branch>` gives the id `git rev-parse HEAD` gives. Where origin refuses the push, run
  `git fetch origin`, then `git merge origin/<branch>`, and push again; on a conflict, ask the user. Never rebase: the
  records hold the close commit's id.
- Give the user the session-start prompt, verbatim, from between `--- session-start prompt ---` and `--- end ---`.
