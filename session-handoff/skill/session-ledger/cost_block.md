---
type: reference
title: cost_block.py
description: Writes the close's cost keys, once, into the closing entry's handoff-cost in the primary held task's lifecycle.
tags:
- reference
- session-close
- scripts
---

# cost_block.py

**Purpose.** Records what the close cost, in tokens and time, in the primary held task's lifecycle. It is skipped where
`task-records-tool`, `legacy-tools` or `harnesses-dir` is not named.

**How it is run.** `python3 cost_block.py`, after `commit_paths.py` and `close_stamp.py close finished`, and before
`session_log_entry.py` and `backfill_sha.py`, which commits what it writes.

**A close holding no task.** It prints `cost: no task: the session-log entry carries the cost keys
(session_log_entry.py)` and writes nothing. `session_log_entry.py` calls this script's `composed`, there and where task
records are not kept, so the keys are composed one way at both places.

**Reads.**

- The `close-started` and `close-finished` stamps. No `close-finished` exits 1.
- The reviewer dispatch's `agent-ids`, from the input's `reviewer-manifest`.
- The facts' `tokens.session-totals`, `tokens.parent-tokens-before-close` and `tokens.command`.
- One call of `close-cost.py`, in the folder `legacy-tools` names, with `<session-id> <close-started-at> <reviewer>=<id>
  … --until <close-finished> --harnesses <harnesses-dir>`, and the same call with `--json` for the numbers. Every id of
  an agent dispatched twice is passed under the one label. A non-zero exit is exit 2. A label whose row does not carry
  exactly the ids given exits 1, naming them.

`<reviewer>`, here and in the keys, is the settings' `reviewer` as one lower-case word.

**The keys**, in this order. They go above `run-times:` in the closing entry's one `handoff-cost`, or in a
`handoff-cost` created at the entry's end where there is none.

| Key | Value |
|---|---|
| `harness`, `harness-version`, `declaration-verified` | as `close-cost.py` printed them |
| `close-started-at`, `close-completed-at` | the two stamps |
| `<reviewer>-invoked` | `true` |
| `<reviewer>-invocation-path` | `scripted` |
| `parent-tokens-before-close` | the facts' block |
| `window`, `models` | as printed |
| `session-totals` | as below |
| `parent-close-phase-tokens`, `<reviewer>-dispatches`, `<reviewer>-totals` | as printed |
| `cost-note` | the call's note lines, then `Every close step but the <reviewer> dispatch: scripts, no model.` and `dispatch-block-comparison: not applicable: a scripted close stamps no dispatch block.` |

A block copied as printed is inserted as its own lines, indented to the entry.

**No reviewer dispatched.** Where `memory_write.py` wrote the memory in the dispatch's place, no row is asked for it.
`<reviewer>-invoked` is `false`, and `<reviewer>-dispatches` and `<reviewer>-totals` read
`none (memory_write.py wrote in the dispatch's place)`. The first added note line reads `Every close step: scripts, no
model; no <reviewer> dispatch ran (memory_write.py wrote in its place).`

**`session-totals`.** For each of the four counters: the facts' totals before the close (the parent and every subagent
up to `close-started-at`), plus the parent's close phase and its dispatches' totals, from `close-started-at` to
`close-finished`. A counter that is not a number in any of the readings is `unrecorded (<which reading lacks it>)`,
since a partial sum would read as the whole. `basis` joins the readings' bases, and `composed-from` names the readings.

Where the parent took no turn in the close window, its close phase gives no number. `session-totals` is then the totals
before the close plus the dispatch rows read in the window, so nothing read in the close is dropped, and
`composed-from` names the sources and the absent one, with `close-cost.py`'s reason.

**Absent counters.** `close-cost.py` prints a counter it cannot read as `unrecorded (<kind>: <reason>)`, which does not
parse as YAML. `parent-close-phase-tokens` and `<reviewer>-totals` are then written from the `--json` reading, each
absent counter with its reason. Any other printed key that does not parse exits 2, naming it.

**Without the cost tools.** `composed`, called for the session log, gives `harness`, `models` and `session-totals` as
`unrecorded (no tool named)`, and the two times.

**The save.** The lifecycle is read again just before the write. After it, the parse must equal the lifecycle before
plus exactly these keys in the one `handoff-cost`, every other value unchanged, or the original bytes are restored and
the script exits 1. A second `handoff-cost` key is never written.

**A run again.** A key already present with the value this run would write is skipped. One present with another value
exits 1 naming it, and nothing is written.

**Exit codes.** 0 written, or every key already there; 1 refused, nothing written; 2 cannot run, as one line with no
traceback; 3 no session id. The run-time row's `wrote` holds the lifecycle where the script wrote it.
