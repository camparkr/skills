# The brief

Load this file only when the brief writer refuses a brief, when you write a brief by hand or when the dispatch check
refuses a dispatch. Load 'A brief with no persona' when you write a brief with no persona, 'The options `brief.py`
takes' before you give `brief.py` an option you have not given before, and 'The worktree check' where your harness branches worktrees from somewhere other than the local `HEAD`, or
you made the worktree yourself. Do not load it for a brief `brief.py` writes without refusing, from options you have
given before.

Every member gets a brief: one Markdown file, whose absolute path is the first path its prompt names. The ledger's
capture takes the first readable file a prompt names as the brief and reads its front matter. If another file comes
first, the record reads that file instead and says the dispatch was never triaged.

The brief writer, `scripts/brief.py`, writes each brief to this format. It refuses a brief that breaks any rule
below, gives the reason and writes nothing. The `subagent-return` skill's `SKILL.md`, 'Before you send a member',
says which of its checks each part of a brief keeps from failing.

## Front matter

| Key | Holds |
|---|---|
| `persona-name` | the persona the brief is for: the recipient, never the author |
| `act_kind` | the kind of act the part asks for, as the act decision read it |
| `task` | the task's id |
| `member` | the member's id, as the plan issues it. Ids are unique within a session, and hold only letters, digits, `.`, `_` and `-`, beginning with a letter or digit, so a pending file's name can keep them |
| `attempt` | the attempt number: `1` for the first dispatch, one more for each re-dispatch |

The keys above are the ledger capture's default names, which it reads unless its settings say otherwise. A project
with its own names maps them in the ledger's settings, under `frontmatter`. A project that keeps its keys under a
prefix maps them like this:

```json
{
  "frontmatter": {
    "persona-name": "team.persona",
    "act_kind": "team.kind",
    "task": "team.task_id",
    "member": "team.member",
    "attempt": "team.attempt"
  }
}
```

A dotted key is a path, read one name at a time. So in the front matter `team.persona` is `persona` nested under
`team`, and a key written with the dot in it is never read:

```yaml
team:
  persona: <persona>
  task_id: <task id>
```

The writer writes each value at the key the settings name for it, and refuses where they name no key for `member` or
`attempt`. It writes the kind as the ledger's `kind_names` map spells it, where the settings name one, and refuses a
kind the ledger's list of kinds does not hold.

**Fixed fields.** A workspace whose front-matter validator requires more fields, such as a `type`, sets them in the
ledger's settings, under `brief_frontmatter`. It maps each key, dotted for nesting as above, to a string on one line
or a whole number. The writer writes these first in every brief, in the order given. With no `brief_frontmatter`, or
an empty one, it writes nothing more. It refuses the brief where the setting is not such a map, or where a key names
no field, or is, sits under or holds one of the keys above or another of the setting's own keys.

## Body

The body holds these parts, in this order.

**The opening instruction.** The body opens by telling the member to read its persona's file, its memory index and
the memory that index lists, before it does anything else. It names the file and the index, each by its absolute
path:

```markdown
Before your first act, read your persona's file, `<absolute path>`, its memory index, `<absolute path>`, and the
memory that index lists.
```

The memory index is the file at the path the setting `memory_index` names, in the ledger folder's `config.json`,
read against the persona file's folder. With no path set, it is `index.md` in that folder.

**No memory index.** Where no file stands at that path, the brief names no memory index and still goes out. Its
opening instruction is this sentence instead, its second path being the one where no index stands:

```markdown
Before your first act, read your persona's file, `<absolute path>`. No memory index stands at `<absolute path>`, so
there is none to read.
```

**The task.** What the part asks for, the files it reads and changes, named as 'Paths that do not resolve' says, and
what done looks like. Where the delegation comes from a specification, a build specification, a DESIGN.md or a
commission, the task quotes the passage it carries and does not restate it. The writer copies each section `--source`
names, whole, its heading included, each line quoted with `> `, under a line naming the file by its absolute path and
the section by its heading:

```markdown
Quoted from `<absolute path>`, the section `<heading>`:
```

The text of the task file `--body` names follows, less any front matter: only what the source lacks. Its lines are
not quoted, so every unquoted line of the task is the brief writer's own. With no source, the task is that text
alone. A path the quoted text names must resolve, like any other the task names. The task holds no `## Write set`
section of its own, since the capture would read that as the write set.

**Below the line, where it applies.** Where the persona decision found no persona adequate, the body says so in a
sentence of its own, with the adequacy probability and the line. The writer fills it from the `below_line` value in
the member's pending triage file:

```markdown
No persona was found adequate for this part. You were the closest, at <probability> against a line of <line>
(definition version <version>). If the part asks for work your role does not cover, say so in your report.
```

**The assigned settings, where they are given.** Where you give `brief.py` the model and effort you dispatch the
member at, the body states them in a sentence of its own, so the member can name them in its report:

```markdown
You run on <model> at <effort> effort, as the triage assigned them. Where your report names a model and effort, give
these as the ones assigned.
```

**The write set.** A section headed `## Write set`, one path or folder prefix a line, or the single word `none`
for a read-only member:

```markdown
## Write set

src/report/
docs/report.md
```

- Every path is relative to its repository's root. Never give the main checkout's absolute path, or a path that
  begins with `~` or leaves the repository.
- All the paths lie in one repository, the top folder of a git working tree. A part whose writes span two
  repositories is split into one member for each.
- A folder prefix ends with `/`, and covers everything under it.
- A path may name a file the member is to create. It need not exist, but its repository must.

Inputs other than the write set, such as the persona's file and memory, may be read from the main checkout by
absolute path.

**What the work is checked for.** The instruction in the `subagent-return` skill's
`references/brief-instruction.md`, copied word for word, with its placeholders filled from the return check's
settings as that file says. It tells the member what to write, where, with what front matter and how to end its
report. That file is its one home. The writer refuses a brief where the settings name no front-matter validator,
since the instruction could not be filled.

## Paths that do not resolve

Before the brief is written, its paths are resolved: the persona's file and each absolute path the task names. A
path that does not resolve stops the brief, and the parent is told which path failed. The memory index is the one
exception, as 'No memory index' says.

`SKILL.md`, 'Write each brief', says which paths the task names by absolute path and which relative to the
repository's root.

An absolute path here begins with `~/`, a drive letter or `/` followed by at least two names, so a quoted slash
command such as `/review` is not one. A path in quotation marks is quoted text, not an input, and a bar (`|`) ends a
path.

## What else stops a brief

The writer also refuses a brief, writing nothing, where:

- the member id holds a character other than those the front matter table allows, or the attempt is not a whole
  number from 1;
- a source's file does not exist, holds no section of that heading or holds more than one, or a source is not
  `<path>#<section>`; or neither a source nor a task file is given;
- a file already stands at the brief's path;
- the member's pending triage file names another persona or another kind than the brief: record a persona override
  in the pending file first; or
- the pending file records the member as sent with no persona: a brief naming a persona would put it on the record.

Before it writes, it reads the brief back with the ledger capture's own readers: the front matter must give the
member and attempt, and the write-set section the paths given.

## The Triage Subagent's brief

No script writes the Triage Subagent's brief: you write it by hand, in the plan folder, from this template. Fill each
`<...>`, and leave out a line marked 'where' when it does not apply. Leave out the opening instruction where your
project names no persona file.

```markdown
---
persona-name: <the Triage Subagent's persona, where your project names one>
task: <task id>
act_kind: <the kind of act, where you name one>
---

Before your first act, read your persona's file, `<absolute path>`, its memory index, `<absolute path>`, and the
memory that index lists.

Read <this skill's SKILL.md, by its absolute path>. Propose the parts as its 'Divide the delegation' says, applying
its questions before you divide, its rule for the synthesiser and its 'Never when you divide work'. Run no planner.py
and dispatch nothing: the parent ran planner.py and sent you, and sends each member itself. Then run its steps 'Ask
each part's decisions', 'Write each brief' and 'Write the plan file'.

Plan request: <plan request id>
Session: <session id>
Ledger folder: <ledger folder>. Give it plan.py as --ledger: it reads the unaided effort file there from your
worktree.

The delegation: <the delegation, with each piece under the name you gave planner.py>

Options for decide.py and brief.py: <the roster, the stage, your own persona and any forms map or
reachable list>
Plan folder: <relative to the repository's root>. Its part files, briefs, proposal and plan file go here.
Main checkout: <folder>. Give it brief.py as --repository for each writer's brief, and plan.py as --main.
Plan history: <the folder that holds every plan folder>. Give it plan.py as --history.
Files the members read: <each by its absolute path in the main checkout, not in its own worktree>

Stop before any dispatch. Return the plan file, each part's pending file and brief, each part you send back, and each
part answered `keep`, which you leave out of the plan's members and name among the parts you leave to the parent.

## Write set

<the plan folder, relative to the repository's root>/
```

**Front matter.** The capture copies the dispatch record from these keys. Put each at the key the ledger's settings
map names for it: a key with a dot in it is a path, so write it as nested keys, as 'Front matter' shows. A key the
capture cannot read leaves its value unrecorded on the record. With no `act_kind`, the ledger's own triage reads the
kind, where its settings name one. Give the brief no member key.

**The ledger folder** goes to `plan.py` as `--ledger`. The Triage Subagent writes the plan in its worktree, where the
default ledger folder is the worktree's own, which holds no effort file, so without `--ledger` the script refuses the
plan request.

**The plan request id** stands alone in the brief, as the template's line gives it. The dispatch check lets the
Triage Subagent's dispatch through on that id, and its dispatch record says it is the planner's and names the plan
request.

**The persona file.** Where your project names a persona file for the Triage Subagent, name that persona in the
front matter, and open the body with the same opening instruction as every other brief, as 'The opening
instruction' gives it. Where no memory index stands, use the sentence 'No memory index' gives instead.

**The write set** is the plan folder. The Triage Subagent is a writer, so the `subagent-return` skill's check 4,
writes stay in the write set, reads `pass` or `fail`.

## A brief with no persona

No script writes this brief: you write it by hand, from this template. It names no persona and holds no opening
instruction, since there is no persona file to read. Put each key at the name the ledger's settings give it, as 'Front
matter' says. Give the member id and attempt exactly as the no-persona command gave them, so the dispatch check finds
the pending file.

```markdown
---
task: <task id>
member: <member id>
attempt: <attempt>
act_kind: <the kind of act, where you name one>
---

<What the member is to do, each file it reads by absolute path, and what done looks like.>

## Write set

<each path relative to the repository's root, or none>

<The instruction from the subagent-return skill's references/brief-instruction.md, filled as that file says.>
```

## The options `brief.py` takes

`SKILL.md`, 'Write each brief', gives the options every brief needs. Here are all of them:

```bash
python3 <skill>/scripts/brief.py --out <brief path> --member <id> --attempt <n> --persona <name> \
  --persona-file <path> --kind <kind> --task <task id> [--source <path>#<section> ...] [--body <task file>] \
  --write-set <path> [--write-set <path> ...] [--repository <folder>] [--ledger <ledger>] [--session <session id>] \
  [--pending <pending file>] [--model <model> --effort <effort>]
```

- `--repository` names the repository the write set lies in, where it is not the one your shell is in. Each
  write-set path is relative to its root.
- `--ledger` and `--session` say where the member's pending triage file is: the script finds it in the session's
  pending folder, the session being `--session` or else `CLAUDE_CODE_SESSION_ID`.
- `--pending` names the pending triage file. Give it only where the file sits elsewhere.
- `--model` and `--effort` name the model and effort you dispatch the member at, from the triage's result. Give both
  or neither; with both, the brief states them.

## The worktree check

`worktree_check.py` checks the write set against the commit the writer's worktree will branch from:

```bash
python3 <skill>/scripts/worktree_check.py --brief <brief path> --ledger <ledger> [--repository <folder>] [--base head|remote]
python3 <skill>/scripts/worktree_check.py --brief <brief path> --ledger <ledger> [--repository <folder>] --worktree <worktree folder>
```

`--base` names the commit your harness branches worktrees from: `head`, the default, for the local `HEAD`, as
Claude Code does with `worktree.baseRef: "head"`, or `remote` for the remote's default branch. Where you made the
worktree yourself, use the second form: the check reads the commit the worktree holds.

## The dispatch check

Where the user has placed it, the dispatch check runs before each of your Agent and Task calls. It finds the brief as
the capture does, the first readable file the prompt names, and reads its member and attempt. It refuses, with the
reason:

- a call that has no pending triage file for its member and attempt and is not the Triage Subagent's. Where the brief
  names its member, the refusal prints the no-persona override's command for it;
- a call whose model is absent or is not the one the last no-persona override in its pending triage file records. The
  refusal gives the model passed and the model recorded, and prints that override's command; and
- a call whose effort is absent or is not the level its pending triage file records. That level is the last effort
  override's, else the one the last no-persona override gives, else the effort decision's. The refusal gives the effort
  passed and the level recorded, and prints the command that records another level: the effort override's or, where the
  no-persona override gave the level, that override's. Send the call again with the recorded level, or first record
  another level and your reason with that command.

The effort rule holds even where the file records that another decision failed, or that the part goes with no persona.
At the recorded level, both calls go through. The check never holds these to an effort:

- the Triage Subagent's dispatch;
- a call whose pending triage file records no level, because the effort decision failed, the model is offered no level
  or no triage ran and the no-persona override gives no level;
- a call whose pending triage file cannot be read;
- a call whose tool takes no effort;
- a message to a running member, which never reaches the check; and
- a member's own dispatch, which the check never refuses.

Where the triage ran but the file records no level, your unaided effort is the one to pass. The check lets a call
without it through, and `close` still reports that call as a fault.

A call refused for its model or effort, or by the `subagent-return` skill's gate, keeps its pending triage file, so
the corrected call needs no new triage. A check that errors refuses nothing.
