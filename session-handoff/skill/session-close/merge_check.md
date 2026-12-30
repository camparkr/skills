---
type: reference
title: merge_check.py
description: "Says whether a merge of a branch's origin can be written by this process, and names each path that stands in the way; leaves nothing changed and fetches nothing."
tags:
- reference
- session-close
- scripts
---

# merge_check.py

**Purpose.** Says whether a merge of a branch's origin can be written here, and names what stands in the way. A merge
that reaches a path this process cannot write, such as one a sandbox protects, stops part way: git resets the working
tree and dies before it puts uncommitted changes back. So the check comes before the merge.

**How it is run.** `merge_origin.py` calls `merge_check.blocked(repo, upstream)` for each repository that is not level,
before `git merge`. As a command, `python3 merge_check.py [--repo <folder>]...`: each `--repo` is a repository's
folder, absolute or from the working folder; with none, it reads this repository. It reads each repository's branch
against `refs/remotes/origin/<branch>` as last fetched, so a caller fetches first.

**What it does.** It lists each path that differs between the merge base and the upstream, as
`git diff --no-renames --name-only` gives them, so a rename counts at both its paths. A path stands in the way where
this process cannot write it: the file itself, where it exists, or the nearest existing folder above it. Git writes a
merge by replacing files in their folders, so a folder that cannot be written stops it as surely as a file. It prints
one line for each such path, or that the repository is clear. It leaves nothing changed and fetches nothing. Windows
does not say whether a folder can be written, so there the check makes an empty file in it and removes it.

## Exit codes

| Exit | Meaning |
|---|---|
| 0 | every repository is clear |
| 1 | refused: a detached `HEAD`, a `--repo` that names no repository or a path in the way |
| 2 | cannot run: no merge base, no `refs/remotes/origin/<branch>` yet or an unexpected error, as one line with no traceback |

It reads no session id, and leaves no file and no run-time row, because it needs no close in progress.
