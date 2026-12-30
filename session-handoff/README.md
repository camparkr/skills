# session-handoff

**Close every session. Trust the record.**

[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](../LICENSE)
![Version](https://img.shields.io/badge/version-v01.000.000-green.svg)
![Python](https://img.shields.io/badge/python-3-blue.svg)
![Platforms](https://img.shields.io/badge/platforms-Claude%20Code%20%7C%20Codex%20%7C%20Gemini%20CLI%20%7C%20OpenCode-lightgrey.svg)
![Format](https://img.shields.io/badge/format-Agent%20Skill-green.svg)

An agent can tell you the work is done and be wrong. *Session-handoff* makes it show its work. Scripts record what
happened, a second agent checks the account, and nothing is pushed until you say so.

## How it works

<p align="center">
  <img src="images/how-it-works.svg" width="880" alt="How it works. Every session closed, none orphaned: scripts keep the books, two questions for you, and no session left behind.">
</p>

*Session-handoff* starts and closes an AI agent's working session. Each session works on a task: a piece of work
with its own records. A shared work queue lists each open task and who takes it next.

The agent runs the start: it pulls the repository, says which branch it is on and reads its note in the queue. If
you have named a working branch, it warns you when it is on another. At the close, scripts record the session
against its task and pass the work to whoever you name: another agent role, the same one, or the queue for sorting
later.

### Scripts keep the books

Scripts do the close's bookkeeping. They write the session log, the task's line in the
queue, the next session's brief and the prompt that opens it. They commit and, once you give the word, push. Each
script does one job and is documented beside it. Each time, commit ID and session ID a script stamps is read from the
system, not composed by a model. Name your own tools in the settings file and the close also records costs, calls and task
records. Without them it skips those steps and says so.

### Two questions for you

A close starts only when you ask for one. If the work is done or the agent is running short
of context, it says so and asks. During the close it asks you two things in chat. Early on: who takes the work on
next. At the end, in one message: is its account of the session right, and may it push? Nothing is pushed until you
say so. It asks more only when it must: for example, whether the task goes on, if you have not said, a few questions when
a task ends for good, or what to do about a merge conflict.

### No session left behind

Each close goes in the session log, against its task where it has one. A task that goes on is handed to whoever you
name, or waits in the queue until you choose. The next session starts from its brief, not from what an agent recalls.

### Works beside your agent's memory

Your agent may keep memory files of its own. Keep using them: they suit your preferences and habits, and the skill
does not change them.

A handoff does a different job. It records where one piece of work stands: what was done, what is undecided and who
takes it next. It lives in your repository, so once pushed it reaches another machine or a colleague. A second agent
has checked the account behind it, and you have confirmed it. That is why the next session takes its work from the
brief, not from memory.

## Assurance flow

<p align="center">
  <img src="images/assurance-flow.svg" width="640" alt="The session-handoff assurance flow: start, reflection, review, ledger, handover and close, each with what it does.">
</p>

**The author is not the reviewer.** An agent's account of its own session reviews its own work. So the account is
drafted from the record: your corrections, work that was sent back or redone, and any failure records you keep. Each
failure it names must cite its evidence. A second agent, started fresh with none of the session's context, checks it
against the record before you read it. The close will not record your confirmation until that review is on file. Once
you confirm, the account is filed for later sessions.

The reviewer is an agent too, and it can be wrong. That is why its review reaches you unedited, and why you have the
last word.

## Why it matters

<p align="center">
  <img src="images/why-it-matters.svg" width="880" alt="Why the ceremony matters: no orphaned sessions, accounting you can see, your time kept for judgement, a clean hand-over, every claim checked, and no loose ends.">
</p>

An agent's account of its own work is a claim, not evidence. If nobody checks it, a mistake passes to the next
session, which builds on it. The close asks for evidence: facts read by scripts, an account checked by a second agent,
and your confirmation. All of it is kept in your repository, where you can check it yourself.

Scripts do the bookkeeping, so the time a close takes is mostly the agent's reflection, its review and your answers.
Each script the close runs as a step records its own run time.

## Install

You need git, Python 3 and PyYAML, and a repository with a remote named `origin` if you want the close to push. The
review needs a second agent. Where your agent app cannot start one, the close asks you to open a new session for it.

1. Clone this repository: `git clone https://github.com/camparkr/skills.git`.
2. Link `session-handoff/skill/` into your agent app's skills folder: `~/.agents/skills/session-handoff` for Codex,
   Gemini CLI and OpenCode, or `~/.claude/skills/session-handoff` for Claude Code. Link it rather than copy it, so a
   pull updates it.
3. In your own repository, ask the agent to run the *session-handoff* start. There is nothing to set up: the first
   record makes a `session-handoff/` folder, and the rest are kept there.

## Settings

Every setting is optional. To change one, add `session-handoff.json` at your repository's root.

| Key | Default | What it sets |
|---|---|---|
| `user` | `the user` | your name, as the records and messages give it |
| `reviewer` | `Reviewer` | the name of the second agent |
| `branch` | none | the branch you work on; the start warns you when you are on another |
| `start-notes`, `close-notes` | none | a file of your own that the agent reads at each start, or each close |
| `prompt` | the skill's | your own template for the next session's opening prompt |
| `paths` | in `session-handoff/` | where records go: `queue`, `session-log`, `close-reports`, `kickoffs-dir` |

`skill/scripts/paths.md` lists every key, with the tools `paths` can name for costs, task records, a catalogue and a
link check. Each script's document says what its tool must accept. Name only a tool you have: the close stops if the
file is not there.

## Skills it works with

- **agent-ethics**, a pre-release in this collection, drafts the session's account. Without it, the agent reflects by
  hand, as the close procedure says.
- **subagent-ledger** keeps the ledger: every call a session makes outside itself, with its cost.
- **subagent-triage** plans the second agent: its model, effort and brief.
- **subagent-return** checks what the second agent hands back against what it actually wrote.

## Status

The first public release, for macOS and Windows.
