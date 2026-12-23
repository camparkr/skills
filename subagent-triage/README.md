# subagent-triage

**Every dispatch decided before being sent.**

[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](../LICENSE)
![Version](https://img.shields.io/badge/version-0.1.1%20(pre--release)-lightgrey.svg)
![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg)
![Platforms](https://img.shields.io/badge/platforms-Claude%20Code-lightgrey.svg)
![Jev](https://img.shields.io/badge/Jev-1.13.0-blue.svg)
![Format](https://img.shields.io/badge/format-Agent%20Skill-green.svg)

> **Pre-release.** The scripts are built and pass their tests. The decision lines are provisional and uncalibrated.
> Try the skill in a session whose settings no other session loads before you rely on it.

## Overview

<p align="center">
  <img src="images/how-it-works.svg" width="880" alt="How it works. Every dispatch decided before being sent. 1, Divide: the Triage Subagent splits the delegation into parts and proposes the team. 2, Decide: each part gets its kind, persona, harness, model and effort, all recorded. 3, Approve and send: scripts write the briefs and plan, and the parent approves and sends.">
</p>

An agent that sends work to subagents chooses, each time, who gets the work, on what model, at what effort and with
what brief. It makes those choices quickly and records none of them. Afterwards no one can say why a part went where
it did, whether a better-suited persona was passed over or whether the effort matched the work. *Subagent-triage*
makes those choices in a fixed order and records each one on the call's dispatch record, in the ledger the
`subagent-ledger` skill keeps. In this README, the parent is the agent that sends the work.

### Divide

The parent names the delegation's pieces and stamps the effort it would give each, before it sees the skill's. It then
sends the Triage Subagent once: a subagent briefed with this skill. The Triage Subagent divides the delegation into
parts, gives each part its write set, says which parts run side by side and proposes the team. It stops before anything
is sent. A delegation sent as one part, or a stage of a ratified pipeline, gets no Triage Subagent. The parent asks its
decisions itself, and a stage keeps the persona its pipeline fixes.

### Decide

Each part is put through its decisions in a fixed order: the kind of act, the form of what a build part makes, the
persona, the harness, the model and the effort. Each answer is recorded with its probability, the line it was judged
against and the version of the decision that gave it. 'Decisions for each part', below, shows each decision and where
a part can be sent back.

### Approve and send

Scripts write each brief and the plan. A brief quotes the specification or other source its part comes from, where it
has one, rather than restating it. The parent reads the plan, overrides any decision it disagrees with and gives its
reason, then sends each member. At the close, the plan reports which hand-overs the parent used and what it overrode.

## Why use subagent-triage

<p align="center">
  <img src="images/why-use.svg" width="880" alt="Why use subagent-triage. Its own choice kept: the parent's effort is stamped before the skill's is shown. Exact eligibility: only ratified roster personas, and an unknown name is refused. Weak matches marked: a part no persona fits still goes, and the record says so. Unused hand-overs dropped: one the parent never used is left out of the next plan. Work never stopped: a failed decision is recorded, and the dispatch still goes. No brief points at nothing: a missing file stops the brief before the member is sent.">
</p>

### Its own choice kept

The parent's unaided effort is stamped before the skill's is shown, so they can be compared honestly. Over many
dispatches, the record shows whether the skill's levels suit the work better than the parent's own.

### Exact eligibility

Only personas the roster lists, with a ratified declaration, are candidates. A name the roster does not hold is
refused, never matched to the nearest one.

### Weak matches marked

A part no persona is adequate for still goes to the closest one, and its brief and record both say so. The member
knows to take care, and the record shows where the roster has a gap.

### Unused hand-overs dropped

At the close, a hand-over whose output the parent never used is marked. The next plan with the same pattern of parts
leaves it out.

### Work never stopped

A decision that fails is recorded with its reason, and the dispatch still goes out, with the parent's own choice in
its place.

### No brief points at nothing

A persona file or an input that does not exist stops the brief. A persona with no memory index is named as having none.
A writer whose worktree would not hold its write set is refused before it is sent.

## Intended users

*Subagent-triage* suits anyone whose agent sends work to a roster of personas and wants each choice recorded and
measurable. Every Agent or Task call goes through it. It is not for the agent's own search, fetch or MCP tools, which
send no subagent, or for checking what came back (use `subagent-return`).

## Owner of each choice

<p align="center">
  <img src="images/how-the-skill-decides.svg" width="880" alt="How the skill decides. A person, the user: parts read as theirs to settle; the roster of personas; which persona builds each form; the harnesses and models offered; and each persona's ratification. A reasoning model, the parent and the Triage Subagent: the pieces and the parent's effort; the parts, write sets and team; each brief's task text; approval and each override; and sending each member. Fixed rules, Jev and the scripts: act, form and persona; harness, model and effort; who is eligible; the briefs and the plan; and the close's counts.">
</p>

Each choice has one owner: a person, a reasoning model or a fixed rule. The record shows which, so any answer can be
traced to whoever gave it.

### Person

The user settles any part the triage reads as theirs to decide. The parent asks before it writes a brief or sends
anything for that part. The user also sets what every choice draws on: the roster of personas and the list of harnesses
and models the parent can reach. The user's forms map names the persona who builds each form. A persona is a candidate
only once its declaration is ratified.

### Reasoning model

The parent and the Triage Subagent are reasoning models. The parent names the pieces, stamps its own effort for each,
approves the plan, overrides where it disagrees and sends each member. The Triage Subagent divides the delegation,
proposes the team and writes the task text of each brief. Neither changes a persona, model or effort the skill gave
without the change and its reason going on the record.

### Fixed rules

Jev, TypeSafe's decision engine, answers the decisions. Each decision is a written definition with a line: Jev
gives a probability, and the line says what that probability means. The scripts apply exact rules: which personas are
eligible, the persona the forms map names, a harness or model that the list offers alone, the brief and plan files and
the close's counts. A decision that fails is recorded as failed, and the parent chooses.

## Decisions for each part

<p align="center">
  <img src="images/decisions.svg" width="880" alt="How each part is decided. The decisions, in order, each answer recorded with its probability. Act: none goes back to the parent as a finding; two or more kinds, split the part and triage each. Form, for build parts: code or model, the map names its builder; both, split one part per form. Persona: eligible personas ranked and the first judged adequate; none eligible goes back to the parent; below the line it is still sent, and marked so. Harness, then model, from the reachable list within any independence rule; one listed is assigned without asking. Effort, over the levels that model is offered. Keep or send, asked last, after the effort: a stage is not asked. The pending file the dispatch carries holds every answer. A pipeline stage has its persona fixed by the pipeline and skips act, form and persona.">
</p>

A part sent back gets no persona and no pending file, so it is never sent as it stands.

### Act

The act decision reads the part and asks which kind of act it is. A part read as none goes back to the parent as a
finding. A part read as two or more kinds goes back to be split, one part for each kind. Each new part is triaged on its
own.

### Form

Asked only of a build part: does code decide the output of what it builds, or a model's inference? The forms map
names the persona who builds each form, so the answer names the builder. A part that needs both goes back to be split,
one part for each form. An answer below the line goes to the builder for a model's inference, and the record says so.

### Persona

Eligibility comes first, and it is exact: a persona must be a row of the roster whose file carries a ratified
declaration. A part that reviews other work loses every persona in the group of the persona who did that work. Jev
ranks the eligible personas against the part and asks whether the first is adequate. With none eligible, the part goes
back to the parent. Below the line, the part still goes to the persona ranked first, and its brief and record say that
no persona was found adequate.

### Harness and model

The harness, then the model, come from the list of what the parent can reach. Where the list offers only one, it is
assigned without asking. A pipeline stage's independence condition keeps any harness or model it names off the list.
With it, a review stage can be kept off the model that did the work it reviews.

### Effort

Asked after the harness and model, over the effort levels the assigned harness offers the assigned model. The answer
is set beside the parent's unaided effort, stamped earlier, so they can be compared at the close. The member's pending
file then carries every answer onto its dispatch record.

### Keep or send

Asked last, after the effort: does sending the part to the model brought in do the work better than the parent doing it
itself? A stage is not asked. A part custody binds, one that works on a unit the register records, is asked like any
other, but the answer alone does not settle it. The parent may keep it, or override the answer, only where its own
persona is among the part's custodians. Otherwise the keep and any override are refused, and the part goes to a
custodian. Whether the parent is a custodian is read when it keeps or overrides, never by the decision. A planned part
the parent keeps clears its entry in the plan: the close counts it as kept, not as planned but not dispatched.

### Pipeline stages

A stage of a ratified pipeline, such as a build or strategy pipeline, keeps the persona its pipeline fixes. The act,
form and persona decisions are not asked, and the record names the persona as fixed by that pipeline, neither chosen
nor overridden. The stage's harness, model and effort are still decided.

## Step by step

<p align="center">
  <img src="images/steps.svg" width="720" alt="subagent-triage step by step. The parent checks the ledger is writing, reads the task's stage and divides the delegation, naming its own effort for each piece. The Triage Subagent asks each part's decisions. The parent overrides a decision where it chooses otherwise. The Triage Subagent writes each brief and writes the plan file. The parent brings the plan folder home, approves the plan, checks each writer's worktree, dispatches, re-dispatches a member whose work it rejects and closes the plan.">
</p>

`skill/SKILL.md` gives each step and its command, in this order. The steps in colour are the Triage Subagent's, and
the parent runs the rest.

### Check the ledger is writing

Before the first dispatch, the parent checks that the ledger has recorded the session's start. If it has not, no
member is sent, since a team sent with no record cannot be checked afterwards.

### Read the task's stage

The stage is a fact the persona and effort decisions read: a build specification, a ratified specification or
neither. The parent reads it once for each task.

### Divide the delegation

For each piece, the parent states the effort it would give unaided, and a script stamps it with the time. The stamp
comes before the Triage Subagent is sent, so the skill's answer cannot sway it. The Triage Subagent then splits the
delegation into parts, each with its write set. It says which parts run side by side and who writes the synthesis.

### Ask each part's decisions

For each part, the Triage Subagent asks its decisions. A part that is to be split, reported or settled by the user
goes back to the parent with the reason.

### Override a decision

Where the parent disagrees with a decision, it records an override with its reason before the dispatch. For a
delegation the Triage Subagent divided, it overrides only once the Triage Subagent returns. A persona override after
the Triage Subagent wrote the brief gets a new brief, since a brief is never written over.

### Write each brief

A script writes each member's brief: the persona file to read, the task, the write set and how to hand back. The task
quotes its source rather than restating it.

### Write the plan file

A script writes the plan: the members, which run side by side and the hand-overs between them. The Triage Subagent
then stops and returns everything to the parent.

### Bring the plan folder home

The Triage Subagent writes in its own worktree. When it returns with its checks passed, the parent copies the plan
folder into the main checkout and commits it before any member is sent. Where the setting `commit_without_asking` is
off, it asks the user first.

### Approve the plan

The parent reads each part's decisions and approves the plan before any member is sent. To divide the delegation
another way, it asks the Triage Subagent for a new plan. The old plan stays as the record of the division it proposed.

### Check each writer's worktree

For each member that writes, the Triage Subagent included, a script checks that its worktree will hold its write set.

### Dispatch

The parent sends each member with its brief, model and effort, on the harness it runs in.

### Re-dispatch a member whose work you reject

For the next attempt, the parent asks the part's decisions again and writes a new brief. In a plan, it lists the
re-dispatch with its reason. A delegation sent as one part has no plan to list it in.

### Close the plan

At the end, the close reports which hand-overs the parent used, the override rates, the parent's effort beside the
skill's and any dispatch that departed from the plan.

## Terms

This README uses the working terms `skill/SKILL.md` defines under 'Terms': the **parent** sends the work, a **part**
of it goes to one **member**, briefed to take a **persona** from the **roster**. A **hop** is a hand-over of a
member's output.

This skill's triage is not the ledger's own `triage_command`, which reads a brief's kind after the fact.

## Known limits

- **The lines are provisional.** The act decision reads one kind, none or two or more with a provisional Choice until
  its lines are set. The adequacy and form lines are 0.5, a starting value the skill's specification set, with no
  measured basis. The harness, model and effort decisions are uncalibrated.
- **The keep-or-send line is provisional.** The keep-or-send decision's line is 0.5, definition version 0, a starting
  value with no measured basis. It stays there until a labelled set of parts, each run kept and sent, exists to
  calibrate it on. The answer key that scores it against always sending has a scorer, `skill/scripts/keep_key.py`, but
  no labelled set to read, so the key has not been read.
- **The citation rule is a starting value.** A hop counts as cited on a path, a call id or 20 consecutive words
  quoted. The number of words is a starting value the skill's specification set, and no one has measured it. A parent
  that acts on a hop's output in its own words is marked not cited. The Triage Subagent's own hop is cited by a
  dispatch that names his plan request, or an output that names his plan or a brief, and the next delegation of the
  same pattern runs without him where it was not.
- **Eligibility trusts its sources.** A persona's standing comes from its file's ratified declaration, and the skill
  checks only that the mark is there. A register of capabilities narrows the set only where the parent names one.
- **The dispatch check is evidence, not a lock.** It finds a pending triage file for the member and attempt, and
  compares the effort passed with the level that file records. A parent that writes that file by hand gets past it.
- **Claude Code only.** Other harnesses wait on probes of whether they take a per-call effort and carry a brief's
  front matter to the record.
- **Jev is required** for the decisions, which are written for model `jev-1.13.0`. Without it, every decision
  records its failure and the parent chooses.
- **With no classification source, every request to Jev is held.** Until the ledger's `classification` setting names a
  record that gives the session a classification you let go, nothing is sent. Each decision that would ask Jev records
  its failure, and the parent chooses. A request carries the part's text to a third party, so you say what may go, and the skill never
  assumes it.

## Requirements

- Python 3.9 or later, with PyYAML to read front matter and a YAML roster (the suite was last run on Python 3.14.7 with
  PyYAML 6.0.3).
- The `subagent-ledger` skill, at a version that holds `skill/scripts/classification.py`. Its capture copies the
  pending triage file onto the dispatch record, and that script says whether a session's work may go to Jev. Without
  the script, every request is held.
- The `subagent-return` skill, whose output section instruction every brief carries.
- Jev, TypeSafe's decision engine, at model `jev-1.13.0`, and a key for it.
- git, for the brief's repository, the worktree check and each part file's commit.

## Install

1. Keep this folder beside `subagent-ledger` and `subagent-return` in one checkout of the repository. The scripts
   find theirs there.
2. Link `skill/` into your harness's skills folder, for Claude Code `~/.claude/skills/subagent-triage`. Link it
   rather than copy it. Where the other skills sit elsewhere, set `SUBAGENT_LEDGER_SCRIPTS` and
   `SUBAGENT_RETURN_SCRIPTS` to their `scripts` folders.
3. Set `JEV_API_KEY` in the environment the scripts run in.
4. Set `classification` in the ledger folder's `config.json` to the path of your classification record. In that record,
   mark each session whose work may go to Jev with a classification that may go: `public` by default, or one in your
   `classifications_sent` list, which replaces that default. A session is marked by its id, so each new session is held
   until you add its line. In Claude Code the id is in `CLAUDE_CODE_SESSION_ID`. The `subagent-ledger` skill's README,
   'Settings', gives the record's form, what to check before you list a classification, and the field that keeps the
   answer on record.
5. Set the return check's `validator` in the ledger folder's `config.json`, as the `subagent-return` skill's README
   says. The brief writer needs it to fill the brief's instruction.
6. For the dispatch check, add `checks.dispatch` to the ledger folder's `config.json`:

   ```json
   {"checks": {"dispatch": "python3 \"<skill>/scripts/dispatch_check.py\""}}
   ```

   `<skill>` is the full path to this folder's `skill/`. Then print the hook entries with the ledger's wrapper:

   ```bash
   python3 <ledger-skill>/scripts/wrapper.py --hook-entries --ledger <ledger folder>
   ```

   `<ledger-skill>` is the full path to `subagent-ledger/skill`. Place the entries in your settings yourself. They
   take the place of the capture's own entries, and they change how your harness runs. Try them first in a session
   whose settings no other session loads.

## Use

Invoke the skill before every Agent or Task call, and close the plan when a planned team's work is done.
`skill/SKILL.md` gives the steps in order.

## Settings

The scripts take most settings as options, so they read any project without knowing its layout.

**The input files** (`decide.py`). The roster, the reachable list, the forms map and the register are JSON or YAML
files. `skill/references/inputs.md` gives the shape of each, with an example, and the options that say where each
keeps its keys. Every persona on the roster needs a file whose front matter carries its declared goal and a ratified
mark.

**The stage** (`stage.py`, and `decide.py` with the same options). `skill/references/decisions.md`, 'The task's
stage', gives the rule and its options.

**The parent and the work** (`decide.py`). `--parent-persona` names who sends the part, recorded as `sender`.
`--work-call` names the call id of the work a review part calls to account, as `skill/references/decisions.md`, 'The
options `decide.py` takes', says.

**The parent's unaided effort** (`planner.py`, `decide.py`). For a delegation that divides, `planner.py` takes
`--effort <piece>=<level>` once for each piece, and stamps each level before the Triage Subagent is dispatched.
`decide.py` then reads a part's level by `--plan-request` and `--piece`. For a delegation sent as one part,
`decide.py` takes `--effort-unaided <level>` instead.

**A pipeline stage** (`decide.py`). `--fixed-figure` names the persona the pipeline `--fixed-by` names fixes for the
stage, recorded as fixed by that pipeline. `--exclude-harness` and `--exclude-model`, each repeatable, name a harness
or a model the stage must not run on.

**The brief's source** (`brief.py`). `--source <path>#<section>`, repeatable, quotes a section of the specification
or other file the part comes from as the brief's task. `--body` then holds only what the source lacks.

**The environment.**

| Variable | Holds |
|---|---|
| `JEV_API_KEY` | the key for Jev. `decide.py --key-from-zsh` fills it, where it is not set, from what zsh sets it to on starting |
| `SUBAGENT_TRIAGE_JEV_URL` | another endpoint for Jev, such as a stand-in for tests |
| `SUBAGENT_TRIAGE_RETRY_WAIT` | the seconds to wait before the first retry, multiplied by the try's number for each later one; 2 by default, the builder's choice with no measured basis (`skill/references/decisions.md` gives the retry rule) |
| `SUBAGENT_LEDGER_SCRIPTS` | the ledger skill's `scripts` folder, where it is not beside this one |
| `SUBAGENT_RETURN_SCRIPTS` | the return skill's `scripts` folder, where it is not beside this one |
| `SUBAGENT_LEDGER_DIR` | the ledger folder, where `--ledger` is not given |
| `SUBAGENT_LEDGER_SESSION` | the session the dispatch check reads, where the payload names none. The ledger's wrapper sets it |
| `SUBAGENT_LEDGER_CALL_ID` | the dispatch whose triage `decide.py`'s requests to Jev serve, recorded on each request |
| `CLAUDE_CODE_SESSION_ID` | the session id, where `--session` is not given to `witness.py`, `brief.py` or `plan.py`. `decide.py` reads it, or `CODEX_THREAD_ID`, to name your harness where `--parent-harness` is not given |

**The ledger's `config.json`.** The brief writer reads the ledger's `frontmatter` map for the keys it writes, its
`kind_names` map for how it spells each kind and the return check's `validator` and `markdown` for the brief's
instruction. The dispatch check runs as `checks.dispatch`, as 'Install' shows. These settings sit there too:

| Key | Holds | With none |
|---|---|---|
| `classification` | the path of the record that gives each session's classification, which decides whether its work may go to Jev. `decide.py` has it read before each request, in the folder `--ledger` names. The `subagent-ledger` skill's README, 'Settings', gives the record's form | every request is held |
| `classifications_sent` | the classifications whose work may go to Jev. The same README section gives the rule, and what to check before you add one | only `public` may go |
| `memory_index` | the path of each persona's memory index, read against the persona file's folder. `skill/references/brief-format.md`, 'The opening instruction', says how a brief names it | `index.md` |
| `brief_frontmatter` | front-matter fields every brief carries first, such as the `type` your validator requires: an object mapping each key, dotted for nesting, to a one-line string or a whole number. The brief writer refuses a key the capture reads | nothing extra |
| `commit_without_asking` | whether the parent commits a writer's changed write-set files before its dispatch without asking. The `subagent-return` skill owns this setting, and its README says what it covers | off |

## Changing the skill

### Decision definitions

Each definition in `skill/decisions/` holds these keys:

| Key | Holds |
|---|---|
| `id` | the definition's name, the same as its file's |
| `question` | the question in one sentence |
| `definition_version` | a whole number, raised by one whenever a question, criterion, line or outcome changes |
| `provisional` | `true` while any line or criterion has no measured basis |
| `basis` | where the lines and criteria come from, in a sentence |
| `engine` | the engine and model the definition is written for and asked of: Jev, `jev-1.13.0` |
| `decision_point_classification` | `exact`, `bounded_semantic`, `mixed` or `authority_bearing` |
| `exact_facts` | the facts established exactly before any semantic question is asked |
| `asked_for_kind` | for a decision asked of one kind only: that kind |
| `builders` | for the form decision: where the builder for each form is named, and what happens when none is |
| `composition` | each Noul and Choice with its instructions and criteria, and how their results combine |
| `outcomes` | each result the composition can reach, with the answer recorded, where the part goes and its lane |
| `override` | for a decision the parent can override: what the override records |
| `calibration` | what calibration measures, and the smallest held-out set it needs |

A definition in `skill/decisions/` changes only by a new version. Keep each version's results: a record names the
version it was decided under, so results from different versions are never pooled.

- **Lines** are set on a calibration half of a labelled set and tested on a held-out half. Nothing is tuned on the
  held-out half.
- **Each rate** is reported as a count of items with its exact binomial interval, beside the line it supports.
- **The best constant answer** is fixed on the calibration half, and every result is reported beside it.
- **A revision of `d4-effort.json`** is written from calibration misses only, and tested on a fresh held-out half.

A row whose line cannot be set keeps its fallback lane, and the result goes to the user.

The retry count and wait for a failed request to Jev (`skill/references/decisions.md`, 'How the script asks them')
are the builder's choice, with no measured basis.

### Brief wording

The brief writer reads some of a brief's wording from `skill/references/brief-format.md`: the opening instruction, the
sentence for no memory index and the below-the-line sentence. It reads each from the fenced block under the part of that
name, 'The opening instruction', 'No memory index' or 'Below the line', so the wording has one home. It finds each part
by its name, as a bold label or a heading. Keep each label and its fenced block together when you change them, and begin
no earlier label or heading with one of those names.

## Contents of this folder

- `README.md`: this file.
- `skill/SKILL.md`: the steps, from checking the ledger to closing the plan.
- `images/`: the graphics this README shows.
- `skill/decisions/`: the decision definitions, one JSON file each.
- `skill/references/decisions.md`: the decision definitions, the options `decide.py` takes, the task's stage,
  the kinds of act, the order the decisions are asked in, the lanes, the decision record and what an override
  refuses.
- `skill/references/brief-format.md`: the brief every member gets, the options `brief.py` takes and the dispatch
  check.
- `skill/references/plan-format.md`: the plan file, its proposal and what `close` reports.
- `skill/references/inputs.md`: the shape of the roster, the reachable list, the forms map and the register.
- `skill/scripts/`: the scripts. Each states what it does in its first docstring line and prints its exits with
  `--help`.
- `tests/`: the tests, listed in `tests/index.md`. Run them from this folder with
  `python3 -m unittest discover -s tests`.
- `index.md`: a list of this folder's files, written by hand.
