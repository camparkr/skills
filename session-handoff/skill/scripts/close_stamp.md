---
type: reference
title: close_stamp.py
description: Stamps a close phase's start or finish from the clock into close-stamps.yaml, and at the close's start records the close base from git.
tags:
- reference
- session-close
- scripts
---

# close_stamp.py

**Purpose.** Takes every time a close records from the clock, so none is typed by hand: the close's start and finish,
and the moments of `reflection-at-close`. At `close started` it also records the close base, the commit the close
measures changes from.

## Usage

```
python3 close_stamp.py <phase> started|finished [--clock <ISO 8601>]
python3 close_stamp.py reflection-at-close surfaced [--clock <ISO 8601>]
python3 close_stamp.py procedure-read [--clock <ISO 8601>]
```

A phase is lower-case words joined by hyphens, such as `close` or `reflection-at-close`. Each stamp is taken once,
except as said below for `procedure-read` and `reflection-at-close finished`. `finished` needs `started`.

## The surfaced stamp

`reflection-at-close surfaced`, taken as the parent puts the reflection to the user, records
`reflection-at-close-surfaced`. Before it the parent composed; after it the user read and confirmed, so the user's own
time can be told from the session's. It is refused for any other phase, before `started`, after `finished` or a second
time. `session_log_entry.py` writes the two parts in the entry's elapsed block.

## The review gate

`reflection-at-close finished`, which every path stamps, is refused while the reviewer's review of the close's prose is
not on file. `surfaced` does not check it. The review's path is the one `stamp_review_brief.py` set: the path ending
`-close-review.md` in the `wrote` of that script's latest run-time row with exit 0. Where no such row exists, the
refusal names `stamp_review_brief.py`; where the file is absent, it names the path.

## What was reviewed, and on which review

With `reflection-at-close-finished` the script writes two more keys, so that a later reflection cannot pass on an
earlier one's review:

- `reflection-at-close-sha256`: the digest of the reflection as reviewed (`memory_common.reflection_digest`). It covers
  the input's `reflection`, stripped, and the amendment records of the session's agent-ethics entries file. It leaves
  out `reflection-entries`, because the parent writes them once the user has confirmed.
- `reflection-at-close-review`: the path of the review it was finished on.

`reflection-at-close finished` may be taken again only where the reflection has changed since and the review on file is
another one. It then replaces its three keys. With the reflection unchanged it is refused as already stamped. Changed
and still on the first review, it is refused, and the message says to stamp the brief again and have the changed prose
reviewed. `close_prepare.py` and `close_finish.py` compare the digest with the reflection's as it is then.

## An ended close's folder

Where `close-stamps.yaml` holds `close-finished`, every stamp is refused, `procedure-read` among them, and nothing is
written. The folder holds that close's base, facts and run-time rows, so a second close begun in it would record the
first one's figures. The message names the folder and the two ways on: go on with that close where it still has a step
to run, or delete the folder and open this close from its first step. `close_prepare.py` and `stamp_review_brief.py`
refuse there too, through `refuse_ended`. Finish deletes the folder at exit 0; a close pushed by hand deletes it last
([push_branch.md](../session-close/push_branch.md)).

## The procedure-read stamp

`procedure-read`, with no `started` or `finished`, is taken as the parent opens the skill's
`session-close/session-close.md`, which the script finds in the step folders beside its own. It records
`procedure-read`, the clock, and `procedure-read-sha256`, the sha256 of the file's bytes then. The stamp covers that
file alone: the other steps' procedures are read when their step is reached. `close_prepare.py` refuses a close whose
stamp is missing or whose sha256 differs from the file's now.

Taken again for the same version, it writes nothing, prints
`procedure-read already stamped at <clock> for this version …; not stamped again` and exits 0. Taken again after the
file changed, it replaces both keys: the whole file is written once and must parse to the document with the new values,
or its bytes are restored.

## Inputs

- The clock. `--clock` pins the time for a replay and is refused unless `CLOSE_TOOLS_TEST=1`.
- The session id. Where `harness-contract` is named, it is read through that tool, from the harness's declared
  self-identification: the tool must give `caller_session(environ=…, directory=<harnesses-dir>)`, returning a mapping
  whose `caller_session` is the id, or is itself a mapping with a `reason`. With none, it is `SESSION_HANDOFF_ID`, else the one of
  `CLAUDE_CODE_SESSION_ID` and `CODEX_THREAD_ID` that is set.
- For the close base, `git rev-parse HEAD` in this repository.

Nothing else is accepted.

With no `harness-contract`, a session id that cannot be read prints one of these after `close_stamp.py: absent: ` and
exits 3:

- `No session id found. Set SESSION_HANDOFF_ID to one value for the whole session, then run this again.`
- `CLAUDE_CODE_SESSION_ID and CODEX_THREAD_ID are both set. Set SESSION_HANDOFF_ID to this session's id, then run this again.`

A session id that cannot name a folder is refused.

## Outputs

`close-stamps.yaml` in `close-<session-id>/` under the temporary folder, of which this script is the only writer. Each
stamp is one key, `<phase>-started` or `<phase>-finished`, holding the UTC time to the second with a `Z`.
`close started` adds `close-base`, and `repository-bases`: the `HEAD` of every working tree the close looks in, keyed by
its resolved path (`paths.tree_heads`), which `records_common.py` and `commit_paths.py` read as each other working
tree's base. A tree with no commit is left out. A second `close started` is refused, and `close_prepare.py` run again
skips it, so the recorded bases stand. For example:

```
reflection-at-close-started: '2026-01-31T04:38:26Z'
reflection-at-close-finished: '2026-01-31T04:44:37Z'
close-started: '2026-01-31T04:47:00Z'
close-base: b14e02d5ae1cb54332884ca7e569bea0586b645c
```

The write is checked by parsing: the file is read again just before writing and must not have changed; after writing it
must parse to the document before plus the new keys, or the original bytes are restored and the script exits 1.

## Every fault together

`Refused`, which the close's scripts raise, carries `faults`, the list of faults it names: one or several. `Faults`
collects them: a check runs each field's tests in `with faults.field():`, where a `Refused` ends that field only, and
`faults.done()` raises one `Refused` naming them all, joined by `; `. `close_input_check.py` prints each on its own
line.

## Exit codes

| Exit | Meaning |
|---|---|
| 0 | written and printed |
| 1 | refused, nothing written: a phase stamped twice, `finished` with no `started`, `reflection-at-close finished` with no review on file or taken again without a changed reflection and another review, any stamp in the folder of a close that has ended, `--clock` without `CLOSE_TOOLS_TEST=1`, an argument refused or a file that changed or did not parse |
| 2 | cannot run: no git repository, bad settings, the harness contract will not load, the procedure cannot be read or an unexpected error |
| 3 | a declared absence: no session id can be read |

Every run, whatever its code, records its run-time row through `run_record.py`.

An exception the script does not raise on purpose, a failed import among them, ends the run with exit 2 and one line
on standard error, `<script>: cannot run: unexpected <type>: <message> (<file>:<line>)`, never a traceback.
`KeyboardInterrupt` keeps Python's own handling.

**Windows.** The temporary folder is Python's (`TEMP` or `TMP`).
