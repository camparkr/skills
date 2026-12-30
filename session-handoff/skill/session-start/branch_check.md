---
type: reference
title: branch_check.py
description: At session start, says whether the repository has a settings file, and warns when its checkout is not on the working branch.
tags:
- reference
- session-start
- scripts
---

# branch_check.py

**Purpose.** Tells a session, at its start, where its records go and whether the repository is on the branch the
settings name. Work committed on another branch does not reach the shared one, and nothing else says so.

**How it is run.** `python3 branch_check.py` checks the repository of the working folder.
`python3 branch_check.py <folder>` checks the repository holding that folder, for a rehearsal.

**Output.** First, one line on the settings file:

| Case | Output |
|---|---|
| No `session-handoff.json` | `settings: none; records go in session-handoff/` |
| One is found | `settings: session-handoff.json` |

Then one line on the branch. The working branch is the one `branch` names.

| Case | Output |
|---|---|
| On the working branch, or none is named | `branch: <name>` |
| On another branch | `WARNING: <repository> is on <branch>, not <working branch>; work committed here will not reach the shared branch` |
| Detached HEAD | the same line, with `a detached HEAD` for the branch |
| A linked worktree | `branch: <name> (a linked worktree; not checked)`, never a warning, since a worktree is on its own branch by design |
| The branch cannot be read | `branch: unknown (<reason>)` |

Last, where `start-notes` is named, `read next: <path>`.

**Scope.** One repository only. Where the settings also cover project repositories, those work on a branch for each
task and are not checked.

**Exit codes.** 0, whatever the branch: the check never fails a session start. 2 where the settings file cannot be
read or names something that is not there.

**Platforms.** Standard library only, apart from the skill's `paths`; it runs on macOS, Linux and Windows.
