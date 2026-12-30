---
type: reference
title: verify_claims.py
description: "Checks the close's claimed files before anything is committed: fetch and conflicts, paths, kickoff pointers, validation and minted ids; writes nothing."
tags:
- reference
- session-close
- scripts
---

# verify_claims.py

**Purpose.** Checks the close's claimed files before anything is committed, and writes nothing.

**How it is run.** `python3 verify_claims.py [--clock <ISO 8601>]`, after the postbox and kickoff scripts and before
`commit_paths.py`. `--clock` is for tests and needs `CLOSE_TOOLS_TEST=1`.

## The claimed set

`records_common.claimed_set` ([records_common.md](../scripts/records_common.md), What else it holds) is every path the
`reviewer-manifest`'s `files-written:` names, then every path in the `wrote` field of this session's run-time rows.
Close briefs are never in it.

- `files-written:` is one line split at `; ` outside round and square brackets, or one `- <path>` per line straight
  beneath an empty `files-written:`. `none` or `[]` with nothing beneath is legal, for a dispatch that wrote no file.
- Each trailing bracketed note is removed, its brackets matched by balance, so a note quoting a bracketed heading
  leaves nothing on the path. A list item naming several paths, `a, b, c`, is split where every part names an existing
  path, a part with no folder read in the first part's folder; otherwise it stays one path and is refused as missing.
- Text in any other form is refused, naming the dispatch, the line and the two forms: no `files-written:` line at all; a
  key spelt, emboldened or indented otherwise; a blank line, a bare path or a `*` or numbered item beneath an empty
  key; or anything beneath a key line that names its paths, `none` or `[]`.
- A manifest path names a file in any repository under the workspace root, a project worktree included: absolute,
  relative to the repository or from the workspace root (`projects/<repo>/…`). A path outside the workspace root is
  refused before any fetch. A relative path is read against the repository's root, or from the workspace root where that
  reading names nothing and its first part is a folder of the workspace root that the repository does not hold.
- Each path's repository is `git -C <folder> rev-parse --show-toplevel`, so a worktree is fetched, committed,
  backfilled and pushed on its own checked-out branch.
- A task's lifecycle is the one claimed path `records_common.is_record_path` reads as it, and its envelope likewise.

`reviewer-manifest` is checked first: `{agent-ids, manifest}`, `agent-ids` a non-empty list, one id per dispatch in
order, and `manifest` the last dispatch's. A mapping keyed by a dispatch letter, a single `agent-id` and the older key
`lane-manifests` are refused, the last naming the new one. The manifest's first line is
`<reviewer> manifest — <this session id>`, with a note allowed after the id; the older `Lane manifest — B — …` is
refused, naming it. Its `status:` is read by its first word, `complete`, so `complete, with one item deferred (…)`
passes and its whole line reaches the session log with the manifest.

**No elapsed time in a manifest.** A line whose key begins `elapsed`, however spelt, is refused:
`<key> is the close's to derive; remove that line (session_log_entry.py derives it from the ledger)`. It is first met at
`close_input_check.py --after-reviewer`; the parent removes that one line, records it in the close report and does not
dispatch again. A number inside a `notes:` sentence is not a field and is not read.

## The guard on the constitution

Where `constitution-dir` is named, a claimed path under it, from a manifest or a run-time row, is refused as the set is
read, naming the path and its claimant: only a person changes its text. It comes before the fetch and every other check,
and every script that reads the set refuses the same way, so `commit_paths.py` never commits such a path. The folder is
also the same folder in the main tree under the workspace root, which an absolute path may name from a worktree. The
write stays in the working tree for the parent to undo.

## The hollow-pass gate

Where the input's `m7-discovered` is true, a correction to how checks are made must reach every file it names. The
reviewer's manifest carries one line, `hollow-pass: made — <path>; <path>; …` or
`hollow-pass: deferred — <each site and whether it applies>` (an em dash, en dash or hyphen after the word). It runs
before the fetch and refuses with `hollow-pass correction required but not made`, followed by what is missing, where:

- the line is absent, or reads as neither `made — …` nor `deferred — …`;
- `made` names no file; a part after `made` names no file, which is refused quoting it and saying that the line takes
  paths only and any explanation belongs on the manifest's `notes:` line; or a file it names is not in the claimed set.
  The parts are read as `files-written:` is. Nothing guesses which words are prose: a part is a path where it names a
  file;
- `deferred` names no postbox site, a path ending `<roles-dir>/<group>/<role>/postbox/open.md` (either slash), or names
  one that is not claimed. Only the postbox paths of a deferral are checked: its other sites may be named as not
  applying, so their files need not be written.

The line's reading, all but the claimed-set check, is in `hollow_pass_named`, which `close_input_check.py
--after-reviewer` calls too, so a line in the wrong form is caught before `close_finish.py` runs. The reviewer is told
the form in its brief. The reviewer judges whether the correction is whole; the script checks what is mechanical. Where
`m7-discovered` is not true, or no memory files are named, nothing is read and a stray `hollow-pass:` line is ignored.

## The checks, in order

1. `git fetch origin` in every repository of the set; a failed fetch exits 2. A repository with no `origin` prints
   `fetch: <repository> has no remote named origin; not fetched`. Then any path `git status --porcelain=v1` lists as
   unmerged, or a merge or rebase in progress, is refused, listing them, before anything else runs.
2. Every claimed path exists and lies in a repository, or the path and its claimant are named. Every claimed `.yaml`
   and `.yml` file parses, or the file, the parser's line and its claimant are named, so a broken record never reaches a
   commit.
3. The kickoff pointer of each queue entry `queue_upsert.py` writes (the held tasks, the follow-on and the
   completed-on-ruling tasks) is null or names a file.
4. Where `okf-validate` is named, that tool is run once with every claimed `.md` as arguments, from the repository
   root; any exit but 0 refuses, with its output printed.
5. For each store (the `gotchas` and `lessons` files, and the invoking role's `standing-rules.md` and
   `memory-<role>.md`), an id the working tree holds and the close base did not is minted this close, read from git,
   never from a manifest; one the fetched tip `refs/remotes/origin/<branch>` also holds is a duplicate. With no fetched
   tip: `ids: no fetched tip for <branch>; not checked`. Where that tip is already in
   `HEAD`'s history, nothing can collide, and it says so. A project's lessons file is not checked.

The checks of a project checkout run before the queue is written
([queue_upsert.md](../session-handover/queue_upsert.md)).

## Exit codes

| Exit | Meaning |
|---|---|
| 0 | every check passed; the claimed set printed |
| 1 | refused |
| 2 | cannot run, a failed fetch among the reasons |
| 3 | no session id |
