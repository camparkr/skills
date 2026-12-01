---
name: subagent-return
description: "Checks each subagent's report as it comes back, before you act on it. A hook runs four exact checks on every member of a team: that the files it claims are its own, that its Markdown front matter conforms, that its call is on the ledger and that its writes stayed inside its write set. It records each result and, for a failure, recommends a repair. It refuses, removes and repairs nothing in the member's work. A failure holds your own tool calls until you record what you decided, with one command. Use it when you send work to subagents and must know what came back is what was claimed. Use it also when you read a return to decide whether to merge, re-send or discard, and when a tool call is refused because a check failed. Triggers: /subagent-return, check this subagent's return, did the subagent write what it says, can I merge this worktree, record a disposition, why was my tool call refused. Not for judging whether the work is good, for subagent calls with no brief file or for writing the ledger."
---

# subagent-return

The checks are exact: none asks a model whether the work is good, and neither they nor the record of your
decision changes the member's work. What you
decide on a failure is yours, and its recommended repair is advice. This file says what you do before you send a
member, when its results reach you, when the gate holds you and when you bring a worktree home.

## Terms

- **parent**: you, the agent that sends the work.
- **member**: one subagent of your team, sent with a brief and known by its member id and its attempt number.
- **brief**: the file that tells a member what to do, named first in its prompt.
- **write set**: the paths a member may write, listed in its brief, or `none` for a read-only member. A member with a
  write set is a **writer**, and runs in its own **worktree**. The commit that worktree branches from is its
  **baseline**.
- **scratch folder**: the harness's own scratch folder, and any other the settings name, where any member may write.
- **hand-back**: a report a member hands to you by a tool, before it stops.
- **output section**: the end of a member's report, listing the files it claims as its output.
- **the ledger**: the record of each session's calls that the `subagent-ledger` skill keeps. Its **capture** writes a
  call's **dispatch record** when it is sent and its **return record** when it comes back, and a **witness line** at
  each hand-back and stop.
- **gate**: the check that holds your tool calls while a failure stands undecided.
- **disposition**: your recorded decision on a failure, which lifts the gate for it.

## Commands

In the commands below, `<skill>` is this skill's folder, the one holding this file, `<ledger-skill>` is the
`subagent-ledger` skill's folder, and `<ledger>` is the ledger folder. Each of this skill's scripts you run exits 0
where it did what was asked, and 1 where it refused its input, with the reason, or could not read an argument.
`disposition.py` and `merge_plan.py` exit 2 where they cannot run. `return_check.py` exits 3 on an error outside the
four checks, with its traceback on standard error. The scripts the ledger's wrapper runs, the checks, the gate and
the context step, refuse nothing when they fail: the wrapper records the result as `not_checkable`. `--help` prints a
script's own description, which names each of its exits, and exits 0. The settings this file names sit in the ledger
folder's `config.json`.

## Before you send a member

The checks can only read what the brief sets up. For each member:

- **Write the brief to a file**, and give its absolute path as the first path in the prompt. Check 3 finds the brief
  by the ledger's own rule, the first readable file the prompt names, and through it the dispatch record. A dispatch
  whose first file is not a brief has no member to match.
- **Put the member key and the attempt in its front matter,** at the keys the ledger's settings name. Check 3 keys
  the dispatch record by them, so a re-dispatch is matched to its own attempt. A brief without the member key gets
  check 1 `not_applicable (no member brief)`, and its output section is never read.
- **Give it a `## Write set` section**, one path or folder prefix a line, each relative to the repository's root, or
  the single word `none` for a read-only member. Check 4 compares every change in the worktree with these paths, and
  a path given from the main checkout would match nothing there. A read-only member may write only to the scratch
  folder, and owns no output file.
- **Copy the instruction in [`references/brief-instruction.md`](references/brief-instruction.md)** into the brief's
  body, word for word, with its two placeholders filled from your settings: load that file when you write a brief by
  hand, or change the instruction. Do not load it for a brief the `subagent-triage` skill writes, since that skill
  copies the instruction itself. It tells the member what checks 1, 2 and 4 look for.

The `subagent-triage` skill does each of these for every brief it writes. If you write a brief by hand, do them
yourself, with one exception. The brief you write by hand for that skill's Triage Subagent, its planner, carries no
member key. Its check 1 reads `not_applicable (no member brief)`, and check 3 finds its dispatch record by the call's
id. It is a writer, its plan folder its write set, so check 2 reads each brief it writes there. Each must pass your
validator, so give the ledger's `brief_frontmatter` setting every field the validator requires.

A writer's worktree holds only what is committed, so its changed write-set files are committed before its dispatch.
The `subagent-triage` skill's 'Check each writer's worktree' finds them and runs that commit, by the setting
`commit_without_asking`.

## The four checks

| Check | Applies to | Passes when |
|---|---|---|
| 1. The claimed output is the member's | the files the report's output section lists | every listed file is the member's, as [`references/output-section.md`](references/output-section.md), 'Results', defines it |
| 2. Front matter conforms | every Markdown file of the kinds your settings name that the member wrote, named in its report or not | the front-matter validator your settings name passes it. It is `not_applicable` only where the member wrote no such file |
| 3. The call is on the ledger | every member | a dispatch record carries this member and attempt, or, for a call with no member brief, this call's id |
| 4. Writes stay in the write set | every member | every path changed in the worktree is inside the write set, and no Write, Edit or NotebookEdit call in the member's transcript names a path outside the worktree. For a read-only member, no such call names a path outside the scratch folder. A write to the scratch folder never fails check 4 |

Load `references/output-section.md` only when check 1's result surprises you or you need an output section's exact
grammar: not for a clean check 1, nor to write a brief, whose instruction gives the member the grammar.

Check 2 and check 4 read what the member wrote, not what its report says. Check 4 reads two sources, the worktree's
changes and the transcript's write calls, because each sees writes the other misses. Neither sees a write by a shell
command or an MCP tool outside a writer's worktree, or anywhere by a read-only member, which has no worktree: the
transcript's write calls are Write, Edit and NotebookEdit alone. So never read a check 4 `pass` as proof that no such
write landed. Paths are compared in full, after every link and other spelling of a folder is resolved, so `/tmp/x`
and `/private/tmp/x` are one path.

## Results

Each check gives one of five results:

| Result | Means |
|---|---|
| `pass` | the check ran and found nothing wrong |
| `fail` | the check ran and found a fault. The result names each path or reason, and carries a recommended repair |
| `not_applicable` | nothing to check, such as a report claiming `none`. The reason follows where one is set |
| `not_checkable (<reason>)` | the check could not run, such as `not_checkable (check timed out)` |
| `ledger_absent` | the ledger was not writing for this session, so check 3 cannot tell a missing record from a missing ledger |

A return can also read `unrecorded (no check result when the return was written)` for a check. That means no result
existed in time. It is never a pass.

Each result carries an id unique in its call, such as `3fa94c1e-2`: the run's own part, then the check's number. A
fault the hand-back's run found and the stop's run finds again, unchanged, keeps the hand-back's id, so one fault is
one `fail`.

Two results say more than their name:

- Check 4 for a read-only member that used a shell reads `not_checkable (shell writes not checkable: ...)` where it
  found no fault.
- Check 4 for a writer that used a shell reads `pass` where it found no fault, with a `residue` note naming the limit
  'The four checks' states.

## When the checks run

The checks run inside the ledger's hook wrapper, before the capture writes:

- **at each hand-back**, before the report reaches you; and
- **at each stop** of the member.

Each run makes all four checks. Its result names the report it read, `hand-back message` or `final message`, with
that text's SHA-256. A hand-back's run goes on its witness line before its report reaches you. The call's one return
record carries every run's result, in the order the checks ran, in its `check_results` field. Where check 1 read a
report you did not expect, `references/output-section.md`, 'Which text is read', says which text each run reads.

**Where the hooks do not run,** no check runs by itself. For each return, dispatch the Checking Subagent, a subagent
briefed with this skill. Where your project names a persona file for the Checking Subagent, brief it with that file
too, and send it through the `subagent-triage` skill as that skill sends a pipeline stage ('Divide the delegation'):
as one part, with `--fixed-figure <that persona> --fixed-by subagent-return` given to its `decide.py`. Keep the
member's report, as it reached you, in a file. The brief gives the Checking Subagent, each by its absolute path where
it is one, this skill's `SKILL.md`, the call id of the member's dispatch, the report file, the ledger folder, the
session id and an output file in the scratch folder. It runs the four checks by hand, in a shell call of its own
that keeps what the script prints in the output file:

```bash
python3 <skill>/scripts/return_check.py --call <call id> --report <report file> [--ledger "<ledger>"] [--session <session id>] [--cwd <folder>] [--scratchpad <folder>] > <output file>
```

`--cwd` is the member's working folder, where its transcript does not record it. `--scratchpad` is a scratch folder
check 4 allows a read-only member, beside any the settings name. The script prints the object a hook's run prints,
its `report` reading `report file`, and writes nothing to the ledger.

The Checking Subagent gives you the four results, with the recommended repair each `fail` carries. It recommends;
you decide. Read the results, and decide on each `fail`, as 'Reading the results' says. Then, before you act on the
report or go further, record each decision yourself, in a Bash call of its own, with the command 'Recording a
decision' gives and `--by-hand` naming the output file.

No gate holds you here, so recording each decision first is yours to keep. The script refuses as 'Recording a
decision' lists, with the output file's results in place of the ledger's, so each `--result` must be an id the output
file carries. It refuses also, writing nothing and exiting 1, where the output file is for another call, is not what
`return_check.py` prints by hand, or holds no `fail`. On exit 0 it writes the disposition line to the ledger itself
and prints `written`, with what it recorded. The check results stay off the ledger.

Where the hooks run, the Checking Subagent is not sent, except to re-check a `not_checkable` return: the checks reach
you before the report does.

## Reading the results

Read a member's results before you act on its report. They reach you four ways.

- **A foreground call.** When the Agent call returns, its results come with it, as added context: the latest run's
  four results, then each `fail` with its id and its recommended repair, marked as standing or settled. Where a
  `fail` stands, the command that records your decision follows.
- **A background call.** The member's report reaches you as a notification. When that notification names the
  member's agent id, the same summary comes with it, for each agent it names. Where a `fail` stands and no summary
  reached you, the gate's refusal at your next tool call names it.
- **The ledger.** The return record's `check_results` holds every run, and the ledger's reader lists each call with
  its results and its dispositions:

  ```bash
  python3 <ledger-skill>/scripts/calls.py --session <session id> --ledger "<ledger>"
  ```

  While a `fail` stands the gate refuses that Bash call. Read the session's ledger file, `<ledger>/<session id>.jsonl`,
  with your read tool instead.
- **The Checking Subagent.** Where the hooks do not run, it gives you each member's four results, as 'When the
  checks run' says.

The latest run shows the member's work as it now stands. A `fail` from any run still holds you until a disposition
settles it, whatever later runs found.

Then decide:

- **Every check `pass` or `not_applicable`:** the return is clean. Act on the report, and merge a writer's worktree
  as 'Bringing a worktree home' says.
- **Any `fail`:** the gate holds you. Read the recommended repair, decide and record your decision as 'The gate'
  says.
- **Any `not_checkable`, `unrecorded` or `ledger_absent`:** this stops nothing, and it is not a pass. Treat the return
  as unchecked. Ask the user before you merge it.

### Recommended repairs

Each `fail` carries its repair, written from what the check found. A repair is advice for you, not an instruction.
You may choose another, and you may choose none. In outline:

| Result | Recommended repair |
|---|---|
| check 1 `fail (no output section)` | Ask the member, at a new attempt, to end its report with the section. Or read the report yourself and treat it as claiming nothing |
| check 1 `fail (output section malformed)` | As for no output section. The repair names the fault: no non-blank line, or `none` beside a path |
| check 1 `fail (claimed file does not exist: ...)` | Do not act on the claim. Ask the member, at a new attempt, to write the file or take it out of the section |
| check 1 `fail (claimed file not changed since the dispatch: ...)` or `(... not among the worktree's changes: ...)` | Do not credit the member with the file. Check it is not a stale copy before you use it |
| check 1 `fail (a read-only member claims output)` | Credit none of the files to the member. Look for each, and read check 4's result for where it wrote |
| check 2 `fail` | Run the validator on each file named and fix what it names, or send the member back, as 'Recording a decision' says in choosing the kind |
| check 3 `fail` | The ledger missed this dispatch. Report it to the user. Do not send the member back to repair the record |
| check 4 `fail`, a writer | Merge none of the named paths. Whether to discard the worktree, or to merge only the paths inside the write set, is the user's decision: ask, and record it with `--decided-by user`. `discarded` by `parent` is refused, and while the `fail` stands the merge plan asks for every path |
| check 4 `fail`, a read-only member | Look at each path it wrote outside the scratch folder, and report them to the user. Record `accepted` to keep them as they are, or `discarded` and then revert each yourself: recording `discarded` removes nothing |

Results that stop nothing still need a word:

| Result | What to do |
|---|---|
| check 3 `ledger_absent` | The ledger was off. Report it to the user. Every result for this session is unchecked |
| any `not_checkable` | Its reason says what could not be checked. Where you can mend the cause, such as a validator not set or a file the check could not read, mend it and dispatch the Checking Subagent for that return, as 'When the checks run' says. Otherwise treat the return as unchecked: read the output yourself for what the check would have looked at, and ask the user before you merge a writer's worktree |

## The gate

While a `fail` in this session stands with no disposition, the gate refuses each of your tool calls. The refusal
names the call refused and each standing `fail`, with its call, member, attempt, check, id and recommended repair. It
ends with the command that records your decision.

It lets through only:

- Read, Grep and Glob, so you can look at the output;
- TaskStop, so you can stop a member;
- AskUserQuestion, so you can ask the user; and
- the Bash call that runs the disposition command, as below.

Everything else waits: a write, an edit, any other shell command, a message to a member and a new dispatch, the
`subagent-triage` skill's scripts included.

What the gate does not do:

- It never refuses a member's tool call, so a member can always hand back. A `fail` on a member's own dispatch, a
  call one level down, holds you and not the member.
- A gate that errors or runs out of time refuses nothing. Its result reads `not_checkable` on a witness line.
- A reply with no tool call is not stopped, so a session can end with a `fail` undecided. The ledger's count check
  reports each such `fail` as a fault.

### Recording a decision

The refusal, and the summary that comes with a return, print the command for each call with a standing `fail`:

```bash
python3 "<skill>/scripts/disposition.py" --call <call id> --result <id> --kind <accepted|repaired|sent-back|re-dispatched|discarded> --reason "<why>" --decided-by <parent|user> --ledger "<ledger>"
```

It names each standing result with a `--result` of its own. Run it as printed, in a Bash call of its own, with its
placeholders filled. You may add these flags and no others:

- `--path <path>`, once for each path a `repaired` decision will change;
- `--quote "<the user's words>"`, where the user decided;
- `--session <session id>`, where your shell does not set `CLAUDE_CODE_SESSION_ID`; and
- `--by-hand <output file>`, for checks the Checking Subagent ran, as 'When the checks run' says.

The command holds nothing else. No `;`, `&`, `|`, `<`, `>`, backtick, `$` or line break may appear anywhere in it,
the reason and the quote included, or the gate refuses it and names the fault first. One command settles the results
it names, on the call it names. Where two calls have standing fails, record each.

Choose the kind by what the fault touches and who can mend it:

- Does the fault leave alone what you will use? Where it is in the record or the form only, and the content you act
  on is sound, as for check 3 or a claimed file you will not use, record `accepted`, with the reason.
- Is the fix small, and do you know it exactly, such as a front-matter field the validator names? Record `repaired`.
  A fix by you costs less than a resume, but the change is then yours.
- Does the fix need what only the member has: its reasoning, its worktree or work it left unfinished? Record
  `sent-back` while it is still running. Record `re-dispatched` where it has stopped or its brief was wrong, so a new
  attempt starts from a new brief.
- Is the output wrong in a way no repair saves, or no longer needed? Record `discarded`. For a writer with a check 4
  `fail`, the user decides.

| `--kind` | Means | Then |
|---|---|---|
| `accepted` | the output stands as it is | act on it |
| `repaired` | you change the output yourself | name each path with `--path`, change them and commit the change by path: without asking where the setting `commit_without_asking` is on, and once the user says yes where it is off. The script's `commit` says which. The count check reports a repaired decision with no later commit changing its paths |
| `sent-back` | you resume the member to fix it | send it your message. Its next hand-back is checked afresh: a fault it has not fixed gets a new id and holds you again |
| `re-dispatched` | you send the member's next attempt | brief and dispatch it as a new attempt. Its checks run afresh |
| `discarded` | the output is dropped | leave it unused |

`--decided-by` says who decided:

- `parent`: you did.
- `user`: a standing rule asks the user to decide, and the user did. Quote the user's words with `--quote`. Ask with
  AskUserQuestion, which the gate lets through.

Who decided is your own statement. The record is evidence of the path you took, not a check on it.

The script refuses, writing nothing and exiting 1, where:

- the ledger holds no check result for the call;
- a `--result` is not a result of that call;
- the `--reason` is empty;
- a `repaired` decision names no path;
- a `user` decision gives no quote; or
- the call is a writer with a `fail`, and the decision is `discarded` by `parent`. A failed writer's worktree is
  discarded only once its paths are settled with the user, so record `--decided-by user` with the user's words.

It cannot run with no session id. On exit 0 it writes a pending file and prints what it recorded. When the Bash
call finishes, the ledger's capture turns that file into a disposition record, and the gate lifts for the results it
settles. For an `accepted` or `repaired` writer with a `fail`, it adds that the merge still needs the user's word,
asked for in chat.

## Bringing a worktree home

You may merge a writer's worktree into the shared tree, path by path, only when every check on its return reads
`pass` or `not_applicable`. Merge a path only where the main checkout's state of it still equals the member's
baseline. Where another session has changed the path since, do not merge it: ask the user.

Whether you may merge and commit without asking turns on the setting `commit_without_asking`. Where it is on, a merge under this rule covers bringing the paths in and committing them by path, without
asking. Where it is off, ask the user before you merge or commit any path. No setting covers a push: it needs the
user's word.

The merge plan reads the ledger and the worktree and lists which paths may come home without asking:

```bash
python3 <skill>/scripts/merge_plan.py --call <call id> --worktree <worktree folder> --ledger "<ledger>" [--main <main checkout>] [--session <session id>]
```

Give `--ledger`: your shell does not name the ledger folder, so without it the plan reads `<git top>/.subagent-ledger`.
`--main` is the main checkout, by default the repository your shell is in. The plan prints `merge`, the paths you may
bring in without asking, and `ask`, each other path with the reason to ask. Where the setting is off, every path is
under `ask`. A `fail`, `not_checkable` or `unrecorded` result, or no return, also puts every path under `ask`,
whatever disposition you recorded. The plan changes nothing. It refuses a call that is no writer or has no dispatch
record, and cannot run where the ledger folder holds no file for the session.

Any other result needs the user's word before you merge. Discard a worktree only once every path in it is merged or
settled with the user. Discarding is your act, never the check's.

## Leave these alone

- Never edit a check result, a return record or a disposition record, and never write a disposition's pending file
  by hand. Report a wrong result to the user: a record edited by hand no longer shows what the checks found.
- Never read a section from a member's closing text, and never treat a path its report names outside the section as
  a claim. Only the section is a claim, so a member can cite its inputs without claiming them.
- Leave the hook entries to the user, who places them in any settings other sessions load. Each entry changes how
  every such session runs.
