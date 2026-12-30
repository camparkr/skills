---
type: reference
title: close_prepare.py
description: "Runs the half of a scripted close before the dispatches: the close's start stamp, the facts, the memory write and the reviewer's brief where the reviewer is still dispatched."
tags:
- reference
- session-close
- scripts
---

# close_prepare.py

**Purpose.** Runs its half of the close's order.

**How it is run.** `python3 close_prepare.py [--clock <ISO 8601>]`. `--clock` is for tests and needs
`CLOSE_TOOLS_TEST=1`; it is passed to every step.

## Before any step

In this order, each refusal exit 1:

1. **An ended close's folder.** Where `close-stamps.yaml` holds `close-finished`, the folder is a close that has ended;
   the message names it and the two ways on ([close_stamp.md](../scripts/close_stamp.md), An ended close's folder).
2. **The input.** `close-input.yaml` is missing: its path is named.
3. **The procedure-read stamp.** `procedure-read-sha256` in `close-stamps.yaml` must equal the sha256 of the skill's
   `session-close/session-close.md` now. With no stamp it says
   `close-stamps.yaml holds no procedure-read stamp for session-close/session-close.md; the parent runs
   close_stamp.py procedure-read …`; where the two differ, both values are named. Otherwise it prints
   `procedure-read: session-close/session-close.md matches its stamp (<sha256>)`. Run again, it needs no fresh stamp
   unless the file has changed.
4. **The reflection finished.** A close that carries a reflection must hold the `reflection-at-close-finished` stamp,
   which `close_stamp.py` refuses while the reviewer's review is not on file, so no close that reflects starts without
   its review. A reflection is the input's `reflection` where it is not blank, its `reflection-entries` where the list
   is not empty or an agent-ethics entries file for the session; a close with none of the three passes. The message
   names the missing stamp, where the reflection is and what to do: have the authored prose reviewed, then run
   `close_stamp.py reflection-at-close finished`. The stamp must also be of the reflection as it is now:
   `close_stamp.py` records the reflection's digest with it, and a stamp whose digest is another text's is refused,
   naming the reflection, the stamp's time, the review it was taken on and what to do. The digest leaves out
   `reflection-entries`, so entries written once the user has confirmed do not change it. `close_finish.py` makes the
   same check, so a reflection changed or first added after Prepare is refused there.

The input is read before the start stamp, so one that is not YAML exits 2 with no stamp taken.
`close_input_check.py` does not make the reflection check: it runs before the review, when the stamp is rightly absent.

## The steps

A constant in the script, each run with `python3` as its own process, its exit code read from that process:

| Step |
|---|
| `close_stamp.py close started`, which records the close base |
| `close_derive.py`, the input fields a script reads from the system, before the facts that check them |
| `close_facts.py` |
| `memory_write.py`, where memory files are named |
| `stamp_memory_brief.py`, only where `memory_write.py` exits 3 or the input's `m7-discovered` is true |

**The memory write.** `memory_write.py` writes the memory delta from the close's confirmed agent-ethics entries, and
the reviewer's manifest ([memory_write.md](../session-reflection/memory_write.md)). Then:

- it exits 0 and `m7-discovered` is not true:
  `close_prepare: memory_write.py wrote the memory delta and its manifest into reviewer-manifest; no brief is stamped
  and <reviewer> is not dispatched` is printed, and the run ends, exit 0;
- it exits 0 and `m7-discovered` is true (read from the input before `memory_write.py` runs): the brief is stamped for
  the hollow-pass correction alone, which an agent still makes, since finding the original verdict is judgement;
- it exits 3, no entries file: `close_prepare: no agent-ethics entries file and no reflection-entries in the input; the
  <reviewer> brief is stamped and <reviewer> dispatched as before`, and the brief is stamped;
- any other exit stops the run, `stopped at memory_write.py: exit <code>`.

Where a brief is stamped, the parent then dispatches the reviewer, sends the same brief again where the dispatch fails,
adds `reviewer-manifest` to `close-input.yaml`, and `commit-message` where `close_derive.py` could not read it, and
runs `close_finish.py`. Where none is, `reviewer-manifest` is already there, and the parent adds only
`commit-message` where it is unread.

Where no memory files are named, the run ends after `close_facts.py`: no brief is stamped and no manifest is needed.

**Skipped steps.** A step whose tool the settings do not name is left out and said
([close_common.md](../scripts/close_common.md), What a close skips).

## A stop, and running again

The first non-zero exit stops the run, which prints `stopped at <script>: exit <code>` on standard error and exits with
that code. A `close_stamp.py` step whose key is already in `close-stamps.yaml` prints
`close started already stamped at <clock>; not stamped again` and the run goes on, since `close_stamp.py` refuses a
second stamp. Every other step's re-entry is its own. So a run stopped at a step that asks the parent something is run
again whole once the parent has answered.

## Exit codes

| Exit | Meaning |
|---|---|
| 0 | every step exited 0 |
| 1 | refused before any step, or `--clock` without `CLOSE_TOOLS_TEST=1` |
| 2 | cannot run: any unexpected error, as one line with no traceback |
| 3 | no session id |
| any other | the stopping step's own code |

Its run-time row's `wrote` is `[]`: each step records its own writes.
