---
type: protocol
title: 'Amending a confirmed reflection'
description: 'How the parent amends a reflection the user has confirmed, before the close commit and after it.'
tags: [protocol, session, close, reflection]
---

# Amending a confirmed reflection

**Trigger.** Read this before you change a reflection the user has confirmed, where the close turns up something that
changes it.

Run each command as 'How to run a command' in `../session-close/session-close.md` says.

Never rewrite the confirmed text. Test what you found before you amend; where the amendment blames the reflection rather
than the records, test it twice. The steps depend on whether Finish has got past `commit_paths.py`, which makes the
close commit.

**Before the close commit:**

1. Append the correction to the input's `reflection`, marked as made after confirmation. Leave the entries as they are.
2. Where Prepare has run, run `python3 <skill>/session-close/close_derive.py`.
3. Stamp the review brief again: `python3 <skill>/session-review/stamp_review_brief.py`.
4. Dispatch the reviewer with it to review the changed prose, and correct what it finds.
5. Show the user the change with the new review. Do not run `surfaced` again.
   - Where they do not confirm it: take the correction out, so `reflection` is exactly what they last confirmed, and go
     to the last step. Another correction in its place starts again at the first step.
6. Once they confirm, correct the matching `reflection-entries` item, where the input has entries. An item withdrawn
   stays in the list, with `destination: none`.
   - Where the skill kept the reflection: run `entries.py amend` instead.
   - Where the reviewer was dispatched to write the memory: the input has no entries. Add none.
7. Run `python3 <skill>/scripts/close_stamp.py reflection-at-close finished` again.
8. Go on: Prepare if it has not run, otherwise Finish. Never run Prepare again for an amendment.
   - Where the reviewer was dispatched to write the memory, and the amendment is confirmed: before Finish, dispatch it
     again with the brief Prepare stamped and the amendment. Its new manifest replaces the first in the input.

Change a `reflection-entries` item on its own only to make it say what the confirmed reflection says. Anything new goes
through the steps above.

**After the close commit,** an amendment needs no second review, and nothing has to be put back:

1. Tell the user.
2. Write the amendment in the close report, marked as made after the review, and say whether they have confirmed it.
3. Run Finish again where it has steps left. It commits the report, and pushes it where the push is authorised.
   - Where Finish exited 0: run `python3 <skill>/session-close/commit_session_records.py` instead. Its commit is not
     pushed; the next push carries it.
   - Where Finish stopped at the last merge: run that script instead, once the merge is committed and before
     `push_branch.py`, which pushes it with the rest.
