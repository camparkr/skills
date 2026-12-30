---
type: reference
title: close_common.py
description: "The module the close's scripts share: the close's files, the proved save, git with its own exit code and the postbox entry."
tags:
- reference
- session-close
- scripts
---

# close_common.py

**Purpose.** What the close's scripts share, kept in one module so each rule has one home. It is imported, never run,
and does nothing at import.

## The close's own files

**`read_close()`.** The session id (through `close_stamp.read_session_id`), the close's scratch folder,
`close-facts.yaml`, `close-input.yaml` and `close-stamps.yaml`. Where `close-derived.yaml` exists, its values are laid
over the input where the input gives none (`merged`). It is refused as cannot run where it was read from another
version of the input.

**Dates.** `record_date(moment)` gives the date a record takes: the Sydney day where `time-zone` is
`Australia/Sydney`, else the machine's own. `sydney_date(moment)` computes the Sydney day from New South Wales's
daylight saving rule since 2008, because Python on Windows has no time-zone data. A time with no offset, or before
2008, cannot be dated and is cannot run. It never falls back to UTC.

**Paths.** `repo_file(rel)` reads a relative path against the repository's root, or from the workspace root where it
names another repository. `repo_path(text)` reads a path as the queue writes it.

## Git

`git(folder, *args)` gives git's own exit code with its output. With it: `repository_of`, `head_commit`,
`common_folder` and `place_in_repository`.

**`committed_text(path)`** gives the file as its repository's `HEAD` commit holds it, line ends as git stores them, or
None where it is in no repository or `HEAD` holds no such file. `kickoff_stamp.py` and `postbox_entry.py` replace a
kickoff or an entry the parent wrote before the close only where this shows it committed, so nothing is lost.

`has_origin(repo)` says whether the repository has a remote named `origin`. Where it has none there is nothing to
fetch, merge or push.

**`commit`, `changed`, `message_of`, `closing_entry` and `last_line`** make a commit of named paths and find the
lifecycle's closing entry. The commit's file list is read back: a commit holding anything but the changed claimed
paths, and the unclaimed paths the caller adds, is refused.

## The proved save

**`save_checked(path, first, new_text, check)`.** The file is read again just before the write and must equal its first
read; after the write `check` parses it against the intended change. A mismatch restores the original bytes, or
removes a new file, and refuses. While the records writer's overlay is on (`overlay_on`), the same checks run on the
text in memory and nothing touches disk, so the records parts run on one copy of each file and each changed file is
written once.

Under `CLOSE_TOOLS_TEST=1`, `CLOSE_TEST_APPEND` text is appended to the file named in `CLOSE_TEST_APPEND_TO` between
the two reads, to imitate another writer.

## The postbox

**`Postbox` and `Entry`.** A postbox file as its head and its entries, each the exact text it holds. An entry begins at
a `## ` heading with a `**Status:**` line before the next `## ` heading and ends where the next such heading begins. An
entry's key is `Date:` and `Task-id:`, or `Date:` and its heading where it has no `Task-id:`.

## The runners' step loop

**`run_steps(steps, clock, session_id, prefix, skip)`.** The loop `close_prepare.py` and `close_finish.py` share; their
step lists stay in each script. Each step is `python3 <paths.script(script)> <args>`, run from the repository root, its
exit code read from its own process, with `--clock <clock>` where a clock is pinned. A `close_stamp.py` step whose key
is already in `close-stamps.yaml` prints `<phase> <event> already stamped at <clock>; not stamped again`, and the loop
goes on. A step for a phase named in `skip` is not stamped. A step whose tool is not named is not run. The first
non-zero exit stops the loop: it prints `stopped at <script>: exit <code>` on standard error and returns that code.

## What a close skips

`NEEDS` is the one table of what needs a tool or a document. Finish, Prepare and the input check read it, and each
prints one line naming what it skipped (`say_skipped`): `skipped, no tool named: task records, inbox entries, session
cost, catalogue, link check`, with the names of what was left out. The line may also name `memory`, `kinds of work`
and `validation`.

| Skipped | Needs these keys |
|---|---|
| task records | `task-records-tool` |
| inbox entries, leftover briefs | `roles-dir` |
| session cost | `legacy-tools`, `harnesses-dir` |
| the ledger prune, without a line | `call-reader`, `subagent-ledger-dir` |
| catalogue | `aggregator` |
| link check | `link-check-dir` |
| memory | `gotchas`, `stamper` |
| kinds of work | `work-kinds-dir` |
| validation | `okf-validate` |

`runs(what)` asks the table. `keeps_records()` says whether a held task has records of its own; where it has none, the
close of a held task takes the path of a close holding none, and the session log is the record. `keeps_memory()` says
whether the reflection's entries go into memory files, and so whether a close needs the manifest of who wrote them;
where they do not, the session log carries the confirmed reflection. A record gives `unrecorded (no tool named)` for a
value only an unnamed tool could give.

## The uncertainties, numbered once

`numbered_uncertainties(facts, data)` gives each of the input's `flagged-uncertainties` its `u_id`: an item's own
`u-id` is kept; each new one is numbered in input order from the facts' `next-uncertainty-id` for the primary held
task, or from one above the highest carried id of that task, whichever is higher, so a carried id is never given
twice. `uncertainty_lines` renders each on one line, `- <u-id> — <claim> (why unverifiable: …; resolution path: …)`,
for the kickoff, the session log and the reviewer's brief. `disposition_lines` renders `uncertainty-dispositions` one
to a line. `envelope_uncertainties.py` records the same ids in the envelope.

## The environment

`environment()` is the record field `environment`. With no `environment-dir`, it is the operating system's name as
Python's `platform.system()` reports it. With one, it is the name of the folder there whose `machine.json` names that
system. Where two declarations name it, the one whose `workspace-root` holds the close's repository wins, and a close
in neither, or in both, refuses naming them. A system no declaration names refuses, naming it. It reads no working
directory and no input.

`declared_environment(word)` is the one check on a machine a close is told. With `environment-dir` it gives the word
where it names a declared folder, else it refuses naming the folders. With none it gives any name on one line without
brackets, else refuses:
`environment '<word>' cannot be used. Give this machine's name on one line, without brackets.`

## Shared readers

| Function | What it gives |
|---|---|
| `frontmatter`, `moment_of`, `moment` | a file's front matter, and a time as a UTC moment |
| `renamed_keys` | the input's older key names, each with the name it has now |
| `checked_branch` | the queue's `branch:` value, rewritten from this close's checkout facts |
| `queue_entries`, `held_tasks`, `invoking_figure`, `session_commits` | the queue and commits, as `close_derive.py` and `stamp_review_brief.py` read them; `Unread` where the system does not answer a field |
| `generated_by`, `session_of` | a record's writing session |
| `session_failure_files` | this session's files of failure rows |

**`session_failure_files(session_id)`.** Where `failure-rows` is named, the session's files there, one a session,
sorted. The folder is the main checkout's, from a linked worktree too. A file's name matches the session id where the
two are equal, or one is a prefix of the other and the shorter is eight characters or more. A capture log in the same
folder matches no session. `commit_session_records.py` and `stamp_review_brief.py` call it.
