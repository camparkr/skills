---
type: reference
title: commit_paths.py
description: "Copies the run-time rows into the lifecycle, then commits exactly the claimed paths, one commit per repository."
tags:
- reference
- session-close
- scripts
---

# commit_paths.py

**Purpose.** Copies this session's run-time rows into the primary task's lifecycle, then commits exactly the claimed
paths, one commit per repository.

**How it is run.** `python3 commit_paths.py [--clock <ISO 8601>]`, after `remove_briefs.py`. The parent adds
`commit-message` (`{title, body}`, both non-empty, the body ending with the attribution lines) to the input first, where
`close_derive.py` could not read it. `close_input_check.py --after-reviewer` checks its shape too. `--clock` is for
tests and needs `CLOSE_TOOLS_TEST=1`.

## For each repository

This repository first and the rest in name order:

1. **The re-entry check.** A repository is skipped, run-time rows included, where it already holds this close's commit: a
   commit titled with `commit-message.title` whose file list lies inside the claimed set, among the commits since the
   close base in this working tree and since the base the start stamp recorded in any other, or at `HEAD` where none is
   recorded. Inside, not equal, because the claimed set then holds the session log, which the close commit does not: so
   `close_finish.py` run again whole after a stop past the close commit makes no second close commit, though
   `cost_block.py` and `session_log_entry.py` have since changed claimed paths, which `backfill_sha.py` commits. Where no
   claimed path differs from `HEAD` and `HEAD`'s title is the input's, it is skipped too.
2. Where no claimed path differs and `HEAD` is another commit, it is refused.
3. The run-time rows, where the primary held task's lifecycle lies in that repository.
4. `git add -- <changed claimed paths>` (a new file cannot be committed by path alone), then
   `git commit -m <title> -m <body> -- <changed claimed paths>`. A claimed path with no change is printed
   `claimed, unchanged: <path>`.
5. After the commit, `git show --name-only --format= HEAD` must equal the changed claimed paths, plus any unclaimed file
   the caller names (`backfill_sha.py`'s ledger), or each difference is named and it exits 1. Another session's edit
   inside a claimed file still rides in with that file; only unclaimed files are kept out.

## The run-time rows

In the closing entry (the last under `lifecycle:` or `entries:` whose `session` is this one), in `handoff-cost:`,
created at the end of the entry where absent, a `run-times:` list holds one flow mapping per row, in file order, each
written by `yaml.safe_dump(row, default_flow_style=True)` so every value keeps its type. On a re-run the block is
replaced whole. The proof parses the lifecycle: the block's rows equal the JSON rows and every other key is unchanged.
`backfill_sha.py` imports `write_run_times()` to do the same.

## Exit codes

| Exit | Meaning |
|---|---|
| 0 | committed, or a re-entry |
| 1 | refused: a misshapen `commit-message`, nothing to commit that no earlier run committed, no closing entry for this session in the lifecycle, the lifecycle changed under the script or not parsing to the intended change (its bytes restored), a commit whose file list differs or `--clock` without `CLOSE_TOOLS_TEST=1` |
| 2 | cannot run: no git repository, no `close-input.yaml`, git failing or any unexpected error |
| 3 | no session id |
