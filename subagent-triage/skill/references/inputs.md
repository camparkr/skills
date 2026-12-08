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
- unit: skills/report-tables/SKILL.md
  custodian: builder
- unit: skills/report-tables/SKILL.md
  custodian: reviewer
```

A unit with more than one row has more than one custodian. Custody reads each unit as a path from `--unit-root` (the
current folder, where it is not given), by exact rule and never by a decision.

**What binds a part.** Custody reaches a writer, a part whose delegation carries a `## Write set`, and never a
read-only part. A writer works on a unit, and goes only to its custodians, where either holds:

- one of its write-set paths lies within the unit's reach, or holds that reach or any part of it. A write set that
  names a folder holds the reach of each unit in it. The paths are read against `--repository`, the repository the
  write set lies in, by default the git working tree the current folder lies in; or
- its text names the unit, standing whole. A unit is not named where a path character joins it, so an absolute path
  ending in the unit, or the unit with a suffix, is not it. This also covers a unit that is not a path.

A unit's **reach** is: for a `SKILL.md`, the folder that holds it, subfolders included; for a folder, that folder; for
a Python script, its own file and each module in its own folder that it imports, directly or through another such
module, read from its import lines; for any other file, that file alone. So a write to a script's helper module binds
the custodians of each script that imports it, and a write to a file beside a unit that nothing imports binds no one.

Every unit and write-set path is compared by its canonical path, with links resolved. A part naming several units
needs a persona recorded against each: its candidates are the personas recorded against every unit it works on. Where
none is eligible, the part goes back to you as a finding naming the units and their custodians.

**The repository names.** Where a register names one repository by more than one name, such as a public name and the
folder it is developed in, the settings file `--register-keys` names says which local folders each name stands for.
It holds an object at `repositories`, mapping each name the register uses to a list of folders, each read against
`--unit-root`:

```json
{"repositories": {"<name>": ["<folder>", "<other folder>"]}}
```

A folder may stand for more than one name, and a path is compared under each. So a unit written as `<name>/skill/SKILL.md`
and a write under `<folder>/skill/` name the same capability. With no such file, or no `repositories` object, each
path is compared as it stands. A settings file that cannot be read, or a `repositories` value that is not names mapped
to lists of folders, stops the script with exit 2.

**A unit in no repository.** A unit whose every path lies in no git repository cannot be changed by a writer sent to
it, since a worktree holds only a repository's files. A writer working on it goes back to you as a finding, and no member is sent. You may keep
it where you are a custodian, unless the builder rule below sent it back too.

**The builder, and a stage's figure.** Where the part builds a capability, custody must include the persona the forms
map names for its form. Where it does not, the part goes back to you as a finding naming the builder, the units and
their custodians, and saying the register must name the builder as a custodian of those units for the part to go
ahead. No other custodian takes its place, and you do not keep the part. A stage goes through custody the same way,
with the persona its pipeline fixes in the builder's place.

**Where you are a custodian.** A part whose custodians include your own persona, `--parent-persona`, is open: the
keep-or-send answer stands, you may override it, and a part you send still goes to a custodian. Custody is read for
this at the keep and at an override, never by a decision.

With no `--register`, no part is bound, and each record says no register was read. A register that cannot be read, or
holds no list at `--register-rows-key`, stops the script with exit 2. A row without a unit or a custodian is passed
over.
