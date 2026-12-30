---
type: reference
title: push_branch.py
description: "Pushes every repository the close committed to, and proves each push by ls-remote."
tags:
- reference
- session-close
- scripts
---

# push_branch.py

**Purpose.** Pushes every repository the close committed to, and proves each push reached its remote.

**How it is run.** `python3 push_branch.py [--clock <ISO 8601>]`, last, so one push carries the close commit and the
backfill commit. `--clock` is for tests and needs `CLOSE_TOOLS_TEST=1`.

**What it does.** It pushes only where `push-authorised` is a mapping of `words` (the user's words authorising the push,
quoted) and `said-at` (the ISO 8601 date or date-time they were said), read by `close_facts.push_words`
([close_facts.md](close_facts.md), The push word). Absent, `false`, a bare `true` or any other shape prints
`push: held; the user has not said to push`, pushes nothing and exits 0; the close refuses the other shapes before it
runs. A word said on an earlier day than the run prints
`push: held; <user>'s word was given on <date>. Ask again today.` and exits 0 the same way. Where it pushes, it first
prints `push: on <user>'s word, said <said-at>: '<words>'`, once.

Then, for each repository the claimed set names, this repository first:

1. The branch from `git symbolic-ref --short HEAD` (a detached `HEAD` is refused), or, where that is the side branch
   `close-<session-id>` of a close opened from a worktree ([session-close.md](session-close.md), Open the close), the
   branch `close-facts.yaml`'s `held` records for that repository in a held task's queue `branch:` (none recorded is
   refused).
2. `git push origin HEAD:refs/heads/<branch>`, its own exit code read.
3. `git ls-remote origin refs/heads/<branch>` must print the hash `git rev-parse HEAD` gives, or it exits 1 naming the
   repository.

A repository with no `origin` exits 2.

## After a stop at the last merge

Where Finish stopped at `merge_origin.py --before-push` on a conflict, nothing is pushed, and Finish is not run again.
The parent runs each remaining script by hand:

1. In the repository `merge_origin.py` named, run `git merge origin/<branch>`, correct the files in conflict, `git add`
   those files alone and commit the merge.
2. Run `python3 <skill>/session-close/merge_origin.py --before-push` until it exits 0, so each other repository is level.
3. Run `python3 <skill>/session-close/push_branch.py`. It pushes on the user's words of that day and proves each push.
4. Run `python3 <skill>/session-handover/session_start_prompt.py`. It prints the prompt Finish had not reached.
5. Once the prompt is printed, delete the close folder, `close-<session-id>/` under the temporary folder. A later close
   of the same session is refused while it stands.

A stopped Finish keeps the close folder these scripts read; only exit 0 sweeps it, which a close pushed by hand never
reaches. The run times of these last steps are not committed.

## Exit codes

| Exit | Meaning |
|---|---|
| 0 | held, or every push proved |
| 1 | refused: a detached `HEAD`, `git push` failing (git's message named), a remote head that does not equal local `HEAD` after a push git reported done or `--clock` without `CLOSE_TOOLS_TEST=1` |
| 2 | cannot run: no git repository, no `close-input.yaml`, a repository with no `origin` or any unexpected error |
| 3 | no session id |
