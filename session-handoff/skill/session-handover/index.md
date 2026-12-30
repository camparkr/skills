---
type: index
title: "The handover step: scripts and documents"
description: "One row per script and each procedure of the handover step in session-handover/, with what each does."
tags:
- index
- session-close
- scripts
---

# The handover step: scripts and documents

The handover step hands the work on: the queue entry, the kickoff, the postbox entries and the next session's prompt.

| Script | One job | Document |
|---|---|---|
| `queue_upsert.py` | writes the close's queue changes, every entry and every Contents line, in one save: re-hand or completion, a successor's entry, completions on the user's word and peer postscripts | [queue_upsert.md](queue_upsert.md) |
| `queue_clear.py` | clears a finished task from the queue, its entry and its Contents line in one save, committed before the push; where task records are kept, only after the task close survey, and it first copies the postscript trail to the lifecycle | [queue_clear.md](queue_clear.md) |
| `kickoff_stamp.py` | writes the kickoff for each `handoff-to` item with `kickoff: true`, every part from the parent's input or the facts, checked before and after it is written | [kickoff_stamp.md](kickoff_stamp.md) |
| `postbox_entry.py` | adds the entry for each `handoff-to` item naming a role at the top of that role's postbox | [postbox_entry.md](postbox_entry.md) |
| `postbox_close_out.py` | closes the entry that commissioned each task the close completes or re-hands, and moves it below every open entry | [postbox_close_out.md](postbox_close_out.md) |
| `postbox_archive.py` | moves closed entries from each postbox file the close wrote to its archive: append first, then delete only what the archive holds | [postbox_archive.md](postbox_archive.md) |
| `session_start_prompt.py` | prints the prompt for each next session, one per `handoff-to` item, and keeps what it printed beside the scratch folder, to print it again after the sweep | [session_start_prompt.md](session_start_prompt.md) |

| Document | What it holds |
|---|---|
| [session-handover.md](session-handover.md) | Who takes the work on, the task close survey, and the report, sync and prompt that end a close. |
| [queue-rules.md](queue-rules.md) | Who writes the queue, the edits made by hand, a worked entry, and what each state and postscript means. |
