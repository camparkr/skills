#!/usr/bin/env python3
"""Hold the functions the triage skill's scripts share. It is a library with no command line.

They cover finding the other two skills, reading files, the custodian register, stamps, the plan file, the team's
records and how a script fails. No script runs this module.

Each function here has one home. A script that needs one imports this module and calls it here; no script keeps a
copy. Dependence runs one way: the triage calls the return skill's functions and the ledger skill's, and neither of
those calls the triage's. So the ledger skill is found by the return skill's ledger_lookup.py, every command line is
read by the return skill's arguments.py, and every stamp is read by the ledger skill's ledger.parse_time(). Standard
library only, besides PyYAML where a file is YAML or carries front matter.
"""

import datetime
import json
import os
import re
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent

LEVELS = ('low', 'medium', 'high', 'xhigh', 'max')  # the levels the Agent tool offers
EFFORT_DECISION = 'd4-effort'
PERSONA_DECISION = 'd3-figure'
FORM_DECISION = 'd5-form'
HARNESS_DECISION = 'd6-harness'
MODEL_DECISION = 'd7-model'
NO_PERSONA = 'no-persona'  # the parent's dispatch with no persona, recorded as an override
BELOW_LINE = ', below the line'
MAP_CHOSEN = 'not asked (the forms map named the builder)'
FIXED_CHOSEN = 'not asked (the pipeline %s fixes the figure)'  # a pipeline's stage: no figure is chosen
FIXED_BY = 'fixed by the pipeline %s'
# An absolute path: `~/` and one name or more, a drive letter, or `/` and at least two names. A word of one name
# after `/`, such as a quoted slash command (`/dry-run`), is not read as a path. A path starts at the start of a line
# or after a space, a backtick or an opening bracket: one that follows a quotation mark is quoted text, not a path the
# task names. A bar ends a path, so a pattern of paths joined by bars, such as `/a/|/b/`, is not read as one path.
ABSOLUTE_PATH = re.compile(r'(?:(?<=[\s`(<\[])|^)(~/[^\s`\'"<>()\[\]{}|]+|/[^\s`\'"<>()\[\]{}/|]+/[^\s`\'"<>()\[\]{}|]*'
                           r'|[A-Za-z]:[\\/][^\s`\'"<>()\[\]{}|]+)', re.MULTILINE)


class CannotRun(Exception):
    pass


def fail(code, text):
    print(json.dumps({'error': text}, ensure_ascii=False))
    return code


def parser(doc):
    """An argument parser whose --help prints the script's docstring `doc`, which names each of its exit codes: the
    return skill's arguments.parser()."""
    return _arguments().parser(doc)


def read_arguments(made, argv):
    """(the arguments, None); or (None, the exit code) where the parser `made` stopped, by the return skill's
    arguments.read(), the rule's one home: 0 after --help has printed the usage and the docstring, and 1 for an
    argument it cannot read, with the triage's error object on standard output. Every script of this skill exits
    alike on these."""
    args, code = _arguments().read(made, argv)
    if code == 1:
        return None, fail(1, 'the arguments could not be read')
    return args, code


def _arguments():
    """The return skill's arguments.py, found as return_scripts() finds the skill. Where the skill or its
    arguments.py is not found, the script cannot run: it prints the error object and exits 2."""
    try:
        folder = return_scripts()
        try:
            import arguments
        except ImportError:
            raise CannotRun('the return skill at %s holds no arguments.py, which reads the command line' % folder)
    except CannotRun as exc:
        raise SystemExit(fail(2, str(exc)))
    return arguments


# ---------------------------------------------------------------------------
# Finding the return skill, and the ledger skill through it
# ---------------------------------------------------------------------------

def beside(name):
    """The places the skill `name` may keep its scripts folder beside this skill, in the order tried: one for each
    layout the skills ship in. camparkr/skills keeps each skill's runtime folder as <root>/<skill>/skill/; an install
    as <skills>/<skill>/. Read from where this skill sits once links are resolved."""
    return [SKILL.parent.parent / name / 'skill' / 'scripts', SKILL.parent / name / 'scripts']


def return_scripts():
    """The return skill's scripts folder: SUBAGENT_RETURN_SCRIPTS, else the first place beside this skill
    (beside()) that holds output_section.py, with references/brief-instruction.md beside the folder."""
    named = os.environ.get('SUBAGENT_RETURN_SCRIPTS')
    tried = [Path(named)] if named else []
    tried += beside('subagent-return')
    for folder in tried:
        if (folder / 'output_section.py').is_file() and \
                (folder.parent / 'references' / 'brief-instruction.md').is_file():
            if str(folder) not in sys.path:
                sys.path.insert(0, str(folder))
            return folder
    raise CannotRun('output_section.py and references/brief-instruction.md not found at %s'
                    % ', '.join(str(p) for p in tried))


def ledger_scripts(variable='SUBAGENT_LEDGER_SCRIPTS'):
    """The ledger skill's scripts folder, put on the import path: the folder $variable names, else the first place
    beside this skill that holds ledger.py and kinds.json, as the return skill's ledger_lookup.py looks. With
    `variable` None, only the places beside this skill. The return skill is found first (return_scripts())."""
    folder = return_scripts()
    try:
        import ledger_lookup
    except ImportError:
        raise CannotRun('the return skill at %s holds no ledger_lookup.py, which finds the ledger skill' % folder)
    found = ledger_lookup.ledger_scripts(SKILL, variable)
    if found is None:
        raise CannotRun('ledger.py and kinds.json not found at %s'
                        % ', '.join(str(p) for p in ledger_lookup.ledger_places(SKILL, variable)))
    return found


# ---------------------------------------------------------------------------
# Reading files
# ---------------------------------------------------------------------------

def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def read_structured(path):
    """A JSON or YAML file. YAML needs PyYAML."""
    text = Path(path).read_text(encoding='utf-8')
    try:
        return json.loads(text)
    except ValueError:
        pass
    try:
        import yaml
    except ImportError:
        raise CannotRun('%s is not JSON, and PyYAML is not installed to read it as YAML' % path)
    return yaml.safe_load(text)


def frontmatter(path):
    text = Path(path).read_text(encoding='utf-8')
    if not text.startswith('---'):
        return {}
    end = text.find('\n---', 3)
    if end == -1:
        return {}
    try:
        import yaml
    except ImportError:
        raise CannotRun('PyYAML is not installed to read the frontmatter of %s' % path)
    data = yaml.safe_load(text[3:end])
    return data if isinstance(data, dict) else {}


def dig(data, dotted):
    """The value at a dotted key path, or None. A key holding a dot is tried whole before it is split."""
    if not dotted:
        return data
    if isinstance(data, dict) and dotted in data:
        return data[dotted]
    head, _, rest = dotted.partition('.')
    if not rest or not isinstance(data, dict) or head not in data:
        return None
    return dig(data[head], rest)


def full_body(text):
    if text.startswith('---'):
        end = text.find('\n---', 3)
        if end != -1:
            text = text[end + 4:]
    return text.strip()


# ---------------------------------------------------------------------------
# The custodian register
# ---------------------------------------------------------------------------

def add_register_arguments(made):
    """The options that name a custodian register and where its rows keep each unit and its custodian, as decide.py
    takes them."""
    made.add_argument('--register')
    made.add_argument('--register-rows-key', default='rows')
    made.add_argument('--unit-key', default='unit')
    made.add_argument('--custodian-key', default='custodian')


def read_register(args):
    """{unit: [custodian, ...]} from the register --register names, or None where it names none."""
    if not args.register:
        return None
    try:
        data = read_structured(args.register)
    except (OSError, ValueError) as exc:
        raise CannotRun('the register %s could not be read: %s' % (args.register, exc))
    except CannotRun:
        raise
    except Exception as exc:
        raise CannotRun('the register %s could not be read: %s: %s' % (args.register, type(exc).__name__, exc))
    rows = data if isinstance(data, list) else dig(data, args.register_rows_key) if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise CannotRun('the register %s holds no list at %r' % (args.register, args.register_rows_key))
    held = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        unit, custodian = dig(row, args.unit_key), dig(row, args.custodian_key)
        if isinstance(unit, str) and unit.strip() and isinstance(custodian, str) and custodian.strip():
            held.setdefault(unit.strip(), [])
            if custodian.strip() not in held[unit.strip()]:
                held[unit.strip()].append(custodian.strip())
    return held


# ---------------------------------------------------------------------------
# Stamps
# ---------------------------------------------------------------------------

def stamp():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%fZ')


def stamped(value):
    return {'value': value, 'stamped_at': stamp()}


# ---------------------------------------------------------------------------
# The plan file
# ---------------------------------------------------------------------------

PLANNER_PREFIX = 'planner-'
# The parent's unaided effort for each piece of a planned delegation: unaided-<plan request>.effort, beside the
# planner's pending file. Every file the ledger's captures read or remove there ends in `.json`, by name or by pattern
# (planner-*.json, triage-*, check-*, disposition-*, resume-*, join-*, and *.json for the Codex and OpenCode
# captures), so a name ending in `.effort` matches none of them: no capture takes it, and none removes it.
EFFORT_PREFIX = 'unaided-'
EFFORT_SUFFIX = '.effort'
ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]*$')
MEMBER_KEYS = ('member', 'attempt', 'part', 'act_kind', 'persona', 'brief', 'repository', 'write_set',
               'redispatch_reason')


def text(value):
    return isinstance(value, str) and value.strip() != ''


def new_request_id():
    return 'plan-%s' % uuid.uuid4().hex[:12]


def write_json(path, data, exclusive=False):
    path = Path(path)
    body = json.dumps(data, indent=1, ensure_ascii=False) + '\n'
    if exclusive:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(str(path), 'x', encoding='utf-8') as handle:
            handle.write(body)
        return
    writing = path.with_name(path.name + '.writing')
    writing.write_text(body, encoding='utf-8')
    os.replace(str(writing), str(path))


def is_plan(data):
    return isinstance(data, dict) and all(key in data for key in ('plan_request', 'pattern', 'members', 'hops'))


def effort_file(folder, session, request):
    """The path of the parent's unaided effort file for plan request `request`, in the session's pending folder of
    the ledger folder `folder`. The ledger skill's scripts must be on the import path."""
    import ledger
    return Path(folder) / '.pending' / ledger.pending_name(session) / (
        '%s%s' % (ledger.pending_name(EFFORT_PREFIX + request), EFFORT_SUFFIX))


def piece_effort(path, piece):
    """The stamped unaided effort, {value, stamped_at}, the effort file at `path` holds for `piece`; or raises
    ValueError saying why there is none."""
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except OSError as exc:
        raise ValueError('the unaided effort file %s could not be read: %s' % (path, exc))
    except ValueError as exc:
        raise ValueError('the unaided effort file %s is not JSON: %s' % (path, exc))
    pieces = data.get('pieces') if isinstance(data, dict) else None
    held = pieces.get(piece) if isinstance(pieces, dict) else None
    if not isinstance(held, dict) or held.get('value') not in LEVELS or not text(held.get('stamped_at')):
        raise ValueError('the unaided effort file %s holds no stamped level for the piece %r: it holds %s'
                         % (path, piece, ', '.join(sorted(pieces)) if isinstance(pieces, dict) and pieces
                            else 'no piece'))
    return {'value': held['value'], 'stamped_at': held['stamped_at']}


# ---------------------------------------------------------------------------
# The team's records, as the close reads them
# ---------------------------------------------------------------------------

PLANNER_MARK = "unrecorded (the planner's own dispatch"
# The plan request the capture writes into the planner's dispatch record: "..., plan request <id>: ...".
PLANNER_REQUEST = re.compile(r'plan request ([A-Za-z0-9][A-Za-z0-9._-]*)')
REFUSED_CLASS = 'refused_by_check'


def value_of(row, name):
    held = row.get(name)
    return held.get('value') if isinstance(held, dict) else None


def summary(row):
    return {'call_id': row.get('call_id'), 'member': row.get('member'), 'attempt': row.get('attempt'),
            'persona': row.get('persona-name'), 'dispatched_at': row.get('dispatched_at')}


def ledger_rows(folder, session):
    import ledger
    path = Path(ledger._session_file(folder, session))
    if not path.is_file():
        return []
    rows = []
    for line in ledger.read_text(path, errors='replace').splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def planner_request(row):
    """The plan request a planner's dispatch record names, or None where the record is no planner's or names none."""
    member = str(row.get('member', ''))
    if not member.startswith(PLANNER_MARK):
        return None
    found = PLANNER_REQUEST.search(member)
    return found.group(1) if found else None


def outside_reason(row):
    """Why a parent's dispatch whose member the plan names at no attempt is outside the plan, or None where its record
    gives no reason. The reason is the triage's own record: a stamped `chosen_by`, which decide.py writes for every
    part whose figure it chose or a pipeline fixed, and override.py for every part the parent sent another way. Where
    the dispatch's d3-figure record names `fixed_by`, the figure is a pipeline's, and the stage is sent as one part,
    outside any plan. Otherwise the part was triaged on its own: a delegation sent as one part, or a part of another
    plan, which the record does not tell apart, since neither record names a plan."""
    chosen = value_of(row, 'chosen_by')
    if not text(chosen) or chosen.startswith('unrecorded ('):
        return None
    found = [r for r in value_of(row, 'decision_records') or []
             if isinstance(r, dict) and r.get('question') == PERSONA_DECISION]
    basis = found[-1].get('uncertainty_basis') if found else None
    pipeline = basis.get('fixed_by') if isinstance(basis, dict) else None
    if text(pipeline):
        return 'the pipeline %s fixes its figure (chosen_by: %s): a stage sent as one part, outside any plan' % (
            pipeline, chosen)
    return 'triaged as a part of its own (chosen_by: %s), and the plan names no member %s: a delegation sent as one ' \
           'part, or a part of another plan' % (chosen, row.get('member'))


def sort_dispatches(plan, rows):
    """(the parent's subagent dispatches sorted against the plan, the returns by call id, the dispatches counted
    against it). A member's dispatch counts from the plan's written_at on. The planner's own runs before the plan is
    written, so it is matched to the plan by the plan request its record names, whatever its time, and a planner's
    dispatch naming another plan's request is left out. A planner's dispatch naming no request, or a plan with none,
    keeps the time rule.

    A parent's dispatch whose member the plan names at no attempt, and whose record gives the triage's reason for it
    (outside_reason()), is outside the plan: listed under `outside_plan` with that reason, its record kept in
    `outside_rows`, and neither matched nor counted against the plan. A dispatch of a member the plan names, at an
    attempt it does not list, and one whose member the plan does not name and whose record gives no reason, are
    `not_in_plan`."""
    import ledger
    start = ledger.parse_time(plan.get('written_at'))
    returns = {}
    for row in rows:
        if row.get('record') == 'return' and isinstance(row.get('call_id'), str):
            returns[row['call_id']] = row
    entries = set((m.get('member'), m.get('attempt', 1)) for m in plan.get('members') or [])
    members = set(member for member, _ in entries)
    out = {'planned': {}, 'not_in_plan': [], 'outside_plan': [], 'outside_rows': [], 'planner': [], 'members_own': [],
           'refused': [], 'no_persona': [], 'resumptions_left_out': 0}
    parents = []
    for row in rows:
        if row.get('record') != 'dispatch' or row.get('route') != 'subagent':
            continue
        named = planner_request(row)
        if named is not None and text(plan.get('plan_request')):
            if named != plan['plan_request']:
                continue
        else:
            sent = ledger.parse_time(row.get('dispatched_at'))
            if start is not None and (sent is None or sent < start):
                continue
        continues = row.get('continues_call_id')
        if isinstance(continues, str) and not continues.startswith('unrecorded ('):
            out['resumptions_left_out'] += 1
            continue
        caller = row.get('caller', 'parent')
        if caller != 'parent':
            out['members_own'].append(summary(row))
            continue
        if str(row.get('member', '')).startswith(PLANNER_MARK):
            out['planner'].append(summary(row))
            continue
        returned = returns.get(row.get('call_id'))
        reason = returned.get('outcome_reason') if isinstance(returned, dict) else None
        if isinstance(reason, dict) and reason.get('class') == REFUSED_CLASS:
            out['refused'].append(summary(row))
            continue
        why = outside_reason(row) if row.get('member') not in members else None
        if why is not None:
            out['outside_plan'].append(dict(summary(row), reason=why))
            out['outside_rows'].append(row)
            continue
        if str(row.get('persona-name', '')).startswith('unrecorded ('):
            out['no_persona'].append(summary(row))
        key = (row.get('member'), row.get('attempt'))
        if key in entries:
            out['planned'][key] = row
        else:
            out['not_in_plan'].append(summary(row))
        parents.append(row)
    return out, returns, parents
