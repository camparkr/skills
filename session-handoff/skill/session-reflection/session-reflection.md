---
type: protocol
title: 'Session reflection'
description: 'The reflection at a close, through the agent-ethics skill or by hand where it is not available.'
tags: [protocol, session, close, reflection]
---

# Session reflection

**Trigger.** The parent reads this at every close, at 'reflect' in `../session-close/session-close.md`.

Run each command as 'How to run a command' in `../session-close/session-close.md` says.

## Stamp the start, then reflect

Run `python3 <skill>/scripts/close_stamp.py reflection-at-close started`. Where you find you missed it, run it as soon
as you find out, tell the user and note the late stamp in the close report; `surfaced` and `finished` are refused
without it. Never reconstruct a stamp. Then:

- **Where agent-ethics is in your list of available skills:** run its close, as its `references/close.md` says. File
  each item as `memory-fields.md` sets out, after putting it to 'The sensitive-material question' below. Where the
  skill's close asks the user to confirm, hold the question until the review is on file
  (`../session-review/session-review.md`).
- **Where it is not:** read `session-reflection-by-hand.md` in full and reflect as it sets out.

Either way, go on to 'Once the reflection is written'.

## Once the reflection is written

This section is for both cases, with agent-ethics and without it.

**Put each item to 'The sensitive-material question'** below before you surface it: what fails it is restated without
the detail, or kept out. Beneath the reflection, not in it, give the line
`sensitive-material: none | <class> -> <destination>[; …]`, which the user confirms with the rest. It is not carried in
the `reflection` field. Where no reflection is confirmed, it is `none`.

**Surface the reflection in chat** in the one message 'Ask for the push' in `../session-close/session-close.md` sets
out, with the stamp it names. You compose it; the close writes it, once the user confirms.

- **Where `gotchas` and `stamper` are not named,** the session log keeps the confirmed `reflection` whole, and there is
  nothing more to file.
- **Where they are,** and the skill's entries file does not hold the items, put each confirmed item that has a
  destination into `reflection-entries`, one mapping per item, in the fields `memory-fields.md` sets for its form.
  `memory_write.py` writes them and the reviewer is not dispatched. One writer per file.

**A confirmed reflection may still be amended, by you,** where the close turns up something that changes it: read
`session-reflection-amendment.md` before you change anything.

**Each item's destination,** where memory files are named:

| What it produced | Destination |
|---|---|
| A failure mode carrying a recurrence worth preventing | the file `gotchas` names, with its line in `gotchas-index` |
| Virtues and counterweights | the file `lessons` names, with its line in `lessons-index` |
| Everything else | your role's `memory/memory-<role>.md`, with a pointer row in `memory/standing-rules.md` |

Each lesson names its paired gotcha by ID, and the gotcha names it back. The index row is required, or the entry is
unreachable. Write each item once: the incident in the gotcha only, the lesson pointing to it, and the role's memory
holding only what is true of this role.

**Where the survey's key learning contradicts the reflection,** flag it rather than smooth it, and let the user's answer
govern.

## The sensitive-material question

Before an item goes into the session log or a memory file, ask of it: does it carry a person's name (the user's, and a
role's, excepted; a file path is not a name), an address or contact detail, a client-ID-style value (a customer,
account, order or record identifier), material held back from public release, or material held under a sovereignty
commitment?

No: write it. Yes: restate it as a rule without that detail; where no useful rule survives, do not write it. This
question governs over any instruction to write an entry verbatim, a confirmed reflection included.

The `sensitive-material` line records the answer: `none` when nothing was restated or withheld, or one
`<class> -> <destination>` for each item that was. The class is the first that applies of `name`,
`address or contact detail`, `client-ID-style value`, `unreleased data` and `sovereignty-held material`. The
destination is `discarded`, or a named place outside the records, such as `held by the user in chat`; never the material
itself. Separate several with `; `.
