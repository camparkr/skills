---
type: reference
title: backfill_sha.py
description: "Writes the close commit's SHA into this session's lifecycle entries, refreshes the run-time rows and commits by path."
tags:
- reference
- session-close
- scripts
---

# backfill_sha.py

**Purpose.** Writes the close commit's SHA into this session's lifecycle entries, refreshes the run-time rows and
commits by path: the close's second commit.

**How it is run.** `python3 backfill_sha.py [--clock <ISO 8601>]`, after `commit_paths.py`, `close_stamp.py close
finished`, `cost_block.py` and `session_log_entry.py`. `--clock` is for tests and needs `CLOSE_TOOLS_TEST=1`.

## A close holding a task

For each held task's lifecycle the close commit is `git log -1 --format=%h -- <lifecycle>`, the latest commit to touch
that file. Every entry of this session whose `git_commit` is `[pending]` takes it, as `"<sha>"`; another session's
`[pending]` is left. Then the run-time rows are refreshed in the primary task's lifecycle.

It then commits, in each repository of the claimed set, every claimed path that differs from `HEAD`, so the
lifecycles, with `cost_block.py`'s keys, and the session log ride this commit. The title is `Backfill the close
commit's SHA in the <primary task-id> lifecycle`. The body is `Sets git_commit in this session's lifecycle entries to
<sha>, the close commit, adds the close's cost readings and session-log entry, and refreshes the run-time rows. Second
commit of the close.`, then every `Co-Authored-By:` line of the input's commit message. Where the settings name no
cost tool, the body leaves out `cost readings and`. Where the catalogue's files, `catalogue-json` and
`catalogue-briefing`, are in the commit, the body gains
`It carries the close's catalogue, <the files>, as catalogue.py wrote it.`

Where no claimed path differs from `HEAD`, nothing is committed. Where no `[pending]` remains and `HEAD`'s title is the
backfill title, the run is a re-entry and skips.

## A close holding no task

A close holding no task, or one whose held tasks have no records, sets no SHA. The `run-times:` of the session-log
entry's handoff-cost block are refreshed ([session_log_cost.md](../scripts/session_log_cost.md)), then every claimed
path that differs from `HEAD` (the session log) is committed with the session's ledger, by path. The title is `Record
session <id's first 8>'s session log and cost readings`; the body is `Adds this close's session-log entry, with its
survey, cost readings and run-time rows, and the session's subagent ledger. Second commit of the close.` and the
attribution lines. Each names only what the commit holds: cost readings where the settings name a cost tool, the survey
where the input carries `survey-answers`, and the ledger where it is in the commit. Re-entry: `HEAD` is already that
commit, under either title, and the run skips.

## The session's ledger

Where `subagent-ledger-dir` is named, the session's subagent ledger, `<subagent-ledger-dir>/<session-id>.jsonl`, rides
the same commit, by path, where it differs from `HEAD`, so the call ids a failure row cites are in git. An absent
ledger, or one outside the repository, prints one line and does not stop the commit. The session's copies folder and
other sessions' ledgers are never committed. The commit's file-list check compares it with the claimed paths and the
ledger.

## Exit codes

| Exit | Meaning |
|---|---|
| 0 | committed, nothing to do or a re-entry |
| 1 | refused: a misshapen commit message, a held task with no lifecycle in the claimed set, a lifecycle changed between the script's read and its write or not parsing to the intended change (its bytes restored), a commit whose file list differs or `--clock` without `CLOSE_TOOLS_TEST=1` |
| 2 | cannot run |
| 3 | no session id |
