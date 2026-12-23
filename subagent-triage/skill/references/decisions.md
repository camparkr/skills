# Decision definitions

Load this file only:

- when a decision's answer surprises you, before you override a decision or when `override.py` refuses one;
- before you give `decide.py` an option you have not given before;
- when you choose a `--kind`; and
- the first time you read a task's stage in a project, or when the stage is not the one you expected.

Do not load it for a part whose answers you accept as they stand.

The skill asks each part of a delegation the questions below that apply to it. Each question is a decision
definition, kept as one JSON file in `skill/decisions/`:

| File | Question | Shape |
|---|---|---|
| `d1-act.json` | Which kinds of act does this part ask for? | a Noul for each kind; a provisional Choice until their lines are set |
| `d3-figure.json` | Which eligible persona takes this part, and is it adequate? | exact eligibility, then the forms map's builder or a Choice, then a Noul on adequacy; for a pipeline stage, the persona the pipeline fixes, with nothing asked |
| `d4-effort.json` | Which effort level does this part warrant? | a Choice over the levels the assigned harness offers the assigned model |
| `d5-form.json` | Does code or a model's inference decide the output of what this part builds? | a Choice over code, model, both and none, for a build part only |
| `d6-harness.json` | Which reachable harness fits this part best? | a Choice over the harnesses the reachable list names |
| `d7-model.json` | Which reachable model fits this part best? | a Choice over the models the reachable list gives the assigned harness |
| `d8-keep.json` | Does sending this part to the model brought in do the work better than the parent doing it itself? | a Noul on that one proposition, asked last |

A **Noul** asks whether one proposition is true and returns a probability of yes. A **Choice** picks one member of a
closed set and returns a probability for each. Neither is a measurement, and neither probability is relabelled a
score.

The definitions are written for Jev, TypeSafe's decision engine, at model `jev-1.13.0`. Noul and Choice are
Jev's question types, and each definition's instructions and criteria are written to be asked of it. Each file names
the engine and model in its `engine` key. Asking a definition of another model, or another engine, is a change to
the definition: it takes a new version, and its lines are calibrated again.

A line is the probability at or above which a Noul's answer counts as yes, or the form decision's answer stands. A
line set to `null` is not set yet. The adequacy, form and keep-or-send lines are 0.5, a starting value the skill's
specification set, with no measured basis; calibration replaces each. The keep-or-send definition is version 0 and
provisional: its calibration waits on a labelled set of parts.

## The options `decide.py` takes

`SKILL.md`, 'Ask each part's decisions', gives the options every call needs. Here are all of them, each default
shown:

```bash
python3 <skill>/scripts/decide.py --delegation <part file> --roster <roster file> \
  --ledger <ledger> --session <session id> --member <id> --attempt <n> \
  (--effort-unaided <level> | --plan-request <id> --piece <name>) \
  --task <task id> --build-root <folder> --ratified-root <folder> [--task-key task_id] [--status-key status] \
  --parent-persona <your own persona> [--work-call <call id>] \
  [--rows-key rows] [--name-key name] [--group-key group] [--file-key file] [--file-root <folder>] \
  [--goal-key declaration.goal] [--does-key declaration.does] [--ratified-key declaration-ratified] [--user <name>] \
  [--register <file>] [--register-rows-key rows] [--unit-key unit] [--custodian-key custodian] \
  [--register-keys <file>] [--unit-root <folder>] [--repository <folder>] \
  [--forms <file>] [--forms-key builders] [--reachable <file>] [--reachable-key harnesses] \
  [--parent-harness <name>] [--parent-model <name>] \
  [--fixed-figure <name> --fixed-by <pipeline>] [--exclude-harness <name> ...] [--exclude-model <name> ...] \
  [--pending-ledger <folder>] [--key-from-zsh]
```

What each does:

- `--effort-unaided` is one of `low`, `medium`, `high`, `xhigh` or `max`.
- `--plan-request` and `--piece` name the plan request and the piece the part comes from. The script copies that
  piece's level, with its stamp, from the file `planner.py` wrote. A part split from another keeps the piece of the
  part it was split from. Give these or `--effort-unaided`. Both, neither, or a piece the file does not hold is
  refused before anything is asked.
- The stage options are the ones you gave `stage.py` ('The task's stage').
- `--parent-persona` is the persona you yourself are. The Triage Subagent gives the one its brief names for you. It
  is recorded as `sender`, and no decision reads it. `keep.py` and `override.py` compare it with a part's custodians,
  and where you give none, you are no custodian.
- `--work-call` is for a part that reviews or judges other work: the call id of the dispatch whose work it reviews.
  A part read as `verdict-or-review` goes to no persona in the group of the persona that did that work. Without
  `--work-call`, or with a call the ledger holds no record of, it comes back to you with no persona.
- The roster options say where the roster keeps its rows and where each persona file keeps its fields. `--user`
  names a row that is the user, never a candidate; repeat it for more. `references/inputs.md`, 'The roster', gives
  the roster's shape and each key.
- `--register` names a register of capabilities and their custodians. A writer that works on a unit the register
  lists goes only to that unit's custodians. `--register-keys` names the settings file that says which local folders
  each repository name stands for, `--unit-root` the folder the register's units are read from and `--repository` the
  repository the write set lies in. `references/inputs.md`, 'The register', says what binds a part.
- `--forms` names the forms map: the persona that builds each form, `code` and `model`.
- `--parent-harness` and `--parent-model` are your own harness and model, and the kept way's facts for the keep-or-send
  decision. The harness defaults to the one the session's own variables name. Where a fact is not given or found, it
  reads `unrecorded (<why>)` and the decision is still asked.
- `--reachable` names the reachable list: the harnesses you can reach, each with its models and the effort levels
  each model is offered. Where it lists one harness or model, that one is assigned without asking. Where it lists
  none, your own, `--parent-harness` and `--parent-model`, are passed. `references/inputs.md` gives the shape of the
  register, the forms map and the reachable list, with the key options for each.
- `--fixed-figure` and `--fixed-by`, given together, are for a pipeline stage: the persona the pipeline fixes for the
  stage, and the pipeline. 'How the script asks them' says what the script does with them. The pending file carries
  no kind, so give `brief.py` the kind of act the stage asks for. Custody is read for a stage as for any part, and a
  stage whose pipeline figure is not a custodian of every unit it works on goes back to you as a finding.
- `--exclude-harness` and `--exclude-model`, each repeatable, are a stage's independence condition: a harness or a
  model it must not run on, such as the model that did the work a review stage reviews. Neither is offered or
  passed. Where your own would be passed and the condition excludes it, `harness.pass` or `model.pass` reads
  `unrecorded (...)`: pass one the reachable list leaves, and record it as an override. A condition that leaves
  nothing to assign is refused before anything is asked.
- `--pending-ledger` names the folder whose `.pending/` folder the script writes the pending triage file to, and reads
  the unaided effort file from. It defaults to `--ledger`, which still takes the records of the requests to Jev and
  the work `--work-call` names.
- `--key-from-zsh` fills `JEV_API_KEY`, where it is not set, from what zsh sets it to on starting.

## The task's stage

`stage.py` reads the stage, and `decide.py` reads it again with the same options. The stage is:

- `build specification`, where a file named `*-build-spec.md` under a build folder carries the task's id;
- otherwise `ratified specification`, where a file named `*-surviving-spec.md` or `*-architectural-spec*.md` under a
  ratified folder carries the task's id and the status `ratified`; and
- otherwise `unrecorded (no specification found for <task-id>)`, or `unrecorded (...)` with the reason where no task
  id or no folder was given.

No other file counts, whatever it carries. An amendment, a file whose name matches `*-amendment*`, never counts,
even where another pattern matches it. Each `--build-root` and `--ratified-root` names one folder, or a glob pattern
naming several, such as `<project>/*/docs`. Repeat either for more. The script reads each folder to any depth.

`--task-key` and `--status-key` name the front-matter keys that hold a file's task id and its status, each default
shown above. Where your files keep them under other names, such as under a prefix, give both, or those files do not
count.

## The kinds of act

The act decision reads a part as one of these kinds, each a Noul. The list is the ledger skill's, in its
`kinds.json`, and `d1-act.json` takes the kinds from it. The brief writer refuses any other kind. Each gloss is drawn
from the kind's test in that file:

- `verdict-or-review`: rules whether work may go ahead, or reviews instructions an agent loads, against a standard
  that existed before the work.
- `deliberation`: settles or challenges how work still to be done should be shaped, without ruling whether it may go
  ahead.
- `build`: changes what a program or an agent's instructions do, following a design already settled.
- `inquiry`: returns an account or a catalogue entry with its sources, ruling on nothing.
- `archiving`: puts a stored record out of use, brings it back or deletes it, where it stays stored.
- `transfer`: moves something from one place or system to another, so that it arrives unchanged.
- `conversion`: changes the conditions a program runs in, or the form of its input, not what the program does.
- `user-decision`: needs someone with authority over the work to set its objective, accept a risk no standing rule
  covers, or approve or refuse its result.
- `setting-right`: sets right the wording of a governing text (a project's rules, policies or standing definitions,
  not a skill's, a prompt's or any other capability's instructions) from matter already decided, adding no ruling of
  its own and returning no verdict or review.

## How the script asks them

`scripts/decide.py` asks them for one part, in this order. Custody is read before the first, from the register where
one is given, by exact rule ('The register' in `inputs.md`), and no decision reads it as a fact about who sent the
part:

- **The act decision** asks each of its Nouls and records each probability. While their lines are unset it applies none,
  and the provisional Choice over the kinds, `none` and `two-or-more` gives the answer. A part read as `none` goes back
  to the parent as a finding. A part read as `two-or-more` goes back to be split into one part per kind, each triaged on
  its own. Neither gets a persona or a pending file.
- **The form decision** is asked only of a part read as `build`: which decides the output of what it builds, code,
  a model's inference, both or neither. `code` or `model` names the builder through the forms map the
  settings give. `both` sends the part back to be split, one part for each form. `none` means the part builds no
  capability, and the persona Choice decides. An answer below the line goes to the builder the map names for
  `model`. Its record's `answer` is the form read with ', below the line' after it, such as `code, below the line`,
  and its `uncertainty_basis` holds the probability, the line and the line's version.
- **The persona decision** is asked only where the act decision read one kind and nothing split the part. Eligibility is
  settled first, exactly: a persona is eligible where it is a row of the roster, its file exists, that file's front
  matter carries a ratified declaration with a goal and it is not the user. A `verdict-or-review` part also loses every
  persona in the group of the persona that did the work it calls to account. That persona is read from the work's own
  dispatch record, the one whose call id `--work-call` names. Where no call is named, or no record names a persona, no
  persona is chosen and the part goes back as a finding. Where the form decision named a builder, that builder is the
  answer if it is eligible, and nothing is asked; a map with no eligible builder sends the part back as a finding. With
  no persona eligible the answer is `none adequate`, with the rule that emptied the set, and nothing is asked. Otherwise
  one Choice ranks the eligible personas by each one's declared goal and what it declares it does, with the part, its
  kind and the task's stage as state. The adequacy Noul is asked of the persona it ranks first. No decision reads who
  sent the part.
- **A pipeline stage** is asked no act, form or persona decision. Its persona is the one the pipeline fixes, named by
  `--fixed-figure` with the pipeline `--fixed-by` names, and it must be a row of the roster, or the script refuses. The
  persona decision's record answers with that persona, its adequacy `not asked (the pipeline <pipeline> fixes the
  figure)`, in the `delivered` lane under the pipeline's authority. The pending file records who chose it as `fixed by
  the pipeline <pipeline>`, and carries no kind. The persona was neither chosen nor overridden, and an override of it is
  refused.
- **The harness decision** and then **the model decision** are asked whatever the others read. The harness comes
  from the reachable list the settings give, and the model from the models that list gives the assigned harness,
  less any a stage's independence condition excludes ('The options `decide.py` takes'). With one listed, it is
  assigned without asking. With none listed, or a request that fails or answers off the list, the parent's own is
  passed and the record says why.
- **The effort decision** is asked after those, whatever the others read, over the levels the assigned harness offers
  the assigned model. Its state is the kind, the persona, the task's stage, the harness and model assigned and size
  measures of the part. Where the model is offered no level the decision defines, or the request fails, the parent's
  unaided level is passed.
- **The keep-or-send decision** is asked last, after the effort. Its question: does sending the part to the model
  brought in do the work better than the parent doing it itself? It is one Noul on the probability of `send`. At or
  above its line (0.5, definition version 0, provisional) the answer is `send`; below it, `keep`. Its facts are exact.
  For the sent way: the part's kind, the task's stage, the persona, harness, model and effort assigned, the part's
  length in words, the files it names outside its write set and their size in bytes, the number of paths in its write
  set, and the sizes in bytes of the persona's file and its memory index, which the model brought in must read before
  it starts. For the kept way: the parent's own harness and model, and what the part would add to the parent's
  context, which is its words and its inputs' bytes. It never reads the sender, the persona's group or the parent's
  harness and model as the sender's. Where the request fails, the answer reads `unrecorded (<reason>)` and the part is
  sent, as it would be without the decision. The decision's lane is `delivered` under the parent's delegated
  authority, which an override withdraws.

  It is not asked of a part read as `none`, `two-or-more` or `user-decision`, of one whose form reads `both`, of a
  part with no persona, or of a part custody sent back: each already goes back to you, and no keep-or-send record is
  written. A part custody binds is asked like any other, but the answer alone does not settle it. You may keep it, or
  override the answer, only where your own persona is among its custodians: otherwise `keep.py` refuses the keep,
  `override.py` refuses any override of the answer, and the part goes to a custodian. Whether you are one is read at
  the keep or the override, never by the decision. A stage is not asked: its record reads `not asked (the pipeline <pipeline> fixes the figure)`, and it is sent, unless the figure
  the pipeline fixes is your own persona, custody allows the keep and no independence condition excludes your own
  harness or model, when you may keep it. `keep.py` records a keep ('Override a decision' in `SKILL.md`).

A request that fails with HTTP 429, 500, 502, 503 or 504 is tried again, up to three more times. Before each, the
script waits 2 seconds times the number of tries so far: 2, 4 and then 6 seconds. `SUBAGENT_TRIAGE_RETRY_WAIT` sets
the 2. Any other failure, another HTTP status among them, is not tried again. Each try is a request of its own.

Before each request, a retry included, and before it looks for the key, the script asks the ledger skill's
`classification.py` for the classification of the session `--session` names. The request goes only where the ledger
folder lets that classification go. In any other case it is held: nothing is sent, and it is not tried again. A held
request ends as a failed one does. The decision takes its outcome for a failed request, the pending file records the
reason, which begins `held:`, and the script exits 3. The ledger skill's README, 'Settings', gives the rule, the
`classification` and `classifications_sent` settings that set it, and the record's form.

## Lanes

Each outcome names one lane:

- `delivered`: the answer goes on without review, under the authority the outcome's `delegated_authority` names;
- `reasoned`: the parent weighs the answer and decides; and
- `user_ratification`: the parent raises the answer with the user, who decides.

An unchecked answer enters `delivered` only under delegated authority. A failed or timed-out request never reaches
`delivered`, and never stops a dispatch.

## The decision record

Each answer is written as a decision record into the member's pending triage file, and from there onto its dispatch
record. A record carries only these fields:

| Field | Holds |
|---|---|
| `question` | the definition's `id` |
| `definition_version` | the version applied |
| `subject` | the part asked about: its member, its attempt and the file its text came from, at the file's last commit, or at its SHA-256 where git holds none |
| `answer` | one answer from the definition's outcomes, or `none` or `unrecorded` with the reason |
| `uncertainty_basis` | the probabilities returned, the line applied and its version |
| `decision_point_classification` | as the definition states it |
| `exact_evidence` | for a `mixed` definition: the exact facts supplied to the semantic question |
| `lane` | the outcome's lane |
| `delegated_authority` | where `lane` is `delivered`: who delegated it; otherwise absent |
| `evidence_state` | whether the answer has been checked against anything other than itself |
| `decided_by` | the engine and model the definition is written for, such as Jev at `jev-1.13.0`, and beside them the model Jev says served the decision's requests, or that no request was answered |
| `final_disposition` | `pending`, as the script writes it |
| `classification` | the session's classification as read for the request, or `none` where none could be read |
| `endpoint_binding` | the URL the request went to, or would have gone to |
| `binding_verification` | `permitted` where the classification let the request go, or `held` where it was stopped |

A record carries the last three only where its decision asked Jev something, whether or not the request was held. They
are those of the decision's first held request, or of its last request where none was held. A request that was let go
and then failed stays `permitted`. A decision settled without asking, such as a harness assigned because it is the only
one listed, carries none of the three.

The record's shape also has `disposed_by`, for who disposed of an answer and when, and `override`, for the override that
replaced it. The script writes neither, and leaves `final_disposition` at `pending`. An override is kept beside the
records instead, in the pending triage file's `overrides` list, each entry holding the values the definition's
`override` lists, its `decision` and the time. A persona override also restamps the file's persona and who chose it, and
a harness override restamps the harness to pass. The records stay as the engine answered.

Beside the records, the pending triage file holds, each stamped from the clock as it is written: the parent's unaided
effort, first of all; the kind read; the persona chosen, the facts the choice rested on and who chose it; the
below-the-line mark, where it applies; the harness to pass (`harness_assigned`); who sent the part (`sender`), or
`unrecorded (<reason>)`, which no decision reads; whether custody binds the part (`custody_binds`) and the personas
that are its custodians (`custodians`), where a register was read; the outcome, `kept` or `sent` (`kept_or_sent`), and
who chose it (`kept_or_sent_by`); the plan request the part was asked under (`plan_request`) and the task (`task`),
where given; any failure, with its reason; and any overrides. A part you keep also carries the kept mark, which
`keep.py` writes last. No pending file is
written for a part read as `none` or sent back to be split. The ledger skill's `pending.schema.json` defines the file.

Each request a definition makes is itself a call, with its own dispatch and return records through the ledger's
writer. Both carry the same three keys for that request, in `harness_payload`, where the ledger's `fields` setting
turns that field on. A held request has both records too, its return with the outcome `refused`. The exception is a
`config.json` the ledger cannot read: the request is held, but the ledger refuses the records and writes a line to its
`capture-errors.jsonl`. The part's text goes to the engine only, and no record holds it.

## What an override refuses

`override.py` refuses, with exit 1 and the pending file unchanged, an empty reason for any decision, and:

- for the persona (`d3-figure`): an empty parent persona, a persona the roster does not list, a persona custody left
  out, the decision's own persona and a decision that chose no persona. A pipeline stage's persona was not chosen, so
  it is refused too;
- for the effort (`d4-effort`): a level the assigned harness does not offer the assigned model. After a model
  override, the level is checked against the model passed;
- for the harness or the model (`d6-harness`, `d7-model`): a value the reachable list does not name, one the
  independence condition excludes and the decision's own;
- for the keep-or-send answer (`d8-keep`): a file with no keep-or-send record, a part it was not asked of, the
  answer's own outcome (`kept` for `keep`; `sent` for `send` or a failed request), a part already kept and, for a part
  custody binds, an override either way where your own persona, the file's `sender`, is not among the custodians of
  every unit the part works on, or where you gave no persona. The refusal names the units and their custodians, and
  the part goes to a custodian. Where you are a custodian, the override is not refused for custody; and
- for a dispatch with no persona (`no-persona`): a part custody binds, whether or not you are a custodian, since it
  goes to a custodian. The refusal names the units and their custodians. Where no triage ran, or the file holds no
  custody record, custody is read from the brief you name.

`keep.py` refuses a keep where the answer does not give it, where custody forbids it or where the part is to be sent
with no persona ('Keep a part' in `SKILL.md`).
