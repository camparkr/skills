---
type: reference
title: session_classification.py
description: Records the session's classification in the main checkout, one line a change, for the subagent-ledger skill to read.
tags:
- reference
- session-start
- scripts
---

# session_classification.py

**Purpose.** The *subagent-ledger* skill sends a session's work to an outside model only where its classification is
one that `classifications_sent` lists in that skill's configuration; without that setting, only `public` work goes.
This script records the classification at the session's start, and again when the work changes, in the form that
skill's `classification.py` reads.

**How it is run.** `python3 session_classification.py <label>`, where the label is `public`, `internal` or
`client-confidential`. It runs only where the settings file names `classification-record`.

**Output.** It appends `{"session": <id>, "classification": <label>, "at": <UTC time ending Z>}` to the file
`classification-record` names, in the main checkout, so a session in a linked worktree writes the file the ledger
reads. Where the label is already the session's last, it writes nothing and says so. It never rewrites a line.

**Kept on each machine.** Have git ignore the file: an uncommitted line in a tracked file stops every pull that brings
another. The ledger records the classification each request was sent or held under, so it keeps the audit trail. The
history of the label itself stays only in this file, on its machine.

**Exit codes.** Nothing is written on 1, 2 or 3.

- 0: written, or already in force.
- 1: refused: any other label, a bad argument, or a line of the file that is not JSON, named by its number. The ledger
  would hold every session on that line, so put it right first.
- 2: cannot run, as one line with no traceback: `classification-record` is not named, or the folder it is in does not
  exist.
- 3: no session id.

**Platforms.** Standard library and the skill's `scripts/` modules. It appends in binary, so a line ends `\n` on
Windows too.
