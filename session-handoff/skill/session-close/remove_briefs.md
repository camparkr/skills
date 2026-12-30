---
type: reference
title: remove_briefs.py
description: "Deletes every close brief carrying a held task id, trying each and reporting each refusal."
tags:
- reference
- session-close
- scripts
---

# remove_briefs.py

**Purpose.** Deletes every close brief carrying a held task id.

**How it is run.** `python3 remove_briefs.py [--clock <ISO 8601>]`, after `verify_claims.py`. It runs where
`roles-dir` is named. `--clock` is for tests and needs `CLOSE_TOOLS_TEST=1`.

**Which files.** In the reviewer's delegation folder, `<roles-dir>/<group>/<reviewer>/delegation/`, where the briefs
are written whichever role invokes the close, since a delegation goes to the receiving role's folder:

- each file named `*-<held task id>-close-brief.md`, or a leftover `*-<held task id>-close-brief-<suffix>.md`;
- at a close holding no task, each `<date>-<reviewer>-none-close-brief.md`, or such a leftover, of this close's date,
  another date's kept.

A brief is never a claimed path, so the run's `wrote` is empty.

## Exit codes

| Exit | Meaning |
|---|---|
| 0 | every match deleted, or none to delete |
| 1 | a delete refused (every delete is tried, each refusal reported, none retried), or `--clock` without `CLOSE_TOOLS_TEST=1` |
| 2 | cannot run |
| 3 | no session id |
