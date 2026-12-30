---
type: protocol
title: 'Session close from a worktree'
description: 'Opening the close from a worktree where another session''s work is in the main checkout, and its last
  steps once Finish has pushed.'
tags: [protocol, session, close, worktree]
---

# Session close from a worktree

**Trigger.** Read this in full where 'Open the close' in `session-close.md` sends you to a worktree, and again once
Finish has pushed.

Run each command as 'How to run a command' in `session-close.md` says. `<branch>` is the branch the close pushes to.

**To open the close from a worktree:**

On macOS or Linux, first run `test ! -e .git/worktrees || test -w .git/worktrees` in the main checkout. Where it exits
1, as Claude Code's sandbox can cause, no step below can run: git can neither make a worktree nor commit in one. On any
system, then run `git fetch origin <branch>` there. Where it prints `couldn't find remote ref` or `'origin' does not
appear to be a git repository`, no step below can run either: there is no `origin/<branch>` to start from. In each case
stop, and tell the user which files block the close and, where you can tell, whose they are. Where both scripts under
'Open the close' in `session-close.md` exited 0 and the user says to include the other session's lines, go on in the
main checkout from 'Then, in parallel' there. Otherwise, once the files are committed, go back to those two scripts and
run them in the main checkout.

1. In the main checkout, run
   `git worktree add --no-track <temp>/worktree-<session-id> -b close-<session-id> origin/<branch>`.
2. In the worktree, `git cherry-pick` each commit this session made that origin does not hold, such as the one
   `commit_session_records.py` has just made.
3. Carry this session's uncommitted files into it, one path at a time:
   - **a new file:** copy it;
   - **a changed file that holds only your edits:** in the main checkout, run
     `git diff HEAD --output=<temp>/carry.patch -- <path>`, then `git apply <temp>/carry.patch` in the worktree. Do not
     copy the file: origin's may be newer;
   - **a file the patch does not fit, or one that also holds another session's edits,** often the queue: make your own
     edits again by hand in the worktree's copy.
4. Read `git status --short` and `git diff` in the worktree. Every change is this session's, and nothing is staged.
5. Run those two scripts again there, then every later step. There, both print the commits ahead as unknown: for the
   push question, list them with `git log --oneline origin/<branch>..HEAD`. Where `subagent-ledger-dir` is named, set
   `SUBAGENT_LEDGER_DIR` to that folder in the main checkout. Where `call-reader` is named, set
   `SUBAGENT_LEDGER_SCRIPTS` to the folder that holds it there.

At a close holding no task, leave `push-authorised` out and push by step 2 below.

**Once `close_finish.py` has pushed:**

1. Copy from the main checkout into the worktree, over any copy there, the session's ledger, where
   `subagent-ledger-dir` is named, and each failure file `commit_session_records.py` named. There, commit by path every
   file `git status --short` lists: Finish commits only what the close claims, and every change there is this session's.
   Where that is more than those files, name the others to the user and ask for their word before step 2.
2. In the worktree, run `git push origin close-<session-id>:<branch>`. It carries those commits and the run-time commit
   `close_finish.py` made after its push or, where the push was held, the whole close. Where origin refuses it, run
   `git fetch origin`, then `git merge origin/<branch>`, and push again; on a conflict, ask the user.
3. In the worktree, check that `git ls-remote origin refs/heads/<branch>` gives the id `git rev-parse HEAD` gives, and
   that `git status --short` prints nothing. Only both together show that origin holds every edit you carried.
4. In the main checkout, read `git diff HEAD -- <path>` again for each changed file you carried, one that git tracks.
   Where it shows only the edits you carried, run `git restore -- <path>`. Delete your own copy of each new file you
   carried, one that git does not track there, the session's ledger included, where it is the same as the one you
   committed. Leave any other file, and name it in your report.
5. In the main checkout, run `git worktree remove <temp>/worktree-<session-id>`, then
   `git branch -D close-<session-id>`. In Claude Code's sandbox, `git branch -D` prints
   `could not lock config file .git/config` but still deletes the branch: carry on, and leave it out of your report. Run
   neither this step nor the one above before both checks in step 3 pass, and never remove the worktree with `--force`.

Leave the main checkout's `<branch>` as it stands: it comes level at its next pull. Where you left a changed file
there, git can refuse that pull until the file is settled: tell the user so. Where the push is held, leave the worktree
and its branch, name both in your report, and take these steps when the user gives their word.
