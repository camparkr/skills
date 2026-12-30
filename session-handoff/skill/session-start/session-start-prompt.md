---
type: protocol
title: 'Session start: the prompt'
description: 'The template of the prompt a close prints to open the next session, and how it is filled.'
tags: [protocol, session, handoff, template]
---

# The session-start prompt

`session_start_prompt.py` prints this prompt at Finish, filled from the close's own records. The parent gives it to the
user word for word, and they paste it to open the next session. Where the script prints `not written`, the parent fills
it by hand as 'Filling the prompt' says. Some handoffs have no prompt ('When there is no prompt').

Where `prompt` is named, the script reads the `## Template` section of that file in place of this one.

## Template

```
[Task heading] — [Role]
You are [Role]. Check out [branch], then run the session-handoff skill's start in full. Read your brief, [kickoff path], and begin.
```

**Nothing specific to a session joins line 2.** Task facts, path corrections and open questions go in the kickoff.

In a template of your own, the first two lines hold the bracketed fields. Any text beneath them is the same in every
prompt: fill nothing in it and change nothing.

## Filling the prompt

Fill every bracketed field with an actual value. Leave no placeholder.

| Field | What to write |
|---|---|
| `[Task heading]` | The task's name, from the input's `task-title` under `kickoff-parts`. In Claude Code its first 3 to 4 words become the session's heading, so make them specific. |
| `[Role]` | The receiving role, capitalised, from `handoff-to`. Where that is `self`, the role this session worked as. |
| `[branch]` | The branch and repository, or repositories, where the task's files live, from the kickoff's `Branch:` line, such as `main on notes-app`, or `export-fixes on notes-app and main on recipes`. Use `main` or `master` only where the files are there. One clause, which reads on from 'Check out'. |
| `[kickoff path]` | The path to the kickoff `kickoff_stamp.py` wrote, from the repository's root. Where the kickoff is in another repository, or `routing-view` and `roles-dir` are named, it is from the folder that holds the repository. |

A template of your own may also hold these, where `routing-view` and `roles-dir` are named:

| Field | What to write |
|---|---|
| `[role path]` | The path to the role's file, from the folder that holds the repository. |
| `[memory-index path]` | The path to the role's `memory/standing-rules.md`, from the same folder. Where the role has none, leave this read out of line 2, with its comma. |
| `[group path]` | The path to the `about.md` of the role's group, from the same folder. |

**Line 1** is the session heading. It names the task and the role in 6 to 10 words.

**Line 2** is the whole entry point for the next session. It carries the checkout instruction, the clause that runs the
start and every read the role has. Without the clause that runs the start, a session begins from the paste and skips the
start. Nothing else goes on line 2.

## Worked examples

**One repository:**

```
Notes Export Review — Checker
You are Checker. Check out main on notes-app, then run the session-handoff skill's start in full. Read your brief, session-handoff/kickoffs/2026-01-31-2026-01-31-notes-export-for-checker.md, and begin.
```

**Branches in several repositories:**

```
Notes Export Build — Builder
You are Builder. Check out export-fixes on notes-app and main on recipes, then run the session-handoff skill's start in full. Read your brief, session-handoff/kickoffs/2026-01-31-2026-01-31-notes-export-for-builder.md, and begin.
```

## When there is no prompt

When `handoff-to` is `triage`, no prompt is written. A triage close ends the thread's sessions: the next session
belongs to whatever new task the user brings. The open thread closes later, by the task close survey, in whichever
session is live when the user signals closure. A prompt here would convene a session with no task.

Nor is one written where the work goes to the user, or where the item has `kickoff: false`.
