---
type: reference
title: envelope_migrate.py
description: Brings the primary held task's envelope to schema version 0.8.0 where it is below it.
tags:
- reference
- session-close
- scripts
---

# envelope_migrate.py

**Purpose.** The envelope schema migration, 0.7.0 to 0.8.0. A close changes no envelope's `schema_version` in any other
way, except where `envelope_sensitive.py` adds the first `sensitive_material` list.

**How it is run.** As the first part of [records_write.py](records_write.md). `python3 envelope_migrate.py` runs it
alone.

**The migration.**

1. `schema_version` is set to 0.8.0.
2. In every phase block, and every item of a `phase_gates` list, a non-empty `date` gives
   `flagged_uncertainties: unrecorded-pre-0.8.0`, and an empty one `flagged_uncertainties: []`. A block that already
   carries the field keeps it.
3. One line is added to `totals.outcome_notes`, on its own line after any text there: `[<date>] Migration:
   schema_version 0.7.0 → 0.8.0 (the envelope schema migration).`

Only what is missing is written. At 0.8.0 or above nothing is. A `phase_gates` mapping is passed over, since the
migration reads list items. Each write is proved by parsing the file.

**Exit codes.** 0 migrated, or nothing to do: no envelope, no held task, or 0.8.0 or above; 1 refused, nothing written;
2 cannot run, as one line with no traceback; 3 no session id.
