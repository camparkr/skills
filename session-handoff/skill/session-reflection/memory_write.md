---
type: reference
title: memory_write.py
description: 'Writes the reflection''s confirmed entries into the memory files, in place of a reviewer dispatch, with the manifest that dispatch would return.'
tags:
- reference
- session-close
- scripts
---

# memory_write.py

This step is skipped where the settings file, `session-handoff.json`, names no memory files: it needs both `gotchas` and
`stamper`. The session log then keeps the confirmed reflection.

**Purpose.** Writes the reflection's confirmed entries as gotchas, lessons, role memory, standing rules, project
lessons and quarantine entries, with the survey's key learning. The deciding is done before the close: the user
confirms each item and its destination at the reflection. What is left is adding text in a known form to known files,
which a script does faster than a reviewer and in one form.

**How it is run.** `python3 memory_write.py`, a step of `close_prepare.py`, after `close_facts.py`. `--entries <file>`
names the entries file where it is not found as below. `python3 memory_write.py --pair <lesson id> <gotcha id>` runs
outside any close: see [Pairing alone](#pairing-alone).

What each entry must carry, and the form each destination takes, is in [memory-fields.md](memory-fields.md).

## Where the entries come from

**The entries file** the *agent-ethics* skill keeps for the session, the first of these that applies:

1. `--entries`
2. the `entries_folder` of the configuration `AGENT_ETHICS_CONFIG` names
3. the `entries_folder` of the configuration `ethics-config` names
4. the folder `ethics-entries-dir` names, `.agent-ethics/` by default.

Where `AGENT_ETHICS_CONFIG` is not set and the folder at 3 holds no file for the session, the folder at 4 is looked in
too, since the skill writes there when the variable is unset. The first file found is used, and the output says where.
The newest close in the file must be confirmed: one drafted or incomplete is refused.

Its confirmed entries are read in number order with their amendments applied, the latest winning. An amendment may
change `description`, `mode`, `evidence`, `rule_that_should_have_fired`, `counterweight` and `destination`, and
`workspace` key by key. So nothing is written from text since replaced. A rejected entry, and one whose destination is
`none`, is named in the manifest's `notes:` and not written.

**The input's `reflection-entries`,** where there is no entries file, as where the skill is not installed. The parent
puts each item the user confirmed in chat there, one mapping an item. Each is numbered by its place in the list and
written as a confirmed entry is. `close_facts.py` runs the same checks at the input check, so `close_input_check.py`
names every missing piece in one run. The manifest's notes name the input as the source.

**Neither.** Exit 3, and the close dispatches the reviewer to write the memory.

## Pairing alone

`--pair <lesson id> <gotcha id>`, as often as needed, pairs entries that already exist and reads no close. Each gains
the line naming the other, where no line of that label names it already. Run again, it writes nothing. An id of the
wrong kind, or naming no entry, is refused and nothing is written. The date on the line is the clock's.

## What it refuses

Every problem is named together, with the entry (`entry <n> (<entry id>)`) and the missing piece, before the first
write:

- a field the form needs that is absent
- a destination naming no one file, another role's memory or rules, or a rule for every role
- a mode naming no page, an index section that is not one, a `pairs` or `recurs` naming no entry of the right kind
- a standing rule with no `workspace.new_rule`, or a rules file that gives no prefix
- a project lesson with no rule, or a lessons file with no ids
- a quarantine entry not phrased as an observation
- no memory file for the closing role
- survey answers without a key learning.

A file changed between its read and its write is refused too, the original bytes kept.

**Ids.** Each new id is one above the highest in the file as read just before the write, and the save refuses where the
file has changed since. No number is carried from earlier in the session.

**Rule ids an entry names.** Each rule id beginning `MT-`, a system rule's excepted, is looked for in the standing rules
of the role the entry is about: the closing role's, or the quarantine's target's. One that is not there is written
`<id> (unresolved)` and named in the notes, `unresolved rule ids: entry <n>: <id> (not in <role> standing-rules.md)`.
It is never corrected.

## Written once

The script only adds lines, and changes or removes nobody else's. Run again, it writes nothing and prints the same
manifest. It finds what this close already wrote:

| What | Found by |
|---|---|
| a gotcha, lesson or project lesson | its heading and task line; its id is used again |
| a memory section, a standing rule | its text |
| an index line | its id |
| a pairing line | its label and id |
| a quarantine entry | its date, task, target role and writing session |

**A quarantine entry** is looked for in the working tree and, after `git fetch origin`, on the fetched tip of the
checked-out branch. The tip's entry counts as written only where `HEAD` does not hold it, since an entry `HEAD` holds
is in no later merge, and the tip holds every `Learning:` line as it is confirmed now. Otherwise the entry is written.

## An entry amended after it was written

Two records in the close's folder let the script take back its own lines first:

- `memory-written.yaml` holds `source-sha256`, the digest of what the run wrote from: the entries file or the input's
  `reflection-entries`, with the survey's answers. Where `--entries` was given it also holds `entries-file`, so
  `close_finish.py` compares the same file.
- `memory-edits.jsonl` holds one line for each file written, added before the write: the file, that digest, and the span
  that changed, as it was and as written. Where a write is refused its line is taken out again.

Run with another digest, the script first takes back every span it wrote, last first, and then writes the entries as
they are now. Every span must be found exactly once, and all are checked before any file is touched. Where one is not
found, because the text has been changed since, the script refuses, takes nothing back, and names the file and the log
that holds the text. Only its own spans are touched, so another session's entries in the same files stay. It takes
nothing back once `close-finished` is stamped, nor where the digest is the same.

- **Withdrawing an item.** Set its `destination` to `none`. What was written for it is taken back, and where no item is
  left the manifest says `files-written: none`. Where this close has written its memory and now holds no entries at
  all, the script refuses: exit 3 would ask for a reviewer dispatch, which is no longer possible.
- **A new quarantine file keeps its head.** The head is no entry's text, so it is not in the log. Another session may
  have added to the file since, and a run-time row of this close already names it.
- **A stop part way** leaves some files changed and others not. Run it again with the same amended entries: it goes on,
  or is refused where text it must take back is already gone. Do not put the first entries back and go straight to
  Finish. `memory-written.yaml` still holds their digest, so Finish sees no change and commits the files as the stop
  left them. Put them back, run `close_derive.py`, then this script: the files hold the first entries again.

## The manifest

It has the form `verify_claims.py` reads: `<reviewer> manifest — <session>`, `status: complete`, `files-written:` with
one `- <path>` line for each file holding this close's writes, or `none`, a project's file named from the workspace
root; `sensitive-material: none`, since the script restates and withholds nothing and the parent's answer is the input's
`sensitive-material`; and `notes:`.

- Where the input's `m7-discovered` is not true, the manifest goes into `close-input.yaml` as `reviewer-manifest:
  {agent-ids: [memory_write.py], manifest: …}`, so the parent does not copy it. An input already holding a reviewer
  agent's manifest is refused.
- Where it is true, the reviewer is dispatched for the hollow-pass correction alone (the correction owed where work
  passed as good was later found to fail its intent), and its manifest goes there. This script's files reach the
  claimed set through its run-time row.

Either way the manifest is written to `memory-written.yaml`, which tells `stamp_memory_brief.py` that the memory is
written and `close_finish.py` what it was written from. Writing the input leaves `close-derived.yaml` read from the
earlier version until `close_derive.py` runs again, which `close_finish.py` and `close_input_check.py` do first.

**Exit codes.** 0 written, or found already written; 1 refused, nothing written; 2 cannot run, as one line with no
traceback: no facts or input, an entries file that does not read, or a failed fetch; 3 no session id, or no entries.
The run-time row's `wrote` holds each file changed in that run.
