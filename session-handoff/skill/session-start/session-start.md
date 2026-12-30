---
type: protocol
title: 'Session start'
description: 'The start every session runs, and the trigger that opens each of the step''s other files.'
tags: [protocol, session, start]
---

# Session start

**Trigger.** Every session start. Run every step, in this order. Three steps fire on a trigger and live in their own
files beside this one: the pickup, the adjudication and the uncertainty check. Read each only when its trigger applies.

Run every command from your repository. `<skill>` is this skill's folder, as an absolute path.

## Sync the repository

Sync before you read any file: a stale read is a wrong read.

```bash
git pull --no-rebase --no-edit
```

Where it prints `There is no tracking information for the current branch` or `no such ref was fetched`, run
`git pull --no-rebase --no-edit origin <branch>`, with the branch you are on. Where that prints
`couldn't find remote ref` or `'origin' does not appear to be a git repository`, there is nothing to pull: go on.

**Where your task's branch is in a worktree,** pull there too: a pull in one checkout does not reach another.

**Where a pull fails in any other way,** leave the uncommitted work in that checkout alone: no stash, no discard. Run
`git merge --abort` there only where your own pull printed `Automatic merge failed`. Any other message about a merge, a
conflict or unmerged files means it was there before your pull, and may be another session's, part resolved: leave it.
Stop and give the user git's message. Where the pull that failed was in another repository, name it to the user, and go
on only if your task does not use it.

**Then check the settings and the branch:**

```bash
python3 <skill>/session-start/branch_check.py
```

- `settings: none; records go in session-handoff/`: the repository has no `session-handoff.json`, and the records go to
  their default places. `settings: session-handoff.json`: it has one, the settings file.
- `branch: <name>`: carry on. A linked worktree is named as one and is not checked.
- `WARNING: …`: tell the user before you commit anything in the repository.
- `branch: unknown (<reason>)`: give the user the reason before you commit anything in the repository.
- `read next: <path>`: read that file in full now.

Where it exits 2 the settings file is at fault: stop, and give the user the line it printed.

## Pick up your handoff (on a trigger)

The queue is the file `queue` names, by default `session-handoff/queue.md`. Where there is no such file, tell the user
that there is no queue here yet. Go by what they have said they want done, and ask only where they have not said.

**If your prompt, your brief, your kickoff or the user names a task:** execute `session-start-pickup.md`, whatever
`handoff-to` says. The entry in the queue with its `task-id` is the handoff.

**If none does:** show the user the lines under 'Open', 'Awaiting pickup' and 'Held' in the queue's Contents block, and
ask which task this session takes. An entry they pick, or a new task, goes through `session-start-pickup.md`. Work that
needs no entry goes on without it. Where the user has already said what they want done, do not ask. It is a new task
where another session may need to carry it on, and otherwise needs no entry.

**Which role you are:** the one the entry's heading names after 'handoff to'. `self` is the role in its latest
`picked up by` or `opened and held by` postscript. Where it reads `triage`, or there is no entry because the user opened
the task or the work needs none, ask them which role takes the work before you go on. Where `roles-dir` is not named, do
not ask: use one word for the work, such as `builder`.

## Read, in this order

Read each once, even where your prompt names it too. Add no other reads but those a `read next:` file names.

1. The queue: the Contents block, then your entry only. Confirm the task and your role from it.
2. The kickoff your entry's `kickoff:` names. Where it reads `none` or `null`, the brief or record the entry names
   instead.

**Where `classification-record` is named,** then run
`python3 <skill>/session-start/session_classification.py <label>`, and again if the work changes. The label is `public`,
`internal` or `client-confidential`. Take it from the task's envelope or the user; where neither gives it, ask the user
once.

## Rebuild durable context from git alone

Durable context comes from the files in 'Read, in this order', never from your harness's own memory or chat history.
Reading the harness's folder for local state, such as settings, is fine.

## Adjudicate your quarantine (on a trigger)

**If your role has a folder under `roles-dir`, and its `memory/quarantine.md` holds entries in `state: quarantine`:**
execute `session-start-adjudication.md`.

## Orientation checks

One sentence each, every session:

- **Goal restatement:** present, in prose, naming the same initiative as 'Task in one line'. Where there is no
  kickoff, restate the goal from the user's own request.
- **`track_rationale`:** present and non-empty in the task's envelope, where `task-records-tool` is named.
- **Your remit:** where your role's work stops, and any decision near your task that is someone else's to make.

**If your kickoff flags uncertainties, or the goal restatement or `track_rationale` shows a defect:** execute
`session-start-uncertainty.md`.
