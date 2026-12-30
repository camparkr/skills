---
type: reference
title: envelope_calls.py
description: Copies the session's calls to other agents and services into the envelope, and puts the calls it could not class in the close's output.
tags:
- reference
- session-close
- scripts
---

# envelope_calls.py

**Purpose.** Records in the task's envelope the calls this session made outside itself, as the *subagent-ledger* skill
kept them.

**How it is run.** As a part of [records_write.py](records_write.md), after `envelope_uncertainties.py`.
`python3 envelope_calls.py` runs it alone. It runs the tool `calls-adapter` names, with `--session <id> --until
<close-started-at> --json`, with `--since` unless the facts read `none`, and with `SUBAGENT_LEDGER_SCRIPTS` set to the
folder of the tool `call-reader` names.

**What it writes.** `research_calls` and `agent_calls` at the top level, every printed entry copied, two printed alike
included. An entry counts as already written only where this close wrote it. For each key the script compares entries
whole, and writes the printed list less what the file already holds beyond its state at the close's start. So an
earlier close's identical entry never suppresses this close's, and a run again adds nothing.

The current phase block's notes gain the `count_check` line, as one line of JSON, where the tool exits 4. Where the
session ran in Codex they gain a note on what the ledger cannot see there.

**Calls it could not class.** The `uncertain` list goes to `uncertain-calls.json` in the close's scratch folder, never
to the envelope, as the tool printed it. The script prints its count and its path, for the close report.

**No ledger for the session.** Where the tool exits 3, `research_calls` and `agent_calls` each gain one entry under the
key `unrecorded`: `{ledger_line: 'unrecorded (<reason>)', notes: 'no calls recorded for session <id> at the close
started <close-started-at>'}`. The current phase block's notes gain ` Calls (session <id>): unrecorded (<reason>).` The
script prints `calls: unrecorded (<reason>)` and exits 0, and the close goes on. The reason is the tool's standard
error on one line, less a leading `calls: `. Nothing is written twice.

**A run again.** Where this script, or `records_write.py`, has a run-time row with exit 0 since `close-started-at`, it
prints `calls already written this close` and the uncertain line, and does not run the tool again.

**Exit codes.** 0 written or already there, the tool's 3 included; 1 refused, nothing written; 2 the tool exited 1 or
2, or the script cannot run, as one line with no traceback; 3 no session id.
