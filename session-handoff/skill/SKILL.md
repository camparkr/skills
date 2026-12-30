---
name: session-handoff
description: "Starts and closes an agent's working session. At the start it checks the branch and picks up the work the last session handed on. At the close the agent writes its account of the session, a second agent checks it, scripts write the records and commit them, and the work is handed to whoever takes it next. Nothing is pushed until the user says so. Use at the start of every session, and when the user asks to close, pause or hand over a session. Never start a close unasked: where the work is done or context is short, say so and ask. Triggers: /session-handoff, close this session, save state, create handoff, I need to pause, load handoff, resume from, continue where we left off. Not for a commit mid-session, or for writing a brief alone."
---

# Session handoff

Paths here are relative to this file's folder. In commands the procedures write this folder as `<skill>`.

## Start

Read `session-start/session-start.md` in full and run it before any other work. Where your memory of the last session
and its handoff disagree, the handoff wins: it was written from the record at the close.

## Which close is yours

**Start a close only when the user asks for one.** Where the work is done, or your context is running short, say so and
ask. Ask while you still have room: the close has several files to read and a review to wait for. A paused session closes
the same way as a finished one: the next session resumes from the handoff the close writes.

**Invoked with no other words:** run the start where it has not run in this session; otherwise ask whether they want to
close.

| You hold | Your close |
|---|---|
| a brief that dispatches you as the reviewer at a close, to review its prose or for the work Prepare stamped | follow the brief and read nothing else on the close. A Prepare brief with no close sheet in it is incomplete: stop and return to the agent that sent it, naming what is missing |
| anything else, a session the reviewer's own role picked up from the queue included | the parent's: read `session-close/session-close.md` in full and follow it. It holds the order of the whole close and sends you to each step's procedure when you reach it |

The parent is the agent whose session is closing. The reviewer is the second agent, which the parent dispatches.

## The settings file

`session-handoff.json`, at the repository's root, names a workspace's own tools, places and names. The file is
optional, and so is every key in it. The procedures name a tool, a folder or a record by its key, such as `aggregator`;
[scripts/paths.md](scripts/paths.md) lists the keys. A step whose tool is not named is skipped.
What you write into a record gives the user and the reviewer the names `user` and `reviewer` set.

## The steps with a sibling skill

Three steps hand work to a sibling skill where it is in your list of available skills; where it is not, the step runs
its long-hand fallback. The other steps have no sibling and run as written. The ledger step decides this itself.

| Step | Sibling that fills it | Long-hand fallback |
|---|---|---|
| `session-reflection/` | agent-ethics | `session-reflection/session-reflection-by-hand.md` |
| `session-review/` | subagent-triage (the model and effort); subagent-return (checking what came back) | dispatch by hand with the brief `stamp_review_brief.py` writes or, where you cannot start a subagent, ask the user to open a new session with it |
| `session-ledger/` | subagent-ledger | none needed: where task records are kept, a script records the calls as `unrecorded`, with the reason |

## What to read, and when

| Trigger | Read | Holds |
|---|---|---|
| Every session start | `session-start/session-start.md` | the sync and the branch check; the pickup trigger; the read order; the quarantine trigger; the orientation checks |
| Your prompt, your brief, your kickoff or the user names a task | `session-start/session-start-pickup.md` | the pickup |
| Your role's quarantine holds entries in `state: quarantine` | `session-start/session-start-adjudication.md` | one disposition per entry |
| Your kickoff flags uncertainties, or the goal restatement or `track_rationale` shows a defect | `session-start/session-start-uncertainty.md` | the goal restatement, `track_rationale`, a disposition per inherited uncertainty, escalation |
| Finish prints `not written` for the session-start prompt | `session-start/session-start-prompt.md` | the prompt's template, and how to fill it by hand |
| Every close, as the parent, first | `session-close/session-close.md` | how to run a command; the order; opening the close; the input; its check; the push question; Prepare; Finish; what waits on what |
| 'Open the close' sends you to a worktree, and again once Finish has pushed | `session-close/session-close-worktree.md` | the close opened from a worktree; its last steps after the push |
| At 'reflect' | `session-reflection/session-reflection.md` | the stamp; the reflection with agent-ethics; once it is written, the sensitive-material question, showing it to the user and each item's destination |
| At 'reflect', where agent-ethics is not in your list of available skills | `session-reflection/session-reflection-by-hand.md` | the reflection by hand: the record to draw on, what went wrong, what helped |
| Before you change a reflection the user has confirmed | `session-reflection/session-reflection-amendment.md` | the amendment, before the close commit and after it |
| The prose is written; again where Prepare stamped a brief | `session-review/session-review.md` | the review before the user reads the prose; the dispatch Prepare asks for; how each is sent |
| At 'who takes the work on', the survey and after Finish | `session-handover/session-handover.md` | the handoff question; the task close survey; the report, sync and hand-over |
| A script in the ledger step stops, or you need which script writes a record | `session-ledger/session-ledger.md` | which script writes what |
| Before you change the queue, or to read a state or postscript | `session-handover/queue-rules.md` | who writes the queue, the six hand edits, a worked entry, the states and postscripts |
| Where a record goes, or which script writes it | `session-close/datum-destinations.md` | one destination per record |
| A script refuses and you need to know what it does | the script's own `.md`, beside it; `index.md` where you do not know its folder | what it does, and when it stops |

When a step is ambiguous, read its procedure, then your role's file where there is one, then ask the user.

## Do not load

| File | Do not load |
|---|---|
| `session-close/session-close.md` and the other close procedures | at the start, or as the dispatched reviewer: your brief is your procedure |
| the start's pickup, adjudication and uncertainty files | unless their trigger above fires |
| `session-start/session-start-prompt.md` | unless Finish prints `not written` for the prompt |
| `session-ledger/session-ledger.md` | unless a script there stops, or 'Open the close' sends you to its table, which it does only where `task-records-tool` is named: `close_finish.py` runs the step, and the parent runs nothing there by hand |
| `about.md`, the `index.md` files and the scripts' own `.md` files | during a start or a close, unless the procedure you are in sends you to one, or a script refuses and you need to know what it does |

## Never

- **Never begin the session's work before `session-start.md` has run.** Its sync comes before any read: a stale read
  is a wrong read.
- **Never write the queue by hand, outside the six edits `session-handover/queue-rules.md` allows.** A hand edit can
  leave an entry and its Contents line disagreeing; the scripts write both in one save.
- **Never take the session id, the date or the time from your context.** Context carries old values after a
  compaction or a resumed session, and a wrong one files the record under another session.
  `session-start/session-start-pickup.md` says where each is read at a start, and `session-close/session-close.md`,
  'Open the close', at a close.
- **Never move another session's work out of the way in the shared checkout:** no stash, no discard, no commit of it.
  A commit by path takes the whole file, so a shared file such as the queue carries their lines into your commit.
  Where their work blocks a script, or sits in a file the close commits, leave it alone and close from a worktree, as
  `session-close/session-close.md`, 'Open the close', says. Only the user's word in this session lets the close carry
  their lines, and the close report and the commit message then name whose they are.
- **Never push without the user's words in this session.** An approval from an earlier session or another agent's
  message is not their word on this push. The close holds the push until `push-authorised` quotes their words and the
  date they said them; an escalation made while they are absent waits for their word too.
