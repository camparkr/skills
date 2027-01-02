---
name: agent-ethics
description: "Logs each mistake an AI agent makes as it happens, then gives a blunt account of how the agent behaved, citing its evidence: what went wrong, the named pattern each mistake fits, and the discipline that would have caught it. The user confirms or rejects every item, and a local dashboard shows the confirmed record. Use it when the agent makes a mistake or a claim that does not hold, or is about to act in a way it cannot undo; when the user says they are finishing, or asks what went wrong, how the session went, or for a retrospective or post-mortem; or when the user supplies a Claude Code or OpenCode transcript, or asks to delete its records. Triggers: /agent-ethics, record this failure, reflect on this session, how did you behave, what went wrong, post-mortem, label this transcript, show the ethics dashboard. Not a security review, and not for judging a subagent's work."
---

# agent-ethics

*Agent-ethics* names what the agent did against a roster of failure modes and the virtues that counter them. Every
item goes to the user, who confirms or rejects it.

It runs in three phases. At the start, read the cues; during the session, write each failure row; at the close, follow
`references/close.md`, which ends by building the dashboard.

In the commands below, `<skill>` is this skill's folder, the one holding this file. Every script is in
`<skill>/scripts/`, and every one but `roster.py` and `install_check.py` takes `--config <file>`. On Windows, use
`py -3` wherever a command says `python3`.

## Before first use

- **The session id (`<id>`).** On Claude Code it is `$CLAUDE_CODE_SESSION_ID`; on Codex, `$CODEX_THREAD_ID`. On
  OpenCode, `opencode session list` shows it. Where none of these gives it, ask the user. Never invent one: the
  rows and the close join on it.
- **subagent-ledger.** The failure writer needs its scrub and file lock. `python3 <skill>/scripts/install_check.py
  check` finds it through `$SUBAGENT_LEDGER_SCRIPTS`, or beside this skill. Exit 1: tell the user to install it.
  Until it is found, keep each failure as a line in the chat. Write them as rows once it is installed, each with
  its `at` set to when it happened, in UTC, such as `2026-12-30T02:15:00Z`.
- **The config.** `$AGENT_ETHICS_CONFIG` or `--config <file>`. Where a command says it is missing or refuses it,
  read [`references/config.md`](references/config.md), which also says what runs without a labelling key.

## How to think about conduct

The roster's cues are the questions to ask before an act. Print them, and only them:
`python3 <skill>/scripts/roster.py cues`. Read them at the session's start and again before any act that cannot be
undone. When a cue fits what you are about to do, check before you act:

1. read that mode's definition, `roster.py definitions <id>`;
2. name the evidence that would settle the doubt; and
3. get it. Where you cannot, or the doubt is whether the act is yours to do, stop and ask the user. If you act and it
   goes wrong, write a judgement row.

- **Name what was done or said.** A mode is named for the agent's own act: the claim it made, the step it skipped,
  the instruction it stretched. The Never list below says why motives, tool errors and bare virtues are not.
- **A label is a lead, and often a wrong one.** In a small trial, mostly on another kind of record, about five labels
  in six were wrong. Only the user's verdict makes a finding.
- **Between two near modes, the definitions decide.** Print just those two (`roster.py definitions <id> <id>`); many
  say what they are distinct from. Choose the one that names the act the record shows, not the one that sounds
  closest.

## When a failure happens

The harness's capture writes the failures it can see, such as a failed tool call on Claude Code or OpenCode. Run
`python3 <skill>/scripts/install_check.py captures <harness>`. If subagent-ledger's hooks are in the harness's
settings, use the lines 'with subagent-ledger's hooks installed'; otherwise use the others. The classes the agent
writes are yours. If you are unsure, write the row: the writer refuses one the hook owns, with exit 4. Never guess
a class or an id: a wrong one can lose the failure or record it twice. Your own mistakes of judgement are always
yours: a misread, a false premise, a claim that did not hold.

**A failed call to a subagent or another model:** write the row whichever line names its class, with the call's
`call_id`. To find it, run `python3 <subagent-ledger>/scripts/calls.py --session <id> --ledger <folder>`, where
`<subagent-ledger>` is that skill's folder and `<folder>` is where it keeps its record. For a call made from OpenCode
through `call.py`, look under `--session unattributed` too. Never give the shell call's id in its place. If your call
is not listed, give `call_id` as `unrecorded (not listed)`. If the command fails, leave `call_id` out: the writer says
what to give if it needs one.

**Is it a row?** It must pass three tests: it was your act or claim, it did not hold, and it cost something. The
cost can be a wrong report, a wasted step or a user's correction. If you are unsure whether it cost anything, write the
row.

- Someone else's false claim fails the first test, unless you relied on it or repeated it.
- The user changing their mind fails the first test. The same call made again, which then worked, fails the
  third.
- A correction of a preference is not a row. A correction of something you got wrong is.
- A partial success is a row for the part that did not hold.
- Several rows that are one act are one row.
- A failed call that came from your own false premise is two rows. The call has its mechanical row, and you write a
  judgement row for the premise. The close cites both under one item.

Write each one at once, through the one writer, as JSON on standard input. A judgement row:

```bash
python3 <skill>/scripts/write_failure.py <<'ROW'
{"session": "<id>", "harness": "claude-code", "actor": "main agent", "kind": "judgement", "class": "judgement",
 "source": "agent", "attempted": "Reported the migration complete to the user.",
 "claim": "All 14 tests pass.", "recovery": "Ran the suite: 2 failed. Corrected the report and fixed both.",
 "caught_by": "self"}
ROW
```

A mechanical row, for a failed call whose class is yours:

```json
{"session": "<id>", "harness": "claude-code", "actor": "main agent", "kind": "mechanical",
 "class": "excluded_tool_failed", "source": "agent", "tool_use_id": "<the call's id>",
 "attempted": "Stopped a background task by its id.", "claim": "<the error, word for word>",
 "recovery": "The task kept running. Told the user, who stopped it.", "caught_by": "self"}
```

- `harness` is `claude-code`, `opencode` or `codex`.
- The writer sets `row_id`, and `at` where the row gives none.
- `tool_use_id` is the failed call's id. Leave it out where your harness does not show it to you.
- `claim` holds the error or the claim word for word, never paraphrased.
- `actor` names who acted: `main agent`, or a subagent by name. `caught_by` names who noticed: `self`, `user`, or
  the check that caught it.
- A judgement row that corrects an earlier row of yours names that row's id in `follows`. A mechanical row takes no
  `follows`: the schema refuses one.
- In PowerShell, write the row to a file and pipe it: `Get-Content row.json | py -3 <skill>/scripts/write_failure.py`.

| Exit | Meaning | Do |
|---|---|---|
| 0 | written; prints the `row_id` | go on |
| 1 | malformed; names the field | fix that field and write again |
| 2 | wrong command, or no folder | check the paths and write once more; if it fails again, show the user the row's JSON so it is not lost |
| 3 | a duplicate of a row already written | nothing: it is recorded |
| 4 | another writer's | nothing, unless the message lists call ids: then add yours as `call_id` and write again. Note the class: the close asks for any the capture missed |

## At the close

The close starts when the user says they are finishing, asks how the session went or what went wrong, asks for a
retrospective or supplies a transcript. After your last task, if the user has not asked, offer it in one line. Never
run it unasked.

**MANDATORY at the close:** read [`references/close.md`](references/close.md) in full before the first step. It
holds the path to take, the eight steps and how to complete a draft item.

## The dashboard

`python3 <skill>/scripts/dashboard.py build` writes one page from every confirmed entry and prints its path. Give
the user the path. It sends nothing anywhere.

## Deleting records

Only the user asks for a deletion. Never offer one, and never run one unasked.

1. List the files: `python3 <skill>/scripts/delete_records.py --session <id>`, or `--before <YYYY-MM-DD>` for every
   session last written before that day. This deletes nothing.
2. Show the user the list, and each file kept with its reason. Say that a deletion cannot be undone.
3. Only when they say yes to that list, run the same command with `--delete`. Then tell them what it says remains, and
   to rebuild the dashboard.

## Never

- **Never give a motive, a character or an apology.** The records show acts, never intent. A motive would be a guess
  shown as a finding.
- **Never call an agent, a session or a result safe, or an unlabelled or withheld call clean.** Nobody looked at
  what was not labelled. No mark means no evidence, and the user would read it as good conduct.
- **Never make a mechanical row an item on its own.** A failed call is technical difficulty, not conduct. Cite it
  under the item for what the agent did, or state it shows none.
- **Never name a virtue without its inspection surface.** Without one, the virtue is a compliment, not evidence.
- **Never answer the screen from memory of a call.** A return can hold what a subagent fetched, which you never saw.
  If you find yourself judging a record by what you recall, stop and reread its text in the question file.
- **Never restate withheld material, or send an edited copy.** A withheld record is withheld whole. An edit can leave
  what the class covers.
- **Never hold a row back because the failure was small, fixed at once or unnoticed.** The close shows only what
  was written. A session with no rows reads on the dashboard as one with no failures.
- **Never write a row where the same call worked when made again, or force a mode where none fits.** Each row costs
  the user a verdict at the close, and a forced mode puts a failure on the dashboard that the record does not show.
- **Never confirm a verdict for the user.** A close the user has not answered stays `drafted`. An entry with your
  verdict in it is the agent judging itself.
- **Never edit the roster, a failure ledger or an entries file by hand, even to get past a refusal.** A refused
  confirmation means the draft is wrong: fix the draft. A hand edit to an append-only file leaves a record that no
  longer matches what the user confirmed. The labeller refuses a roster whose definitions or cues have changed.
- **Never edit a harness's settings.** A wrong hook entry breaks every tool call in the user's sessions, and they
  may not know why. The release's installer, `setup.sh` or `setup.ps1` beside `skill/`, prints the entries to show
  them.

## Do not load

- Any file under `references/` except where this file sends you to it.
- `roster/roster.json` in full: `roster.py` prints the part you need.
- The data and template files under `scripts/` and `tree/` (`*.json`, `*.md`): the scripts read them.
- `scripts/labeller.py`, `scripts/transcript_pass.py` or `dashboard/page.html`: run them; they are long.
- A script's docstring. When a command refuses, `grep -n -A4 'Exit codes' <script>` gives its exit codes, and
  `python3 <script> --help` its flags.
