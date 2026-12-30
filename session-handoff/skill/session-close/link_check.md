---
type: reference
title: link_check.py
description: "Prints the link defects that are new since the close began, in the files this close wrote."
tags:
- reference
- session-close
- scripts
---

# link_check.py

**Purpose.** Prints the link defects that are new since the close began, in the files this close wrote, so a close
sees the links it broke and is not asked to answer for older ones.

**How it is run.** `python3 link_check.py [--clock <ISO 8601>]`, after `catalogue.py` and before `backfill_sha.py`, so
the claimed set it reads is complete and its defects are printed before anything is pushed. `--clock` is for tests and
needs `CLOSE_TOOLS_TEST=1`.

## What it checks

The claimed set (`records_common.claimed_set`): the `files-written:` paths of the `reviewer-manifest` and the `wrote`
of this session's run-time rows, close briefs left out; of these, `.md`, `.yaml` and `.yml`. It reads the set, adds
nothing to it and never walks a folder. A claimed path that no longer exists prints
`link check: not checked, missing: <path>`.

Each file is checked twice at its own path: as it is now, and as its text stood at the close base. New defects are
the current messages less the base's, counted as multisets. A file with no text at the base has every defect new,
with a line saying why.

## What the tool must accept

`link-check-dir` names the folder holding `okf_linkcheck.py`. It must give `LinkValidator(<repository>)`, whose
`validate_file(<path>, text=…)` returns the defects and warnings and which counts `advisories` and
`pointers_examined`, and a `shared_tail_index()` context.

## What it prints

`link defect: <path>: <the checker's message>` for each new defect, then
`link check: <f> files, <p> pointers, <n> new defects, <o> older defects, <a> advisory (not counted)`. With nothing to
check: `link check: no markdown or YAML file this close wrote; nothing checked`, never clean. Where the checker cannot
be imported or raises, or the close's files cannot be read: `link check: not run (<reason>)`.

## Exit codes

| Exit | Meaning |
|---|---|
| 0 | checked, nothing to check or not run (recorded): it never stops the close |
| 1 | an argument refused |
| 2 | cannot run, or its own unexpected error, one line |
| 3 | no session id |

## What it records

`wrote: []`. `counts`: `{files, pointers, new_defects, older_defects, advisory, exit: 0}`, or
`new_defects: unrecorded (<reason>)` where nothing was checked or the check did not run.
