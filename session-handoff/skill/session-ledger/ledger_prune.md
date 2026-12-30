---
type: reference
title: ledger_prune.py
description: Runs the subagent ledger's prune of this session's copies, and records what it did.
tags:
- reference
- session-close
- scripts
---

# ledger_prune.py

**Purpose.** Runs the *subagent-ledger* skill's prune of the copies it kept of this session's calls. The step is
skipped, without a line, where `call-reader` or `subagent-ledger-dir` is not named.

**How it is run.** `python3 ledger_prune.py`, after `session_log_entry.py` and before `backfill_sha.py`, so the line the
prune writes in the ledger goes into the same commit as the ledger. It runs the tool `call-reader` names with
`--session <id> --ledger <the ledger's folder> --prune`.

**By the reader's exit code.**

| The reader exits | The script prints | The script exits |
|---|---|---|
| 0 | `ledger prune: removed <n>, fingerprinted <n>, already missing <n>` | 0 |
| 3, no ledger file or no call recorded | `ledger prune: not run: <reason> (calls.py exit 3)` | 0, so the close goes on |
| 1 or 5, refused | `ledger prune: halted: calls.py --prune exited <n>: <reason>` | 1 |
| 2 or 6, could not run or did not finish | the same line | 2 |
| any other code | that it cannot run | 2 |

An exit of 1 or 2 stops `close_finish.py` before the backfill commit.

**What it records.** `counts` in its run-time row: `{removed, fingerprinted_from_copies, already_missing, exit}`.
`wrote` names the ledger where its bytes changed and it lies in the repository.

**Its own exit codes.** As the table says; also 1 for an argument refused, 2 where it cannot run, as one line with no
traceback, and 3 for no session id.
