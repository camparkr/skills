---
type: concept
title: 'The session start folder'
description: 'What the session start folder is for: the procedure every session starts with, and the check that says where the records go and whether the repository is on the working branch.'
tags: [concept, session]
---

# The session start folder

**Trigger.** Read it when you need to know what this folder is for.

**Purpose.** This folder holds the procedure every session starts with, and the branch check. `session-start.md` is
the start every session runs; the other `session-start-*.md` files are read on the triggers it names, or at a close.
`branch_check.py` says whether the repository has a settings file, prints its current branch and warns when that is not
the one `branch` names. `session_classification.py` records the session's classification in the main checkout's
`classification-record`, which git ignores.
