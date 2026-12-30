---
type: reference
title: task_records_create.py
description: Where the primary held task has no records, creates them through the workspace's records tool, and nothing else.
tags:
- reference
- session-close
- scripts
---

# task_records_create.py

**Purpose.** Creates a task's lifecycle, envelope and figure log at its first close, by running the tool
`task-records-tool` names. The step is skipped where none is named.

**How it is run.** `python3 task_records_create.py`, before `records_write.py`.

| What the task has | What the script does |
|---|---|
| no record | runs the tool |
| all three | prints `records exist` |
| all but the figure log | leaves it to `invocation_records.py` |
| a lifecycle and no envelope | refuses, naming the envelope |
| an envelope and no lifecycle | runs the tool in a scratch folder, as below |

**Where the tool writes.** Under the workspace root, in the store its own `PROJECTS` table gives the project. The script
runs it there only where that store is the task's records home. Where the records home is in a worktree of the
repository holding that store, the two sharing one git common folder, the tool runs in a scratch folder and the script
copies its three records into the home. Any other checkout, a separate clone or another repository, is refused, naming
the home.

**In a scratch folder.** The tool runs with `--root` set to `task-records-root` in the close's scratch folder, which
holds copies of its four templates.

- **Beside an existing envelope,** the script copies the lifecycle, and the figure log where the home has none. In the
  envelope it sets only `lifecycle`, `lifecycle_available` and `lifecycle_provenance`, each only where it holds the
  template's absence; another value is left and printed. The values come from what the tool wrote, not derived again.
  The tool's own envelope is discarded with the folder.
- **In a worktree home with no record,** the script copies the envelope too, as the tool wrote it.

Every read and check comes before the first write into the records home. The writes then run together, and any failure
restores every file the run wrote, so the run-time row names only files that stand.

**The brief.** The tool reads a temporary file in the close's scratch folder, removed when the run ends. It holds
`session-id`, `session-date`, `harness`, `task-id`, `invoking-figure`, `environment`, the group, the kind of work,
`effort`, `session-models-used`, `tokens-before-close`, `source-task-disposition` and `dry-run: false`. It holds no
flagged uncertainties, which `envelope_uncertainties.py` writes, and no task summary.

**The arguments**, each from one source:

| Argument | Source |
|---|---|
| `--project` | the tool's key for the records home |
| `--classification`, `--track`, `--track-rationale`, `--component` | the input's `task-records` |
| `--output`, `--artifact` | the input's `stage-output` and `artifact` |
| `--description` | the facts' summary of the task |
| `--branch` | git, in the records home |
| `--invocation-type` | whether an earlier session worked at this stage |
| `--stage`, `--envelope-phase` | the input, only for a role the register does not name |
| `--figure-specific <key>=<value>` | each field the figure-log template declares for the role, the escalation fields included |
| `--no-close-window` | the reason, only where the facts hold no token counts |

The tool writes `unrecorded (no harness records it)` for what was put into the session's context. An input that still
gives `injection-context` is admitted, and the field is not read.

**Refused before the tool runs.** Each fault the tool would stop on, naming its field: a brief field empty; a
`task-records` value missing or not one the tool takes; `stage-output` or `artifact` empty; a stage or phase missing, or
out of range; no model; a token counter missing; a `figure-specific` field missing or not the role's; a
`source-task-disposition` the tool does not take; a task id that opens with no date. The input's own faults are listed
together, so `close_input_check.py` names them all in one run.

**Exit codes.** 0 created, or nothing to create; 1 refused, the tool never run, or a copy that did not read back, every
file restored; 2 cannot run, as one line with no traceback, a non-zero exit of the tool included; 3 no session id.
`wrote` holds the three paths the tool printed, or the files a scratch run copied or changed.
