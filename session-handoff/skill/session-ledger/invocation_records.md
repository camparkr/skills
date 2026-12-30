---
type: reference
title: invocation_records.py
description: 'Writes this session''s part in the task once, on all three sides: the lifecycle entry, the figure-log entry and the envelope''s phase block.'
tags:
- reference
- session-close
- scripts
---

# invocation_records.py

**Purpose.** Records which role worked on the task in this session, on what and with which model. Three records hold it:
the lifecycle, the role's own log (the figure log) and the envelope. One script writes every side, so they agree.

**How it is run.** As a part of [records_write.py](records_write.md), after `envelope_migrate.py`.
`python3 invocation_records.py` runs it alone.

**The two entries.** The lifecycle entry and the figure-log entry are built from the register's row for the role (its
stage and phase), the facts and the input. Each carries the record fields `environment`, `harness`, `figure` (the
role), its group, the kind of work and `effort`, the group and the kind of work under the words `record-names` gives
them. A figure log absent beside the envelope and the lifecycle is created with the template's header.

`execution_type` is `mechanical` for a stage the register marks as transport, and `llm` otherwise.

**The envelope's phase block**, the register's for the role, or the input's `envelope-phase`:

- each model in the facts, and the pointer to the token readings, where absent
- `environment`, `harness`, `figure` and the group, where the template gives the block the field and it is empty; a
  value already there stands
- `artifact`, from the input's `phase-artifacts`
- for `phase-complete`, the block's `date` from the clock and a summary line in its notes, both skipped where this
  session's summary is there already
- for a role whose part of the figure-log template lists `escalations`, the input's count added and its reasons joined,
  once, with this close's figure-log entry
- for a rework, its fields.

A null block becomes a mapping. A block the envelope lacks is inserted before the next key the template places after it.
A block this close opens, one that held nothing or only the template's empty values, takes the clock's day as its `date`
where that is empty, so no opened phase is left undated. A block an earlier close opened keeps what it holds. No token
counter is written.

**A rework, for a role the register gives a stage.** An `invocation_seq` above 1 is a rework, whether or not the input
gives `rework`. With it, the scope and cause are written. Without it, the entries carry `invocation_type: rework`, the
envelope block's `rework_triggered` is set where the block carries it, and nothing else: scope and cause are judgements
the script cannot read from any record, so the figure log's `rework_cause` stays null and the block's `rework_scope` and
`rework_cause` stand.

**For a role the register does not name,** a given `rework` is written with its cause, the entry's kind `rework`.
Without one, a rework is never inferred from the count alone.

**Refused.** A `rework` at `invocation_seq` 1, for a role the register gives a stage; a stage the register gives no
envelope phase; a block named by `phase-artifacts` or `phase-complete` that the envelope lacks, other than this
session's own, which is inserted; models of several families; the lifecycle or the envelope absent.

**A run again.** This close's own entry is compared on the keys it carries, less `git_commit`, `handoff-cost` and
`survey`, which other scripts write; for an entry the records tool wrote this close, less its `notes` too. Equal is
skipped; different is refused, naming the file and key.

**Exit codes.** 0 written or already there; 1 refused, every file of the run restored; 2 cannot run, as one line with no
traceback; 3 no session id. `wrote` holds each file changed, in order.
