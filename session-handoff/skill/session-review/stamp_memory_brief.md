---
type: reference
title: stamp_memory_brief.py
description: Stamps the brief for the reviewer dispatch that writes the memory, or the hollow-pass correction, through the workspace's stamper.
tags:
- reference
- session-close
- scripts
---

# stamp_memory_brief.py

This step is skipped where the settings file, `session-handoff.json`, names no memory files: it needs both `gotchas` and
`stamper`. No reviewer is then dispatched after the review.

**Purpose.** Stamps the brief for the one reviewer a close may dispatch after the review, and nothing else. That
dispatch writes the memory where no confirmed entries were kept for `memory_write.py`, or makes the hollow-pass
correction: the correction owed where work passed as good was later found to fail its intent.

**How it is run.** `python3 stamp_memory_brief.py`, last of `close_prepare.py`'s steps, after `memory_write.py`, and
only where that script exits 3 (no entries) or the input's `m7-discovered` is true.

**What it runs.** `bash <stamper> <23 arguments>`, the tool `stamper` names, with `--directions <text>` where the input
gives `directions`: the user's words alone. Its exit code is read from its own process. The stamper's environment
carries the repository's root and the workspace's root, in forward slashes, each variable under the prefix
[paths.md](../scripts/paths.md) sets out. The stamper fills the template's `[FILL — workspace root]` from the second.

**The sheet folder.** `CLOSE_SHEET_DIR` is set to the folder `close-sheets-dir` names, whatever the caller's shell holds.
Where none is named the variable is removed, and the stamper uses its own folder.

**The arguments**, each from one source:
- From the input: `invoking-figure`, `close-status`, `uncertainty-dispositions` (one line an item, `- <u-id>:
  <disposition> — <basis>`, as the session log gives them), `reflection` (or `null`), `m7-discovered`,
  `follow-on-task-id` and `source-task-disposition` (or `null`).
- From the facts: `session-id`, `session-date`, `close-started-at`, `harness`, the primary held task's `summary.text`,
  the `parent-tokens-before-close` block less its heading line, and `models` as a block list.
- The goal: the primary held task's `summary:` in the queue, or `none (no queued task)`.
- `geography`, the fourth argument: the machine the close runs on, from `close_common.environment()`.
- The task: the first held task.
- `handoff-to`: the role in the item that hands on the kickoff's task, which is the follow-on where it differs from the
  primary, else the primary. The stamper takes one handoff, so a close handing on more than one piece of work briefs
  the dispatch with that item's.
- The transcript: the file name of the one transcript the facts' harness declares for this session, or `unrecorded (<n>
  transcripts match the <harness> evidence pattern)`.
- `flagged-uncertainties`: the input's, numbered by `close_common.numbered_uncertainties` and given one to a line by
  `close_common.uncertainty_lines`, with the ids the kickoff and the envelope carry, or `null` where empty.
- The kickoff: the kickoff pointer from `handoff_items.kickoff_pointer()`, which the queue write also calls.
- `false` for dry-run, since a rehearsal runs from a clone of the repository.
- `survey-answers`, every line indented two spaces so the stamper keeps the nesting, empty where absent.

**After memory_write.py.** Where `memory-written.yaml` is in the close's folder, the memory is already written, and the
brief is stamped only because `m7-discovered` is true. The reflection argument then says so, `This dispatch is for the
hollow-pass correction alone: write what the correction needs and no other memory delta.`, and the survey argument is
empty. So the brief carries nothing for the reviewer to write a second time.

**A known limit.** The stamper writes the flagged uncertainties as one double-quoted value, which a YAML reader folds,
so a dispatch reading it receives one line.

**A close holding no task.** The brief is stamped too: the task id is `none`, the summary the input's `task-line`, the
kickoff pointer `null` and the uncertainties unnumbered. The brief is `<date>-<reviewer>-none-close-brief.md`.

**Refused before the stamper runs**, exit 1, nothing stamped:

- a `handoff-to` list `handoff_items.py` refuses
- `directions` that is not text. A direction meant for a script belongs in `task-line`, `postbox-body` or `close-out`
- no `invoking-figure`
- no machine declaration naming this system, where `environment-dir` is named
- a field that names a project where no `kickoff-home` is given, asked as the question
  [queue_upsert.md](../session-handover/queue_upsert.md) sets out under 'The kickoff field'.

`close_input_check.py` runs the rules on `directions` and `invoking-figure` too, so those faults are listed at the input
check.

**Output.** `brief: <path>`; the run-time row's `wrote` holds it. A close brief is never in the claimed set.

**Exit codes.** 0 stamped; 1 refused as above; 2 cannot run, as one line with no traceback: no stamper, or any non-zero
exit of it, given with its standard error, since every refusal it could make on these arguments is checked first; 3 no
session id.

**On Windows.** The stamper is a bash script, run as `bash <path>`. The roots are passed to it in forward slashes,
because bash reads a backslash as an escape.
