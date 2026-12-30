---
type: index
title: "The review step: scripts and documents"
description: "One row per script and each procedure of the review step in session-review/, with what each does."
tags:
- index
- session-close
- scripts
---

# The review step: scripts and documents

The review step stamps the briefs for the reviewer's check of the close's prose, and for its dispatch.

| Script | One job | Document |
|---|---|---|
| `stamp_review_brief.py` | stamps the brief for the review of the close's authored prose, every value read from the close, and claims the review's path so Finish commits it | [stamp_review_brief.md](stamp_review_brief.md) |
| `stamp_memory_brief.py` | stamps the brief for the reviewer's dispatch, every argument from one source, where that dispatch still runs: no confirmed entries, or the hollow-pass correction alone | [stamp_memory_brief.md](stamp_memory_brief.md) |

| Document | What it holds |
|---|---|
| [session-review.md](session-review.md) | The reviewer's check of the close's prose, and the dispatch Prepare stamps a brief for. |
