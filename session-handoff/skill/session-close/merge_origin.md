---
type: reference
title: merge_origin.py
description: "Brings the branch level with its origin in each repository the close is given, at the opening and once more before the push; aborts on a conflict and never commits a conflict marker."
tags:
- reference
- session-close
- scripts
---

# merge_origin.py

**Purpose.** Brings this branch level with its origin in the repositories it is given, so a push is not refused for
being behind and the close does not run on old scripts. No other script merges: `verify_claims.py` only fetches and
reports.

**How it is run.**

- At the opening, on its own, after `commit_session_records.py` and before `close_stamp.py procedure-read`:
  `python3 merge_origin.py`, with `--repo <folder>` for each project repository the session wrote to, named from the
  workspace root as the queue writes it. Where the merge changed the procedure the stamp hashes, the skill's
  `session-close/session-close.md`, it prints `read session-close/session-close.md again`. It takes the file's digest
  before `git merge` and after it, so it sees the change whichever repository holds the skill.
- In Finish, as `merge_origin.py --before-push`, after `commit_session_records.py` and before `push_branch.py`. It reads
  the repositories as `push_branch.py` does and takes no `--repo`. Where `push-authorised` does not hold the user's
  words with their date, said on the day of the run, it prints `merge: skipped, the push is held` and exits 0. Nothing
  is run again after this merge.

`--clock` is for tests and needs `CLOSE_TOOLS_TEST=1`.

## For each repository

1. The branch from `git symbolic-ref --short HEAD`; a detached `HEAD` is refused. Before the push, origin's branch is
   the one `push_branch.py` pushes to: where a close opened from a worktree runs on its side branch
   `close-<session-id>`, the branch `close-facts.yaml`'s `held` records for the repository, so the merge brings in what
   the push will land on. At the opening it is `HEAD`'s own.
2. A repository with no `origin` prints `merge: <repository> has no remote named origin; nothing to merge`.
3. `git fetch origin <branch>`, bounded as `close_input_check.py` bounds it. Where origin has no such branch, or
   nothing to bring in, it prints `level`. A fetch that fails is printed and nothing is merged; the push reports it if
   origin matters.
4. `merge_check.py`'s check: where this process cannot write a path of the merge, it prints the repository and each such
   path and refuses with no merge started and nothing changed; a merge begun there would stop part way and leave
   origin's new files untracked.
5. Where a merge is already in progress there, such as one another session is resolving, it starts none, leaves that
   one as it is and is refused.
6. `git merge -m <title> -m <body> origin/<branch>`, titled `Merge origin/<branch> (<short id>) into <branch>`, its body
   naming the moment of the close that made it. A conflict runs `git merge --abort` before anything else, prints each
   conflicted path and is refused: no merge is left in progress and no file with conflict markers is committed. A merge
   git will not start, such as one that would overwrite uncommitted changes, prints git's own list and is refused with
   nothing changed.

Then it lists the commits each branch is ahead of origin, so the list the user is asked about before the push exists
before the reflection is surfaced.

A conflict before the push stops Finish at this step with nothing pushed: the parent resolves it, pushes by hand
([push_branch.md](push_branch.md), After a stop at the last merge) and does not run Finish again.

## Exit codes

| Exit | Meaning |
|---|---|
| 0 | level, merged, skipped or the fetch failed |
| 1 | refused |
| 2 | cannot run |
| 3 | no session id |

It writes no file, so its run-time row's `wrote` is `[]`.
