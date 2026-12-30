---
type: protocol
title: 'The queue''s rules'
description: 'Who writes the queue, the edits made by hand, a worked entry, and what each state and postscript means.'
tags: [protocol, session, handoff, queue]
---

# The queue's rules

**Trigger.** Read this before you change the queue, or when you need to know what one of its states, categories or
postscripts means.

The queue, the file `queue` names, by default `session-handoff/queue.md`, holds one entry per task. A close upserts its
own entry and never replaces the file.

**Never write the queue by hand, except as the next paragraph allows.** `queue_upsert.py` and `queue_clear.py` write
each entry and its Contents line in one save; a hand edit can leave the two disagreeing.

Six edits are made by hand: the pickup; an escalation while the user is absent, and its repair after a crash; opening a
task the user brings directly; where `close-sheets-dir` is named, a proposed promotion's `promoted_to_corpus:` line; an
entry `queue_upsert.py` cannot write; and, with the user's word, an entry's `branch:` line that names another repository
while the task's envelope is in this one, cut to name this repository alone before the close's input is written. Each
changes the entry and its Contents line in the same save; the `branch:` edit leaves the Contents line as it is. After
that edit, give the `handoff-to` item no `branch` naming the other repository, or the close writes it back
(`queue_upsert.md`).

## A worked entry

The user asks a session to build a notes export, and no entry exists. The session works as `builder` on a machine named
`laptop`, in the repository `notes-app`. It writes this whole queue, the file's first:

```markdown
# Session handoff queue

## Contents

The Contents lists live entries only: `- <task-id> — <who> — <time>`.

**Open** — never started.

**Awaiting pickup** — nobody has taken it.

**Held** — a session has it now.

- 2026-01-31-notes-export — builder (laptop) — 2026-01-31T09:05:00Z

**Awaiting survey** — the work is done; the user has not yet closed the task for good.

---

One entry for each task.

### ~~2026-01-31-notes-export — handoff to builder (laptop)~~
- task-id: 2026-01-31-notes-export
- branch: main on notes-app
- kickoff: null
- opened: 2026-01-31T09:05:00Z
- summary: Build the export of notes to a file.
- postscripts:
  - opened and held by builder (11111111-2222-4333-8444-555555555555) @ 2026-01-31T09:05:00Z
```

Where the queue exists, add the entry below `---` and its Contents line, and leave the rest as it stands.

- **The Contents line's `<who>` is the heading's words after 'handoff to':** the role, then the machine in brackets
  where one is named, `builder (laptop)`. With no machine named, both read `builder`.
- **A task id is the date the task opens and a few words that name it,** all lower case, joined by hyphens.
- **The brackets in a postscript hold the session id,** never the machine.
- **Every field starts at the left margin; each postscript is indented two spaces.** Times are UTC, ending `Z`.
- **`branch:` reads `<branch> on <repository>`,** with several joined by `; `.

## States

An entry is **open** (handed off, plain heading), **in hand** (struck; latest custody postscript a pickup), **done
awaiting survey** (struck; latest postscript a completion) or **cleared** (removed once the task is finished for good).
**Retired** sits outside that run: its latest postscript begins `superseded by` or `folded by`, its work folded into
another task.

**Who clears an entry.** `queue_clear.py`, late in a close whose `close-status` is `completed`, after the close's own
commits, and only once `session_log_entry.py` has written a session-log entry reading `completed`.

- **Where task records are kept,** only the task close survey clears one (`session-handover.md`, 'Task close survey').
  A clear removes the entry from the queue alone; the lifecycle file, session log, envelope and memory deltas survive
  it, and the postscript trail is copied to the lifecycle first.
- **Where none are kept,** the close that completes a task clears its entry, with or without the survey. The session log
  and git's history of the queue are the record.

Nothing else clears one: the `opened:` time shows staleness.

## The Contents block

**It changes in the same save as the entry.** Any operation that inserts, strikes, postscripts or removes an entry moves
that entry's Contents line in the same save, never as a later step. The line reads `- <task-id> — <who> — <time>`,
keeps any bracketed tail it had, such as `[on hold — after the import]`, and goes first in its category.

**Custody-changing postscripts set the category:**

- `opened by`, `handed to` and `re-handed to`: **awaiting pickup**.
- `picked up by` and `opened and held by`: **held**. A session that opens a task it is itself working writes the
  second, not `opened by`, and hands it on later with `handed to`. It writes the time directly after the brackets, and
  any note after the time: `opened and held by <role> (<session-id>) @ <ISO 8601 UTC>`. The close reads that time as the
  session's start on the task. The postscript still keys on its action and session id.
- `completed by …`: **awaiting survey**.
- No postscript at all: **open**.
- `superseded by` and `folded by`: the line leaves the block, which lists live entries only; the entry stays in the body
  until it is cleared.

Any other postscript (`amended by`, `corrected by`, `session-close by`, `self-handoff by` and the like) records work,
not a change of hands, and leaves the category as the latest custody-changing postscript set it. A clear removes the
line.

## Words and keys

**Two words kept distinct.**

- **Session-close:** a working session ends, every session. Writes postscripts; never clears a task that goes on.
- **Task-close:** the task is finished as a whole. Rare. The only thing that clears.

**Every postscript keys on (action, session-id), never on a timestamp.** A re-entry a second later must not add a
second postscript. This holds for pickup, re-hand, completion and escalation alike, until a later postscript changes
custody. After that, the same action by the same session is a new act and takes its own postscript: a session that hands
its task on and takes it up again writes a second pickup.

**A close that emits a follow-on kickoff also upserts a queue entry for that task-id.** A kickoff with no queue entry
halts the next session's pickup.
