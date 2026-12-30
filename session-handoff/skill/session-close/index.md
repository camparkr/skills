---
type: index
title: "The close step: scripts and documents"
description: "One row per script and each procedure of the close step in session-close/, with what each does."
tags:
- index
- session-close
- scripts
---

# The close step: scripts and documents

The close step is the spine: it checks the input, derives the facts, runs the steps before and after the review, and
commits and, on the user's word, pushes.

| Script | One job | Document |
|---|---|---|
| `commit_session_records.py` | commits this session's own failure rows and its own close report, and nothing of anyone else's; the one close commit made with no pathspec, because git has no by-path form for part of a file | [commit_session_records.md](commit_session_records.md) |
| `merge_origin.py` | brings the branch level with its origin in each repository it is given, at the opening and once more before the push; on a conflict it aborts the merge and stops | [merge_origin.md](merge_origin.md) |
| `merge_check.py` | says whether a merge of a branch's origin can be written by this process, and names each path that stands in the way; `merge_origin.py` calls it before it merges | [merge_check.md](merge_check.md) |
| `input_lookups.py` | prints what a parent looks up by hand before it writes the input: the kinds of work, the task's open uncertainty ids and the role's last recorded stage | [input_lookups.md](input_lookups.md) |
| `close_input_check.py` | checks the close input once, before any close script runs, and lists every problem the owning scripts would refuse, by calling their own check functions; run by the parent at the input check and again after a reviewer dispatch | [close_input_check.md](close_input_check.md) |
| `close_prepare.py` | runs the close's steps before the dispatch: the start stamp, the facts, the memory write, and the reviewer's brief where that dispatch still runs | [close_prepare.md](close_prepare.md) |
| `close_derive.py` | reads from the system the close-input fields a script can read (held tasks, each item's kickoff-home, the session's output and artefact from its commits, the commit message) and writes each with its source, or why it could not, to `close-derived.yaml`, which every reader lays over the input | [close_derive.md](close_derive.md) |
| `close_facts.py` | derives every fact a close can read into `close-facts.yaml`: the session, the held tasks and their fields from the queue, the task summaries, one bounded token reading and the models | [close_facts.md](close_facts.md) |
| `close_finish.py` | runs the close's steps after the dispatch, from the records scripts to the session-start prompt, then commits the last run times, unpushed | [close_finish.md](close_finish.md) |
| `verify_claims.py` | checks the claimed files before any commit: fetch and conflicts, paths, kickoff pointers, validation and minted ids; holds the claimed set; writes nothing | [verify_claims.md](verify_claims.md) |
| `remove_briefs.py` | deletes every close brief carrying a held task id | [remove_briefs.md](remove_briefs.md) |
| `commit_paths.py` | copies the run-time rows into the lifecycle, then commits exactly the claimed paths, one commit per repository | [commit_paths.md](commit_paths.md) |
| `backfill_sha.py` | writes the close commit's SHA into this session's lifecycle entries and commits by path | [backfill_sha.md](backfill_sha.md) |
| `catalogue.py` | runs the catalogue's tool once for this close and records what it wrote; never stops the close | [catalogue.md](catalogue.md) |
| `link_check.py` | prints the link defects new since the close began, in the files this close wrote; never stops the close | [link_check.md](link_check.md) |
| `push_branch.py` | pushes every repository the close committed to and proves each push by `ls-remote`, or says that the push is held | [push_branch.md](push_branch.md) |

| Document | What it holds |
|---|---|
| [session-close.md](session-close.md) | The order of the whole close, and how the parent runs its scripted steps. |
| [session-close-worktree.md](session-close-worktree.md) | The close opened from a worktree, and its last steps once Finish has pushed. |
| [datum-destinations.md](datum-destinations.md) | The one place each record of a close is written where the settings name nothing, and who writes it. |
