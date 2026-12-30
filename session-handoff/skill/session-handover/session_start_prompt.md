---
type: reference
title: session_start_prompt.py
description: Prints the prompt that starts the next session, and keeps a copy so it can be printed again after the close's scratch folder is deleted.
tags:
- reference
- session-close
- scripts
---

# session_start_prompt.py

**Purpose.** Prints the prompt the user pastes to start the next session.

**How it is run.** `python3 session_start_prompt.py`, last of the steps in Finish, whether or not the push ran: the
next session needs its prompt either way.

**The template.** The file `prompt` names, or the skill's own
[session-start-prompt.md](../session-start/session-start-prompt.md) where it names none. The script reads the first
fenced block under `## Template`. Its first two lines hold the fields. What follows them, after a blank line, is a
standing block, copied byte for byte; a template may have none.

**What it prints.** The two lines filled, then the standing block after a blank line, between
`--- session-start prompt ---` and `--- end ---`.

| Field | Filled from |
|---|---|
| `[Task heading]` | `task-title` in the input's `kickoff-parts` |
| `[Role]` | the item's role, `self` read as the closing role |
| `[branch]` | the kickoff's `Branch:` line, as below |
| `[kickoff path]` | the kickoff file in this close's `kickoff_stamp.py` run-time row |
| `[role path]`, `[memory-index path]`, `[group path]` | the role's file, its `memory/standing-rules.md` and its group's `about.md`, only where `routing-view` and `roles-dir` are both named |

Where `routing-view` and `roles-dir` are both named, every path is written from the workspace root, with the
repository's name first; otherwise the kickoff's path is written from the repository's root. Where the role has no
memory index, `[memory-index path], ` is taken out of line 2, and only then must line 2 hold that text. Each path but
the kickoff's is checked to exist. Where the kickoff cannot be read, the not-written line names `[branch]`, the field it
gives.

**The branch field carries branches only.** It is each `<branch> on <repository>` the `Branch:` line names, in order,
joined with `; `. Any other words are left out: they come from the queue entry's `branch:`, where an earlier session
may have written a worktree or a machine, and a place is not a branch. The place to read from is the kickoff path. A
line naming no repository is given whole.

**Several items.** One prompt for each `handoff-to` item, headed `session-start prompt for handoff-to item <n>
(<task>):` and filled from that item's own parts. Its kickoff is the file in the row named `-<task>-for-<role>.md`. A
single item has no heading.

**When there is no prompt.** `triage`, a handoff to the user, and `kickoff: false` each print one line saying why:

- `session-start prompt: none: a triage close starts no session`
- `session-start prompt: none: a handoff to <user> starts no role's session`
- `session-start prompt: none: the handoff writes no kickoff, so line 2 has nothing to name`

Where the script cannot fill the prompt it prints `session-start prompt: not written: <reason>` and exits 0, so the
close's last commit still lands.

**Printed again after the close.** `close_finish.py` deletes the close's scratch folder after a run that exits 0. So
each run also writes everything it printed for the items to `session-start-prompt-<session-id>.txt`, beside that folder
and not in it. Where the folder is gone, a run prints that file again after a line naming it. A file that cannot be
written is named on standard error, and the exit code stands. It is scratch, not a record, so the run-time row's
`wrote` stays empty.

**Exit codes.** 0 printed, printed again, or one of the lines above; 1 an argument refused; 2 cannot run, as one line
with no traceback: the template cannot be read, its first two lines hold no field, or line 2 lacks the memory-index
text it must hold; 3 no session id.
