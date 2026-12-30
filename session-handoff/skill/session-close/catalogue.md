---
type: reference
title: catalogue.py
description: "Runs the catalogue's tool once for this close and records what it wrote; never stops the close."
tags:
- reference
- session-close
- scripts
---

# catalogue.py

**Purpose.** Runs the tool named as `aggregator` once for this close and records what it wrote, so the catalogue is
refreshed at every close, not in a session someone must remember.

**How it is run.** `python3 catalogue.py [--clock <ISO 8601>] [--catalogue-timeout <s>]`, after `ledger_prune.py` and
before `link_check.py` and `backfill_sha.py`. `--clock` and `--catalogue-timeout` are for tests and need
`CLOSE_TOOLS_TEST=1`.

## What the tool must accept

The script runs `python3 <aggregator> --workspace <workspace root> --repo <repository root>` from the repository root,
so a close in a worktree catalogues that worktree, never the main tree. The tool writes the two files named as
`catalogue-json` and `catalogue-briefing`. The JSON holds `meta`, `summary`, `projects`, `open_tasks`, `roles`,
`sessions` and `graph`, and no `_errors`. The script reads `sessions_counted`, `open_tasks` and
`paths_matching_nothing` from `summary`, and `project`, `kind` and `reason` from each row of
`meta.accounting.discovery`.

The tool runs as its own process group under a 60 s bound; past it the group is ended by its process id. No other
step of a close is limited; this one is, because its result can wait for the next close.

## What counts as written

Exit 0; the JSON parses and holds its keys with no `_errors`; and both files are newer than the start reading. Then it
prints `catalogue: written; sessions <n>, open tasks <n>` and a
`catalogue: missing on this machine: <project> <kind> (<reason>)` line for each catalogued path that matched nothing.
Where the two files are not both named, the tool's exit code is all there is to judge, and it prints
`catalogue: written`.

**On a failure** (an exit code, a start failure, the bound or an output that does not parse or was not written) both
files are put back byte for byte, or removed where they did not exist, `catalogue: not written (<reason>)` is printed
with the tool's first line of standard error and the script exits 0: the close goes on uncatalogued.

**Re-entry.** Where this session already has a `written` row since `close-started-at`, it prints
`catalogue: already run this close` with those counts and does not run the tool again.

## Exit codes

| Exit | Meaning |
|---|---|
| 0 | written, not written (recorded) or already run |
| 1 | an argument refused |
| 2 | cannot run, or its own unexpected error, one line |

## What it records

`wrote`: both files on success, `[]` otherwise, so they ride `backfill_sha.py`'s commit through the claimed set.
`counts`: `{outcome: written, changed, sessions_counted, open_tasks, paths_matching_nothing, missing_projects,
exit: 0}`, or `{outcome: unrecorded (<reason>), exit}`.
