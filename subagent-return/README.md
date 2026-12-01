# subagent-return

**Every return checked before being acted on.**

[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](../LICENSE)
![Version](https://img.shields.io/badge/version-0.1.0%20(pre--release)-lightgrey.svg)
![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg)
![Platforms](https://img.shields.io/badge/platforms-Claude%20Code-lightgrey.svg)
![Format](https://img.shields.io/badge/format-Agent%20Skill-green.svg)

> **Pre-release.** The checks, the gate and the disposition script are built and pass their tests. Try the skill in
> a session whose settings no other session loads before you rely on it.

## How it works

<p align="center">
  <img src="images/how-it-works.svg" width="880" alt="How it works. Every return checked before being acted on. 1, Ask: every brief asks for an output section, the files the member claims. 2, Check: four checks run as it hands back, each result on the ledger. 3, Decide: a failure holds the parent's next tool call until it decides.">
</p>

An agent that sends work to a team of subagents acts on what each one reports. A report can claim a file the member
never wrote, or one that does not exist. A member can write outside the files it was given, or write a document whose
front matter breaks the project's rules. The agent rarely checks, and when it does it reads the report, which is the
thing in doubt. *Subagent-return* checks each report as it comes back, against what the member actually wrote. In this
README, the parent is the agent that sends the work.

### Ask

Every member's brief carries one instruction: end the report with an output section that lists the files the member
claims to have written. That section is the only claim the checks read. A path mentioned in passing, as evidence, is
not a claim, so a reviewer that cites its inputs does not fail.

### Check

As the member hands back, four checks run, and each writes its result on the call's records:

1. The claimed output is the member's.
2. Front matter conforms.
3. The call is on the ledger.
4. Writes stay in the write set.

`skill/SKILL.md`, 'The four checks', says when each check passes.

### Decide

The checks refuse and repair nothing in the member's work. A failure stops the parent instead: its next tool calls
wait until it records a decision, with one command. 'What a check's result leads to', below, shows the decisions it can
record.

## Why use subagent-return

<p align="center">
  <img src="images/why-use.svg" width="880" alt="Why use subagent-return. Reads the work: checks read the worktree and transcript, not the report. One place for claims: only the output section is a claim, and a cited path is not. Checks what arrives: at a hand-back it reads the message the parent receives. No fail slips past: the parent's tool calls wait while a failure stands. Every decision on record: one command records it, beside the check it settles.">
</p>

### Reads the work

Checks 2 and 4 read the member's worktree and transcript. A report that leaves out a write does not hide it.

### One place for claims

Only the output section is a claim. A path mentioned as evidence is not, so a reviewer that cites its inputs does not
fail.

### Checks what arrives

At a hand-back, the checks read the message the parent receives, not the closing text the member writes after it.

### No fail slips past

The parent's tool calls wait while a failure stands, except reading, asking the user and recording a decision. The
member is never stopped, so it can always hand back.

### Every decision on record

One command records what the parent chose. Each check result sits on the ledger with the SHA-256 of the text it read,
beside the decisions that settled it.

## Who it is for

*Subagent-return* suits anyone whose agent sends work to several subagents at once and merges what comes back. It is
not for judging whether a member's work is good, or for calls with no brief file.

## What a check's result leads to

<p align="center">
  <img src="images/results.svg" width="880" alt="What a check's result leads to. pass or not_applicable: clean, so act on the report and merge a writer. not_checkable or ledger_absent: unchecked, so ask the user before a merge. fail: the gate holds the parent's next tool call until it records one decision: accepted, act on it as it is; repaired, the parent fixes it; sent back, the member fixes it; re-dispatched, a new attempt; discarded, left unused.">
</p>

Each check gives one result. A missing result reads `unrecorded`, never `pass`.

### pass or not_applicable

The check ran and found nothing wrong, or there was nothing for it to check, such as a report that claims no file.
Where every check reads one of these, the return is clean: the parent acts on the report and may bring a writer's work
home, as 'Bringing a worktree home' in `skill/SKILL.md` says.

### not_checkable or ledger_absent

The check could not run, and the result gives the reason, such as a check that timed out. `ledger_absent` means the
ledger was not writing, so check 3 cannot tell a missing record from a missing ledger. Neither stops the parent, and
neither is a pass. The parent treats the return as unchecked and asks the user before it merges anything.

### fail

The check ran and found a fault. The result names each path or reason and carries a recommended repair. The checks
change nothing: the member's work and its worktree stay as the member left them.

### The gate holds the parent

While a failure stands with no decision recorded, the gate refuses the parent's tool calls. It lets through only
reading, asking the user, stopping a member and the one command that records a decision. A member's own calls are
never refused, so a member can always hand back.

### One decision

The parent records one decision for each failure, and the gate then lets it go on.

| Decision | What happens |
|---|---|
| accepted | the output stands as it is, and the parent acts on it |
| repaired | the parent changes the named paths itself and commits the change |
| sent back | the parent resumes the member to fix it, and its next hand-back is checked afresh |
| re-dispatched | the parent sends the member's next attempt, with a new brief |
| discarded | the output is left unused; recording it removes nothing |

Where a writer's check 4 fails, discarding its work is the user's decision, not the parent's.

## From brief to merge

<p align="center">
  <img src="images/workflow.svg" width="880" alt="subagent-return from brief to merge: send, hand back, check, hold, decide and bring home. Where the hooks do not run, the Checking Subagent runs the same four checks by hand, and the parent records each decision with --by-hand.">
</p>

The ledger's hooks run the checks and the gate, so the parent runs none of them. `skill/SKILL.md`, 'When the checks
run', gives both routes.

### 1. Send

The parent writes each brief with the instruction the checks need: what the output section is and what each check
looks for. A member that writes works in a worktree of its own.

### 2. Hand back

The member ends its report with its output section. The report the parent will receive is what the checks read.

### 3. Check

The four checks run at the hand-back, before the report reaches the parent, and again when the member stops. Each
result goes on the ledger with the SHA-256 of the text it read.

### 4. Hold

A failure holds the parent's next tool call. The refusal names each standing failure, its repair and the command that
records a decision.

### 5. Decide

The parent records its decision with one command, in a closed form the gate checks. The decision sits on the ledger
beside the result it settles.

### 6. Bring home

A writer's work comes home path by path, and only when every check passed. A path that another session has changed
since stays out, and the parent asks the user.

### Where the hooks do not run

The parent sends the Checking Subagent, a subagent briefed with this skill, for each return. It runs the same four
checks by hand and gives the parent the results, with a repair recommended for each failure. The parent records each
decision with `--by-hand`, and the decision has the same standing on the ledger.

## Terms

This README uses the working terms `skill/SKILL.md` defines under 'Terms': the **parent** sends the work to a
**member** with a **brief**, which gives its **write set**. The member's report ends with an **output section**. The
**gate** holds the parent while a failure stands, and a **disposition** is the parent's recorded decision on it.

## Known limits

- **A shell write outside the member's worktree is not seen.** Check 4 reads the worktree's changes and the
  transcript's Write, Edit and NotebookEdit calls. A shell command that writes outside the worktree shows in neither.
  A read-only member has no worktree, so a relative shell write lands in the shared tree unseen.
- **A write by an MCP tool is not seen.**
- **Check 2 judges form, not content.** It runs the validator your settings name and nothing else.
- **The gate holds tool calls, not replies.** A parent that answers in plain text with no tool call is not stopped,
  so a session can end with a failure undecided. The ledger's count check reports each one.
- **The decision command takes one closed form,** which `skill/SKILL.md`, 'Recording a decision', sets out. The gate
  refuses any other.
- **Claude Code only.** Other harnesses wait on probes of what their hooks carry.

## Requirements

- Python 3.9 or later, standard library only (the suite was last run on 3.14.7).
- The `subagent-ledger` skill, from the same checkout of this repository. Its hook wrapper runs the checks and the
  gate, and its capture writes the results.
- Claude Code, with subagents run in worktrees for any member with a write set, and worktrees branched from the
  local `HEAD` (`worktree.baseRef: "head"`), since the checks read a writer's changes against the commit `HEAD` was
  at when it was sent.

## Install

1. Keep this folder beside `subagent-ledger` in one checkout of the repository. The scripts find the ledger's scripts
   there, and the decision command the gate prints names this checkout's path.
2. Link `skill/` into your harness's skills folder, for Claude Code `~/.claude/skills/subagent-return`. Link it
   rather than copy it, so the scripts still find the ledger's.
3. Add this skill's commands and settings to the ledger folder's `config.json`, as 'Settings' below shows.
4. Print the hook entries those settings need:

   ```bash
   python3 <ledger-skill>/scripts/wrapper.py --hook-entries --ledger <ledger folder>
   ```

   `<ledger-skill>` is the full path to `subagent-ledger/skill`. The wrapper runs each check and then the capture,
   in one process, so its entries take the place of the capture's own entries on every event they name. The
   PreToolUse entry matches every tool, because the gate runs before each of the parent's calls. Each entry's time
   limit is set above the capture's longest wait, so `background_wait_seconds` must be set in `config.json`.
5. Place the entries under `hooks` in your settings yourself. Each changes how your harness runs. Try them first in
   a session whose settings no other session loads.

## Use

The parent writes each brief as `skill/SKILL.md`, 'Before you send a member', says. The hooks do the rest. Each
member's results reach the parent with its return, or with the notification of a background member's report. Where
a check fails, the parent records its decision with the command the gate prints, then goes on.

## Settings

The settings sit in the ledger folder's `config.json`, beside the ledger's own.

**`checks`** names the commands the ledger's wrapper runs, each with the payload on standard input:

| Key | Command | Runs |
|---|---|---|
| `handback` | `python3 "<skill>/scripts/return_check.py"` | at each hand-back, before the report reaches the parent |
| `stop` | `python3 "<skill>/scripts/return_check.py"` | at each stop of a member |
| `gate` | `python3 "<skill>/scripts/gate.py"` | before each of the parent's own tool calls |
| `context` | `python3 "<skill>/scripts/return_context.py"` | after a foreground call returns, and when a notification reaches the parent |

The `subagent-triage` skill's dispatch check takes the `dispatch` key.

**`check_seconds`** bounds each check, 10 seconds by default, the builder's choice with no measured basis. A check
that runs past it refuses nothing and reads `not_checkable (check timed out)`.

**`return_check`** holds the checks' own settings:

| Key | Holds | With none |
|---|---|---|
| `validator` | the front-matter validator check 2 runs, as a command. Each file's path is added as its last argument. Exit 0 passes the file | check 2 reads `not_checkable (no front-matter validator is set)` where the member wrote Markdown |
| `markdown` | glob patterns, read against each path relative to the working root, naming the Markdown files check 2 reads | every file whose name ends `.md` |
| `validator_not_checkable` | regular expressions searched in the validator's output. A non-zero exit whose output matches one reads `not_checkable`, not `fail`, since the validator failed and not the file. A list you set replaces the default, so list a pattern for a Python traceback too where you still need it | a Python traceback, `Traceback \(most recent call last\)` |
| `validator_seconds` | how long the validator may take on one file | 5 seconds, the builder's choice with no measured basis |
| `scratch` | a folder, or a list, where any member may write. `{session}` is replaced by the session id. The harness's own scratch folder always counts | the harness's scratch folder alone |

**`commit_without_asking`** says whether the parent commits and merges without asking. It is on only where it holds
`true`; any other value, or none, is off. Where it is on, the parent commits a writer's changed write-set files before
its dispatch, merges and commits a passed worktree and commits a `repaired` decision's change, each by path and
without asking. Where it is off, the parent asks the user before each, and the scripts' outputs say so. No setting
covers a push.

For example:

```json
{
  "background_wait_seconds": 600,
  "checks": {
    "handback": "python3 \"<skill>/scripts/return_check.py\"",
    "stop": "python3 \"<skill>/scripts/return_check.py\"",
    "gate": "python3 \"<skill>/scripts/gate.py\"",
    "context": "python3 \"<skill>/scripts/return_context.py\""
  },
  "check_seconds": 10,
  "return_check": {
    "validator": "python3 /opt/tools/validate_front_matter.py",
    "markdown": ["docs/*.md", "notes/*.md"]
  },
  "commit_without_asking": false
}
```

`<skill>` stands for the full path to this folder's `skill/`. `background_wait_seconds` is the ledger's own setting,
which step 4 of 'Install' needs.

**By hand.** Where the hooks do not run, the Checking Subagent runs `return_check.py` by hand, as `skill/SKILL.md`,
'When the checks run', says. It takes as options what a hook's payload would give:

| Option | Default | Names |
|---|---|---|
| `--call` | none: required by hand | the call id of the member's dispatch |
| `--report` | none: required by hand | the file holding the member's report as the parent received it |
| `--ledger` | the ledger's own rule | the ledger folder |
| `--session` | `CLAUDE_CODE_SESSION_ID` | the session |
| `--cwd` | the last working folder the member's transcript records | the member's working folder |
| `--scratchpad` | none | a scratch folder check 4 allows a read-only member, beside any `return_check.scratch` names |

The settings above still apply. The run writes nothing.

## Contents of this folder

- `README.md`: this file.
- `skill/SKILL.md`: what the parent does before sending a member, how it reads the results, how it records a
  decision and when it brings a worktree home.
- `images/`: the graphics this README shows.
- `skill/references/output-section.md`: the grammar of a report's output section, which the parser applies.
- `skill/references/brief-instruction.md`: the instruction every member's brief carries, telling the member what each
  check looks for.
- `skill/scripts/`: the scripts, each with its component document. `skill/scripts/index.md`, generated from them,
  lists each.
- `tests/`: the tests, listed in `tests/index.md`. Run them from this folder with
  `python3 -m unittest discover -s tests`.
- `index.md`: a list of this folder's files, written by hand.
