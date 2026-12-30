---
type: reference
title: lifecycle_survey.py
description: Writes the input's survey answers into this close's own lifecycle entry.
tags:
- reference
- session-close
- scripts
---

# lifecycle_survey.py

**Purpose.** Records the user's answers to the task-close survey in the task's lifecycle.

**How it is run.** As a part of [records_write.py](records_write.md), after `envelope_calls.py`.
`python3 lifecycle_survey.py` runs it alone.

**What it writes.** `survey:`, the answers word for word, in this close's own lifecycle entry. With no answers in the
input it writes nothing. The same answers already there are skipped; other answers are refused. At a close holding no
task it prints `survey: no task: the session-log entry carries the survey (session_log_entry.py)` and writes nothing.

**Exit codes.** 0 written, already there, or nothing to write; 1 refused, nothing written: other answers there, no
lifecycle, or no entry of this close in it; 2 cannot run, as one line with no traceback; 3 no session id.
