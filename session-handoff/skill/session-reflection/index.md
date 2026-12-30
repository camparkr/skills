---
type: index
title: "The reflection step: scripts and documents"
description: "One row per script and each procedure of the reflection step in session-reflection/, with what each does."
tags:
- index
- session-close
- scripts
---

# The reflection step: scripts and documents

The reflection step writes the memory entries the reflection and the user's survey answers confirm.

| Script | One job | Document |
|---|---|---|
| `memory_write.py` | writes the memory delta from the close's confirmed entries (gotchas, lessons, role memory, standing rules, quarantine entries, project lessons, the survey's key learning) and the reviewer's manifest, in place of the reviewer's dispatch; with `--pair`, names existing lessons and gotchas to each other | [memory_write.md](memory_write.md) |

| Document | What it holds |
|---|---|
| [session-reflection.md](session-reflection.md) | The reflection at a close, through the agent-ethics skill or by hand where it is not available. |
| [session-reflection-by-hand.md](session-reflection-by-hand.md) | The reflection by hand, where agent-ethics is not available. |
| [session-reflection-amendment.md](session-reflection-amendment.md) | How a reflection the user has confirmed is amended, before the close commit and after it. |
| [memory-fields.md](memory-fields.md) | The fields of a reflection entry, where each destination is written, and the form each takes in its file. |
