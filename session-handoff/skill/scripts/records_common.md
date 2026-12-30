---
type: reference
title: records_common.py
description: "The module the records scripts share: the records home, a record's base, this close's own entry, the register row, the invocation, the model, the pointer and the proved text edits."
tags:
- reference
- session-close
- scripts
---

# records_common.py

**Purpose.** What more than one of the records scripts reads, computed one way, so the records and the kickoff never
derive one value two ways. A module, not a script: it has no `main`, records no run time and does nothing at import.

## Where a task's records live

`Home.lifecycle`, `Home.envelope`, `Home.lifecycle_rel`, `is_record_path` and `agents_home` are the one place the rule
is stated, with `paths.TASK_DIR` and `paths.RECORD_NAMES`.

| Home | Lifecycle | Envelope | Role log |
|---|---|---|---|
| this repository | `<task-dir>/<task-id>/lifecycle.yaml` | `<task-dir>/<task-id>/envelope.yaml` | `<figure-log-dir>/<task-id>-<role>.yaml` |
| a project repository | `<project-records-dir>/lifecycles/<task-id>.yaml` | `<project-records-dir>/envelopes/<task-id>.yaml` | `<project-records-dir>/figure-logs/<task-id>-<role>.yaml` |

`lifecycle_rel` gives this repository's lifecycle from its root and a project's from the workspace root.
`is_record_path` says whether a claimed path is a task's lifecycle or envelope in either shape.

**Choosing the home** (`records_home`, `home_for`). A project repository has one where it has a row in the records
tool's `PROJECTS`. Of the names the task's queue `branch:` gives, only those that are such a row's folder, or its last
part, count; any other, such as `the` in 'on the laptop' or a repository with no records, is passed over.

- None counted: this repository.
- One: that repository's records, in the checkout the `kickoff-home` of the `handoff-to` item handing on the primary
  task names where it is that repository, else at its folder under the workspace root. That checkout's branch is
  checked against the queue before any write; a detached `HEAD` or another branch is refused.
- Two counted names, or a task whose lifecycle exists both here and in the project, are refused naming both.

Where `task-records-tool` is not named, no task has records of its own.

## What else it holds

- **The base of a record** (`base_of`, `at_base`): the close base for this working tree, `repository-bases` for any
  other; none recorded reads as new.
- **This close's own entry** (`own_indexes`): an entry of this session at an index the file at its base does not reach.
  An earlier close's entry of the same session is never this close's.
- **The register row** (`register`), through the records tool's readers; for a role the register names in no row, the
  input's `stage` and `envelope-phase`, composite id null.
- **The invocation** (`invocation`): one more than the role log's entries at the same stage by another session (null
  and `unrecorded (…)` stages read as null); `parallel` at stage 2, `rework` above 1 for a role the register gives a
  stage, else `sequential`.
- **The model** (`model_value`, `model_family`): the facts' models as the records tool writes them, joined by `/`; the
  family by the tool's `model_family`, models of several families refused.
- **The record fields** (`record_fields`): environment, harness, role, group, kind of work and effort, under the words
  `record-names` gives. The group is read by `group-reader`, and is `unrecorded (no tool named)` without one.
- **The payload** (`payload`, `passed_value`): the input's `figure-specific` in the template's key order, with
  `escalations` and `escalation_reasons` from the input's `escalations` where the role's part of the template lists
  them, a value as `task_records_create.py` passes it to the tool (a non-string by `json.dumps`).
- **The pointer** (`pointer`): `<records home lifecycle> handoff-cost, session <id>`.
- **The claimed set** (`claimed_set`, `present_set`, `check_present`): the paths the `reviewer-manifest` and the run-time
  rows name, close briefs left out. A path under `constitution-dir` is refused, so no script reading the set goes on and nothing is committed;
  a manifest path outside the workspace root is refused too. With it: `manifests`, `manifest_paths`, `record_of`,
  `minted_ids`, `check_kickoff_checkout` and `check_project_branches`.
- **The text edits** (`set_in_mapping`, `append_to_list`, `append_list_item`, `save_proved`, `Writes`): insertions at
  anchors found by composing the YAML, each proved by parsing against the document expected; `Writes` restores every
  file of a run when any proof fails. `append_to_list` writes a flow list holding items again in block form, its items
  first, then the new ones; a null or empty list takes the items the same way.

## The rules the scripts keep

- **Never a placeholder, never a zero.** Where a value is missing, the script stops and names the field, or writes
  `unrecorded (<why>)` where the record allows an absence.
- **The records tool creates and never appends.** Where the envelope exists and the lifecycle does not, the script
  creates the missing records beside it and leaves the envelope's header as written.
- **No token counter in the envelope or the figure log.** A close's readings live once, in the lifecycle's
  `handoff-cost`, which `cost_block.py` writes.
- **The call blocks come from the ledger, never from transcripts.** With no ledger, `envelope_calls.py` records the
  calls as `unrecorded`, with the reason, and the close goes on. Commands the sorter could not class go to the close's
  output and its close report, not the envelope.
- **A conflicting disposition is never overwritten.** A note naming both is appended for the next gate.
- **The envelope's version moves only where that version's rule is written:** 0.8.0 by the migration, 0.9.0 when
  `envelope_sensitive.py` adds the `sensitive_material` block.
- **The invocation relation is derived, not declared:** `parallel` where the pipeline register puts the stage at 2,
  `rework` where the figure log shows an earlier invocation of a role the register gives a stage, otherwise
  `sequential`.

## The `reviewer-manifest`

`{agent-ids, manifest}`: `agent-ids` a non-empty list of strings, one per dispatch in order, and `manifest` the last
dispatch's. It is required where the settings name `gotchas` and `stamper`, so the close writes
memory files. Its first line is `<reviewer> manifest — <session-id>`, its
`status:` begins `complete` and it may not carry an elapsed time, which the close derives. `files-written:` names its
paths on that line, separated by `; `, or as `- <path>` lines straight beneath an empty key, or `none`.

## What the tools must give

The `task-records-tool` is loaded as a module. It must give `PROJECTS`, `Halt`, `read_register`, `rows_naming`,
`resolve_stage`, `payload_keys` and `model_family`, and it reads its templates under the workspace root. The
`group-reader` must give `<group word>_of(role, root)` and `RoutingViewUnreadable`, the group word being the one
`record-names` gives for `group`.
