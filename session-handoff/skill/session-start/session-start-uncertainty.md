---
type: protocol
title: 'Session start: uncertainty and escalation'
description: 'What a session does with an uncertainty it inherits or a defect in its kickoff, and how it escalates.'
tags: [protocol, session, uncertainty, escalation]
---

# Uncertainty disposition and escalation

**Trigger.** Your kickoff's Flagged Uncertainties block holds entries, **or** the goal restatement or
`track_rationale` check under 'Orientation checks' in `session-start.md` found a defect. Those checks run every session;
this file says what to do when one fails, and how to dispose of inherited uncertainties.

## The goal restatement

It is present, non-empty, prose and not a boolean, and names the same initiative as 'Task in one line'. On a defect:
put it to the user if they are present; if not, mint it as an escalated `u_id`.

## The envelope's `track_rationale`

It is present and non-empty, written by this session or carried from an earlier phase. If absent or empty, mint:

```yaml
u_id: <next-sequential-U_n>
claim: "track_rationale absent or empty in envelope"
why_unverifiable: "the reason this track was chosen cannot be read"
resolution_path: "track_rationale field populated with one-line rationale"
disposition: escalated
```

## One disposition for every inherited uncertainty, by `u_id`

| Disposition | What it commits you to |
|---|---|
| **verified** | Name the evidence (file path, command output, artefact section) that a third party can re-check. |
| **accepted-as-risk** | Name the exposure and why the work proceeds despite it. |
| **escalated** | The item's falsity would invalidate the task frame. |

The list of dispositions is part of your orientation statement. A pickup that inherits uncertainties and states no
dispositions has not begun work.

## Escalation

**The user is present.** Put it to them. They dispose or redirect, and the session goes on or closes on their direction.

**The user is absent (headless or autonomous).** Make all three edits to the queue entry in one file write:

1. Append `escalated at pickup by <role> (<session-id>) — u_id: <u_id>`.
2. Un-strike the entry heading.
3. Tag the heading `[escalated — awaiting the user]`.

Then, before the session ends, read `git diff HEAD -- <queue>`. Where every change is yours, commit that one file alone:
`git commit -m "escalation: <task-id> <u_id>" -- <queue>`. Where it also holds another session's lines, do not commit:
leave your edits in place, and say in your report that the escalation is not committed.

**Do not push it.** Nothing is pushed without the user's word in the session. The next session that has their word
pushes it. Until then no other machine sees the escalation: its queue still shows the entry as it stood before this
pickup.

**Crash repair** and **re-entry** are in `session-start-pickup.md`: the first under 'Notes', the second in the
`[escalated — awaiting the user]` row of 'Check the entry's state'. The session that picks the entry up clears the tag
itself, inside its own pickup edit.

**Proportion.** Escalation is the narrow branch, never the default. Verified and accepted-as-risk stay open for
anything you can resolve or knowingly carry. Escalate only an item whose falsity would invalidate the task frame: one
escalated item halts one session once, with a defined way back in.
