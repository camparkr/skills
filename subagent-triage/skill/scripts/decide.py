#!/usr/bin/env python3
"""Ask Jev the decisions for one part of a delegation, and write the part's pending triage file.
The decisions are the act, form, persona, harness, model, effort and keep or send, each set out below.

    python3 decide.py --delegation <file> --roster <file> --ledger <folder> --session <id> --member <id>
                      (--effort-unaided <level> | --plan-request <id> --piece <name>)
                      [--attempt 1] [--pending-ledger <folder>] [--key-from-zsh]
                      [--rows-key rows] [--name-key name] [--group-key group] [--file-key file]
                      [--goal-key declaration.goal] [--does-key declaration.does] [--ratified-key declaration-ratified]
                      [--file-root <folder>] [--user <name> ...]
                      [--task <id>] [--build-root <folder> ...] [--ratified-root <folder> ...]
                      [--task-key task_id] [--status-key status]
                      [--register <file>] [--register-rows-key rows] [--unit-key unit] [--custodian-key custodian]
                      [--register-keys <file>] [--unit-root <folder>] [--repository <folder>]
                      [--work-call <call id>] [--forms <file>] [--forms-key builders]
                      [--reachable <file>] [--reachable-key harnesses] [--parent-harness <name>] [--parent-model <name>]
                      [--parent-persona <name>]
                      [--fixed-figure <name> --fixed-by <pipeline>] [--exclude-harness <name> ...]
                      [--exclude-model <name> ...]

The act decision (decisions/d1-act.json). Each of the nine kinds in the ledger skill's kinds.json is asked as a
Noul, one request each, with the definition's instructions and the kind's test as its criterion. Their lines are
unset, so each probability is printed and no line is applied. The provisional Choice over the nine kinds, `none` and
`two-or-more`, each criterion the kind's test, gives the answer. A part read as `none` goes back to the parent as a
finding; one read as `two-or-more` goes back to be split into one part per kind, each triaged on its own. Neither
gets a persona or a pending file.

The form decision (decisions/d5-form.json), asked only of a part read as `build`: one Choice, whether code or a
model's inference decides the output of what the part builds, or both, or none (it builds no capability). `code` or
`model` names the builder through the forms map --forms names: a JSON or YAML file whose object at --forms-key maps
`code` and `model` to a persona each. `both` sends the part back to be split. `none` leaves the persona to the
persona Choice. An answer below the definition's line goes to the builder the map names for `model`, and its record
marks it below the line with its probability, the line and the line's version.

The persona decision (decisions/d3-figure.json), asked only when the act decision read one kind and nothing split
the part. Eligibility is exact: a persona is a row of the roster whose file exists and whose frontmatter carries a
non-empty value at the ratified key and a goal, and whose name is not one given by --user. The roster is a YAML or
JSON file; the --*-key options name where its rows and their fields are, so the script reads any roster without
knowing its workspace. Where the form named a builder, the decision's answer is that builder, if it is eligible, and
Jev is not asked; a map with no builder for the form, or a builder not eligible, sends the part back as a finding.
With no eligible persona, the answer is `none adequate` with the rule that emptied the set, and Jev is not asked.
Otherwise one Choice over the eligible personas, each criterion `<persona>: <goal>`, followed by what it declares it
does (--does-key) where it declares it, with the part, its kind and the task's stage as state; then the adequacy Noul
on the persona it ranks first, against the definition's line. No decision reads who sent the part, or any group a
kind is paired with.

A stage of a ratified pipeline. --fixed-figure names the figure the pipeline --fixed-by names fixes for the stage;
the two are given together or not at all. Neither the act, the form nor the persona decision is asked: the stage
carries no kind, and its figure is neither chosen nor overridden. The figure must be a row of the roster, or the
script refuses. Its d3-figure record answers with the figure, its adequacy `not asked (the pipeline <pipeline> fixes
the figure)`, as the forms map's builder's reads `not asked (the forms map named the builder)`; the pending file
records the figure as `triage_persona` and `chosen_by` as `fixed by the pipeline <pipeline>`, and carries no `kind`.
The harness, model and effort decisions are asked as for any part. Custody is read for a stage as for any part (the
custodian rule below), and its record carries what it read. Where the stage works on a unit the register records and
the pipeline's figure is not a custodian of every unit it works on, or works on a unit in no git repository, the stage
goes back to the parent as a finding: the record answers `none adequate (<finding>)`, naming the pipeline, its figure,
the units and their custodians and saying the register must name the figure; no other figure is chosen, and no
`triage_persona` is written.

The independence condition. --exclude-harness and --exclude-model, each repeatable, name a harness or model the part
must not run on, as a pipeline's review stage must not run on the model that did the work. Neither is offered, and
neither is passed: a harness is left off the list, and so is a model; a harness all of whose models are excluded is
left off too. Where the parent's own would be passed and the condition excludes it, nothing is passed: the value
reads `unrecorded (<reason>)` and the parent passes one the list leaves, by override.py. Where the condition leaves
no harness or model the script can assign, it refuses before anything is asked.

The custodian rule. Where --register names a register (a YAML or JSON file whose list at --register-rows-key holds
rows, each with a unit at --unit-key and a custodian at --custodian-key), a part that works on a unit the register
lists reaches only that unit's custodians: every other persona is excluded with the rule as its reason, and is listed
as left out. A part works on a unit where it would change it, so custody reaches only a writer, a part whose
delegation carries a `## Write set`; a read-only part is never bound. A writer works on a unit where one of its
write-set paths, read against --repository (by default the git working tree the current folder lies in), lies within
the unit's reach or holds that reach or any part of it (a write set that names a folder holds each unit in it), or
where its text names the unit, standing whole, with no path character joining it on either side.
A unit is read against --unit-root (by default the current folder). Its reach: a `SKILL.md`, the folder that holds it;
a folder, itself; a Python script, its own file and each module in its own folder it imports, directly or through
another such module, read from its import lines; any other file, itself alone; a unit that is no path, nothing. Every
unit and write-set path is compared by its canonical path, links resolved, and under each name the repository-names
setting gives the folder it lies in: the object at `repositories` in the settings file --register-keys names, mapping
each name the register uses for a repository to the local folders it stands for, read against --unit-root, so a unit
that begins with a name is also read in each of its folders. The candidates are the personas recorded against every
unit the part works on. Where none is eligible, the part goes back as a finding naming the units and their
custodians. A unit whose every path lies in no git repository cannot be changed by a writer sent to it, so a writer
working on it goes back as a finding. A build part whose form's builder (the forms map's) is not among its custodians
goes back as a finding naming the builder, the units and their custodians, and saying the register must name the
builder as a custodian for the part to go ahead; no other custodian is chosen in its place. The d3-figure record's
`custody` holds what the rule read: the units, how each was reached, their custodians, whether the part is bound, the
candidates, who was left out, the units in no repository and, where the builder's or a stage's figure rule sent the
part back, that rule at `sends_back`; with no register given, no part is bound and it says no
register was read. A register or settings file that cannot be read stops the script with exit 2.

The review rule. A part read as `verdict-or-review` calls work to account. The persona that did that work is read
from the work's own dispatch record: the record in the ledger folder whose call id --work-call names, at its
`persona-name`. Every persona in that persona's roster group is excluded, with the rule as its reason. Where no
--work-call is given, no record has the id, or the record or the roster gives no persona or group, no persona is
chosen and the part goes back to the parent as a finding. The sender is never read for this rule.

The sender, --parent-persona, is recorded in the pending file as `sender`, who sent the part, or `unrecorded
(<reason>)`. No decision reads it.

The task's stage is read by stage.py, from the task --task names and the folders --build-root and --ratified-root
name, before any decision is asked. It is a fact of the persona decision (its state, its exact evidence and the pending
file's persona facts) and of the effort decision.

The harness decision (decisions/d6-harness.json) and the model decision (decisions/d7-model.json), asked after the
persona decision and before the effort decision, whatever the others read. The reachable list --reachable names is a
JSON or YAML file whose list at --reachable-key holds each harness, with its `name`, a `description` and its `models`,
each with a `name`, a `description` and the effort `levels` it is offered on that harness. The harness is chosen from
the list, then the model from the models it gives that harness: with one listed, it is assigned without asking; with
several, one Choice, each criterion `<name>: <description>`. Where the list names none, the parent's own is assigned:
--parent-harness (by default the harness the session's own variables name) and --parent-model. Where a request
fails or answers off the list, the parent's own is passed and the record says why. An answer off the list is never
assigned. A reachable list that cannot be read, or a harness or model with no name, stops the script with exit 2.

The effort decision (decisions/d4-effort.json), asked whatever the others read, before keep or send. The parent's
unaided level is stamped from the clock before Jev is asked anything. For a delegation sent as one part, it is
--effort-unaided, stamped as the script starts. For a part of a planned delegation, it is the level planner.py stamped
for the piece the part comes from, read with that stamp from the unaided effort file of the plan request --plan-request
names, the piece --piece names: <pending-ledger>/.pending/<session>/unaided-<plan request>.effort. Give one or the
other: both, neither, a file not found or a piece it does not hold is refused before anything is asked. One Choice over
the levels the assigned harness offers the assigned model (every level, low to max, where the list gives none), with the
part and these exact facts as state: the kind (or `none`), the persona (or `none`), the stage as stage.py read it, the
delegation's length in words, how many of the absolute paths it names outside its write set are files and their total
size in bytes, the number of paths in its `## Write set` (or `none`), and the harness and model assigned. Where the
request fails, or no level is offered, the level reads `unrecorded (<reason>)` and the output says to pass the unaided
level.

Each decision record's `decided_by` names the definition's engine and model and, beside them, the model Jev says served
the decision's requests, or that no request was answered. Each Jev request is recorded as its own dispatch and return
through the ledger skill's ledger.py, in the ledger folder --ledger names, under --session. The part's text goes to Jev
only; no record holds it, nor any text of a failed request's reply, which can quote it: only why it failed. A retry on
HTTP 429 or 5xx is a request of its own with its own pair.

The classification. A request goes to Jev only for a session whose classification the --ledger folder lets go. Before
each request, a retry included, and before it looks for the key, the script asks the ledger skill's classification.py
about --session. It reads the `classification` and `classifications_sent` settings there. In any other case, such
as where no source is configured or that script cannot be used, the request is held: nothing is sent, its return reads
`refused`, and it ends as a failed request does, with a reason that begins `held:`. Every request's dispatch and return
carry, in `harness_payload`, the `classification` read (`none` where none was), the `endpoint_binding` (the URL it went
to or would have gone to) and the `binding_verification` (`permitted` or `held`). The record of a decision that asked
Jev carries the same three: its first held request's, else its last's.

The pending triage file is <pending-ledger>/.pending/<session>/triage-<member>-<attempt>.json, in the ledger's
pending.schema.json shape, each value stamped from the clock when it is decided: among them `harness_assigned`, the
harness to pass, and `sender`. --pending-ledger defaults to --ledger. Where the act decision reads the part as none,
or a decision splits it, no pending file is written, since the part is not dispatched: the output's `pending_file`
is null and `no_pending_file` says why. A part whose act request failed still has its file, holding the failure.

Output: one JSON object on standard output, whose `harness.pass`, `model.pass` and `effort.pass` are the values to
pass. Exit codes: 0 answered; 1 refused on its input; 2 cannot run (the ledger scripts, kinds.json or a decision file
not found, or the roster, register or reachable list unreadable); 3 a decision's request to Jev failed or was held
(the output and the pending file record why). An independence condition that leaves nothing to assign, a fixed figure
not on the roster, or the unaided level given both ways, neither way or not found, is refused with exit 1. --help prints this text and exits 0; an argument it cannot read exits 1.

The keep-or-send decision (decisions/d8-keep.json), asked last, after the effort, of each part the triage gives a
persona: does sending the part to the model brought in do the work better than the parent doing it itself? One Noul,
its probability of `send` against the definition's line: at or above it the answer is `send`, below it `keep`. Its
facts, the record's exact evidence and the request's state with the part: for the sent way, the kind, the stage, the
persona, harness, model and effort assigned, the delegation's words, the files it names outside its write set and
their bytes, the write set's paths, the persona file's bytes and its memory index's bytes (the index found as brief.py
finds it: the path config.json's memory_index in the ledger folder names, read against the persona file's folder, else
`index.md` there; `unrecorded (<why>)` where none stands); for the kept way, the parent's own harness and model, each
`unrecorded (<why>)` where not given, the part's words and its inputs' bytes being what it adds to the parent's context.
It never reads the sender. Where the request fails, the answer reads `unrecorded (<reason>)` and the part is sent. It
is not asked of a part read as none, split or the user's to decide, of a part with no persona, or of a part custody
sends back: no keep-or-send record is written for it, and the output's `keep` says why. A stage is not asked: its
record reads `not asked (the pipeline <pipeline> fixes the figure)`, and the stage is sent. For a part of a planned
delegation answered `keep`, the output says to leave it out of the plan's members and name it among the parts left to
the parent. keep.py records a keep; override.py an override of the answer.

The pending file also records, each stamped: `custody_binds`, whether the part works on a unit the register records;
`custodians`, the personas recorded against every such unit, where a register was read; `kept_or_sent` as `sent`,
with `kept_or_sent_by` (the planning skill, or for a stage the pipeline), where the answer is `send` or the request
failed, or for a stage; `plan_request`, where --plan-request is given; and `task`, where --task is given.

The overrides of a decision, and a dispatch sent with no persona, are recorded by override.py.

The key is JEV_API_KEY; --key-from-zsh fills it, when it is not set, from what zsh sets it to on starting. The
endpoint is SUBAGENT_TRIAGE_JEV_URL where set, for a stand-in, else Jev's own.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from common import (ABSOLUTE_PATH, BELOW_LINE, BUILDER_RULE, CUSTODIAN_RULE, FIXED_CHOSEN, FIXED_BY,  # noqa: E402
                    LEVELS, MAP_CHOSEN, PIPELINE_RULE, PLANNING_SKILL, SENT, SKILL, CannotRun,
                    add_register_arguments, custody, dig, effort_file, fail, frontmatter, full_body, ledger_scripts,
                    memory_index, piece_effort, read_arguments, read_json, read_register, read_repository_names,
                    read_structured, split_write_set, stamped, unit_root, write_root)
from common import parser as make_parser  # noqa: E402

DECISIONS = SKILL / 'decisions'

JEV_URL = 'https://api.typesafe.ai/v1/systemone'
KEY_VARIABLE = 'JEV_API_KEY'
URL_VARIABLE = 'SUBAGENT_TRIAGE_JEV_URL'
WAIT_VARIABLE = 'SUBAGENT_TRIAGE_RETRY_WAIT'
CALL_ID_VARIABLE = 'SUBAGENT_LEDGER_CALL_ID'
RETRIES = 3
RETRY_STATUSES = (429, 500, 502, 503, 504)
STATE_LIMIT = 12000
NONE_LABEL = 'none'

NO_AGENT = 'unrecorded (no agent: script call)'
NOT_YET = 'unrecorded (not yet returned)'
NO_CALLER = 'unrecorded (the triage cannot tell a lane from its parent)'
NO_CACHE = 'unrecorded (Jev reports none)'
NO_COST = 'unrecorded (Jev reports no cost)'
NO_SPEND = 'unrecorded (Jev has no spend ledger)'
NO_ISOLATION = 'unrecorded (a Jev request runs no tools)'
NO_EFFORT = 'unrecorded (Jev takes no effort level)'
NO_REQUEST = 'unrecorded (no request was sent)'
PERMITTED, HELD = 'permitted', 'held'  # a request's binding_verification: the classification let it go, or stopped it
HELD_AUTH = 'none (the request was held before it was sent: no key was used)'
READER_FAILED = "held: the ledger skill's classification.py could not be used (%s)"
UNCHECKED = 'unchecked: returned by Jev and not checked against anything else'
CHOSEN_BY = PLANNING_SKILL
SPLIT_LABEL = 'two-or-more'  # the act Choice's answer for a part that asks for two or more kinds
MAKING_KIND = 'build'  # the kind whose parts the form decision asks of
REVIEW_KIND = 'verdict-or-review'  # the kind whose candidates lose the group of the work's own persona
USER_KIND = 'user-decision'  # the kind of a part the user settles: it is not yet a part to send or keep
FORMS = ('code', 'model')  # the form answers the settings' forms map names a builder for
NO_SENDER = 'unrecorded (no --parent-persona was given)'
REVIEW_RULE = 'the persona shares its group (%s) with %s, who performed the work called to account'
BARRED = 'unrecorded (the stage\'s independence condition excludes the parent\'s own %s %s, and %s: pass one the list ' \
         'leaves, by override.py)'


class JevFailure(Exception):
    def __init__(self, reason):
        Exception.__init__(self, reason)
        self.reason = reason


# ---------------------------------------------------------------------------
# Reading the inputs
# ---------------------------------------------------------------------------

def body_of(text):
    return full_body(text)[:STATE_LIMIT]


def named_inputs(body):
    """(named, resolving, bytes): the absolute paths the body names outside its write set, in order and once each;
    those that are files; and their total size."""
    rest, _ = split_write_set(body)
    named = []
    for found in ABSOLUTE_PATH.findall(rest):
        path = found.rstrip('.,;:!?')
        if path not in named:
            named.append(path)
    resolving = [path for path in named if Path(os.path.expanduser(path)).is_file()]
    return named, resolving, sum(Path(os.path.expanduser(path)).stat().st_size for path in resolving)


def git_commit(path):
    try:
        done = subprocess.run(['git', '-C', str(Path(path).parent), 'log', '-1', '--format=%h', '--', str(path)],
                              capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() or None


# ---------------------------------------------------------------------------
# The roster
# ---------------------------------------------------------------------------

def read_custody(args, text):
    """What the custodian rule reads for the part whose delegation body is `text`: common.custody() over the register
    --register names, the part's write set, the unit root, the repository and the repository-names setting."""
    register = read_register(args)
    root = unit_root(args)
    names = read_repository_names(args, root)
    _, write_set = split_write_set(text)
    return custody(register, write_set, text, root, write_root(args), names, args.register)


def describe_units(held):
    """Each unit the part works on, with its custodians."""
    return '; '.join('%s, kept by %s' % (unit, ' and '.join(held['custodians'][unit])) for unit in held['units'])


def custody_finding(held, builder, form, eligible, excluded):
    """Why custody sends the part back to the parent, or None. A writer working on a unit in no git repository; a
    build part whose form's builder is not a custodian of every unit it works on; a bound part with no eligible
    custodian."""
    if not held.get('bound'):
        return None
    found = []
    if held['no_repository']:
        found.append('the part works on %s, which lies in no git repository, so no writer can be sent to change it '
                     '(%s)' % (', '.join(held['no_repository']), describe_units(held)))
    if builder is not None and builder not in held['candidates']:
        held['sends_back'] = BUILDER_RULE
        found.append('the forms map names %s for %s, and %s is not a custodian of every unit the part works on (%s): '
                     'the register must name %s as a custodian of those units for the part to go ahead'
                     % (builder, form, builder, describe_units(held), builder))
    if not found and not eligible:
        found.append('no custodian of the units the part works on is eligible (%s)%s' % (describe_units(held), ''.join(
            '; %s: %s' % (name, excluded[name]) for name in held['candidates'] if name in excluded)))
    return '. '.join(found) or None


def stage_finding(held, figure, pipeline):
    """Why custody sends a stage back to the parent, or None: a stage that works on a unit in no git repository, or
    whose pipeline's figure is not a custodian of every unit it works on. Custody chooses no figure in its place."""
    if not held.get('bound'):
        return None
    found = []
    if held['no_repository']:
        found.append('the stage works on %s, which lies in no git repository, so no writer can be sent to change it '
                     '(%s)' % (', '.join(held['no_repository']), describe_units(held)))
    if figure not in held['candidates']:
        held['sends_back'] = PIPELINE_RULE
        found.append('the pipeline %s fixes %s for the stage, and %s is not a custodian of every unit the stage works '
                     'on (%s): the register must name %s as a custodian of those units for the stage to go ahead'
                     % (pipeline, figure, figure, describe_units(held), figure))
    return '. '.join(found) or None


def read_roster(args, text='', held=None):
    """(eligible, excluded, rows, units, groups): eligible as [{name, group, goal, file}] in roster order; excluded
    as {name: rule}; the number of rows; the register's units the part's text names, where the part is a writer; and
    every named row's group. `held` is what the custodian rule read (read_custody()); where it binds the part, each
    roster persona outside its candidates is excluded with the rule and added to its `left_out`."""
    held = read_custody(args, text) if held is None else held
    bound = bool(held.get('bound'))
    units = [unit for unit in held.get('units') or [] if 'text' in held['reached_by'][unit]]
    if bound:
        held['left_out'] = []
    data = read_structured(args.roster)
    rows = data if isinstance(data, list) else dig(data, args.rows_key) if isinstance(data, dict) else None
    if rows is None:
        rows = []
    if not isinstance(rows, list):
        raise CannotRun('the roster\'s %r is not a list' % args.rows_key)
    root = Path(args.file_root) if args.file_root else Path(args.roster).resolve().parent
    users = set(args.user or [])
    eligible, excluded, groups = [], {}, {}
    for row in rows:
        name = dig(row, args.name_key) if isinstance(row, dict) else None
        if not isinstance(name, str) or not name:
            continue
        group = dig(row, args.group_key)
        groups.setdefault(name, group if isinstance(group, str) and group else 'unrecorded (no group)')
        if bound and name not in held['candidates']:
            held['left_out'].append(name)
        if name in users:
            excluded[name] = 'the persona is the user'
            continue
        named = dig(row, args.file_key)
        path = (root / named) if isinstance(named, str) and named else None
        if path is None or not path.is_file():
            excluded[name] = 'its file %s does not exist' % (named or '(none named)')
            continue
        meta = frontmatter(path)
        if not dig(meta, args.ratified_key):
            excluded[name] = 'its file carries no ratified declaration'
            continue
        goal = dig(meta, args.goal_key)
        if not isinstance(goal, str) or not goal.strip():
            excluded[name] = 'its ratified declaration names no goal'
            continue
        does = dig(meta, args.does_key)
        missing = [unit for unit in held.get('units') or [] if name not in held['custodians'][unit]]
        if missing:
            excluded[name] = '%s (%s)' % (CUSTODIAN_RULE, ', '.join(missing))
            continue
        eligible.append({'name': name, 'group': groups[name], 'goal': ' '.join(goal.split()),
                         'does': ' '.join(does.split()) if isinstance(does, str) and does.strip() else None,
                         'file': str(path)})
    return eligible, excluded, len(rows), units, groups


def sender_of(parent):
    """Who sent the part: the name --parent-persona gives, or unrecorded. Recorded only; no decision reads it."""
    return parent.strip() if parent and parent.strip() else NO_SENDER


def work_performer(folder, call_id):
    """(the persona that did the work `call_id` names, read from that work's own dispatch record in the ledger
    folder, or None; and why there is none). Never read from the sender."""
    if not call_id or not call_id.strip():
        return None, 'no --work-call names the work the part calls to account'
    call_id = call_id.strip()
    for path in sorted(Path(folder).glob('*.jsonl')):
        try:
            lines = path.read_text(encoding='utf-8').splitlines()
        except OSError:
            continue
        for line in lines:
            if call_id not in line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and row.get('record') == 'dispatch' and row.get('call_id') == call_id:
                persona = row.get('persona-name')
                if isinstance(persona, str) and persona.strip() and not persona.startswith('unrecorded ('):
                    return persona.strip(), None
                return None, 'the dispatch record of %s names no persona (%s)' % (call_id, persona)
    return None, 'no dispatch record in %s has the call id %s' % (folder, call_id)


def review_rule(args, eligible, excluded, groups):
    """(eligible, excluded, facts, finding) for a verdict-or-review part: every persona in the group of the persona
    that did the work is excluded; where no record names that persona, the finding says why."""
    performer, why = work_performer(args.ledger, args.work_call)
    group = groups.get(performer) if performer else None
    if performer and (not isinstance(group, str) or group.startswith('unrecorded (')):
        why = 'the roster gives no group for %s, who did the work %s names' % (performer, args.work_call)
        performer = None
    if performer is None:
        return eligible, excluded, {'work_call': args.work_call or NONE_LABEL}, \
            'no persona is recorded as having done the work called to account: %s' % why
    kept, excluded = [], dict(excluded)
    for persona in eligible:
        if persona['group'] == group:
            excluded[persona['name']] = REVIEW_RULE % (group, performer)
        else:
            kept.append(persona)
    return kept, excluded, {'work_call': args.work_call, 'work_persona': performer, 'work_group': group}, None


def form_builder(args, form):
    """(the persona the settings' forms map names for `form`, or None; and why there is none)."""
    if not args.forms:
        return None, 'no forms map was given, so no builder is named for %s' % form
    try:
        data = read_structured(args.forms)
    except CannotRun as exc:
        return None, 'the forms map %s could not be read for %s: %s' % (args.forms, form, exc)
    except Exception as exc:
        return None, 'the forms map %s could not be read for %s: %s: %s' % (args.forms, form, type(exc).__name__, exc)
    builders = dig(data, args.forms_key) if isinstance(data, dict) else None
    name = builders.get(form) if isinstance(builders, dict) else None
    if not isinstance(name, str) or not name.strip():
        return None, 'the forms map %s names no builder for %s at %r' % (args.forms, form, args.forms_key)
    return name.strip(), None


def read_reachable(args):
    """The reachable list as [{name, description, models: [{name, description, levels}]}]; [] where none is named.
    A list that cannot be read, or a harness or model with no name, stops the script."""
    if not args.reachable:
        return []
    try:
        data = read_structured(args.reachable)
    except CannotRun:
        raise
    except Exception as exc:
        raise CannotRun('the reachable list %s could not be read: %s: %s' % (args.reachable, type(exc).__name__, exc))
    rows = data if isinstance(data, list) else dig(data, args.reachable_key) if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise CannotRun('the reachable list %s holds no list at %r' % (args.reachable, args.reachable_key))

    def named(row, what):
        name = row.get('name') if isinstance(row, dict) else None
        if not isinstance(name, str) or not name.strip():
            raise CannotRun('the reachable list %s holds a %s with no name' % (args.reachable, what))
        return name.strip(), ' '.join(str(row.get('description') or '').split())

    out = []
    for row in rows:
        name, description = named(row, 'harness')
        models = []
        for entry in row.get('models') or []:
            model, text = named(entry, 'model')
            levels = entry.get('levels')
            if levels is not None and (not isinstance(levels, list) or not all(isinstance(x, str) for x in levels)):
                raise CannotRun('the reachable list %s gives %s levels that are not a list of names' % (
                    args.reachable, model))
            models.append({'name': model, 'description': text, 'levels': levels})
        out.append({'name': name, 'description': description, 'models': models})
    return out


def models_of(harnesses, harness):
    for entry in harnesses:
        if entry['name'] == harness:
            return entry['models']
    return []


def levels_for(harnesses, harness, model):
    """The levels the reachable list gives `model` on `harness`, in LEVELS order; every level where it gives none."""
    for entry in models_of(harnesses, harness):
        if entry['name'] == model and entry['levels'] is not None:
            return [level for level in LEVELS if level in entry['levels']]
    return list(LEVELS)


# ---------------------------------------------------------------------------
# Jev, with every request recorded
# ---------------------------------------------------------------------------

def counter(usage, name):
    value = usage.get(name)
    return value if isinstance(value, int) else 'unrecorded (Jev reported no %s)' % name


def calling_harness():
    found = [harness for name, harness in (('CLAUDE_CODE_SESSION_ID', 'claude-code'), ('CODEX_THREAD_ID', 'codex'))
             if os.environ.get(name)]
    if len(found) == 1:
        return found[0]
    return 'unrecorded (none of CLAUDE_CODE_SESSION_ID, CODEX_THREAD_ID is set)' if not found else \
        'unrecorded (more than one harness session variable is set)'


def project_of(cwd):
    for folder in [Path(cwd)] + list(Path(cwd).parents):
        if (folder / '.git').exists():
            return folder.name
    return 'unrecorded (the working folder is in no git repository)'


def revision(question):
    data = json.dumps(question, sort_keys=True, ensure_ascii=False).encode('utf-8')
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


class Jev:
    def __init__(self, folder, session, model):
        import ledger
        self.ledger = ledger
        self.folder = str(folder)
        self.session = session
        self.model = model
        self.harness = calling_harness()
        self.project = project_of(os.getcwd())
        self.serves = os.environ.get(CALL_ID_VARIABLE) or 'unrecorded (no dispatch named: %s is not set)' % CALL_ID_VARIABLE
        self.url = os.environ.get(URL_VARIABLE) or JEV_URL
        self.calls = []
        self.served = []  # the model each answered request names, in order
        self.bindings = []  # what binding() read for each request since the last decision record was kept, in order

    def base(self):
        return {'session': self.session, 'agent_id': NO_AGENT, 'route': 'script', 'harness': self.harness,
                'caller': NO_CALLER, 'project': self.project}

    def binding(self):
        """(the three keys one request's records carry, why it is held or None where it may go). The ledger skill's
        classification.py reads the session's classification afresh; where it cannot be used, the request is held."""
        try:
            import classification
            recorded, held = classification.read(self.folder, self.session)
        except Exception as exc:
            recorded, held = NONE_LABEL, READER_FAILED % type(exc).__name__
        bound = {'classification': recorded, 'endpoint_binding': self.url,
                 'binding_verification': PERMITTED if held is None else HELD}
        self.bindings.append(bound)
        return bound, held

    def dispatch(self, call_id, item, question, tries, auth, bound):
        brief = json.dumps({'endpoint': 'Jev, %s' % self.model, 'questions': '%s (question_revision %s)'
                            % (item, revision(question)), 'state': 'the part, not copied here'}, ensure_ascii=False)
        payload = {'endpoint': self.url, 'try': tries, 'question_revision': revision(question),
                   'serves_call_id': self.serves, 'item': item}
        payload.update(bound)
        result = self.ledger.dispatch(ledger=self.folder, brief=brief, call_id=call_id,
                                      dispatched_at=self.ledger.now(), outcome=NOT_YET, model_requested=self.model,
                                      auth_route=auth, act_kind=NO_AGENT,
                                      brief_source='unrecorded (the brief is the triage\'s question, not a file)',
                                      harness_payload=payload, **self.base())
        return getattr(result, 'ok', False)

    def record_return(self, call_id, item, question, outcome, reason, status, bound, response=None, answer=None):
        model, tokens = NO_REQUEST, NO_REQUEST
        if isinstance(response, dict):
            got = response.get('usage') if isinstance(response.get('usage'), dict) else {}
            model = response.get('model') or 'unrecorded (the answer named no model)'
            tokens = {'input': counter(got, 'input_tokens'), 'cache_write': NO_CACHE, 'cache_read': NO_CACHE,
                      'output': counter(got, 'output_tokens')}
        elif status is not None:
            model = tokens = 'unrecorded (Jev answered HTTP %s)' % status
        payload = {'http_status': status if status is not None else 'unrecorded (no HTTP answer)',
                   'question_revision': revision(question), 'serves_call_id': self.serves, 'item': item}
        payload.update(bound)
        result = self.ledger.ret(call_id, ledger=self.folder, answer=answer, returned_at=self.ledger.now(),
                                 outcome=outcome, outcome_reason=reason, model=model, tokens=tokens, cost=NO_COST,
                                 isolation=NO_ISOLATION, effort=NO_EFFORT, spend_line=NO_SPEND,
                                 harness_payload=payload, **self.base())
        return getattr(result, 'ok', False)

    def note(self, call_id, item, tries, outcome, written):
        self.calls.append({'call_id': call_id, 'item': item, 'try': tries, 'outcome': outcome,
                           'recorded': written})

    def ask(self, item, state, qid, question):
        """The answer object for one question, or JevFailure. One request; retried as requests of their own. Before
        each, and before the key is looked for, the session's classification is read: a request it holds is not sent,
        its pair says so, and it fails with the held reason. A reply can quote the request, so where there is no answer
        the body is not read and an error's text is not kept: the reason is the HTTP status or the error's class."""
        questions = {qid: question}
        body = json.dumps({'model': self.model, 'state': state, 'questions': questions}).encode('utf-8')
        wait = float(os.environ.get(WAIT_VARIABLE, '2'))
        tries = 0
        while True:
            bound, held = self.binding()
            call_id = str(uuid.uuid4())
            if held is not None:
                ok = self.dispatch(call_id, item, questions, 0, HELD_AUTH, bound)
                reason = self.ledger.reason_for('jev', held, fixed='refused_by_check')
                ok = self.record_return(call_id, item, questions, 'refused', reason, None, bound) and ok
                self.note(call_id, item, 0, 'refused', ok)
                raise JevFailure(held)
            if not os.environ.get(KEY_VARIABLE):
                ok = self.dispatch(call_id, item, questions, 0, 'environment: %s (not set)' % KEY_VARIABLE, bound)
                reason = self.ledger.reason_for('jev', '%s is not set' % KEY_VARIABLE, fixed='missing_key')
                ok = self.record_return(call_id, item, questions, 'failed', reason, None, bound) and ok
                self.note(call_id, item, 0, 'failed', ok)
                raise JevFailure('the Jev key is missing: %s is not set' % KEY_VARIABLE)
            tries += 1
            ok = self.dispatch(call_id, item, questions, tries, 'environment: %s' % KEY_VARIABLE, bound)
            status = None
            try:
                sent = urllib.request.Request(self.url, data=body, headers={
                    'Authorization': 'Bearer ' + os.environ.get(KEY_VARIABLE, ''),
                    'Content-Type': 'application/json'})
                with urllib.request.urlopen(sent) as handle:
                    status = handle.status
                    raw = handle.read()
            except urllib.error.HTTPError as exc:
                status = exc.code
                error = 'HTTP %d' % exc.code
                reason = self.ledger.reason_for('jev', error, fixed='rate_limited' if exc.code == 429 else None)
                ok = self.record_return(call_id, item, questions, 'failed', reason, status, bound) and ok
                self.note(call_id, item, tries, 'failed', ok)
                if exc.code in RETRY_STATUSES and tries <= RETRIES:
                    time.sleep(wait * tries)
                    continue
                raise JevFailure('Jev failed: %s' % error)
            except Exception as exc:
                cause = getattr(exc, 'reason', None)  # URLError's is the error that stopped the request
                error = type(cause if isinstance(cause, Exception) else exc).__name__
                ok = self.record_return(call_id, item, questions, 'failed', self.ledger.reason_for('jev', error),
                                        status, bound) and ok
                self.note(call_id, item, tries, 'failed', ok)
                raise JevFailure('Jev is unreachable: %s' % error)
            try:
                response = json.loads(raw)
                answer = response['answers'][qid]
                kept = self.readable(question, answer)
            except (ValueError, KeyError, TypeError) as exc:
                text = 'the answer could not be read: %s' % (exc if str(exc) else type(exc).__name__)
                ok = self.record_return(call_id, item, questions, 'failed', {'class': 'unreadable', 'text': text[:400]},
                                        status, bound) and ok
                self.note(call_id, item, tries, 'failed', ok)
                raise JevFailure('Jev failed: %s' % text[:200])
            ok = self.record_return(call_id, item, questions, 'served', 'none (served)', status, bound, response,
                                    answer=json.dumps(kept, sort_keys=True)) and ok
            self.note(call_id, item, tries, 'served', ok)
            self.served.append(response.get('model') or 'unrecorded (the answer named no model)')
            return kept

    @staticmethod
    def readable(question, answer):
        if question['type'] == 'noul':
            value = answer.get('noul')
            if not isinstance(value, (int, float)):
                raise ValueError('the Noul carried no probability')
            return {'noul': value}
        labels = list(question['criteria'])
        probabilities = answer.get('probabilities')
        if answer.get('choice') not in labels or not isinstance(probabilities, dict) or not all(
                isinstance(probabilities.get(label), (int, float)) for label in labels):
            raise ValueError('the Choice carried no label among its options with a probability for each')
        return {'choice': answer['choice'], 'probabilities': dict((label, probabilities[label]) for label in labels)}


# ---------------------------------------------------------------------------
# The two decisions
# ---------------------------------------------------------------------------

def outcome(definition, when_starts):
    for entry in definition['outcomes']:
        if entry['when'].startswith(when_starts):
            return entry
    raise CannotRun('%s has no outcome beginning %r' % (definition['id'], when_starts))


def served_by(definition, served):
    """A record's `decided_by`: the definition's engine and model, beside the model or models Jev says served the
    decision's requests, `served`, each once in order; or, where none was answered, that none was."""
    engine = '%s at %s' % (definition['engine']['name'], definition['engine']['model'])
    models = list(dict.fromkeys(served))
    if not models:
        return '%s, served by none: no request was answered' % engine
    return '%s, served by %s' % (engine, ', '.join(models))


def bound_by(bindings):
    """The three keys a decision's record carries, from what was read for each of its requests, `bindings`: the first
    held one's, else the last one's; none where it asked nothing."""
    held = [bound for bound in bindings if bound['binding_verification'] == HELD]
    return (held or bindings[-1:] or [{}])[0]


def record(definition, subject, answer, basis, lane_from, decided_by, exact=None):
    out = {'question': definition['id'], 'definition_version': definition['definition_version'],
           'subject': subject, 'answer': answer, 'uncertainty_basis': basis,
           'decision_point_classification': definition['decision_point_classification']}
    if exact is not None:
        out['exact_evidence'] = exact
    out['lane'] = lane_from['lane']
    if lane_from['lane'] == 'delivered':
        out['delegated_authority'] = lane_from['delegated_authority']
    out.update({'evidence_state': UNCHECKED, 'decided_by': decided_by, 'final_disposition': 'pending'})
    return out


def act_decision(jev, definition, kinds, part, subject, decided_by):
    """The printed act section and its decision record. Every Noul is asked; no line is applied."""
    names = definition['kinds']['names']
    tests = dict(kinds)
    missing = [name for name in names if name not in tests]
    if missing:
        raise CannotRun('kinds.json names no test for %s' % ', '.join(missing))
    composition = definition['composition']
    state = {'part': part}
    nouls, failures = {}, {}
    for name in names:
        question = {'type': 'noul',
                    'instructions': composition['nouls']['instructions_template'].format(test=tests[name]),
                    'criteria': {'true': tests[name]}}
        try:
            nouls[name] = jev.ask('d1-act noul %s' % name, state, 'kind_%s' % name.replace('-', '_'), question)['noul']
        except JevFailure as failure:
            nouls[name] = None
            failures[name] = failure.reason
    lines = composition['nouls']['lines']
    reading = composition['provisional_reading']
    criteria = dict((name, tests[name]) for name in names)
    criteria[reading['none']['label']] = reading['none']['criterion']
    criteria[reading['split']['label']] = reading['split']['criterion']
    choice_question = {'type': 'choice', 'instructions': reading['instructions'], 'criteria': criteria}
    section = {'nouls': nouls, 'noul_failures': failures, 'lines': None if all(v is None for v in lines.values())
               else lines, 'line_applied': False, 'provisional': definition['provisional'], 'split': False}
    try:
        choice = jev.ask('d1-act provisional choice', state, 'kind', choice_question)
    except JevFailure as failure:
        answer = 'unrecorded (%s)' % failure.reason
        section.update(choice=None, kind=None, answer=answer, failure=failure.reason)
        basis = {'nouls': nouls, 'lines': lines, 'choice': None, 'definition_version': definition['definition_version']}
        return section, record(definition, subject, answer, basis, outcome(definition, 'the request fails'),
                               decided_by)
    read = choice['choice']
    if read == NONE_LABEL:
        answer = 'none (the provisional Choice read none: %s)' % reading['none']['criterion']
        lane_from = outcome(definition, 'no Noul')
        kind = None
    elif read == reading['split']['label']:
        answer = 'split (the provisional Choice read two or more kinds: %s)' % reading['split']['criterion']
        lane_from = outcome(definition, 'two or more Nouls')
        kind = None
        section['split'] = True
    else:
        answer = read
        kind = read
        lane_from = outcome(definition, 'user-decision' if read == 'user-decision' else 'exactly one')
    section.update(choice=choice, kind=kind, answer=answer)
    basis = {'nouls': nouls, 'lines': lines, 'line_applied': False,
             'choice': choice['probabilities'], 'provisional': 'the Choice gives the answer while any line is unset',
             'definition_version': definition['definition_version']}
    return section, record(definition, subject, answer, basis, lane_from, decided_by)


def form_decision(jev, definition, part, subject, decided_by):
    """The printed form section and its decision record, for a build part. One Choice over code, model, both
    and none; an answer below the line goes to the model builder, marked."""
    composition = definition['composition']['choice']
    line, version = composition['line'], composition['line_version']
    criteria = dict(composition['criteria'])
    question = {'type': 'choice', 'instructions': composition['instructions'], 'criteria': criteria}
    section = {'choice': None, 'answer': None, 'form': None, 'split': False, 'below_line': None, 'probability': None,
               'line': line, 'line_version': version}
    try:
        choice = jev.ask('%s choice' % definition['id'], {'part': part}, 'form', question)
    except JevFailure as failure:
        answer = 'unrecorded (%s)' % failure.reason
        section.update(answer=answer, failure=failure.reason)
        basis = {'choice': None, 'line': line, 'line_version': version,
                 'definition_version': definition['definition_version']}
        return section, record(definition, subject, answer, basis, outcome(definition, 'the request fails'),
                               decided_by)
    read = choice['choice']
    probability = choice['probabilities'][read]
    below = probability < line
    section.update(choice=choice, probability=probability, below_line=below)
    if below:
        answer, form = read + BELOW_LINE, 'model'
        lane_from = outcome(definition, "the Choice's answer is below")
    elif read == 'both':
        answer, form = 'split (the part builds both: %s)' % criteria['both'], None
        lane_from = outcome(definition, 'the Choice reads both')
        section['split'] = True
    elif read == NONE_LABEL:
        answer, form = 'none (the part builds no capability)', None
        lane_from = outcome(definition, 'the Choice reads none')
    else:
        answer, form = read, read
        lane_from = outcome(definition, 'the Choice reads code or model')
    section.update(answer=answer, form=form)
    basis = {'choice': choice['probabilities'], 'probability': probability, 'line': line, 'line_version': version,
             'definition_version': definition['definition_version']}
    return section, record(definition, subject, answer, basis, lane_from, decided_by)


def persona_decision(jev, definition, part, kind, eligible, excluded, rows, subject, decided_by, stage,
                     units, extra=None, builder=None, finding=None):
    """The persona section and its decision record. Its facts are the part, its kind, the stage and each candidate's
    declared goal and acts: never the sender, and never a group paired with the kind. `builder` is the
    persona the forms map names for the part's form; `finding` is why the part goes back with no persona."""
    composition = definition['composition']
    line = composition['adequacy']['line']
    line_version = composition['adequacy']['line_version']
    exact = {'eligible': [p['name'] for p in eligible], 'excluded': excluded, 'roster_rows': rows,
             'units_named': units, 'kind': kind, 'stage': stage}
    exact.update(extra or {})
    section = {'eligible': exact['eligible'], 'excluded': excluded, 'units_named': units, 'line': line,
               'line_version': line_version, 'choice': None, 'persona': None, 'adequacy': None, 'below_line': None}
    names = dict((p['name'], p) for p in eligible)
    if finding is None and builder is not None and builder not in names:
        finding = 'the forms map names %s for %s, and %s is not eligible: %s' % (
            builder, exact.get('form'), builder, excluded.get(builder, 'the roster does not list it'))
    if finding is not None or not eligible:
        rules = [finding] if finding else (sorted(set(excluded.values())) or ['the roster lists no persona'])
        answer = 'none adequate (%s)' % '; '.join(rules)
        section['answer'] = answer
        basis = {'requests': 'none: no persona is chosen', 'line': line, 'line_version': line_version}
        when = 'the forms map names no' if exact.get('form') in FORMS else 'no persona'
        return section, record(definition, subject, answer, basis, outcome(definition, when),
                               decided_by, exact=exact)
    if builder is not None:
        chosen = names[builder]
        section.update(persona=builder, group=chosen['group'], goal=chosen['goal'], does=chosen['does'],
                       adequacy=MAP_CHOSEN, below_line=False, answer=builder)
        basis = {'requests': 'none: the forms map names the builder', 'form_builder': exact.get('form'),
                 'adequacy': MAP_CHOSEN}
        return section, record(definition, subject, builder, basis,
                               outcome(definition, 'the forms map names an'), decided_by, exact=exact)
    state = {'part': part, 'kind': kind, 'stage': stage}
    template = composition['choice']['criterion_template']
    does_template = composition['choice']['does_template']
    criteria = dict((p['name'], template.format(persona=p['name'], goal=p['goal'])
                     + (does_template.format(does=p['does']) if p['does'] else '')) for p in eligible)
    question = {'type': 'choice', 'instructions': composition['choice']['instructions'], 'criteria': criteria}
    try:
        choice = jev.ask('d3-figure choice', state, 'persona', question)
        probabilities = choice['probabilities']
        first = max(eligible, key=lambda p: probabilities[p['name']])
        section['choice'] = choice
        adequacy_q = {'type': 'noul', 'instructions': composition['adequacy']['instructions'],
                      'criteria': {'true': composition['adequacy']['instructions'].rsplit('. ', 1)[-1]}}
        adequacy = jev.ask('d3-figure adequacy %s' % first['name'], {
            'part': part, 'persona': first['name'], 'goal': first['goal'], 'does': first['does'] or NONE_LABEL},
            'adequate', adequacy_q)['noul']
    except JevFailure as failure:
        answer = 'unrecorded (%s)' % failure.reason
        section.update(answer=answer, failure=failure.reason)
        basis = {'choice': section['choice'] and section['choice']['probabilities'], 'line': line,
                 'line_version': line_version}
        return section, record(definition, subject, answer, basis, outcome(definition, 'the request fails'),
                               decided_by, exact=exact)
    below = adequacy < line
    if below:
        answer = first['name'] + BELOW_LINE
        lane_from = outcome(definition, 'the adequacy Noul is below')
    else:
        answer = first['name']
        lane_from = outcome(definition, 'the adequacy Noul is at or above')
    section.update(persona=first['name'], group=first['group'], goal=first['goal'], does=first['does'],
                   adequacy=adequacy, below_line=below, answer=answer)
    basis = {'choice': probabilities, 'adequacy': adequacy, 'line': line, 'line_version': line_version}
    return section, record(definition, subject, answer, basis, lane_from, decided_by, exact=exact)


def fixed_decision(definition, figure, pipeline, eligible, subject, decided_by, stage, custody_read,
                   finding=None):
    """The persona section and its d3-figure record for a stage of a ratified pipeline: no figure is chosen, and the
    record names the figure `pipeline` fixes, as fixed by it, with what custody read. `finding` is why custody sends
    the stage back to the parent instead: then no figure goes out."""
    held = dict((p['name'], p) for p in eligible).get(figure) or {}
    adequacy = FIXED_CHOSEN % pipeline
    exact = {'fixed_figure': figure, 'fixed_by': pipeline, 'eligible_on_roster': bool(held), 'stage': stage,
             'custody': custody_read}
    if finding is not None:
        answer = 'none adequate (%s)' % finding
        section = {'persona': None, 'fixed_by': pipeline, 'eligible': [], 'excluded': {}, 'choice': None,
                   'adequacy': None, 'below_line': None, 'answer': answer, 'finding': finding}
        basis = {'requests': 'none: custody sends the stage back to the parent', 'fixed_by': pipeline}
        return section, record(definition, subject, answer, basis, outcome(definition, 'no persona'),
                               decided_by, exact=exact)
    section = {'persona': figure, 'fixed_by': pipeline, 'group': held.get('group'), 'goal': held.get('goal'),
               'does': held.get('does'), 'eligible': [], 'excluded': {}, 'choice': None, 'adequacy': adequacy,
               'below_line': False, 'answer': figure}
    basis = {'requests': 'none: the pipeline %s fixes the figure' % pipeline, 'fixed_by': pipeline,
             'adequacy': adequacy}
    return section, record(definition, subject, figure, basis, outcome(definition, 'the pipeline'),
                           decided_by, exact=exact)


def within_condition(harnesses, parent_model, barred_harnesses, barred_models):
    """The reachable list less what the independence condition excludes: each excluded harness, each excluded model,
    and a harness left with no model to assign (all its models excluded, or none listed and the parent's own
    excluded)."""
    kept = []
    for entry in harnesses:
        if entry['name'] in barred_harnesses:
            continue
        models = [m for m in entry['models'] if m['name'] not in barred_models]
        if (entry['models'] and not models) or (not entry['models'] and parent_model in barred_models):
            continue
        kept.append(dict(entry, models=models))
    return kept


def listed_decision(jev, definition, qid, options, parent, state, subject, decided_by, nothing, levels=None,
                    barred=()):
    """The harness or model section and its decision record: chosen from `options`, the reachable list's
    entries; the parent's own where the list names none or the decision gives none. `nothing` says why the list
    names none. `pass` is the value to pass; an answer off the list is never it. `levels`, for the model decision,
    gives the levels each listed model is offered on the assigned harness, so an effort override after a model
    override can be checked against the model passed. `barred` holds what the stage's independence condition
    excludes, already left out of `options`: where the parent's own is one, it is never passed."""
    names = [o['name'] for o in options]
    exact = {'reachable': names, 'parent_%s' % qid: parent}
    if barred:
        exact['excluded_by_independence'] = sorted(barred)
    if levels is not None:
        exact['levels_offered'] = levels
    section = {'reachable': names, 'parent': parent, 'choice': None}

    def parent_barred(why):
        answer = BARRED % (qid, parent, why)
        lane_from = outcome(definition, "the parent's own would be passed")
        section.update(answer=answer, route=lane_from['route'], **{'pass': answer})
        basis = {'requests': 'none passed: %s' % why, 'excluded_by_independence': sorted(barred)}
        return section, record(definition, subject, answer, basis, lane_from, decided_by, exact=exact)

    if not options:
        if parent in barred:
            return parent_barred(nothing)
        lane_from = outcome(definition, 'the settings list nothing')
        basis = {'requests': 'none: %s, so the parent\'s own is assigned' % nothing}
        section.update(answer=parent, route=lane_from['route'], **{'pass': parent})
        return section, record(definition, subject, parent, basis, lane_from, decided_by, exact=exact)
    if len(options) == 1:
        lane_from = outcome(definition, 'the settings list one')
        basis = {'requests': 'none: the settings list one %s' % qid}
        section.update(answer=names[0], route=lane_from['route'], **{'pass': names[0]})
        return section, record(definition, subject, names[0], basis, lane_from, decided_by, exact=exact)
    template = definition['composition']['choice']['criterion_template']
    criteria = dict((o['name'], template.format(name=o['name'], description=o['description'] or o['name']))
                    for o in options)
    question = {'type': 'choice', 'instructions': definition['composition']['choice']['instructions'],
                'criteria': criteria}
    try:
        choice = jev.ask('%s choice' % definition['id'], state, qid, question)
    except JevFailure as failure:
        if parent in barred:
            found = parent_barred('the request failed: %s' % failure.reason)
            section['failure'] = failure.reason
            return found
        answer = 'unrecorded (%s)' % failure.reason
        lane_from = outcome(definition, 'the request fails')
        section.update(answer=answer, failure=failure.reason, route=lane_from['route'], **{'pass': parent})
        basis = {'choice': None, 'definition_version': definition['definition_version']}
        return section, record(definition, subject, answer, basis, lane_from, decided_by, exact=exact)
    answer = choice['choice']
    lane_from = outcome(definition, 'the Choice returns')
    section.update(choice=choice, answer=answer, route=lane_from['route'], **{'pass': answer})
    basis = {'choice': choice['probabilities'], 'definition_version': definition['definition_version']}
    return section, record(definition, subject, answer, basis, lane_from, decided_by, exact=exact)


def effort_decision(jev, definition, part, body, kind, persona, unaided, subject, decided_by, stage,
                    harness, model, levels):
    """The printed effort section and its decision record. Asked whatever the act and persona decisions read, over
    `levels`, the levels the assigned harness offers the assigned model."""
    named, resolving, size = named_inputs(body)
    _, write_set = split_write_set(body)
    facts = {'kind': kind or NONE_LABEL, 'persona': persona or NONE_LABEL, 'stage': stage,
             'words': len(body.split()), 'input_files_resolving': len(resolving), 'input_bytes': size,
             'write_set_paths': len(write_set) if write_set else NONE_LABEL, 'harness': harness, 'model': model}
    exact = dict(facts, levels_offered=list(levels))
    composition = definition['composition']['choice']
    criteria = dict((level, composition['criteria'][level]) for level in levels)
    question = {'type': 'choice', 'instructions': composition['instructions'], 'criteria': criteria}
    state = dict({'part': part}, **facts)
    section = {'unaided': unaided, 'facts': facts, 'levels_offered': list(levels), 'input_files_named': len(named),
               'choice': None, 'level': None}
    if not levels:
        answer = 'unrecorded (the assigned harness %s offers the assigned model %s no level this decision defines)' % (
            harness, model)
        lane_from = outcome(definition, 'the request fails')
        section.update(answer=answer, route=lane_from['route'], **{'pass': unaided})
        basis = {'choice': None, 'definition_version': definition['definition_version'],
                 'provisional': definition['provisional']}
        return section, record(definition, subject, answer, basis, lane_from, decided_by, exact=exact)
    try:
        choice = jev.ask('%s choice' % definition['id'], state, 'effort', question)
    except JevFailure as failure:
        answer = 'unrecorded (%s)' % failure.reason
        lane_from = outcome(definition, 'the request fails')
        section.update(answer=answer, failure=failure.reason, route=lane_from['route'], **{'pass': unaided})
        basis = {'choice': None, 'definition_version': definition['definition_version'],
                 'provisional': definition['provisional']}
        return section, record(definition, subject, answer, basis, lane_from, decided_by, exact=exact)
    answer = choice['choice']
    lane_from = outcome(definition, 'the Choice returns')
    section.update(choice=choice, level=answer, answer=answer, route=lane_from['route'], **{'pass': answer})
    basis = {'choice': choice['probabilities'], 'definition_version': definition['definition_version'],
             'provisional': definition['provisional']}
    return section, record(definition, subject, answer, basis, lane_from, decided_by, exact=exact)


KEEP_ASKED = ("the Noul's probability of yes is at or above", "the Noul's probability of yes is below",
              'the request fails', 'the part is a stage of a ratified pipeline')
KEEP_SEND, KEEP_KEEP = 'send', 'keep'
NOT_ASKED = 'not asked (%s)'


def keep_facts(args, body, kind, persona, stage, harness, model, effort, persona_file, parent_harness, parent_model):
    """The keep-or-send decision's exact facts. The sent way: the part's kind, the stage, the persona, harness, model
    and effort assigned, the part's size and its inputs', and the size of the persona's file and memory index, which
    the model brought in reads first. The kept way: the parent's own harness and model; what the part adds to the
    parent's context is its words and its inputs' bytes. Never the sender."""
    named, resolving, size = named_inputs(body)
    _, write_set = split_write_set(body)
    facts = {'kind': kind, 'stage': stage, 'persona': persona, 'harness': harness, 'model': model, 'effort': effort,
             'words': len(body.split()), 'input_files_resolving': len(resolving), 'input_bytes': size,
             'write_set_paths': len(write_set) if write_set else NONE_LABEL}
    if persona_file and Path(persona_file).is_file():
        facts['persona_file_bytes'] = Path(persona_file).stat().st_size
        index, found = memory_index(args.ledger, persona_file)
        facts['persona_memory_index_bytes'] = index.stat().st_size if found else \
            'unrecorded (no memory index stands at %s)' % index
    else:
        facts['persona_file_bytes'] = facts['persona_memory_index_bytes'] = \
            'unrecorded (the roster names no file for %s that exists)' % persona
    facts.update(parent_harness=parent_harness, parent_model=parent_model)
    return facts


def keep_decision(jev, definition, part, facts, subject, decided_by, planned):
    """The keep-or-send section and its decision record: one Noul, the probability that sending the part does the
    work better than the parent doing it itself, against the definition's line. At or above it, `send`; below it,
    `keep`. A failed request reads `unrecorded (<reason>)`, and the part is sent. `planned` says the part comes from
    a plan request, so a kept part is left out of the plan's members."""
    noul = definition['composition']['noul']
    line, version = noul['line'], noul['line_version']
    question = {'type': 'noul', 'instructions': noul['instructions'], 'criteria': {'true': definition['question']}}
    section = {'asked': True, 'probability': None, 'line': line, 'line_version': version}
    basis = {'line': line, 'line_version': version, 'definition_version': definition['definition_version'],
             'provisional': definition['provisional']}
    try:
        probability = jev.ask('%s noul' % definition['id'], dict({'part': part}, **facts), KEEP_SEND,
                              question)['noul']
    except JevFailure as failure:
        answer = 'unrecorded (%s)' % failure.reason
        section.update(answer=answer, failure=failure.reason, outcome=SENT,
                       next='send the part: the keep-or-send request failed, so the part is sent as it would be '
                            'without the decision')
        return section, record(definition, subject, answer, dict(basis, noul=None),
                               outcome(definition, KEEP_ASKED[2]), decided_by, exact=facts)
    send = probability >= line
    answer = KEEP_SEND if send else KEEP_KEEP
    if send:
        step = 'send the part, unless you override the answer with override.py'
    elif planned:
        step = "leave the part out of the plan's members, and name it among the parts left to the parent; to send " \
               "it, override the answer with override.py first"
    else:
        step = 'do the part yourself, recording the keep with keep.py before you start; to send it, override the ' \
               'answer with override.py first'
    section.update(answer=answer, probability=probability, outcome=SENT if send else None, next=step)
    return section, record(definition, subject, answer, dict(basis, noul=probability),
                           outcome(definition, KEEP_ASKED[0] if send else KEEP_ASKED[1]), decided_by, exact=facts)


def keep_not_asked(definition, why, subject, decided_by, pipeline=None):
    """The keep-or-send section for a part it is not asked of, and its record where one is kept: a stage's, which
    reads that the pipeline fixes the figure. Any other part it is not asked of goes back to the parent, and no
    keep-or-send record is written for it."""
    if pipeline is not None:
        answer = FIXED_CHOSEN % pipeline
        section = {'asked': False, 'answer': answer, 'outcome': SENT,
                   'next': 'send the stage to the figure the pipeline fixes; where that figure is your own persona '
                           'and no independence condition excludes your harness or model, you may keep it with '
                           'keep.py'}
        basis = {'requests': 'none: the pipeline %s fixes the figure' % pipeline, 'fixed_by': pipeline}
        return section, record(definition, subject, answer, basis, outcome(definition, KEEP_ASKED[3]),
                               decided_by)
    return {'asked': False, 'answer': NOT_ASKED % why, 'outcome': None,
            'next': 'nothing to keep or send: the part goes back to you'}, None


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def key_from_zsh():
    """Set JEV_API_KEY, where it is not set, to the value zsh gives it on starting; never prints the key."""
    if os.environ.get(KEY_VARIABLE):
        return
    zsh = shutil.which('zsh') or ('/bin/zsh' if os.path.exists('/bin/zsh') else None)
    if not zsh:
        return
    try:
        done = subprocess.run([zsh, '-c', 'printf %%s "$%s"' % KEY_VARIABLE], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return
    value = done.stdout.strip()
    if done.returncode == 0 and value:
        os.environ[KEY_VARIABLE] = value


def parse(argv):
    parser = make_parser(__doc__)
    parser.add_argument('--delegation', required=True)
    parser.add_argument('--roster', required=True)
    parser.add_argument('--ledger', required=True)
    parser.add_argument('--session', required=True)
    parser.add_argument('--member', required=True)
    parser.add_argument('--effort-unaided', choices=LEVELS)
    parser.add_argument('--plan-request')
    parser.add_argument('--piece')
    parser.add_argument('--fixed-figure')
    parser.add_argument('--fixed-by')
    parser.add_argument('--exclude-harness', action='append', default=[])
    parser.add_argument('--exclude-model', action='append', default=[])
    parser.add_argument('--attempt', default='1')
    parser.add_argument('--pending-ledger')
    parser.add_argument('--key-from-zsh', action='store_true')
    parser.add_argument('--rows-key', default='rows')
    parser.add_argument('--name-key', default='name')
    parser.add_argument('--group-key', default='group')
    parser.add_argument('--file-key', default='file')
    parser.add_argument('--goal-key', default='declaration.goal')
    parser.add_argument('--does-key', default='declaration.does')
    parser.add_argument('--ratified-key', default='declaration-ratified')
    parser.add_argument('--file-root')
    parser.add_argument('--user', action='append')
    parser.add_argument('--work-call')
    parser.add_argument('--forms')
    parser.add_argument('--forms-key', default='builders')
    parser.add_argument('--reachable')
    parser.add_argument('--reachable-key', default='harnesses')
    parser.add_argument('--parent-harness')
    parser.add_argument('--parent-model')
    add_register_arguments(parser)
    parser.add_argument('--parent-persona')
    import stage
    stage.add_arguments(parser)
    return read_arguments(parser, argv)


def input_refusal(args):
    """Why the options cannot run together, or None."""
    planned = (args.plan_request or '').strip(), (args.piece or '').strip()
    if args.effort_unaided and any(planned):
        return 'give the unaided level one way: --effort-unaided for a delegation sent as one part, or ' \
               '--plan-request and --piece for a part of a planned delegation, not both'
    if not args.effort_unaided and not all(planned):
        return 'give the unaided level: --effort-unaided <level> for a delegation sent as one part, or ' \
               '--plan-request <id> and --piece <name> for a part of a planned delegation'
    if bool((args.fixed_figure or '').strip()) != bool((args.fixed_by or '').strip()):
        return '--fixed-figure and --fixed-by are given together: the figure, and the pipeline that fixes it'
    return None


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    args, code = parse(argv)
    if args is None:
        return code
    refusal = input_refusal(args)
    if refusal:
        return fail(1, refusal)
    delegation = Path(args.delegation)
    try:
        text = delegation.read_text(encoding='utf-8')
    except OSError as exc:
        return fail(1, 'the delegation could not be read: %s' % exc)
    part = body_of(text)
    body = full_body(text)
    if not part:
        return fail(1, 'the delegation is empty')
    try:
        scripts = ledger_scripts()
        import ledger
        kinds = [(k['name'], k['test']) for k in read_json(scripts / 'kinds.json')['kinds']]
        d1 = read_json(DECISIONS / 'd1-act.json')
        d3 = read_json(DECISIONS / 'd3-figure.json')
        d4 = read_json(DECISIONS / 'd4-effort.json')
        d5 = read_json(DECISIONS / 'd5-form.json')
        d6 = read_json(DECISIONS / 'd6-harness.json')
        d7 = read_json(DECISIONS / 'd7-model.json')
        d8 = read_json(DECISIONS / 'd8-keep.json')
        for when in KEEP_ASKED:
            outcome(d8, when)
        held = read_custody(args, body)
        eligible, excluded, rows, units, groups = read_roster(args, body, held)
        harnesses = read_reachable(args)
    except CannotRun as exc:
        return fail(2, str(exc))
    except Exception as exc:
        return fail(2, '%s: %s' % (type(exc).__name__, exc))
    pending_root = ledger.ledger_folder(args.pending_ledger or args.ledger)
    if args.effort_unaided:
        unaided_held, piece = None, None
    else:
        piece = {'plan_request': args.plan_request.strip(), 'piece': args.piece.strip(),
                 'effort_file': str(effort_file(pending_root, args.session, args.plan_request.strip()))}
        try:
            unaided_held = piece_effort(piece['effort_file'], piece['piece'])
        except ValueError as exc:
            return fail(1, str(exc))
    fixed = (args.fixed_figure or '').strip() or None
    pipeline = (args.fixed_by or '').strip() or None
    if fixed and fixed not in groups:
        return fail(1, 'the fixed figure %r is not a row of the roster %s' % (fixed, args.roster))
    parent_harness = (args.parent_harness or '').strip() or calling_harness()
    parent_model = (args.parent_model or '').strip() or 'unrecorded (no --parent-model was given)'
    barred_harnesses = set(n.strip() for n in args.exclude_harness if n.strip())
    barred_models = set(n.strip() for n in args.exclude_model if n.strip())
    offered = within_condition(harnesses, parent_model, barred_harnesses, barred_models)
    if harnesses and not offered:
        return fail(1, 'the independence condition leaves no harness on the reachable list with a model to assign')
    if not harnesses and (parent_harness in barred_harnesses or parent_model in barred_models):
        return fail(1, 'the reachable list names no harness, and the independence condition excludes the parent\'s '
                       'own harness or model, so nothing can be assigned')
    if args.key_from_zsh:
        key_from_zsh()

    commit = git_commit(delegation)
    digest = hashlib.sha256(text.encode('utf-8')).hexdigest()[:12]
    subject = 'member %s, attempt %s: %s@%s' % (args.member, args.attempt, delegation.resolve(),
                                                commit or 'sha256:%s' % digest)
    model = d1['engine']['model']
    decided_by = '%s at %s' % (d1['engine']['name'], model)
    jev = Jev(args.ledger, args.session, model)

    # The unaided level is stamped before Jev is asked anything, so its stamp precedes the effort decision's. A part of
    # a planned delegation keeps the stamp planner.py gave its piece.
    pending = {'effort_unaided': unaided_held or stamped(args.effort_unaided)}
    unaided = pending['effort_unaided']['value']
    import stage
    try:
        reading = stage.from_arguments(args)
    except CannotRun as exc:
        return fail(2, str(exc))
    records = []

    def kept(definition, mark, found):
        """Keep the record `found`, its decided_by naming the model Jev served each request since `mark`, with the
        binding of the requests asked since the last record was kept: its own decision's."""
        found['decided_by'] = served_by(definition, jev.served[mark:])
        found.update(bound_by(jev.bindings))
        jev.bindings = []
        records.append(found)

    def engine(definition):
        return '%s at %s' % (definition['engine']['name'], definition['engine']['model'])

    failures = []
    persona = None
    custody_back = False  # whether custody sends the part back to the parent as a finding
    if fixed:
        # A stage of a ratified pipeline: no act, form or persona decision; the figure is the pipeline's.
        act = None
        mark = len(jev.served)
        sent_back = stage_finding(held, fixed, pipeline)
        persona, persona_record = fixed_decision(d3, fixed, pipeline, eligible, subject, engine(d3),
                                                 reading['stage'], held, sent_back)
        kept(d3, mark, persona_record)
        if not sent_back:
            pending['triage_persona'] = stamped(fixed)
            pending['persona_facts'] = stamped({'persona': fixed, 'goal': persona['goal'], 'does': persona['does'],
                                                'fixed_by': pipeline, 'stage': reading['stage']})
            pending['chosen_by'] = stamped(FIXED_BY % pipeline)
    else:
        mark = len(jev.served)
        act, act_record = act_decision(jev, d1, kinds, part, subject, decided_by)
        kept(d1, mark, act_record)
        if act.get('failure'):
            failures.append('act decision: %s' % act['failure'])

    kind = act['kind'] if act else None
    read_as = '%s, read as %s' % (subject, kind)
    form = None
    if kind == MAKING_KIND:
        mark = len(jev.served)
        form, form_record = form_decision(jev, d5, part, read_as, engine(d5))
        kept(d5, mark, form_record)
        if form.get('failure'):
            failures.append('form decision: %s' % form['failure'])
    split = bool(act and act['split']) or bool(form and form['split'])
    if kind and not split:
        pending['kind'] = stamped(kind)
        candidates, ruled_out, extra, finding, builder = eligible, excluded, {}, None, None
        if kind == REVIEW_KIND:
            candidates, ruled_out, extra, finding = review_rule(args, eligible, excluded, groups)
        if form and form['form'] in FORMS:
            extra['form'] = form['form']
            if finding is None:
                builder, finding = form_builder(args, form['form'])
        extra['custody'] = held
        found = custody_finding(held, builder, form and form['form'], candidates, ruled_out)
        custody_back = bool(found)
        if found:
            finding = found if finding is None else '%s. %s' % (finding, found)
        mark = len(jev.served)
        persona, persona_record = persona_decision(jev, d3, part, kind, candidates, ruled_out, rows, read_as,
                                                   engine(d3), reading['stage'], units, extra=extra,
                                                   builder=builder, finding=finding)
        kept(d3, mark, persona_record)
        if persona.get('failure'):
            failures.append('persona decision: %s' % persona['failure'])
        if persona['persona']:
            pending['triage_persona'] = stamped(persona['persona'])
            pending['persona_facts'] = stamped({'persona': persona['persona'], 'goal': persona['goal'],
                                                'does': persona['does'], 'eligible': persona['eligible'],
                                                'choice': persona['choice'] and persona['choice']['probabilities'],
                                                'adequacy': persona['adequacy'], 'stage': reading['stage'],
                                                'form': form and form['form']})
            pending['chosen_by'] = stamped(CHOSEN_BY)
            if persona['below_line']:
                pending['below_line'] = stamped({'probability': persona['adequacy'], 'line': persona['line'],
                                                 'line_version': persona['line_version']})
    chosen = persona and persona['persona']

    # The harness, then the model it offers, each from the reachable list: after the persona, before the
    # effort. Where the list names none, or a decision gives none, the parent's own is passed.
    state = {'part': part, 'kind': kind or NONE_LABEL, 'persona': chosen or NONE_LABEL}
    mark = len(jev.served)
    harness, harness_record = listed_decision(jev, d6, 'harness', offered, parent_harness, state, subject,
                                              engine(d6), 'the settings list no reachable harness',
                                              barred=barred_harnesses)
    kept(d6, mark, harness_record)
    if harness.get('failure'):
        failures.append('harness decision: %s' % harness['failure'])
    models = models_of(offered, harness['pass'])
    mark = len(jev.served)
    model, model_record = listed_decision(jev, d7, 'model', models, parent_model,
                                          dict(state, harness=harness['pass']), subject, engine(d7),
                                          'the settings list no model for the harness %s' % harness['pass'],
                                          levels=dict((m['name'], levels_for(harnesses, harness['pass'], m['name']))
                                                      for m in models), barred=barred_models)
    kept(d7, mark, model_record)
    if model.get('failure'):
        failures.append('model decision: %s' % model['failure'])
    levels = levels_for(harnesses, harness['pass'], model['pass'])
    mark = len(jev.served)
    effort, effort_record = effort_decision(jev, d4, part, body, kind, chosen, unaided, subject,
                                            engine(d4), reading['stage'], harness['pass'], model['pass'], levels)
    kept(d4, mark, effort_record)
    if effort.get('failure'):
        failures.append('effort decision: %s' % effort['failure'])

    # Keep or send, asked last, after the effort, of each part the triage gives a persona. A stage is not asked: the
    # pipeline fixes its figure. Nor is a part read as none, split or the user's, or one with no persona.
    keep_definition = engine(d8)
    if fixed:
        why = None if chosen else 'custody sends the stage back to the parent as a finding'
    elif act is None or act['kind'] is None:
        why = 'the act decision read no single kind: %s' % (act and act['answer'])
    elif split:
        why = 'the part is to be split'
    elif kind == USER_KIND:
        why = "the part is the user's to decide"
    elif not chosen:
        why = 'custody sends the part back to the parent as a finding' if custody_back else \
            'no persona was chosen for the part, so it goes back to the parent'
    else:
        why = None
    if fixed and chosen:
        keep, keep_record = keep_not_asked(d8, None, subject, keep_definition, pipeline=pipeline)
    elif why:
        keep, keep_record = keep_not_asked(d8, why, subject, keep_definition)
    else:
        persona_file = next((p['file'] for p in eligible if p['name'] == chosen), None)
        facts = keep_facts(args, body, kind, chosen, reading['stage'], harness['pass'], model['pass'],
                           effort['pass'], persona_file, parent_harness, parent_model)
        mark = len(jev.served)
        keep, keep_record = keep_decision(jev, d8, part, facts, subject, keep_definition, bool(piece))
        if keep.get('failure'):
            failures.append('keep-or-send decision: %s' % keep['failure'])
    if keep_record is not None:
        if keep['asked']:
            kept(d8, mark, keep_record)
        else:
            records.append(keep_record)
    if keep['outcome'] == SENT:
        pending['kept_or_sent'] = stamped(SENT)
        pending['kept_or_sent_by'] = stamped(FIXED_BY % pipeline if fixed else CHOSEN_BY)
    if args.register:
        pending['custodians'] = stamped(list(held.get('candidates') or []))
    pending['custody_binds'] = stamped(bool(held.get('bound')))
    if piece:
        pending['plan_request'] = stamped(piece['plan_request'])
    if (args.task or '').strip():
        pending['task'] = stamped(args.task.strip())
    pending['harness_assigned'] = stamped(harness['pass'])
    pending['sender'] = stamped(sender_of(args.parent_persona))
    pending['decision_records'] = stamped(records)
    if failures:
        pending['triage_failure'] = stamped('; '.join(failures))

    # A part the act decision read as none is never dispatched: a pending file for it would be listed at the close as
    # never dispatched. A part whose act request failed is not one of these; its file holds the failure.
    read_none = act is not None and act['kind'] is None and not act.get('failure') and not act['split']
    path, skipped = None, None
    if read_none:
        skipped = 'none written: the act decision read the part as none, so it is not dispatched'
    elif split:
        why = 'the act decision read two or more kinds' if act and act['split'] else 'the form decision read both forms'
        skipped = 'none written: the part is to be split (%s), so it is not dispatched; split it and triage each ' \
                  'part' % why
    else:
        folder = Path(args.pending_ledger or args.ledger) / '.pending' / ledger.pending_name(args.session)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / ('%s.json' % ledger.pending_name('triage-%s-%s' % (args.member, args.attempt)))
        path.write_text(json.dumps(pending, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')

    shown = {'delegation': str(delegation.resolve()), 'session': args.session, 'member': args.member,
             'attempt': args.attempt, 'sender': pending['sender']['value'], 'effort_unaided': pending['effort_unaided'],
             'stage': reading, 'act': act, 'form': form, 'persona': persona, 'harness': harness, 'model': model,
             'effort': effort, 'keep': keep, 'decision_records': records, 'jev_calls': jev.calls,
             'pending_file': str(path) if path else None}
    if piece:
        shown['effort_unaided_from'] = piece
    if skipped:
        shown['no_pending_file'] = skipped
    print(json.dumps(shown, indent=1, ensure_ascii=False))
    return 3 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
