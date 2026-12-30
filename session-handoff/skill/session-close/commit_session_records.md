---
type: reference
title: commit_session_records.py
description: "Commits this session's own failure rows and its own close report, and nothing of anyone else's; the one close commit made with no pathspec."
tags:
- reference
- session-close
- scripts
---

# commit_session_records.py

**Purpose.** Commits this session's failure rows and its close report, and nothing of anyone else's. The rows are in two
places: the session's own files in the folder named as `failure-rows`, and the ledger named as `failure-ledger`.
`close_common.commit` commits whole files by path, which would take other sessions' rows, so part of a file needs its
own staging.

**How it is run.** `python3 commit_session_records.py [--clock <ISO 8601>]`, at the opening before `merge_origin.py`,
and in Finish after `queue_clear.py`. It is also the way to commit failure rows when you report, sync and hand over: the
failure ledger is never committed by path. `--clock` is for tests and needs `CLOSE_TOOLS_TEST=1`.

**At the opening** (no close started yet) it first prints `settings: session-handoff.json`, or
`settings: none; records go in session-handoff/`, and, where `close-notes` is named, `read next: <path>`.

## What it commits

- **The ledger's rows.** Where `failure-ledger` is named, the lines of the working ledger that are not in `HEAD`'s
  version, counted as a multiset, whose parsed `session_id` or `session` is this session's. A line that does not parse is
  left alone and named. The staged text is `HEAD`'s bytes plus those lines in file order, put in by
  `git hash-object -w --stdin` and `git update-index --cacheinfo`. Other sessions' rows stay in the working tree,
  uncommitted.
- **The session's failure files.** Where `failure-rows` is named, the agent-ethics writer keeps each session's rows in a
  file of its own, `<failure-rows>/<session id>.jsonl`, in the main checkout. Each of this session's that
  `git status --porcelain` shows as changed or untracked is added whole, because every line in it is this session's. The
  capture log beside them is never read or committed.
- **In a linked worktree** none of the session's failure files is committed, even where the worktree holds a copy: the
  main checkout's file is the one still being written. The script names each as not committed yet and says what to do,
  and its exit code does not change. The file is copied into the worktree once `close_finish.py` has pushed
  ([session-close-worktree.md](session-close-worktree.md)).
- **The report.** Each file under `close-reports` that `git status --porcelain` shows as changed or untracked and whose
  front matter's `generated.by` ends `/<session id>`, with that folder's `index.md` where it is changed and a report of
  this session's goes in. It is read, never given: there is no input field for it.

## The commit

Before it, `git diff --cached --name-only` must be empty, or it exits 1 naming what is staged. It is the one close commit
made with no pathspec, because git has no by-path form for part of a file. After it,
`git show --name-only --format= HEAD` must equal the paths intended, or it exits 1 naming each difference. The title is
`Record session <first 8>'s failure rows and close report`, with a body and the input's `Co-Authored-By` lines where an
input exists. The title, the body and the printed line name only what the commit holds: `failure rows` alone where there
is no report, `close report` alone where there are no rows, and in the line `session records: committed …` only the
counts above zero. With nothing to commit it says so and exits 0, so a re-run does nothing.

`wrote` stays `[]`. A path there joins the claimed set, and `commit_paths.py` would then commit the whole ledger, other
sessions' rows with it.

## Exit codes

| Exit | Meaning |
|---|---|
| 0 | committed, or nothing to commit |
| 1 | refused: something already staged, a commit whose file list is not the paths intended or `--clock` without `CLOSE_TOOLS_TEST=1` |
| 2 | cannot run: no git repository, git failing or any unexpected error |
| 3 | no session id |
