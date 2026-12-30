---
type: reference
title: records_write.py
description: 'Writes the close''s task records once: seven parts run in one process on one copy of each record, then each changed file is written once and proved.'
tags:
- reference
- session-close
- scripts
---

# records_write.py

**Purpose.** Writes the close's task records once. A long task's envelope takes seconds to parse, and seven scripts
reading and rewriting it in turn would make most of a close's time. It is skipped where `task-records-tool` is not
named.

**How it is run.** `python3 records_write.py`, after `task_records_create.py`, which stays a step of its own: it creates
the records through an outside tool, and the parts read its run-time rows.

**The parts**, in order. Each can also be run alone, and its checks, refusals and messages are the same either way.

1. [envelope_migrate.py](envelope_migrate.md)
2. [invocation_records.py](invocation_records.md)
3. [envelope_uncertainties.py](envelope_uncertainties.md)
4. [envelope_calls.py](envelope_calls.md)
5. [lifecycle_survey.py](lifecycle_survey.md)
6. [task_totals.py](task_totals.md)
7. [envelope_sensitive.py](envelope_sensitive.md)

**One copy of each file.** While it runs, `close_common`'s overlay is on. Each part reads and writes as it would alone,
and the write's own proof runs, but on the text in memory, not on disk. The next part reads that text.

**One write.** Once every part has exited 0, each file whose text changed is read again, and refused if another writer
changed it since the first read. It is then written and read back, and refused unless the bytes are those intended and,
for YAML, unless they parse. Any refusal puts every file back as it was.

**A refusal writes nothing.** A part that refuses or cannot run stops the run:
`records_write.py: stopped at <part>: exit <code>; nothing written`. The records stand as before, so a run again starts
from them.

**The YAML loader.** The C loader is used where libyaml is installed, which is much faster on a long envelope.
Elsewhere the Python loader runs, and gives the same result.

**Exit codes.** 0 every part exited 0, and each changed file is written and proved, or nothing changed; 1 refused; 2
cannot run, as one line with no traceback; 3 no session id; otherwise the part's own code, the part named.

**Run time.** One row in `run-times.jsonl`: `wrote` holds the files written, and `counts` each part's elapsed seconds
and the write's.
