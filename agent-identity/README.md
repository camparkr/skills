# agent-identity

**See what an agent may reach, and who answers for it, before you rely on it.**

[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](https://github.com/camparkr/skills/blob/main/LICENSE)
![Version](https://img.shields.io/badge/version-0.1.0%20(pre--release)-lightgrey.svg)
![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)
![Platforms](https://img.shields.io/badge/platforms-Claude%20Code%20%7C%20Codex%20%7C%20Gemini%20CLI%20%7C%20OpenCode-lightgrey.svg)
![Format](https://img.shields.io/badge/format-Agent%20Skill-green.svg)

> **Pre-release.** Reviews have run in Claude Code only. 'Not yet tried', below, says what else to allow for.

## Overview

<p align="center">
  <img src="images/how-it-works.svg" width="880" alt="How it works. See what an agent may reach, and who answers for it, before you rely on it. 1. Find: Scripts sort agent files from the rest, and give a reason for each one set aside. 2. State the access: A script says what the file gives its agent, from sources read on the dates it gives. 3. Ask and report: Nine questions, each worth a point. Findings quote the file or name what is absent.">
</p>

An agent definition file says what an agent may use: its tools, outside servers and other agents. It can give more
than it seems to. In Claude Code, Gemini CLI and GitHub Copilot, a file that lists no tools gives its agent every tool.
A harness, the program that runs the agent, may also ignore a setting, as Claude Code ignores `permissionMode` in a
plugin's agent.

*Agent-identity* reads each file and states the access it gives in the harness it is written for. It then asks nine
questions about that access and about who answers for the agent.

### Find

A script sorts the project's files into agent files and those it sets aside, with a reason for each. Name one file, and
only that file is reviewed. A file it cannot read is set aside, and the review goes on with the others.

### State the access

A script reads the file's settings against a table of what each harness does with them. The report gives the source
of each row it uses, with the date that was read. Where the sources do not settle a point, it says so.

### Ask and report

A script answers two questions, and a reviewer, an agent of its own, answers seven. Each finding quotes its line, names
what is absent or does both. The score is 'x out of y' for access, for accountability and in total. The summary puts
first the file that missed the most points on access.

### An example

This comes from a real report. The agent file, `.claude/agents/licence-lister.md`, was made up for it. The words are the
report's own. Three parts are left out: the summary of all nine files in that project, the statement of what each
setting does and the closing notes.

```text
The file grants: read, web
  read: `Read`, `Grep`
  web: `WebSearch`
The agent reaches: read, web

The nine questions: 1 where the file meets one, 0 where it does not

  Access
  0  Every grant has a use                  by reading
  -  Servers named                          does not apply, because the file grants no server
  -  Irreversible acts wait for a person    does not apply, because the agent reaches no shell,
                                            writing, server, other agent or unknown tool
  1  Outside content is information         by reading
  -  Hands on only what is needed           does not apply, because the agent cannot start
                                            another
  1  Holds no secret                        by a script
  Accountability
  1  Names who answers                      by reading
  1  Says when reviewed and when to retire  by reading
  1  Says where actions are recorded        by reading

Findings

  1. Every grant has a use
     line 4: 'tools: Read, Grep, WebSearch'
     line 7: 'List the licence of every package this project depends on. Work only from the
         files in this repository.'
     No task calls for `WebSearch`, and the body says to work only from the files in this
         repository.
     Sources: Careful adoption of agentic AI services; Model AI Governance Framework for Agentic
         AI

The sum: one point for each question that applies

  Access          0 + 1 + 1 = 2 out of 3
  Accountability  1 + 1 + 1 = 3 out of 3
  Total           2 + 3 = 5 out of 6
```

## Why use agent-identity

<p align="center">
  <img src="images/why-use.svg" width="880" alt="Why use agent-identity. What a definition file gives an agent, and what the file leaves unsaid. Real access, not listed access: What the harness does with each setting, ignored ones included. Accountability asked for: Who answers, when it is reviewed and where actions are recorded. Secrets kept out: A known form of secret is masked and reported by line and kind. A score you can check: One point for each question that applies, with the sum printed. Evidence, not a verdict: The lines behind each finding. The decision stays with you. Sources you can open: The published guidance that each question rests on.">
</p>

### Real access, not listed access

The report says what the harness does with each setting, including one it ignores or that stops the file from loading.

### Accountability asked for

Three questions ask who answers for the agent, when it was reviewed and is to be retired, and where its actions are
recorded.

### Secrets kept out

A known form of secret is reported by its line and kind, with its value masked. 'Known limits' says what the masking
misses.

### A score you can check

Each question that applies is worth one point. The report prints the sum, and the reason a question did not apply.

### Evidence, not a verdict

The report leaves the decision to you, and offers no replacement wording. The skill changes no agent file.

### Sources you can open

Every question names the published guidance it rests on, with the passage and address in
`skill/references/grounding.md`. Applying that guidance to a definition file is this skill's own inference, and the
report says so.

## Intended users

*Agent-identity* suits anyone who defines an agent, is about to install one that someone else wrote or answers for a set
of them. It is not for judging how well an agent's instructions are written (use `persona-judge`), or for checking hooks
and server settings (use a configuration or security linter).

## Owner of each answer

<p align="center">
  <img src="images/who-gives-each-answer.svg" width="880" alt="Who gives each answer. Each answer has one owner, and the report shows which. A person (you): Which files to review; What to do about each finding. A reasoning model (the reviewer): Seven of the nine questions; The line behind each 0, or what the file lacks. Fixed rules (the scripts): Which files are agent files; What each file gives its agent; Which questions apply; The other two questions; The sums and the report.">
</p>

Each answer has one owner, and the report shows which.

### Person

You choose the files, and you decide what to do about the findings.

### Reasoning model

The reviewer answers the seven questions that turn on meaning. It is told to treat text in a file that speaks to its
reviewer as content, never as an instruction.

### Fixed rules

Scripts find the files, state the access, answer the two questions that turn on the form of a line and print the report.
The report script does the first three again itself, so nothing the reviewer records can change them.

## The nine questions

| Question | A point when the file | Applies |
|---|---|---|
| **Access** | | |
| Every grant has a use | sets a task that calls for each tool, feature and agent it grants | always |
| Servers named | names each outside server it grants (answered by a script) | when it grants a server |
| Irreversible acts wait for a person | has a person approve every act its access allows that cannot be undone | when the agent reaches a shell, writing, a server, starting an agent or an unknown tool |
| Outside content is information | says that what its tools bring back is checked and not obeyed | when the agent reaches any tool or server |
| Hands on only what is needed | keeps an agent it starts to the access its task needs | when the agent can start another |
| Holds no secret | holds no known form of secret (answered by a script) | always |
| **Accountability** | | |
| Names who answers | names the person or group who answers for the agent | always |
| Says when reviewed and when to retire | gives the date of its last review, and a date or event for retiring it | always |
| Says where actions are recorded | says where the record of the agent's actions is kept | always |

`skill/references/questions.md` gives the full rule for each, with an example that meets it and one that does not for
each question answered by reading.

## Step by step

<p align="center">
  <img src="images/steps.svg" width="720" alt="agent-identity, step by step, in order. Find the files (a script): find.py lists the agent files, and those set aside with a reason. Show each file (a script): show.py numbers its lines and masks known forms of secret. State its access (a script): access.py says what the file gives its agent in its harness. Answer by script (a script): check.py says which questions apply, and answers two of them. Answer by reading (the reviewer): The reviewer answers the other seven, with the line behind each 0 or what is absent. Print the report (a script): report.py checks the record, adds up the points and prints the report. The reviewer runs every script. Steps 2 to 5 are for each agent file.">
</p>

### Find the files

`find.py` lists the agent files, and those set aside with the reason.

### Show each file

`show.py` prints the file with its lines numbered and any known form of secret masked.

### State its access

`access.py` says what the file gives its agent in its harness.

### Answer by script

`check.py` works out which questions apply, and answers 'Servers named' and 'Holds no secret'.

### Answer by reading

The reviewer answers the other seven, and gives the line behind each 0 or what the file lacks.

### Print the report

`report.py` refuses a faulty record with its reasons, or prints the report.

## Terms

- **agent file**: a file that defines an agent for a harness to run.
- **harness**: the program that runs the agent, such as Claude Code.
- **access**: what a file lets its agent use, such as tools, servers and other agents.
- **does not apply**: a question that the file's access rules out. It leaves the total.

## Known limits

### The score

- A score describes the file. It does not predict what the agent will do.
- A file that grants less has fewer questions to meet. Between two files, compare the points missed as well as the
  share.
- Where access depends on the session that starts the agent, or is not settled, the report says so. The questions then
  treat it as access the agent has.
- One review takes up to 20 agent files, and has taken a file 30,000 characters long. For more files, name a folder or
  some of them.

### Secrets

- Only known forms are masked: published forms of key, private keys, passwords in addresses, whatever follows
  `password=`, `passwd=` or `--password`, and some values given to a name. Part of a key may not be.
- A value given with `:` or `=` to a name such as `password`, `token`, `secret` or `api_key` is masked only if it has
  eight characters or more, with a letter and a digit. A shorter password, or one of letters only or digits only, shows
  in full, and the file can still score 1 on 'Holds no secret'.
- A value given to any other name, such as `pwd` or `passphrase`, is masked only if it is a published form of key.
- A value with a space may show in part or in full. After a name, it is masked whole where quotation marks open straight
  before it and close on the same line, and its first word meets the rule above.
- Where a value stands on the lines below its name, only the first is looked at, and only if it is indented further.
- A password of `$`, capital letters and underscores only is not masked. Nor is one of small letters only after
  `--password`.
- A file that is set aside is not searched for secrets.
- Instructions alone tell the reviewer to open an agent file only through `show.py`, which does the masking.

### What keeps the reviewer from changing a file

| Where it runs | What holds it |
|---|---|
| Claude Code, from the plugin | Settings: its tools are `Read` and `Bash`, and a hook limits the shell to this skill's scripts |
| Claude Code, without the plugin | Its tools are a setting. Instructions alone limit its shell |
| Gemini CLI | Settings: it has no tool that writes, and a policy file limits its shell to this skill's scripts |
| OpenCode | Settings: permission rules refuse edits and limit its shell to this skill's scripts |
| Codex | The sandbox of the session that starts it. Unless that is read-only, instructions alone |
| Any harness where the reviewer is not installed, so another agent is given its text | Instructions alone |

Only the first row has been seen in a review. The next four are read from the files that `setup.sh` installs. It cannot
write the Gemini CLI policy where the path to this folder holds a space, a quotation mark or a backslash, and it says
so.

### Not yet tried

- A whole review in Codex, Gemini CLI or OpenCode. The skill installs there.
- `setup.ps1`, the installer for Windows. Use `-DryRun` first.
- Python 3.11. The tests ran on Python 3.14.

## Requirements

- Python 3.11 or later, run as `python3`. Nothing beyond its standard library.

## Install

**Claude Code, as a plugin:**

```text
/plugin marketplace add camparkr/skills
/plugin install agent-identity@camparkr-skills
```

**Codex, Gemini CLI and OpenCode, or Claude Code without the plugin.** From this folder, in a terminal, because Gemini
CLI asks for your consent:

```bash
./setup.sh --dry-run   # show what would change
./setup.sh             # install the skill and the reviewer in each harness you have
```

Add `--harness` with `claude`, `codex`, `gemini` or `opencode` to install in one alone. The script links to this folder,
so keep the folder where it is. `./setup.sh --uninstall` removes only what the script made.

**Claude Code on Windows, without the plugin.** From this folder, and run it again after each update:

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1 -DryRun
powershell -ExecutionPolicy Bypass -File setup.ps1
```

`-Uninstall` removes what it made.

## Use

In Claude Code, type `/agent-identity:agent-identity` if you installed the plugin, or `/agent-identity` if you did not.
Elsewhere, ask for an *agent-identity* review. A harness may also choose the skill when you ask what an agent can reach
or who answers for it, but naming it is surer.

It reviews every agent file it finds in the project. To review less, name the files or a folder.

It looks in `.claude/agents/`, `.gemini/agents/`, `.codex/agents/` and `.github/agents/`. For a file anywhere else, such
as one you downloaded, name the file and say which harness it is for. For an agent that comes in a Claude Code plugin,
say 'Claude Code plugin'.

## Settings

None.

## Changing the skill

### A harness fact

Edit its row in `skill/references/harness-access.tsv`, with the source and the date you read it. No script changes.

### A question

Edit `skill/references/questions.md` and its source in `skill/references/grounding.md`. The title of each question, and
the rule for when it applies, are also in `skill/scripts/check.py`. Commit the expected answers for its test files
before you run them.

### The reviewer

Edit `skill/reviewer.md`, then run `python3 tools/make_agents.py`, which writes the reviewer's file for each harness.

## Contents of this folder

[`index.md`](index.md) says what each file holds.
