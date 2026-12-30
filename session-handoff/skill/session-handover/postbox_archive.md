---
type: reference
title: postbox_archive.py
description: 'Moves closed entries from each postbox file the close wrote to its archive: append first, then delete only what the archive holds.'
tags:
- reference
- session-close
- scripts
---

# postbox_archive.py

**Purpose.** Moves closed entries from each postbox file this close wrote to its `archive.md`, beside `open.md` in the
role's `postbox/` folder. Postboxes are kept only where `roles-dir` is named.

**How it is run.** `python3 postbox_archive.py`, last of the four postbox and kickoff scripts in Finish.

**Which files.** The postbox files in the `wrote` fields of this session's `postbox_entry.py` and
`postbox_close_out.py` rows in `run-times.jsonl`.

**Which entries.** Those whose `Status:` is exactly `closed`. One whose `Status:` starts `closed` and carries more text
is not in the entry's form: it stays, and the script prints
`archive: Status not exactly closed, not moved: <heading>`. The key is `Date:` and `Task-id:`; an entry with no
`Task-id:` is keyed on `Date:` and its heading.

**Order.**

1. Append to the archive every closed entry it does not hold, creating the file with its front matter where absent.
2. Read the archive again.
3. Delete from the live file only the closed entries the archive now holds.

No commit falls between the steps. A run stopped part way leaves the entry in both files, and the next run deletes it
from the live file without appending it again. The archive ends in one newline after the last entry, whatever blank
lines the entry carried from the live file. Duplicates in the archive count as one and are never removed. Each write
is proved by parsing the file.

Under `CLOSE_TOOLS_TEST=1`, `POSTBOX_ARCHIVE_TEST_STOP=after-append` stops the run before the delete, to imitate a
crash.

**Exit codes.** 0 moved, or nothing to move; 1 refused, the original bytes restored: a file changed while the script
ran, or a failed proof, or `--clock` outside a test; 2 cannot run, as one line with no traceback; 3 no session id.
