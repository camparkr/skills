---
type: reference
title: session_log_entry.py
description: Adds the close's entry at the top of the session log, every field read from its source.
tags:
- reference
- session-close
- scripts
---

# session_log_entry.py

**Purpose.** Adds this close's entry at the top of the session log, the file `session-log` names. Where there is none
yet, it creates one that opens `# Session log` and `One entry for each close, the newest first.`, and prints `session
log: created <path>`.

**How it is run.** `python3 session_log_entry.py`, after `close_stamp.py close finished` and `cost_block.py`.

**The title** is `<session-date> — <task-line>`. Where the input has no `task-line`, it takes the front matter `title` of
the newest commission, where the task summary names one; where that has none, the first sentence of the queue's summary.

**The entry**, in order:

1. The header comment and the title.
2. `**Task:**` and `**Session:**`, with the role.
3. `**Environment:**`, the machine the close ran on; the harness; the session's models; and the close's models, `the
   <reviewer> dispatch: <model>; every other step: scripts, no model`. The model comes from one `close-cost.py` call
   with every id in `reviewer-manifest`'s `agent-ids`, so a dispatch made twice is one row.
4. `**Handoff:**`, naming every `handoff-to` item, each as `<who> for <task>` where there are several, joined by `; `;
   the close status; and the succession fields.
5. `**Branch:**`, and `**Token readings:**`, which points to the primary task's lifecycle or to this entry's own block.
6. The task summary, labelled with its source, and the goal, the primary held task's `summary:` in the queue.
7. The flagged uncertainties, with the ids the kickoff and the envelope carry, and `uncertainty_dispositions`, one line
   an item. Both are labelled as the parent's.
8. `**Files modified:**`, one line for each claimed file with the script or dispatch that wrote it, and the session log.
9. `**Reflection, as <user> confirmed it:**`, only where memory files are not named. The confirmed reflection is written
   whole, since it would otherwise be kept nowhere; where the *agent-ethics* skill kept it, the entry names that file.
10. The reviewer's manifest, in a fenced block.
11. `**Decisions this close made:**`, one line for each item of `decisions`, or `none recorded.`
12. `**Gotchas and constraints found:**`, the heading of each gotcha and lesson written this close, read from git.
13. `**wall-times:**`, `**elapsed:**` and `**skills-fired:**`, as below.

**wall-times.** One line for each phase holding both stamps in `close-stamps.yaml`. `kickoff-authoring` and
`reflection-at-close` read `not applicable` where neither of their stamps is there. A phase started and not finished is
left out, and the script prints its name.

**elapsed.** Times read, not computed, except the seconds of the reflection's two parts.

- Where the reflection's three stamps are there: `- reflection, composed by the parent: started <started> surfaced
  <surfaced> (<seconds> s)` and `- reflection, read and confirmed by <user>: surfaced <surfaced> finished <finished>
  (<seconds> s)`. Without the surfaced stamp, neither line.
- For each reviewer dispatch, the row the tool `call-reader` names gives for that agent: `- <reviewer>-dispatch (<first
  8 of its id>): started <time> finished <time> (<seconds> s)`.
- Where `memory_write.py` ran this close, its run-time rows summed: `- memory_write.py: <seconds> s over <n> run(s)`.

Where there is no value the line reads `unrecorded (<reason>)`, and `- none recorded` where nothing ran. No reading stops
the close. The block is kept apart from wall-times because other tools parse those lines.

**skills-fired.** The output of the tool `session-skills` names, word for word, or `not-measurable (session-skills.py
exited <code>)`. The tool is run with the session's id as its one argument.

A value that only a tool the settings do not name could give reads `unrecorded (no tool named)`.

**A close whose task has no records.** At a close holding no task, or where task records are not kept, two fenced `yaml`
blocks follow the skills: `**survey:**`, the survey's answers, absent where there are none; and `**handoff-cost:**`, the
keys `cost_block.composed` gives, then `run-times:` with this session's rows. Where no task is held:

- the title is `<session-date> — <task-line>`
- `**Task:**`, the summary and the goal read `none (no queued task)`
- `**Branch:**` is the checked-out branch and ` on <repository>`
- the uncertainties are not numbered.

**The write.** The entry goes before the first line starting `<!-- agent:`. The proof is the parse: one more entry,
first, and every other entry byte for byte. An entry with this run's header comment and title is already written, and is
skipped.

**Exit codes.** 0 written or already there; 1 refused, nothing written: a `reviewer-manifest` of the wrong shape, an
agent id for which `close-cost.py` prints no row, a claimed file or lifecycle missing, the log changed while the script
ran, or a failed proof; 2 cannot run, as one line with no traceback; 3 no session id.
