---
type: protocol
title: 'Session start: the pickup'
description: 'How a session takes up the queue entry that matches its task.'
tags: [protocol, session, pickup, handoff]
---

# The pickup step

**Trigger.** Your prompt, your brief, your kickoff or the user names a task. Run the pickup then, whatever `handoff-to`
says: the entry is the handoff, and `handoff-to` only says who it went to.

**Before you start:** you have run `git pull`, so the queue is current.

## The steps, in order

**Take the `task-id`** from your brief or kickoff, or from the entry the user picked.

**Read your session id** as the close will read it:

```bash
python3 -c "import sys; sys.path.insert(0, r'<skill>/scripts'); import close_stamp; print(close_stamp.read_session_id())"
```

Where its last line tells you to set `SESSION_HANDOFF_ID`, choose one value for the whole session, such as a new UUID,
and set it in every command that runs one of this skill's scripts. After a compaction, read it from your postscript in
the queue. Take each time below from the system clock, in UTC.

**Read the queue fresh,** after the pull, never from cached state. Find your entry through the Contents block at the top
and read that entry alone: every other entry is another task's.

**Find the entry** whose `task-id:` matches.

- **Your brief or kickoff names an existing task and no entry is there: halt.** Say `"No session-handoff entry for task
  <task-id>. Cannot proceed without a handoff."` Something was lost; do not work around it.
- **The user opened this task directly and no entry was made: proceed.** There is nothing to pick up. Write its entry
  now, as 'A worked entry' in `../session-handover/queue-rules.md` shows, with this postscript, the time directly after
  the brackets: `opened and held by <role> (<session-id>) @ <ISO 8601 UTC>`.

**Check the entry's state.**

| Entry state | What to do |
|---|---|
| Plain heading (not struck), and no row below fits | Open. Strike the heading. |
| Struck, latest holder postscript names **your** session id | You are re-entering. Go on, and skip the duplicate postscript. |
| Struck, with no custody postscript, or the latest is a hand-over (`opened by`, `handed to`, `re-handed to`), and no row below fits | Nobody holds it, whoever it names. Go on. Do not halt: a hand-over is not a lock. |
| Struck, latest holder postscript names another session | Halt, and ask the user: `"Entry <task-id> is held by session <its id> since <its time>. Is that session still open?"` Where it is, stop. Where they say it is not, go on, and write the takeover postscript below. |
| Latest postscript is `completed by`, whatever the heading | The work is done and waits for the task close survey. Tell the user, and go on only if they say the task continues. |
| Latest postscript is `superseded by` or `folded by`, whatever the heading | Halt, and name the task it gives, if any: that task's entry is the handoff. |
| Tagged `[escalated — awaiting the user]` | Pick up only if your kickoff carries the user's disposition of the named `u_id`. Otherwise halt, naming the escalation. |
| Tagged `[on hold — <release>]` | Pick up only if your kickoff carries the user's release, or the release postscript is on the entry. Otherwise halt, naming the release the latest hold postscript gives. |

**Strike the entry heading** if it is not struck: `### <task-id> — ...` becomes `### ~~<task-id> — ...~~`.

**Append the pickup postscript.** It keys as `../session-handover/queue-rules.md` says. Look for a postscript with the
action `picked up by` or `opened and held by`, your session id and your role. If either is there, and no later
postscript hands the task on or completes it, append nothing and log `"Postscript already present (idempotent
re-entry); skipped duplicate append."` Otherwise append:

```
picked up by <role> (<session-id>) @ <ISO 8601 UTC>
```

When you clear an escalation tag, remove the tag in the same save and append this instead, the time directly after the
brackets and the disposition after the time:
`picked up by <role> (<session-id>) @ <ISO 8601 UTC> — carries the user's disposition of <u_id>: <disposition>`.

When you take an entry over from a session the user says is not open, append this instead:
`picked up by <role> (<session-id>) @ <ISO 8601 UTC> — taken over from <its id>, which the user says is not open`.

**Move the entry's line in the Contents block** in the same save, by the Contents rule in
`../session-handover/queue-rules.md`.

**Leave the change unstaged.** The close commits it, and a staged file stops the close.

## Notes

- After the pickup, change nothing in the entry before the close, except to escalate while the user is absent
  (`session-start-uncertainty.md`) or to correct its `branch:` line as `../session-handover/queue-rules.md` allows.
  The entry is struck, and every other session can see it.
- If you crash after the pickup and before the commit, run the pickup again: 'Check the entry's state' finds your
  postscript and adds no second one.
- **Crash repair.** Where the latest postscript is an escalation but the heading is still struck or untagged, repair
  it first: un-strike it, tag it, and commit as 'Escalation' in `session-start-uncertainty.md` sets out. Then check the
  entry's state.
