---
type: reference
title: envelope_sensitive.py
description: Puts this session's sensitive_material entry in each held task's envelope, copied from the input and the reviewer's manifest.
tags:
- reference
- session-close
- scripts
---

# envelope_sensitive.py

**Purpose.** Records in each held task's envelope what sensitive material this session met and where it was sent.

**How it is run.** As the last part of [records_write.py](records_write.md). `python3 envelope_sensitive.py` runs it
alone.

**The value.** The input's `sensitive-material`, refused where it is absent, null, blank or a `[FILL` placeholder. The
`sensitive-material:` line of the reviewer's manifest is joined to it with `; ` where it is not `none`, or takes the
place of an input `none`. The value is copied, never judged.
`close_input_check.py` runs the input's rule at the input check, through `input_value`.

**Which envelope.** The entry is written whenever the task has an envelope, whether or not a dispatch claimed it: the
claimed one, else `<task-dir>/<task-id>/envelope.yaml`. This run's `wrote` then puts it in the claimed set. With
neither, the run is refused.

**The write.** Under the top-level `sensitive_material:` list, `{session, date, routed_out}`, the values in double
quotes.

- An entry for this session with the same value is left. With another value, its `routed_out` is replaced whole, however
  it was written, by one double-quoted line.
- The template's blank entry, with `session` and `date` empty, is filled in place with its comments kept.
- An envelope without the list gains it at its end, and a `schema_version` below "0.9.0" becomes "0.9.0"; one above
  stays. An envelope with no `schema_version` exits 1.

Each write is proved by parsing: the envelope before, plus that entry. Where the proof fails, or the file no longer
parses, the original bytes are restored and the run exits 1.

**Exit codes.** 0 written or already so; 1 refused, nothing written; 2 cannot run, as one line with no traceback; 3 no
session id.
