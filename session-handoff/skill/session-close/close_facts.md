---
type: reference
title: close_facts.py
description: "Derives every fact a close can read into close-facts.yaml: the session, the held tasks from the queue's custody postscripts, their fields and summaries, one bounded token reading and the models."
tags:
- reference
- session-close
- scripts
---

# close_facts.py

**Purpose.** One job: derive everything a close can read, so the parent and the later scripts never type a fact. It
writes `close-facts.yaml`, which only this script writes.

**Usage.** `python3 close_facts.py [--clock <ISO 8601>]`. `--clock` pins the facts' own reading time for a replay and
is refused unless `CLOSE_TOOLS_TEST=1`.

## Inputs

- The session id, from the harness ([close_stamp.md](../scripts/close_stamp.md), Inputs).
- `close-started` and `close-base`, from `close-stamps.yaml`, which `close_stamp.py` writes.
- The parent's `close-input.yaml`, which holds judgement only ([below](#the-input)).
- The queue, read whole; the commission files and kickoffs its entries name; the task envelopes; the session log.
- The token reading, from `close-cost.py` where `legacy-tools` and `harnesses-dir` are named.
- The succession rules ([queue_common.md](../scripts/queue_common.md), What it holds).

## The input

`close-input.yaml` must be a mapping. A key outside the input's list (`INPUT_FIELDS`) is refused, so no fact can arrive
through the input; a key of a `handoff-to` item given at the top level says where it belongs, as
`kickoff-home belongs in a handoff-to item, not at the top level`. An older key for the reviewer's manifest
(`lane-manifests`, or one built from the word the settings give the reviewer) or for the kind of work (one built from
the word they give it) is refused with the new name. The input is read with
`close-derived.yaml` laid over it ([close_derive.md](close_derive.md), The file and its readers), so a field
`close_derive.py` read stands where the input omits it.

- `held-task-ids` is required, `[]` for a session holding none, the primary task first.
- `work-kind`, required at every close where the kinds of work are named: the name of a file in that folder, other than
  `index` and `about`.
- `m7-discovered: true` needs `m7-artefact`.
- `handoff-to` items: `kickoff-home`, where the item's kickoff goes, must be one word. Where the input hands on more
  than one piece of work, each item is checked by `handoff_items.check` and its own parts as the single item's are.
- `kickoff-goal` and `kickoff-task-line` are optional, checked where given: non-empty prose, the task line one line.
- `kickoff-parts` holds only `description`, `track`, `task-title`, `tags`, `ground-truth`, `stopping-conditions`,
  `output-shape`, `tools-required` and `tools-excluded`: the first three as text and the rest as lists. Every key but
  `ground-truth` is required and non-empty where a `handoff-to` item has `kickoff: true`.
- `postbox-heading` is `{context, brief}`; each `close-out` item names a held or `completed-on-ruling` task.
- `flagged-uncertainties` is a list of `{claim, why-unverifiable, resolution-path}`, with an optional `u-id` naming a
  held or follow-on task; a list of strings is refused.
- `commit-message` and `reviewer-manifest`, which the parent adds after the dispatches, are admitted here and checked
  by `commit_paths.py` and `verify_claims.py`.
- `goal-restatement` and `injection-context` are admitted and ignored: no script reads them.
- `reflection` cannot be left out once confirmed: refused where `close-stamps.yaml` holds
  `reflection-at-close-finished`, `reflection` is absent or blank and no agent-ethics entries file holds it.
  `reflection-entries` are checked as `memory_write.py` will write them.

The records fields (`stage`, `envelope-phase`, `stage-output`, `artifact`, `phase-artifacts`, `task-records`,
`phase-complete`, `rework`, `escalations`, `figure-specific`, `totals`) are checked against the records tool's own
readers, where that tool is named. `stage` and `envelope-phase` are refused where the register gives the role a row,
and required where it gives none; a held task needs `stage-output` and `artifact`; `totals` is given only, and
required, where a close holding a task has `close-status: completed`. `decisions` and `uncertainty-dispositions` are
checked at every close.

**A close holding no task** needs `task-line`, one line, the session-log heading, and hands off to `triage` alone. A
`u-id` on any flagged uncertainty, `totals` and `phase-complete` are refused. A machine its
`triage` item names is kept in the session log's handoff line. It may be `close-status: completed` with no `totals`.

**Every fault of a check together.** A check covering several fields or items tests every one and raises one refusal
listing every fault, joined by `; `. A field whose later tests need an earlier one to pass stops at its own first
fault, and the next field is still checked. Each item of `phase-complete` and of `flagged-uncertainties`, and each
`u-id` at a close holding no task, is a fault of its own, a misshapen item named by its place, `(item <n>)`.
`close_input_check.py` runs the same checks and prints each fault on its own line.

## Outputs

`close-facts.yaml` in the close's scratch folder, `close-<session-id>/` under the temporary folder, written whole by a
serialiser and proved by parsing it back:

- `session-id`, its source, `harness`, `close-started-at`, `session-date`, `close-base` and `facts-read-at`;
- `held`: one item per held task, primary first, with `task-id`, `handoff-to` (the role, one word), `environment`,
  `heading-tail` (whatever follows the handoff in the heading, such as ` [on hold — after the import]`, or empty),
  `branch`, `kickoff`, `commission`, `next-uncertainty-id` and `summary`;
- `succession`: its kind, `follow-on-task-id` and `source-task-disposition`, and, where the follow-on differs from the
  primary held task, the follow-on's own `next-uncertainty-id`;
- `completed-on-ruling`: one `{task-id, ruling, handoff-to, environment}` per task the close completes on the user's
  word, the last two from its queue heading, `[]` where there is none, with `ruling-source`;
- `custody`: for every entry in this close's scope (each held task, the follow-on, each `completed-on-ruling` and
  `peer-task-ids` task, and any entry with a postscript naming this session), in queue order, `task-id`, `holder` (a
  session id or null), `category` (`Open`, `Awaiting pickup`, `Held` or `Awaiting survey`, or `retired` for an entry
  with no Contents line), `on-hold` (the latest flag postscript decides) and `peers` (one `{verb, session, figure, at}`
  per peer postscript, in file order);
- `tokens`: the command and the `--json` command, the window, `session-totals`, `parent-tokens-before-close`,
  `subagent-spend` and the whole print, each as `close-cost.py` printed it, absences included;
- `calls-since` and `calls-since-source`;
- `models` and `effort`;
- `postscripts`: counts of entries, postscripts, classified, unclassified and notes; and `unclassified-postscripts`,
  each with its entry and line.

**`environment`** is the heading's bracket word where it is a declared machine. Any other word, such as a group's name
an old heading holds, is carried as written in an `absent:` value and never used as a machine.

**`next-uncertainty-id`** is one more than the highest `<task>-U<n>` in the task's envelope, the session log and the
kickoffs (every role's kickoff folder and the records home's `kickoffs/`), so an id a kickoff minted is never minted
again. With no id and no envelope it is an `absent:` value.

**`summary`** is `text` and `source`: the newer of the newest commission's `description` and the `description` of the
kickoff the entry's `kickoff` names, or else the queue `summary`, labelled `queue summary, opened <opened>`. Both are
read, because a task whose entry names no commission would otherwise carry its opening summary into every close. A
commission's moment is its `generated.at` and a kickoff's its `timestamp`; one without a moment ranks below every one
with it, and a tie goes to the later in the entry's own order, the kickoff after the commissions.

**`calls-since`** is the newest `handoff-cost.close-started-at`, strictly before this close's own start, of this
session's earlier closes: among the closing entries of every task folder's `lifecycle.yaml`, and among the handoff-cost
blocks of this session's session-log entries, which a close holding no task writes. It is `none` where there is none.
It is read, never composed; `envelope_calls.py` passes it to the ledger adapter as `--since`.

**`models`** are the parent's models and every subagent's, first seen first, from `close-cost.py --json`; the harness
marker `<synthetic>` is left out. With none, `unrecorded (close-cost.py read no model in the window)`.

**`effort`** is each level the parent's transcript and every dispatch's transcript record at the harness declaration's
`effort-source`, inside the window `close-cost.py` printed, joined by `/` in order of first use, the parent's first. It
is `unrecorded (<reason>)` where the declaration reads `absent: <reason>`, and
`unrecorded (no record in the close window carries <source>)` where no record does. Where the transcript store is not
keyed by the parent session, as Codex's is not, the dispatches are found by searching the declaration's
`transcript-search` for each transcript whose first record with a `transcript-identity` carries this session at
`subagent-parent-link`. A dispatch a subagent made names that subagent, so its effort is not counted, and `models`
leaves such a harness's dispatches out. Where the declaration names no such link,
`; dispatches unrecorded (<reason>)` follows the parent's levels.

Where `legacy-tools` or `harnesses-dir` is not named, the token reading, the models and the effort read
`unrecorded (no tool named)`.

## What the tools must give

`legacy-tools` holds `close-cost.py` and `harness_adapters.py`. `close-cost.py <session id> --before-dispatch
<close-started-at> --harnesses <harnesses-dir>`, run from the repository root by the same interpreter as this script,
prints `handoff-cost:`, `parent-tokens-before-close:` and `subagent-spend:` blocks, with `window:` (`since`, `until`),
`session-totals:`, `harness:` and `models:`. With `--json` it gives `parent.models[*].model` and
`subagent-spend.agents[*].models[*].model`. It is bounded at `close-started-at` and never reads the whole session, whose
window would take in the close's own dispatches. For `effort`, `close-cost.py` must give
`subagent_rows(declaration, session_id, root)`, and `harness_adapters.py` `transcript_paths`, `iter_records` and
`in_window`. The harness contract must also give `load`, `evidence_paths`, `resolve`, `resolve_one` and
`DeclarationError`. Every file is read and written as UTF-8.

## Reading postscripts

A line under `postscripts:` is a postscript only when it is a bullet (`  - `) carrying ` @ ` and a date; every other
non-blank line, an unstamped bullet or the second line of a wrapped postscript, is a note, ignored and counted, even
when it carries a stamp. Each postscript is classified by its leading verb phrase, longest verb first. The holder is
read only from `picked up by <role> (<session id>)` and `opened and held by <role> (<session id>)`. A session id is
the last parenthesised group before ` @ ` and a role the word before the first, so
`picked up by checker (laptop) (<id>)` reads holder `<id>`, never `laptop`. In `<verb> by <user>, recorded by <role>
(<id>)` the id is the recorder's. Custody and state rows move custody; flag, peer and work rows do not, but flags set
`on-hold` and peer rows add to `peers`. `re-hand rescinded by` returns the holder and category to what they were
before the latest `re-handed to`. A task is held when, after its lines are read in file order, its holder is this
session.

| Verb | Class |
|---|---|
| `opened by` | custody, released |
| `opened at pickup by` | custody, released |
| `handed to` | custody, released |
| `re-handed to` | custody, released |
| `re-routed from <a> to` | custody, released |
| `picked up by` | custody, taken |
| `opened and held by` | custody, taken |
| `re-hand rescinded by` | custody, reverted |
| `completed by … awaiting survey` | state, awaiting survey |
| `superseded by` | state, retired |
| `folded by` | state, retired |
| `on hold by` | flag |
| `held by` | flag |
| `hold lifted by` | flag |
| `peer close recorded by` | peer |
| `peer-closed by` | peer |
| `peer-linked by` | peer |
| `peer-amended by` | peer |
| `amended by` | work |
| `corrected by` | work |
| `record corrected by` | work |
| `session-close by` | work |
| `self-handoff by` | work |
| `commissioned by` | work |
| `evidence added by` | work |
| `delivered by` | work |
| `built by` | work |
| `widened by` | work |
| `continued by` | work |
| `continued post-close by` | work |
| `recorded as predecessor by` | work |
| `survey deferred by` | work |
| `status clarified by` | work |

The code's copy is `VERBS` in `queue_common.py`. An unknown verb in an entry this close touches (a held task, the
follow-on or an entry with a postscript naming this session), after that entry's latest custody or state postscript,
exits 1: reword it to start with a verb listed above, or ask the user. An unknown verb anywhere else is listed under
`unclassified-postscripts`.

## Checks against the queue

**Held tasks** are exactly the input's `held-task-ids`. The close is refused, naming every difference, where an input
task has no queue entry or its latest custody postscript does not show this session holding it, or the queue shows this
session holding a task the input leaves out.

**A taking postscript that does not read.** Before that, whatever the input gives, the close looks for a
`picked up by` or `opened and held by` line of this session's that does not read as holding its task: one with no time,
or with a note between the session id and the time. Where it finds one it refuses, naming the task, the line and the
repair: the time goes directly after the session id's brackets, and any note after the time. Without this, a close
that left `held-task-ids` out would read no task held and go on with none.

**A re-run after this close's queue write.** A held task whose latest custody postscript is this session's own
`completed by … awaiting survey` or `re-handed to`, stamped at or after this close's `close-started-at`, counts as held
by this session for this close, so the script can be run again after `queue_upsert.py`. Another session's postscript,
or this session's from before the close's start, still refuses.

**The invoking role.** For each held task this session holds, `invoking-figure` must name the role in the task's latest
`picked up by` or `opened and held by` postscript carrying this session's id, without regard to case; otherwise the
close refuses, naming both. Only `close_input_check.py` calls this check. A peer close and a close holding no task have
no such postscript, and are not checked.

**Tasks completed on the user's word, and peers.** Each `completed-on-ruling` item is refused, exit 1 and nothing
written, when its `ruling` is absent, null, not a string or only spaces
(`completed-on-ruling: <task-id> carries no ruling; a task this session does not hold is completed only on <user>'s
word, quoted`); when the task is also in `held-task-ids`; when the queue has no entry for it; and when the queue gives
it a holder, or a category other than `Open` or `Awaiting pickup`, unless its latest custody postscript is this
session's own completion (a re-entry). Each `peer-task-ids` task is refused unless its entry exists and another session
holds it. Both join the close's scope, so an unknown verb after their latest custody postscript stops the close as for
a held task.

## The push word

`push-authorised` absent or `false` holds the push. Otherwise it must be a mapping of two keys: `words`, the user's
words authorising the push, quoted, non-empty; and `said-at`, the ISO 8601 date or date-time they were said. Anything
else, a bare `true` included, is refused, naming the field and the shape it wants; each fault of a mapping (another
key, empty `words`, no or a malformed `said-at`) is named.

A push word holds only on the day it was said, since it covers what the user knew then. The day is the record's day
([close_common.md](../scripts/close_common.md), The close's own files). A date is its own day; a date-time with an offset is the day it
falls on; one with no offset is taken as written. Where `said-at` falls on an earlier day than the run's time, the push
is held with `<user>'s word was given on <date>. Ask again today.`, which `push_branch.py` prints after `push: held;`
and `close_input_check.py` after `push: will be held;`, passing the input.

## Exit codes

| Exit | Meaning |
|---|---|
| 0 | written, its path printed |
| 1 | refused, nothing written: the held tasks and the queue differ, an unknown verb in scope, a succession stated inconsistently, a field outside the input's list or misshapen, a confirmed reflection left out, a ruled or peer task refused as above, `--clock` without `CLOSE_TOOLS_TEST=1` or an argument refused |
| 2 | cannot run: no git repository, no `close-input.yaml` or `close-stamps.yaml`, `close-cost.py` failed or printed a shape this script does not read or any unexpected error, as one line with no traceback |
| 3 | no session id, or no `close-started` or `close-base` stamp |

Every run, whatever its code, records its run-time row.
