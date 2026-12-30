---
type: reference
title: paths.py
description: Finds the repository's root from the working folder, reads the settings file and holds the one table every close script builds its paths from.
tags:
- reference
- session-close
- scripts
---

# paths.py

**Purpose.** One way to find the repository's root, one reader of the settings file and one table of paths. Every
other close script imports it.

## The root

`git rev-parse --show-toplevel`, run in the working folder of the process. The root is the repository the script is
run from, a worktree included, never the one `paths.py` lies in. To rehearse against a clone, run the script from
inside that clone. The skill's step folders are found beside `paths.py`'s own folder, not under the root.

No close script reads the working folder or a variable naming the root, or counts folders upwards: git alone finds
the root. Importing `paths.py` does nothing. The root is found the first time a name of the table is read, and kept,
so a run calls git for it once.

## The settings file

`session-handoff.json`, at the repository's root. It is optional, and so is every key in it: no file and `{}` do the
same. It is read once, when the root is found.

| Key | Default | What it sets | Read by |
|---|---|---|---|
| `user` | `the user` | the person who decides, as messages and records name them | every message and record that names them |
| `reviewer` | `Reviewer` | the name of the second agent, in messages, record keys and brief names | every script that names the reviewer |
| `branch` | none: no check | the branch the work is done on | `branch_check.py` |
| `time-zone` | the machine's own | the zone each record's date is taken in. The one value it accepts is `Australia/Sydney` | `close_common.py` |
| `start-notes`, `close-notes` | none | a document of your own, read at each start or each close; each is printed as `read next: <path>` | `branch_check.py`, `commit_session_records.py` |
| `prompt` | the skill's template | your own template for the next session's opening prompt | `session_start_prompt.py` |
| `ground-truth-roles` | every role | the roles whose kickoffs carry a ground-truth block | `kickoff_stamp.py` |
| `record-names` | `x-session`, `group`, `work-kind` | the words records use for `front-matter`, `group` and `work-kind` | the scripts that write front matter and task records |
| `paths` | below | where records, documents and tools are | every script |

`start-notes`, `close-notes`, `prompt` and each entry of `paths` are given from the root. Either slash divides the
parts. A value that is absolute or leads out of the repository is not taken.

A tool the settings name reads its environment variables under a prefix taken from the `front-matter` word: with
`x-notes`, `HARNESSES` is `NOTES_HARNESSES`. With no setting it is `SESSION_HARNESSES`.

## The path keys

A key of `paths` is a name of the table in lower case with hyphens: `session-log` sets `SESSION_LOG`.

**Places for records.** Each need not be there: the first record makes it.

| Key | Default | What it holds |
|---|---|---|
| `queue` | `session-handoff/queue.md` | the work queue |
| `session-log` | `session-handoff/session-log.md` | the session log |
| `close-reports` | `session-handoff/reports` | the close's reports |
| `kickoffs-dir` | `session-handoff/kickoffs` | the kickoffs, where no role has a folder of its own |
| `task-dir` | `session-handoff/tasks` | each task's lifecycle and envelope |
| `project-records-dir` | `session-handoff` | another repository's own records, from that repository's root |
| `ethics-entries-dir` | `.agent-ethics` | agent-ethics entries |
| `records-dir` | none | the folder of the workspace's own records |
| `figure-log-dir` | none | the log each role keeps |
| `task-ledger` | none | the task ledger |
| `catalogue-json`, `catalogue-briefing` | none | the catalogue's two files |
| `subagent-ledger-dir` | none | the subagent ledger |
| `failure-ledger` | none | the ledger of session failures |
| `failure-rows` | none | the folder of each session's failure rows, under the main checkout |
| `classification-record` | none | the record of each session's classification, under the main checkout |

**Documents and tools.** None has a default. One that is named must be there when the settings load; one that is not
named is left out, and what needs it is skipped.

| Key | What it names | Read by |
|---|---|---|
| `roles-dir` | the folder of role files, `<roles-dir>/<group>/<role>/` | the handoff, kickoff, record and review scripts |
| `work-kinds-dir` | the folder of the kinds of work | `close_facts.py`, `input_lookups.py` |
| `ethos-dir` | the folder of failure and virtue pages | `memory_common.py` |
| `constitution-dir` | the constitution's folder | `records_common.py`, `verify_claims.py` |
| `routing-view` | the register of roles | `session_start_prompt.py`, `stamp_review_brief.py` |
| `envelope-template` | the envelope's template | `close_facts.py`, `task_records_create.py`, `invocation_records.py` |
| `plain-writing`, `australian-english` | the two writing rules the review reads against | `stamp_review_brief.py` |
| `close-sheets-dir` | the folder of the close's sheets | `stamp_memory_brief.py` |
| `gotchas`, `gotchas-index`, `lessons`, `lessons-index` | the gotchas and lessons files and their indexes | `memory_write.py` |
| `harnesses-dir` | the folder declaring each harness | `close_stamp.py`, `cost_block.py`, `session_log_entry.py` and the brief stampers |
| `environment-dir` | the folder of machine declarations | `close_common.py` |
| `legacy-tools` | the folder of the session cost tools and `succession.py` | `cost_block.py`, `session_log_entry.py`, `queue_common.py` |
| `harness-contract` | the tool that reads the session id | `close_stamp.py`, `close_facts.py` |
| `task-records-tool` | the tool that makes a task's records | `records_common.py`, `task_records_create.py` |
| `stamper` | the tool that stamps a brief | `stamp_memory_brief.py` |
| `okf-validate` | the document validator | `close_input_check.py`, `kickoff_stamp.py`, `verify_claims.py`, `stamp_review_brief.py` |
| `group-reader` | the tool that reads a role's group | `records_common.py` |
| `link-check-dir` | the folder of the link checker | `link_check.py` |
| `session-skills` | the tool that lists a session's skills | `session_log_entry.py` |
| `ethics-config` | agent-ethics' settings | `memory_write.py` |
| `calls-adapter` | the tool that reads a session's calls into the records | `envelope_calls.py` |
| `call-reader` | the *subagent-ledger* skill's `calls.py` | `envelope_calls.py`, `ledger_prune.py`, `session_log_entry.py` |
| `aggregator` | the catalogue's tool | `catalogue.py` |

[close_common.md](close_common.md), under 'What a close skips', lists the keys each skipped step needs.

## Bad settings

Each of these stops the script that reads the table with exit 2 and one line, `paths.py: cannot run: <message>`.

| Fault | Message |
|---|---|
| the file is not one JSON object | `session-handoff.json cannot be read at line <line>, column <column>. Correct it and run this again.` |
| an unknown key | `session-handoff.json has an unknown key, '<key>'. The README's 'Settings' lists the keys.` |
| a value a key does not take | `session-handoff.json gives '<key>' a value it does not take. The README's 'Settings' says what each key sets.` |
| a named tool or document is not there | `session-handoff.json names <path> as '<key>', and there is no such file. Correct the path, or take the key out to skip that step.` |
| a step needs a tool that is not named | `session-handoff.json does not name '<key>', and this step needs it. Add its path and run this again.` |

A named tool or document that is not there stops the script, because a mistyped path would otherwise lose that step's
records.
`call-reader` may be in the main checkout only: a link to it may lead nowhere from a worktree elsewhere.

The start and the close's first script say which settings they read: `settings: session-handoff.json` or
`settings: none; records go in session-handoff/`. Without them the records go to their default places.

## Inputs and outputs

**Inputs.** The settings file. No argument is taken.

**Outputs.** Run as a script, it prints `REPO_ROOT: <root>` and one line for each entry of the table that has a
place, `CALL_READER` where it is named and `CLOSE_SCRATCH`, the temporary folder. Imported, it gives:

| Name | What it gives |
|---|---|
| `REPO_ROOT` and the table's names | paths under the root |
| `setting`, `user`, `reviewer`, `record_word`, `document`, `tool_variables` | what the settings say |
| `named(<names>)` | whether every one of them has a place |
| `relative(<name>)`, `text(<name>)` | a name's place under the root |
| `close_folder(<id>)`, `stamps_file(<id>)` | a close's scratch folder and its stamps file |
| `ledger_file(<id>)` | a session's ledger file, under `$SUBAGENT_LEDGER_DIR` where that is set |
| `workspace_root()`, `repository_name()`, `main_checkout(<root>)`, `project_folder(<home>)` | the folders around the repository |
| `working_trees()`, `tree_heads()` | the working trees a close looks in, and their `HEAD` commits |
| `ledger_scripts(<root>)`, `call_reader()` | where the *subagent-ledger* scripts are |
| `script(<name>)` | one of the skill's own files; exit 2 where none or several step folders hold it |
| `figure_folder`, `postbox_file`, `postbox_archive_file`, `postbox_figure`, `kickoff_folder` | a role's folder, postbox and kickoffs |
| `is_inside(<path>, <root>)` | whether one path lies in another |

## The task folders

Each task's lifecycle and envelope live in `<task-dir>/<task-id>/`, as `lifecycle.yaml` and `envelope.yaml`. Another
repository's records are under its `project-records-dir`, in `lifecycles/` and `envelopes/`. The skill's own files
are not in the table: a script finds one with `script(<name>)`.

## The workspace and the working trees

`workspace_root()` is the folder holding the repository's main working tree. From a worktree it gives the main tree's
workspace, not the worktree's parent. `repository_name()` is the main checkout's folder name, so a worktree gives the
same one. `project_folder(<home>)` is `<workspace root>/<home>` where that folder is the top of a git repository and
lies under the workspace root, and None otherwise.

`working_trees()` always lists this repository and each worktree git names for it. Where `task-records-tool` is
named, whose list of projects says that the repositories beside this one belong to the same work, it also lists
every git working tree under the workspace root. It searches six levels down, does not go into a working tree or
follow a link and skips `.git`, `node_modules`, `__pycache__`, `.venv` and `venv`. With no such tool, the folder
above the repository is never searched.

## Where the subagent-ledger scripts are looked for

A repository's `skills/` links may be relative to the folder above it, so in a worktree elsewhere they point nowhere.
`ledger_scripts(<root>)` yields these places in order, each with a label that names it alike in every copy of the
tree:

1. `$SUBAGENT_LEDGER_SCRIPTS`, where set;
2. the folder of `call-reader` under the root;
3. the same folder under the main checkout, where the root is a worktree of it.

With no root, it yields the variable alone. It does not check that a place holds anything: each caller tries them in
turn and names every place it tried where none holds its script. `call_reader()` takes the first of places 2 and 3
that holds `calls.py`, and the root's own where neither does.

## A role's folder

`figure_folder(<role>)` is the one folder of that name under `<roles-dir>/<group>/`. It is refused where there is
none or more than one, so the close never guesses a group. From it come the role's `postbox/open.md`,
`postbox/archive.md` and `kickoff/`. With no `roles-dir`, every role's kickoffs go in `kickoffs-dir` and no postbox
is used.

## Comparing paths

`is_inside` resolves both sides before comparing. On macOS git reports a root reached as `/tmp/...` as
`/private/tmp/...`, so a string-prefix comparison gives the wrong answer.

## Exit codes

| Exit | Meaning |
|---|---|
| 0 | printed |
| 1 | an argument refused |
| 2 | no git repository holds the working folder, naming it; bad settings; or an unexpected error |

An exception the script does not raise on purpose, a failed import among them, ends the run with exit 2 and one line
on standard error, `<script>: cannot run: unexpected <type>: <message> (<file>:<line>)`, never a traceback.
`KeyboardInterrupt` keeps Python's own handling.

Each run as a script writes a run-time row through [run_record.py](run_record.md).
