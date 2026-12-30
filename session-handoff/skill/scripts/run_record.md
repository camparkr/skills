---
type: reference
title: run_record.py
description: Writes one run-time row per run of a close script to the close's run-times.jsonl, from that script's finally block, whatever its exit code.
tags:
- reference
- session-close
- scripts
---

# run_record.py

**Purpose.** Records how long each run of a close script took. Run times are recorded, never limited. It is a module
the scripts call, not a script run alone.

**How it is called.** Each script takes `time.perf_counter()` first thing in `main()` and calls
`run_record.record(<script>, <started>, <exit code>, <wrote>)` from a `finally` block around the whole of `main()`, so a
refused or failed run records too. `<wrote>` is the record files the run wrote, in the order written, `[]` for a run
that wrote none. A run may also name a file that another agent is to write at its step, which must exist by Finish:
`stamp_review_brief.py` names the review the reviewer writes.

**Inputs.** The script's name, its start reading and its exit code; the session id, read through
`close_stamp.read_session_id()`; the wall clock; `time.perf_counter()`.

**Outputs.** One JSON object on one line, appended to `run-times.jsonl` in `close-<session-id>/` under the temporary
folder, beside `close-stamps.yaml`. For example:

```
{"script": "close_stamp.py", "session": "11111111-2222-4333-8444-555555555555", "at": "2026-01-31T02:52:21Z", "elapsed_s": 0.035314, "exit": 0, "platform": "darwin", "python": "3.14.7", "wrote": []}
```

`wrote` holds each file relative to the repository's root where it lies inside it and absolute otherwise, with
forward slashes, and never a file of the close's scratch folder.

`complete` is absent on every row but one. `close_finish.py` calls `record(..., complete=False)` before its run-time
commit, so the row it writes of itself then carries its elapsed time so far and `"complete": false`, placed before
`wrote`. Its own complete row, written by its `finally` block, stays in the scratch file.

`counts` is an optional field after `wrote`, written by `record(..., counts=…)`. Three scripts pass it:

| Script | `counts` |
|---|---|
| `ledger_prune.py` | `{removed, fingerprinted_from_copies, already_missing, exit}` |
| `catalogue.py` | `{outcome, changed, sessions_counted, open_tasks, paths_matching_nothing, missing_projects, exit}`, or `{outcome: unrecorded (<reason>), exit}` |
| `link_check.py` | `{files, pointers, new_defects, older_defects, advisory, exit}` |

`elapsed_s` is the difference between the script's first `perf_counter()` reading and one taken just before the row is
written, in seconds to six places.

Where no session id can be read, the run belongs to no close, and the same row is printed to standard error prefixed
`run-time (unfiled): `. A row that cannot be written is printed the same way with the reason. The lookup of the session
id prints nothing of its own: where it fails, the script has already said why it cannot run, so the line is said once.

**Exit codes.** None of its own. Recording never raises and never changes the calling script's exit code.

**Windows.** The file is opened with `encoding='utf-8'` and `newline=''`, so its lines end in `\n` on every machine.
