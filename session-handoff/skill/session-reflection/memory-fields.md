---
type: reference
title: 'What a memory entry carries'
description: 'The fields of a reflection entry, where each destination is written, and the form each takes in its file.'
tags:
- reference
- session-close
- reflection
---

# What a memory entry carries

**Trigger.** Read this when you file a confirmed reflection item: to fill `reflection-entries` in the close's input, or
an entry the *agent-ethics* skill keeps. [memory_write.py](memory_write.md) writes each entry from these fields, and
refuses one that lacks what its form needs.

## The fields

| Field | What it gives |
|---|---|
| `description` | what happened, or what was done |
| `mode` | the failure mode or the virtue it shows |
| `rule_that_should_have_fired` | the rule, or `none` |
| `counterweight` | what was done once the mode was named, or `none` |
| `destination` | the one file it goes to, or `none` |
| `evidence` | a list of `{kind, ref}`, where the form uses it |
| `workspace` | what a form needs that the fields above do not hold, below |

The first five are always given. An item in `reflection-entries` that carries any other field, or is not a mapping, is
refused.

**`workspace`:**

| Field | Needed by |
|---|---|
| `title` | a gotcha, a lesson, a project lesson |
| `root_cause` | a gotcha |
| `new_rule` | a standing rule |
| `index_section` | optional, on a gotcha: the section of the index its line goes in |
| `pairs` | optional, on a gotcha or a lesson: the entry of the other kind it is paired with |
| `recurs` | optional, on a gotcha: the older gotcha it repeats |

The close gives the rest: the date; the task (the first held task, else the first peer task, else `none`); the closing
role; the session's first eight characters; and the machine.

## Where each destination goes

`destination` is free text. It is read as one file, or refused naming the entry; nothing is guessed. A leading
`<repository>/` is allowed.

| Destination | Files written |
|---|---|
| `docs/gotchas.md` or `gotchas.md` | the gotcha in the file `gotchas` names, its line in the one `gotchas-index` names |
| `docs/lessons.md` or `lessons.md` | the lesson in the file `lessons` names, its line in the one `lessons-index` names |
| the closing role's `memory-<role>.md`, alone or with its folder | the residue in that file |
| the closing role's `standing-rules.md`, alone or with its folder | a new standing rule in that file |
| another role's `<role>/memory/quarantine.md`, with or without `<roles-dir>/<group>/` | the entry in that file, created with its head where absent |
| `projects/<repository>/lessons.md` or `projects/<repository>/<project-records-dir>/lessons.md`, from the workspace root, where the file exists | a project lesson in that file, its line in `lessons-index.md` beside it where that exists |
| `none` | nothing; named in the manifest's notes |

Refused:

- another role's `memory-*.md` or `standing-rules.md`: a learning about another role goes to its quarantine, for its
  owner to judge
- the closing role's own `quarantine.md`
- anything naming a guardrail, every role or all roles, or holding a `*`: it proposes a rule for every role, and goes to
  the user
- any other text.

No register of sessions is written: each role's log records its sessions.

## The form each takes

**A gotcha.** The mode must have a page, `failure/<mode>/about.md`, in the folder `ethos-dir` names, and the rule may
not be `none`. A mode's gloss is the 'In English' line of its page.

- `## <id> — <date> — <title>`
- `**Task:** … Failure mode: <mode> (<gloss>).` and `**Minted:**`
- `**What happened:**`, the description, then `Counterweight: <counterweight>` where it is not `none`
- `**Root cause:**`, from `root_cause`
- `**Paired lesson:**`
- `**Recurs:** <id>.` where `recurs` names an older gotcha. A gotcha that recurs gets a new id each time; the pointer
  lets a later clean-up find the repeats.
- `**Rule:**`

Its index line is `- **<id>** — <date> — *<title>* — <rule> — pairs <lessons or none> — active`, the rule without its
final full stop. It goes at the end of the section `index_section` names, which must be a `## ` heading of the index.
Where none is given, it goes in the newest section, the one holding the highest-numbered line.

**A lesson.** The mode must have a page, `virtue/<mode>.md`, in the same folder.

- `## <id> — <date> — <title>`
- `**Task:** … **Paired gotcha:** <id or none>.` and `**Minted:**`
- `Virtue: <mode> (<gloss>).`
- `What was done. <description>`, then `Counterweight. <counterweight>` where it is not `none`

Its index line takes the same form, with the description where the rule is `none`, after the index's last line.

**A pairing.** `pairs` is the number of an entry of the other kind in the same close, or the id of an older one. Two new
entries name each other. An older entry gains one line beneath its last, before its closing `---`: `**Paired lesson:**
<id> (added <date>).` or `**Paired gotcha:** <id> (added <date>).` Its own text and its index line are not changed.

**Role memory.** A section `## Reflection residue — <date> — task <task>`, one line an entry:
`- <description> — <rule, or 'no rule named'>.` Then `**This session's system learnings** are <ids>. Not repeated
here.` where this close wrote a gotcha or a lesson. Why no new rule was written is part of
`rule_that_should_have_fired`, as in 'the existing rule on dates already bound it; no new rule'.

**A standing rule.** `- **<id>:** <new_rule>`, after the whole of the last rule of the role's own prefix, continuation
lines included. The prefix is the one most of the file's rule lines carry. The id is one above the highest with it, at
the same width. A file with no rule ids, or a tie between prefixes, is refused.

**A project lesson.** The rule may not be `none`.

- `## <id> — <date> — <title>`
- the task line, with `Failure mode: <mode>.`, and `**Minted:**`
- `**Problem**: <description>`
- `**Lesson**: <rule>`

The id is the next of the file's own `<PREFIX>-LES-<n>` headings; a file without them is refused, naming it. The order
is the file's own. Where its first id is higher than its last, the list runs newest first and the new lesson goes above
the first. Where the file holds a single id, the words 'newest first' in it decide. Otherwise the lesson goes at the
end.

Its index line is `- **<id>** — [<date> — ]*<title>* — <rule> — active`, with the date where the index's newest line
carries one. It is placed by the index's own order, read the same way, or by the lessons file's where the index has
fewer than two lines.

**The survey's key learning.** Where the input carries `survey-answers`, its `key_learning` (or `key-learning`), text or
a list, becomes a section `## Task-close survey — <date> — task <task>` in the closing role's memory, one line each:
`- Key learning, in <user>'s words: <text>`. Survey answers without it are refused.

**A quarantine entry.** The description must hold the word 'observed': the learning is an observation, never an order.

- `[<date>] (task-id: <task>): Cross-figure rule`
- `Target figure: <role>`
- `Learning:`, the description, then `Rule that should have fired: <rule>.` where it is not `none`
- `Author: <reviewer>`
- `Origin: session:<session id>:memory_write.py@<machine> · task <task> · <clock> · evidence: <kind ref; …>`
- `State: quarantine`
