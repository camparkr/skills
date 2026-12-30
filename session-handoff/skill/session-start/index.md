---
type: index
title: "The start: scripts and documents"
description: "One row per script and each procedure of the start in session-start/, with what each does."
tags: [index]
---

# The start: scripts and documents

| Script | One job | Document |
|---|---|---|
| `branch_check.py` | says whether the repository has a settings file, and warns when its checkout is not on the working branch | [branch_check.md](branch_check.md) |
| `session_classification.py` | records the session's classification at its start, and again when the work changes, one line a change; used only where `classification-record` is named | [session_classification.md](session_classification.md) |

| Document | What it holds |
|---|---|
| [session-start.md](session-start.md) | The start every session runs, and the trigger that opens each of the step's other files. |
| [session-start-pickup.md](session-start-pickup.md) | How a session takes up the queue entry that matches its task. |
| [session-start-adjudication.md](session-start-adjudication.md) | How a role disposes of the observations others left in its quarantine. |
| [session-start-uncertainty.md](session-start-uncertainty.md) | What a session does with an uncertainty it inherits or a defect in its kickoff, and how it escalates. |
| [session-start-prompt.md](session-start-prompt.md) | The template of the prompt a close prints to open the next session, and how it is filled. |
| [about.md](about.md) | What this folder is for. |
