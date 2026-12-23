---
name: subagent-triage
description: "Plans a team of subagents before any is sent. For each part of a delegation it chooses who takes it, on which harness and model and at what effort, and whether sending it does the work better than doing it yourself, writes the part's brief and records why each was sent where it was or kept. Use it before every Agent or Task call, whether the delegation is one part or many, and when a planned team's work is done. Triggers: /subagent-triage, plan this team, split this delegation, which persona should take this, what effort should this get, keep or send this part, close the plan. Not for your own search, fetch or MCP tools, which send no subagent, for a message to a running subagent or for checking what a subagent returned (use subagent-return)."
---

# subagent-triage

This skill sits between you and every subagent you send. For each part of your delegation it chooses who takes it,
on which harness and model and at what effort, says whether sending the part does the work better than you doing it
yourself, and writes the brief. It records each value in a pending triage file, and the ledger's capture copies that
file onto the member's dispatch record, or, for a part you keep, onto a kept record. You never write the ledger.

Its decisions are written for Jev, TypeSafe's decision engine, at model `jev-1.13.0`. The key is read from
`JEV_API_KEY`. A request goes to Jev only for a session whose classification the user allows. The ledger's
`classification` setting names the record of classifications. Only `public` is allowed unless the ledger's
`classifications_sent` setting gives another list.

## Terms

- **parent**: you, the agent sending the work.
- **part**: one portion of a delegation, sent to one member.
- **piece**: a portion of a delegation as you hand it over to be divided, named, with the effort you would give it
  unaided. Each part comes from one piece.
- **member**: one subagent of your team, known by its member id and its attempt number. A re-dispatch is the
  member's next attempt.
- **persona**: the role a member is briefed to take, with its own file and memory. Its **group** is the standing home
  the roster gives it.
- **roster**: the file listing the personas you may send work to.
- **brief**: the file that tells a member what to do. Its absolute path is the first path in the prompt.
- **write set**: the paths a member may write, or `none` for a read-only member. A member with a write set is a
  **writer**, and runs in its own **worktree**.
- **dispatch**: an Agent or Task call that sends a member. Its **dispatch record** is the line the ledger writes for
  it.
- **the ledger**: the record of each session's calls that the `subagent-ledger` skill keeps. Its **capture** is the
  hook that writes it.
- **pending triage file**: the file this skill writes for a member before its dispatch. The capture copies it onto
  the dispatch record and removes it, unless a check refused the call.
- **line**: the probability at or above which a decision's answer counts. An answer **below the line** is still
  used, and its record marks it.
- **the Triage Subagent**: the subagent you dispatch once for a delegation that divides, briefed with this skill to
  propose the team and stop before dispatch. The scripts and the ledger call it the **planner**. The **plan file**
  records the team it proposed.
- **hop**: a hand-over of a member's output to you or to another member. The Triage Subagent's plan is a hop too,
  from its plan request to you, of the kind `plan`. At the close a hop is marked **cited** where your next output used
  it, and **not cited** where it did not. The next dividing delegation of the same pattern runs without the Triage
  Subagent where his hop was not cited, unless you restore him.
- **keep**: you do a part yourself and send no member. `keep.py` records it, and the ledger's capture writes a **kept
  record** for it. A kept record is no call: it has no call id and no return, and the ledger counts it apart from
  calls.

## Which calls go through it

Every Agent or Task call is a dispatch, whether or not you planned to use the skill. A search or a page fetch sent as
an Agent call is a dispatch like any other: the dispatch check, where the user has placed it, refuses any call with no
triage and any call not at the effort its triage recorded ('Dispatch'), and the ledger must hold every dispatch to be
checked. Where no persona on the roster fits such a call, the no-persona path ('Which path') is the lighter one: it
asks no decision, records your reason in the member's pending triage file, and the dispatch check lets the call
through. Your own search, fetch and MCP tools send no subagent: they are not dispatches, and the ledger records each as
a call of its own. A resumption, or a message to a running member, continues an earlier dispatch and does not go
through again.

## Commands

In the commands below, `<skill>` is this skill's folder, the one holding this file, and `<ledger>` is the ledger folder
(by default `SUBAGENT_LEDGER_DIR`, else `<repository>/.subagent-ledger`). Each script prints one JSON object and exits:

- 0 where it did what was asked;
- 1 where it refused its input, with the reason, or could not read an argument;
- 2 where it cannot run: a skill it needs is not found, or a file it reads is not in the shape it needs. For a skill
  not found, the scripts look for the `subagent-ledger` and `subagent-return` skills beside this one: where they sit
  elsewhere, set `SUBAGENT_LEDGER_SCRIPTS` and `SUBAGENT_RETURN_SCRIPTS` to their `scripts` folders and run it again.
  For a file, the reason names it, and [`references/inputs.md`](references/inputs.md) gives each file's shape; and
- 3 where a request `decide.py` makes to Jev failed or was held, or `close.py` or `team_report.py` found faults.

`--help` prints a script's own description, which names each of its exits, and exits 0. The settings this file names
sit in the ledger folder's `config.json`.

## Which path

The sections from 'Check the ledger is writing' to 'Close the plan' are the steps, in the order they run. Choose the
path first: each runs only the steps listed for it under the table.

| Path | It is this path when | Load at the start |
|---|---|---|
| One part | the delegation asks for one kind of act and writes in one repository at most ('Divide the delegation') | nothing: each step names its own trigger |
| A pipeline stage | a ratified pipeline fixes the persona for the stage, or the `subagent-return` skill fixes it for its Checking Subagent | `references/decisions.md`, 'The options `decide.py` takes', for `--fixed-figure`, `--fixed-by` and an independence condition |
| A delegation that divides | 'Divide the delegation' finds more than one piece, or you want the delegation planned | nothing: 'Divide the delegation' loads `references/brief-format.md`, and 'Write the plan file' and 'Close the plan' load `references/plan-format.md` |
| A dispatch with no persona | no persona on the roster fits the call, such as a one-off search or fetch, or the dispatch check refused it and printed the no-persona command | `references/brief-format.md`, 'A brief with no persona', to write the brief by hand |

- **One part:** 'Check the ledger is writing', 'Read the task's stage', 'Ask each part's decisions', 'Override a
  decision' where you choose otherwise or keep the part, 'Write each brief', 'Check each writer's worktree' where it
  writes, 'Dispatch' and 'Re-dispatch a member whose work you reject' where you reject its work. No Triage Subagent,
  plan file or close. A part you keep takes only the steps up to and including 'Override a decision': it gets no brief
  and no dispatch.
- **A pipeline stage:** as for one part, with the stage's options to `decide.py`.
- **A delegation that divides:** every step. The Triage Subagent proposes the parts and runs 'Ask each part's
  decisions', 'Write each brief' and 'Write the plan file'. Where `planner.py` leaves him out ('Divide the
  delegation'), you run those three steps yourself, under the plan request it issued, and skip 'Bring the plan folder
  home': the delegation still divides, so you still write the plan before the first dispatch.
- **A dispatch with no persona:** 'Check the ledger is writing', 'No persona' under 'Override a decision', a brief by
  hand, 'Check each writer's worktree' where it writes and 'Dispatch'.

The plan names each brief, so the briefs come before it.

## Check the ledger is writing

Before a team's first dispatch, check that the capture wrote this session's witness line, the line it writes at a
session's start:

```bash
python3 <skill>/scripts/witness.py [--ledger <ledger>] [--session <session id>]
```

The script takes the session id from `--session`, or else from `CLAUDE_CODE_SESSION_ID`, and prints it as
`session`. Use that id in every later command. It looks only in this session's own ledger file, and a line naming
another session does not count.

If it exits 1, stop. Tell the user the ledger is not recording this session, with the reason it printed, and send
no member. A team sent with no record cannot be checked afterwards.

## Read the task's stage

The persona and effort decisions take the task's stage as a fact. Read it once per task, to see what they will be
given:

```bash
python3 <skill>/scripts/stage.py --task <task id> --build-root <folder> --ratified-root <folder> [--task-key task_id] [--status-key status]
```

Each `--build-root` and `--ratified-root` names one folder, or a glob pattern naming several. The stage reads
`build specification`, `ratified specification` or `unrecorded (...)`. A file whose front matter cannot be read is
listed under `unreadable`, and a root that names no folder under `roots.naming_no_folder`: check both before you go
on. [`references/decisions.md`](references/decisions.md), 'The task's stage', says which file sets each stage and
when to give the key options: load it the first time you read a stage in a project, or when it is not the one you
expected.

## Divide the delegation

Before you divide, ask:

- Does the work hold more than one kind of act, or need writes in more than one repository? Then it divides: the
  scripts would split it anyway.
- Can two pieces run at once without writing to a shared path? Then they may run side by side.
- Is a piece's report only something you would pass on to another piece? Then fold it into the piece that uses it,
  since an unused hand-over is dropped from the next plan anyway.

**One part, or a pipeline stage.** Ask its decisions with the whole delegation as the part and one member id, such as
`m1`. The pipeline is the plan: send each stage as one part, with `--fixed-figure` naming the persona the pipeline
fixes, `--fixed-by` naming the pipeline, and any independence condition the stage carries.

**A delegation that divides.** Dispatch the Triage Subagent once, unless the script below leaves him out. First name
the delegation's pieces, the effort you would give each unaided and the kind of act each is. Then run:

```bash
python3 <skill>/scripts/planner.py --ledger <ledger> --session <session id> --history <folder> [--history <folder> ...] \
  --effort <piece>=<level> --kind <piece>=<kind> [--effort <piece>=<level> --kind <piece>=<kind> ...] [--restore "<why>"]
```

Give `--effort` and `--kind` once for each piece. A piece's name holds only letters, digits, `.`, `_` and `-`, the
level is one of `low`, `medium`, `high`, `xhigh` or `max`, and the kind is one of the kinds
[`references/decisions.md`](references/decisions.md) lists. Give `--history` the folder that holds every plan folder,
as 'Write the plan file' does. The script writes the Triage Subagent's own pending file and your unaided efforts and
kinds beside it, and prints `plan_request`, a new id.

**Where he is left out.** The kinds make the delegation's pattern. Where the last closed plan of that pattern marked
the Triage Subagent's hop not cited, the script writes no pending file for him. It still prints a `plan_request`,
marks its effort file that he was left out, names that plan, and prints `pending_file` as `null` with `left_out` and
`planner` saying so. It exits 0. Do not dispatch him. Divide the delegation yourself, under that plan request: name
the parts, ask each part's decisions with `--plan-request` and `--piece`, write each brief and write the plan with
`plan.py --plan-request`, before the first dispatch. The plan you write has no hop for him, and you close it as any
plan. Where you send the pieces with no plan, `close` given the plan request ('Close the plan') reports each such
dispatch as a fault.

To have him run anyway, give `--restore` and your reason. The script then writes his pending file as usual, records the
restore in the effort file, and the plan carries it among its changes. A restore where no plan left him out is
refused.

Give the plan request a plan folder of its own inside the repository, such as `plans/<plan request>/`. Its brief,
part files, the members' briefs and the plan file go there, and are committed: the next plan's history and any later
check read them.

Write the Triage Subagent's brief by hand in the plan folder, and make its absolute path the first path in the prompt.
[`references/brief-format.md`](references/brief-format.md), 'The Triage Subagent's brief', gives what it holds as a
template: load that section when you write it.

It is a writer, so it runs in its own worktree. Commit its brief by path, check its worktree as for any writer ('Check
each writer's worktree'), and dispatch it.

The Triage Subagent proposes the parts, each part's write set, which parts run in parallel and who writes the
synthesis, keeping to 'Never when you divide work'. The synthesiser is you, unless the reports together are more than
you can compare in one read, or the synthesis is itself a verdict on the members' work: then a separate member writes
it, so no one judges their own work. A part that 'Ask each part's decisions' sends back to you, that is the user's to
settle, or that it answers `keep`, gets no brief and is left out of the plan's members: it returns that part to you
with the reason, and you do a kept part yourself ('Override a decision'). It dispatches no member and overrides no
decision. Both are yours.

## Ask each part's decisions

Decide the effort you would give each part unaided before you see the skill's: the scripts stamp it from the clock
before any decision is asked. For a delegation sent as one part, give it as `--effort-unaided`. For a part the
Triage Subagent proposes, `planner.py` stamped it already, for the piece the part comes from: give `--plan-request`
and `--piece` instead.

Then write the part's text to a file. The act decision reads that file, and reads each act it names as a kind of its
own. So the part file holds only what the part asks the member to do: the act, its inputs and what done looks like.
Leave out instructions on how to report, your reason for sending the part, and your own steps, such as a commit or a
merge you make once it returns. A part file that carries them can read as `two-or-more` and be split. Where the
member needs them, they go in the brief's `--body` file, which the act decision never reads ('Write each brief').
Then run:

```bash
python3 <skill>/scripts/decide.py --delegation <part file> --roster <roster file> \
  --ledger <ledger> --session <session id> --member <id> --attempt <n> \
  (--effort-unaided <level> | --plan-request <id> --piece <name>) \
  --task <task id> --build-root <folder> --ratified-root <folder> --parent-persona <your own persona>
```

Add the stage options you gave `stage.py`, and any of the others: where the roster keeps its fields, a register, a
forms map, a reachable list, a pipeline stage's options and `--work-call` for a part that reviews other work.
[`references/decisions.md`](references/decisions.md), 'The options `decide.py` takes', gives them all and what each
does: load it before you give an option you have not given before. The same file gives the decisions' order and what
each reads and asks: load it when an answer surprises you, or before you override one.
[`references/inputs.md`](references/inputs.md) gives the shape of each file the options name: load it the first time
you pass a roster, reachable list, forms map or register, or when `decide.py` refuses or cannot read one.

The script reads custody first, from the register where you give one, then asks the part's decisions: the effort
decision, then the keep-or-send decision last. It writes the member's pending triage file,
`<ledger>/.pending/<session id>/triage-<member>-<attempt>.json`, and prints its path as `pending_file`.

Read the output:

- **`act.kind`** is the kind read. Where it is `null`, the output says which of these happened:
  - `act.split` is `true`: the act decision read two or more kinds, and the part is to be split;
  - `act.failure` is set: the request failed, so choose the kind yourself; or
  - neither: the act decision read none. The part goes back to you as a finding: send it to no persona.
- **`form.split`** is `true` where the form decision read `both`. The part is to be split.
- **`form.below_line`** is `true` where the form decision's answer was below its line. The part goes to the
  persona the forms map names for `model`.
- **A part to be split** gets no persona and no pending file: `pending_file` is `null`, and `no_pending_file` says why.
  Split it yourself, into one part for each kind or for each form, and ask each new part's decisions, with a member id
  of its own. Never dispatch the part as it stands: it has no persona and no pending file, so it would go out untriaged.
- **A part read as `user-decision`** is the user's to settle. Ask the user, with the harness's question tool, before
  you write its brief or send anything, or the member works to terms the user may refuse.
- **Custody** is read before any answer, by exact rule from the part's write set and text, never by a decision. A
  part that writes within a unit the register records goes only to that unit's custodians, and a stage's or build
  part's figure must be one of them. [`references/inputs.md`](references/inputs.md), 'The register', says what binds
  a part. Where custody sends the part back, `persona.answer` reads `none adequate (...)` and names the units, their
  custodians and, where a builder's or a pipeline's figure is not one, that the register must name it. The part goes
  back to you as a finding: send it to no one else, and do not keep it. The persona decision's record holds what custody read, at
  `exact_evidence.custody`: read it before you keep or override a part.
- **`persona.persona`** is the persona chosen. Where `persona.below_line` is `true`, the adequacy answer was below
  its line: the part still goes to the persona ranked first, and its brief and its record say no persona was found
  adequate. Where `persona.answer` reads `none adequate (...)`, no persona was eligible, and the part goes back to
  you. Where it reads `unrecorded (...)`, the request failed: choose the persona yourself.
- **`harness.pass`**, **`model.pass`** and **`effort.pass`** are the values to pass: each decision's, or your own
  where it gave none. The pending file records the harness as `harness_assigned`.
- **`keep.answer`** is the keep-or-send answer, with `keep.probability` of `send`, asked after the effort of each part
  that has a persona. `send`: send the part. `keep`: do it yourself and record it ('Override a decision'); for a part
  of a delegation the Triage Subagent divided, leave it out of the plan's members. `unrecorded (...)`: the request
  failed, and the part is sent. `not asked (...)`: no keep-or-send applies, because the part goes back to you, or the
  pipeline fixes a stage's figure and the stage is sent. A part custody binds is asked too, but the answer alone does
  not settle it: you may keep it, or override the answer, only where your own persona is among its custodians.
  Otherwise it goes to a custodian. Whether you are one is read when you keep or override, never by the decision,
  which never reads who sent the part.

Where a request to Jev failed or was held, exiting 3, the output and the pending file record the reason. The
dispatch check still lets the dispatch through, provided the call carries the effort decided, or your override's. Where
the file records neither, your own unaided effort is the one to pass: the check lets a call without it through, but
`close` reports that call as a fault.

After a failed decision, choose as the decision would have: the kind from what the part's text asks for; the persona
whose declared goal fits; your own unaided effort, which the script passes anyway.

## Override a decision

Where the persona decision's answer was below the line, send the part as it stands only if the persona's declared work
still covers what the part reads and writes. Otherwise override the persona, or keep the part and do it yourself.

Override the persona on the mismatch 'Never when you divide work' names: a persona whose declared work does not fit
what the part reads or writes. Override the effort when you know the part's size or risk better than its text shows.

The dispatch goes to the persona decision's persona, on the harness and model assigned and at the effort decision's
level, unless you override. To override, record it in the member's pending triage file before the dispatch, with
your reason:

```bash
python3 <skill>/scripts/override.py --pending <pending file> --decision <decision> <value> --reason "<why>"
```

- `d3-figure`, the persona: `--persona <name> --parent-persona <your own persona>`. Override it before you write the
  brief: the brief writer refuses a persona the pending file does not name. Where the Triage Subagent wrote the
  member's brief already, record the override, then write the brief again with the persona you chose, at a new path
  in the plan folder in the main checkout. Commit it by path and dispatch with it. The plan's entry keeps the brief
  and persona the Triage Subagent wrote.
- `d4-effort`, `d6-harness` and `d7-model`: `--level <level>`, `--harness <name>` and `--model <name>`. Override any
  of them any time before the dispatch, or after the check refuses it for its effort: the pending file is still there.
- `d8-keep`, the keep-or-send answer: `--outcome kept` or `--outcome sent`, the other way from the answer. Override it
  before you keep or send the part. A reason is required. For a part of a plan, an override to `sent` sends it as one
  part outside the plan. A planned part you keep clears its plan entry: its kept record, which names the plan request, is
  counted at the close under `kept`, not as planned but not dispatched.

Pass the value you recorded. [`references/decisions.md`](references/decisions.md), 'What an override refuses', says
what the script refuses for each decision, a pipeline stage's persona among them.

**Keep a part.** To do a part yourself, record the keep before you start it, in a shell call of its own:

```bash
python3 <skill>/scripts/keep.py --pending <pending file>
```

Where the answer was `keep`, run it as it stands. Where the answer was `send` or `unrecorded`, override it first with
`--decision d8-keep --outcome kept` and your reason: the script refuses a keep the answer does not give and no
override chose. Where no keep-or-send was asked because the part came back to you, run it as it stands. The script
stamps the outcome in the pending file and marks it kept as its last act. At the shell call's PostToolUse the ledger's
capture writes the kept record and removes the file. Send no member for the part, write no brief and give it no
dispatch. Where the shell call fails, the file stays, and the capture writes the record at your next shell call that
succeeds.

The script refuses a keep, and the part goes to a custodian or back to you as a finding, where:

- custody binds the part and your own persona, `--parent-persona` on `decide.py`, is not among its custodians, or you
  gave none;
- custody sent the part back because the form's builder or the pipeline's figure is not a custodian: the parent does
  not take its place, whether or not it is a custodian;
- the part is a stage whose figure is not your own persona, or whose independence condition excludes your harness or
  model; or
- the file records a dispatch with no persona.

A kept part that you then dispatch is a fault, `a kept part was sent`, which the ledger's count check reports and
`close` reports where a plan was written. A part answered `keep` and sent with no override of the answer is a fault
too. To send a part you answered `keep`, override the answer to `sent` first.

**No persona.** A dispatch you send with no persona still goes through the triage, as an override with your reason.
Record it before you send it, and the dispatch check lets it through, at the recorded effort where the triage decided
one:

```bash
python3 <skill>/scripts/override.py --decision no-persona --pending <pending file> --reason "<why>"
python3 <skill>/scripts/override.py --decision no-persona --ledger <ledger> --session <session id> --member <id> --attempt <n> --reason "<why>"
```

Use the first where the triage wrote the member's pending file. Use the second where no triage ran for the member:
it writes a pending file holding the override alone, and no decision is asked. The script refuses the override for a
part custody binds, and says which units and custodians bind it: such a part goes to a custodian. Where no triage ran,
or the file holds no custody record, give `--brief` and the register options `decide.py` takes, and it reads custody
from the brief. The brief writer names a persona in
every brief it writes, so write this member's brief by hand, as
[`references/brief-format.md`](references/brief-format.md), 'A brief with no persona', says.

## Write each brief

```bash
python3 <skill>/scripts/brief.py --out <brief path> --member <id> --attempt <n> --persona <name> \
  --persona-file <path> --kind <kind> --task <task id> [--source <path>#<section> ...] [--body <task file>] \
  --write-set <path> [--write-set <path> ...] [--model <model> --effort <effort>]
```

Give `--write-set none` for a read-only member, and each write-set path relative to the repository's root. `--kind`
takes one of the kinds [`references/decisions.md`](references/decisions.md) lists. Give `--model` and `--effort` the
model and effort the triage assigned the part, so the brief states them and the member can report them.
[`references/brief-format.md`](references/brief-format.md) sets out the brief: load it when the writer refuses one or
before you write one by hand, and its 'The options `brief.py` takes' before you give another option, such as for
another repository or a pending file kept elsewhere.

The task is what the part asks for, the files it reads and changes, each named as this section's last paragraph says,
and what done looks like. Where the delegation comes from a specification, a build specification, a DESIGN.md or a
commission, give each passage the part carries by `--source`, once for each: the file's path, `#` and the section's
heading, less its `#` marks. The script quotes each section whole, so the task quotes its source and does not restate
it. The `--body` file then holds only what the source lacks. Give `--source`, `--body` or both. The brief writer never
reads the part file, so the `--body` file may carry what 'Ask each part's decisions' keeps out of it, such as how the
member is to end its report.

Each absolute path the task names must exist when the brief is written, or the writer refuses it. So name by
absolute path only a file the member reads, never the brief's own path. Name a file the member changes or creates
relative to the repository's root, as the write set does: a writer runs in its own worktree, and an absolute path
names the main checkout's copy. The writer cannot tell a file to read from one to change, so it refuses only an
absolute path that does not exist. A brief is never overwritten: a re-dispatch gets a new one.

## Write the plan file

Write the plan file before the first dispatch, in the plan folder beside the briefs. Put the proposal in a JSON file,
with each member's kind, persona and brief as the steps above settled them, and run:

```bash
python3 <skill>/scripts/plan.py --proposal <proposal file> --out <plan file> [--plan-request <id>] [--history <folder> ...] [--main <folder>] [--ledger <ledger>] [--session <id>]
```

Give `--plan-request` the plan request id `planner.py` issued, whether the Triage Subagent ran or was left out, and
`--ledger` the ledger folder: the script reads that plan request's effort file there to see whether he ran. The Triage
Subagent gives `--ledger` too, from its own worktree. Where he ran, the plan lists his hop first, from the plan request
to you, of the kind `plan`. Where the effort file marks him left out, it lists none, and a change records that he was
left out. Where he was restored, a change records the restore and its reason. A plan request the ledger holds no effort
file for is refused. Where you give no plan request, he did not run, and the plan lists no hop of his. The Triage
Subagent writes in its worktree, so its proposal names each brief by its absolute path there, and it gives `--main` the
main checkout: the plan records each brief at the same path under the main checkout, where it lies once its plan folder
is merged.
[`references/plan-format.md`](references/plan-format.md) gives the proposal's keys and the plan's: load it when you
write the proposal.

Where no plan request was issued, give `--session` your session's id instead, so the script refuses a part you kept in
this session. Where you give neither, the script takes your harness's session id, and its output's `kept_check` says
which check it made.

Give `--history` the folder that holds every plan folder: the script leaves out each hop the last closed plan of the
same pattern marked not cited, and a new plan folder holds no earlier plan ('The next plan' in that file). To keep a
hop, name it in the proposal's `restore`, with your reason. The Triage Subagent's hop is not one of these: the effort
file decides it, and you restore him with `planner.py --restore`.

The plan's members are the parts the team takes. Leave out a part answered `keep`: it has no brief and no dispatch, and
its kept record, not the plan, holds its answer.

## Bring the plan folder home

This step and the next are for a delegation the Triage Subagent divided. When it returns with its checks passed, bring
its plan folder home before any member's dispatch. Run `merge_plan.py` on its call and worktree, as the
`subagent-return` skill's 'Bringing a worktree home' says, copy each path under `merge` into the main checkout, and
commit them by path. Where `commit_without_asking` is off, ask the user first.

## Approve the plan

Approve the plan before any member's dispatch. Before you approve, check each pending file and the plan:

- the kind is the act you meant;
- the persona's declared work fits what the part reads, and whether it writes;
- any below-the-line mark, judged as 'Override a decision' says; and
- the parallel order keeps to 'Never when you divide work'.

Override a decision where you disagree, as 'Override a decision' says: for a delegation the Triage Subagent divided,
you override only once it returns.

Once the plan file is written, its division stands. To divide another way, run `planner.py` again for a new plan
request and dispatch the Triage Subagent again. The old plan stays as the record of the division it proposed.

## Check each writer's worktree

A worktree branches from a commit and carries no uncommitted or untracked file. Before each writer's dispatch, the
Triage Subagent's included, check that its worktree will hold the write set as the main checkout has it:

```bash
python3 <skill>/scripts/worktree_check.py --brief <brief path> --ledger <ledger> [--repository <folder>]
```

Where your harness branches worktrees from somewhere other than the local `HEAD`, or you made the worktree yourself,
load [`references/brief-format.md`](references/brief-format.md), 'The worktree check', for the option that says so.
A read-only member is not checked. The Triage Subagent's brief lies inside its write set, so the check refuses its
dispatch while the brief is uncommitted.

Exit 1 refuses the dispatch and names each file that differs. Its reason says what to do, by the setting
`commit_without_asking`:

- on: commit each write-set file you changed, by path, without asking, and run the check again; or
- off: ask the user before you commit. Where the user says no, the worktree cannot hold the file, so
  do not dispatch the part.

A write set whose paths lie in two repositories is refused too: split the part into one member for each.

## Dispatch

Dispatch each member as the plan's parallel order says:

- the brief's absolute path is the first path in the prompt, or the record says the dispatch was never triaged;
- the member runs on the harness you run in, through its own subagent tool: the skill dispatches on no other. Where
  `harness.pass` names another, override it to yours first (`--decision d6-harness --harness <yours>`), so the record
  shows it. Where the reachable list does not name yours, that override is refused: ask the part's decisions again
  with a list that names it, or with no `--reachable`, so your own, `--parent-harness`, is passed;
- the `model` input carries `model.pass`, or your model override's;
- the `effort` input carries `effort.pass`, or your effort override's level; and
- a writer runs in its own worktree (in Claude Code, the Agent tool's `isolation: "worktree"`).

A member whose pending file records no model and no effort goes with neither: the Triage Subagent, and a dispatch with
no persona where no triage ran. 'Leave these alone' forbids passing a value the file does not record, and `close`
checks neither. A part you triaged and then send with no persona carries the model and effort its file records.

The tool asks for `effort` only when you are told to give it, and this is that instruction. `close` checks each
value you pass against the one recorded. The dispatch check, where the user has placed it, checks the effort before the
call goes.

That check refuses:

- a call with no pending triage file for its member and attempt, unless it is the Triage Subagent's; and
- a call whose `effort` is absent or is not the recorded one: your last effort override's level, else the effort
  decision's. Send the call again with the level the refusal names. To pass another level, first record an effort
  override with the command the refusal prints. The refused call keeps its pending file, so it needs neither a new
  triage nor the no-persona path.

[`references/brief-format.md`](references/brief-format.md), 'The dispatch check', gives its full rules: load it when it
refuses a dispatch.

**Where a check on a return failed,** the `subagent-return` skill's gate refuses these scripts and your dispatches
until you record your decision. Record it first.

## Re-dispatch a member whose work you reject

A re-dispatch is your act, at a level you choose. For the next attempt:

- where a `fail` stands on the last attempt, record `re-dispatched` with the `subagent-return` skill;
- ask the part's decisions again, with `--attempt` one higher, and override the effort where you pass another level;
- write a new brief with that attempt, in the plan folder in the main checkout; and
- list it in the plan, with your reason:

  ```bash
  python3 <skill>/scripts/redispatch.py --plan <plan file> --member <id> --brief <new brief> --reason "<why>" [--persona <name>]
  ```

Commit the new brief and the plan file by path. Then check the worktree and dispatch as before. A closed plan takes no
re-dispatch. A delegation sent as one part has no plan, and `redispatch.py` takes only a plan file: take the other
steps, with no plan folder or plan file, then check the worktree and dispatch.

## Close the plan

When the team's work is done, run:

```bash
python3 <skill>/scripts/close.py --plan <plan file> --session <session id> [--ledger <ledger>] [--transcript <your transcript>] [--parent <your own persona>] [--history <folder> ...]
python3 <skill>/scripts/close.py --plan-request <plan request> --session <session id> --history <folder> [--history <folder> ...] [--ledger <ledger>]
```

Use the first for a plan you wrote. Use the second only where `planner.py` left the Triage Subagent out and no plan
file was written: there is no plan to close, so it reports each dispatch that names the plan request as a fault, the
delegation divided with no plan, and counts any part you kept under it.

`close` reads your transcript from the path the plan's dispatch records carry. Where they carry none, it exits 1:
give `--transcript` your harness's session transcript (in Claude Code, the session's `.jsonl` file under
`~/.claude/projects/`). It also exits 1 where the plan is unreadable or already closed. `--parent` names the persona
you are, so the override rates are read by parent. `close` runs `mark_hops.py`, then `team_report.py`; each also
runs alone, with the options above that it takes. Give `--history` the folder that holds every plan folder, as 'Write
the plan file' does: the close reads from it the last closed plan of the plan's own pattern.

Report what `close` prints to the user: lead with the faults, then report the rest, the parts you kept among it.
[`references/plan-format.md`](references/plan-format.md), 'Closing the plan', gives the citation rule and each thing
`close` reports, every fault among them: load it when you read `close`'s output. A dispatch outside this plan, such as
a pipeline stage or a delegation sent as one part, is not a fault ('Outside the plan' in that file).

Once `close` has closed the plan, commit the plan file by path. The next Triage Subagent's worktree branches from the
commit, and finds the closed plan there as its history.

## Never when you divide work

- Never put two writers whose write sets share a path in one parallel group. Each worktree branches from the same
  commit, so whichever comes home second overwrites or conflicts with the first. Run them one after the other, or give
  the path to one of them.
- Never take the top-ranked persona when its declared work does not fit the part: one that reads from elsewhere, or
  one that writes where the part only reads. A misfit between a persona's declared work and what the part reads or
  writes was the cause of every persona override in the skill's trial runs.
- Never give one member two kinds of act to save a dispatch. The act decision reads the part as two or more kinds and
  sends it back, and a reviewer that also builds ends up reviewing its own work.

## Leave these alone

- Never write or edit the ledger, a pending triage file, a planner's file, an unaided effort file or a decision
  record by hand. The scripts and the capture write them, and a record edited by hand no longer shows what was
  decided.
- Never pass a harness, model, effort, persona or decision value that the pending triage file does not record.
  Record an override first, so the record shows what you passed and why.
- Leave a harness's settings to the user, who places any hook. A hook changes how every session that loads those
  settings runs.
