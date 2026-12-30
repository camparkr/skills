---
type: protocol
title: 'Where each record goes'
description: 'The one place each record of a close is written where the settings name nothing, and who writes it.'
tags: [protocol, session, close, records]
---

# Where each record goes

**Trigger.** Read this at a close when you need to know where a record goes or which script writes it.

Every close writes these. Each has one destination, and the procedure files cite this table rather than restating it.
Each place is the default, from the repository's root. The key beside it sets another. `../scripts/paths.md` lists the
keys, with those of the records only the settings can place.

| Record | Destination | Written by |
|---|---|---|
| session record | `session-handoff/session-log.md`; `session-log` | `session_log_entry.py` |
| the confirmed reflection | the session's own entry in the session log | `session_log_entry.py` |
| survey answers, cost keys and run times | the end of the session's own entry in the session log | `session_log_entry.py`; the last run times, `close_finish.py` |
| queue state | `session-handoff/queue.md`; `queue`. Postscripts only | `queue_upsert.py`; `queue_clear.py` removes the entry of a finished task |
| kickoff | `session-handoff/kickoffs/`; `kickoffs-dir`. Where its `kickoff-home` is another repository, that repository's `session-handoff/kickoffs/`; `project-records-dir` | `kickoff_stamp.py` |
| close report: every refusal, error, halt, workaround or step done by hand, or a line saying there was none | `session-handoff/reports/<date>-<role>-<first 8 of the session id>-close-report.md`; `close-reports`. `<date>` is your local date when the close opens. An edit the queue's rules have you make by hand is not a step done by hand. Its front matter holds `type: report`, a `title` and `generated: { by: <role>/<session-id> }`, by which the scripts find it. `commit_session_records.py` commits it in Finish, as its own commit after the close's own commits | the parent, as the close runs (`session-close.md`, 'The close, in order') |
| review of the close's prose | beside the close report, at the path the review brief gives, ending `-close-review.md` | the reviewer |
