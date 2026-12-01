# The input files

Load this file only the first time you pass `decide.py` a roster, a reachable list, a forms map or a register, or
when `decide.py` refuses or cannot read one. Do not load it for a file `decide.py` has read before without complaint.

Each file is JSON or YAML; YAML needs PyYAML. Each option that names a key takes a dotted name for a nested key, so
`team.rows` is `rows` nested under `team`. Where a list is called for, the file may also be the list itself, with no
key around it.

## The roster

`--roster`. A list of rows, each naming a persona, its group and its file:

```yaml
rows:
- name: builder
  group: workshop
  file: personas/builder.md
- name: reviewer
  group: review
  file: personas/reviewer.md
```

A persona's file carries its declared goal, what it declares it does and a ratified mark in its front matter:

```yaml
declaration:
  goal: Builds what a settled design specifies, with tests.
  does: Writes scripts and their tests from a build specification.
declaration-ratified:
  by: the owner
  at: '2026-01-01T00:00:00Z'
```

Where your roster or files use other names, say where they are:

| Option | Default | Names |
|---|---|---|
| `--rows-key` | `rows` | where the rows sit in the roster |
| `--name-key` | `name` | each row's persona name |
| `--group-key` | `group` | each row's group |
| `--file-key` | `file` | each row's file, relative to `--file-root` |
| `--file-root` | the roster's folder | where the rows' files are read from |
| `--goal-key` | `declaration.goal` | the declared goal, in the persona file's front matter |
| `--does-key` | `declaration.does` | what the persona declares it does, in the persona file's front matter |
| `--ratified-key` | `declaration-ratified` | the ratified mark, in the persona file's front matter |
| `--user` | none | a row that is the user, never a candidate. Repeat for more |

A persona is eligible where its row has a name, its file exists, that file's front matter holds a value at the
ratified key and a goal, and it is not a `--user` row. What it declares it does is read where it is given, and is not
required. A row with no name is passed over. Each persona left out is listed under `persona.excluded` with the rule
that left it out.

The group matters to a part that reviews other work: every persona in the group of the persona that did the work is
left out. A row with no group records none, so a review of that persona's work comes back to you with no persona.

A roster with nothing at `--rows-key` has no rows, so no persona is eligible and every part comes back `none
adequate`. A value there that is not a list stops the script with exit 2.

## The reachable list

`--reachable`. A list at `--reachable-key` (`harnesses`) of the harnesses you can reach. Each has a `name` and a
`description`, and its `models`, each with a `name`, a `description` and the effort `levels` it is offered on that
harness. These keys are fixed:

```yaml
harnesses:
- name: claude-code
  description: Runs subagents through the Agent tool.
  models:
  - name: <fast model>
    description: Short reads and small edits.
    levels: [low, medium, high]
  - name: <deep model>
    description: Long reasoning and design.
    levels: [low, medium, high, xhigh, max]
```

The harness and model decisions read each `description` as the criterion they choose by, so say what each is suited
to. A model with no `levels` is offered every level, `low` to `max`. Name your own harness as `decide.py` names it,
such as `claude-code` in Claude Code, so an override to it at 'Dispatch' is not refused.

A list that cannot be read, that holds no list at `--reachable-key` or that gives a harness or model with no name
stops the script with exit 2, as do `levels` that are not a list of names. With no `--reachable`, your own harness
and model, `--parent-harness` and `--parent-model`, are passed.

## The forms map

`--forms`. An object at `--forms-key` (`builders`) naming the persona that builds each form, `code` and `model`:

```yaml
builders:
  code: builder
  model: designer
```

Each persona it names must be eligible on the roster. A build part whose form is read as `code` or `model` goes back
to you as a finding, with no persona, where no forms map is given, it cannot be read, it names no builder for that
form or the builder it names is not eligible.

## The register

`--register`. A list at `--register-rows-key` (`rows`) of capabilities and their custodians, each row with a unit at
`--unit-key` (`unit`) and a custodian at `--custodian-key` (`custodian`):

```yaml
rows:
- unit: report-tables
  custodian: builder
- unit: report-tables
  custodian: reviewer
```

A unit with more than one row has more than one custodian. A part whose text names a unit, standing whole, goes only
to that unit's custodians. A unit is not named where a path character joins it, so an absolute path ending in the
unit, or the unit with a suffix, is not it. A part naming several units needs a persona recorded against each.

A register that cannot be read, or holds no list at `--register-rows-key`, stops the script with exit 2. A row
without a unit or a custodian is passed over.
