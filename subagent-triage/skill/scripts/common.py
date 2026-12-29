#!/usr/bin/env python3
"""Hold the functions the triage skill's scripts share. It is a library with no command line.

They cover finding the other two skills, reading files, the reachable list, stamps, the plan file, the team's records
and how a script fails. No script runs this module.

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
KEEP_DECISION = 'd8-keep'
NO_PERSONA = 'no-persona'  # the parent's dispatch with no persona, recorded as an override
BELOW_LINE = ', below the line'
MAP_CHOSEN = 'not asked (the forms map named the builder)'
FIXED_CHOSEN = 'not asked (the pipeline %s fixes the figure)'  # a pipeline's stage: no figure is chosen
FIXED_BY = 'fixed by the pipeline %s'
PLANNING_SKILL = 'the planning skill'  # who chose: the triage's own answer
DISPATCHING_AGENT = 'the dispatching agent'  # who chose: the parent, by an override or its own act
KEPT, SENT = 'kept', 'sent'  # a part's outcome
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


def split_write_set(body):
    """(the body less its `## Write set` section, the section's paths or None where it has none or says `none`)."""
    lines = body.splitlines()
    for start, line in enumerate(lines):
        if line.strip().lower() == '## write set':
            break
    else:
        return body, None
    end = next((i for i in range(start + 1, len(lines)) if lines[i].lstrip().startswith('#')), len(lines))
    paths = [line.strip() for line in lines[start + 1:end]
             if line.strip() and not line.strip().startswith(('```', '<!--'))]
    rest = '\n'.join(lines[:start] + lines[end:])
    return rest, (None if paths == ['none'] or not paths else paths)


MEMORY_INDEX_KEY = 'memory_index'  # the ledger folder's config.json: the memory index, read against the persona file
DEFAULT_MEMORY_INDEX = 'index.md'


def memory_index(ledger_folder, persona_file):
    """(the path of a persona's memory index, whether a file stands there), found as the brief finds it: the path the
    setting memory_index in the ledger folder's config.json names, read against the persona file's folder; with no
    path set, `index.md` there. A config.json that cannot be read counts as one that names no path."""
    try:
        config = json.loads((Path(ledger_folder) / 'config.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        config = {}
    named = config.get(MEMORY_INDEX_KEY) if isinstance(config, dict) else None
    relative = named.strip() if isinstance(named, str) and named.strip() else DEFAULT_MEMORY_INDEX
    looked = Path(os.path.normpath(str(Path(persona_file).parent / os.path.expanduser(relative))))
    return looked, looked.is_file()


# ---------------------------------------------------------------------------
# The reachable list: the harnesses and models a dispatch may go to
# ---------------------------------------------------------------------------

REACHABLE_KEY = 'reachable'  # the ledger folder's config.json: the reachable list, read against that folder
NO_REACHABLE = 'no reachable list'  # why there is none, where neither the option nor the setting names one


def add_reachable_arguments(made):
    """The options that name a reachable list, where it holds its harnesses, and the parent's own harness."""
    made.add_argument('--reachable')
    made.add_argument('--reachable-key', default='harnesses')
    made.add_argument('--parent-harness')


def reachable_path(args, ledger_folder):
    """(the path of the reachable list or None, why there is none): the path --reachable names, else the one the
    setting `reachable` in the ledger folder's config.json names, read against that folder. A config.json that stands
    and cannot be read, a broken link or a folder among them, names no list, and the reason says so."""
    if args.reachable:
        return args.reachable, None
    path = Path(ledger_folder) / 'config.json'
    if not os.path.lexists(str(path)):
        return None, NO_REACHABLE
    try:
        config = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(config, dict):
            raise ValueError('it holds no JSON object')
    except (OSError, ValueError) as exc:
        return None, '%s, since %s could not be read (%s)' % (NO_REACHABLE, path, exc)
    named = config.get(REACHABLE_KEY)
    if named is None:
        return None, NO_REACHABLE
    if not isinstance(named, str) or not named.strip():
        raise CannotRun('%s names the reachable list by %r, which is no path' % (path, named))
    return str(Path(ledger_folder) / os.path.expanduser(named.strip())), None


def read_reachable(args, ledger_folder):
    """(the reachable list as [{name, description, models: [{name, description, levels}]}], None); or ([], why
    there is none) where none is named. A list that is named and cannot be read, or a harness or model with no name,
    stops the script."""
    source, why = reachable_path(args, ledger_folder)
    if source is None:
        return [], why
    try:
        data = read_structured(source)
    except CannotRun:
        raise
    except Exception as exc:
        raise CannotRun('the reachable list %s could not be read: %s: %s' % (source, type(exc).__name__, exc))
    rows = data if isinstance(data, list) else dig(data, args.reachable_key) if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise CannotRun('the reachable list %s holds no list at %r' % (source, args.reachable_key))

    def named(row, what):
        name = row.get('name') if isinstance(row, dict) else None
        if not isinstance(name, str) or not name.strip():
            raise CannotRun('the reachable list %s holds a %s with no name' % (source, what))
        return name.strip(), ' '.join(str(row.get('description') or '').split())

    out = []
    for row in rows:
        name, description = named(row, 'harness')
        models = []
        for entry in row.get('models') or []:
            model, text = named(entry, 'model')
            levels = entry.get('levels')
            if levels is not None and (not isinstance(levels, list) or not all(isinstance(x, str) for x in levels)):
                raise CannotRun('the reachable list %s gives %s levels that are not a list of names' % (source, model))
            models.append({'name': model, 'description': text, 'levels': levels})
        out.append({'name': name, 'description': description, 'models': models})
    return out, None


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


def calling_harness():
    found = [harness for name, harness in (('CLAUDE_CODE_SESSION_ID', 'claude-code'), ('CODEX_THREAD_ID', 'codex'))
             if os.environ.get(name)]
    if len(found) == 1:
        return found[0]
    return 'unrecorded (none of CLAUDE_CODE_SESSION_ID, CODEX_THREAD_ID is set)' if not found else \
        'unrecorded (more than one harness session variable is set)'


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


# The planner's own hop: from the plan request to the parent, of this kind. A member's hop is `return` or `synthesis`.
PLAN_HOP = 'plan'


def planner_hop(plan):
    """The plan's hop of the planner's own, or None where the plan lists none."""
    found = [hop for hop in plan.get('hops') or [] if isinstance(hop, dict) and hop.get('kind') == PLAN_HOP]
    return found[0] if found else None


def planner_not_cited(plan):
    """Whether a closed plan marked the planner's hop not cited. A plan with no planner's hop marked none."""
    hop = planner_hop(plan) if isinstance(plan, dict) else None
    return hop is not None and hop.get('cited') is False


def last_closed(folders, pattern, exclude=None, before=None):
    """(the path and plan of the most recent closed plan with this pattern under `folders`, or (None, None)). Each
    folder is searched for JSON files, subfolders included; a folder that does not exist holds none. `exclude` is a
    path left out, such as the plan being written or closed. Where `before` is a stamp, only a plan closed before it
    counts. Most recent is by `closed_at`, read by the ledger skill's ledger.parse_time(), then by path."""
    import ledger

    def moment(stamp):
        read = ledger.parse_time(stamp)
        return read.replace(tzinfo=datetime.timezone.utc) if read is not None and read.tzinfo is None else read

    limit = moment(before) if before else None
    found = []
    for folder in folders:
        if not Path(folder).is_dir():
            continue
        for path in sorted(Path(folder).rglob('*.json')):
            if exclude is not None and path.resolve() == Path(exclude).resolve():
                continue
            try:
                data = json.loads(path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            if not is_plan(data) or data.get('pattern') != pattern:
                continue
            closed = moment(data.get('closed_at'))
            if closed is None or (limit is not None and closed >= limit):
                continue
            found.append((closed, str(path), data))
    if not found:
        return None, None
    found.sort(key=lambda item: (item[0], item[1]))
    return found[-1][1], found[-1][2]


def effort_file(folder, session, request):
    """The path of the parent's unaided effort file for plan request `request`, in the session's pending folder of
    the ledger folder `folder`. The ledger skill's scripts must be on the import path."""
    import ledger
    return Path(folder) / '.pending' / ledger.pending_name(session) / (
        '%s%s' % (ledger.pending_name(EFFORT_PREFIX + request), EFFORT_SUFFIX))


def act_kinds():
    """The act kinds the ledger's kinds.json names, in its order. The ledger skill is found first."""
    scripts = ledger_scripts()
    return [entry['name'] for entry in read_json(scripts / 'kinds.json')['kinds']]


def read_effort_file(path):
    """The unaided effort file's data at `path`, a JSON object; or raises ValueError saying why there is none."""
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except OSError as exc:
        raise ValueError('the unaided effort file %s could not be read: %s' % (path, exc))
    except ValueError as exc:
        raise ValueError('the unaided effort file %s is not JSON: %s' % (path, exc))
    if not isinstance(data, dict):
        raise ValueError('the unaided effort file %s is not a JSON object' % path)
    return data


def find_effort_file(folder, request):
    """The unaided effort file for plan request `request` in any session's pending folder of the ledger folder
    `folder`, or None where none is found. A plan request is unique, so it names one file. Raises ValueError where
    more than one session's folder holds one. The ledger skill's scripts must be on the import path."""
    import ledger
    name = '%s%s' % (ledger.pending_name(EFFORT_PREFIX + request), EFFORT_SUFFIX)
    found = sorted((Path(folder) / '.pending').glob('*/%s' % name))
    if len(found) > 1:
        raise ValueError('more than one unaided effort file names the plan request %s: %s'
                         % (request, ', '.join(str(p) for p in found)))
    return found[0] if found else None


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


def named_request(row):
    """The plan request a part's record names, copied from its pending triage file, or None where it names none."""
    found = value_of(row, 'plan_request')
    return found if text(found) and not found.startswith('unrecorded (') else None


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


# ---------------------------------------------------------------------------
# A part's pending triage file, as the keep, its overrides, the dispatch check and the close read it
# ---------------------------------------------------------------------------

def records_of(data, question):
    """The decision records a pending file's data holds for `question`, in order."""
    held = data.get('decision_records')
    return [r for r in (held.get('value') if isinstance(held, dict) else None) or []
            if isinstance(r, dict) and r.get('question') == question]


BY_OVERRIDE, BY_DECISION = 'override', 'decision'


def recorded_level(held):
    """(level, source): the effort level recorded for a part, and whether an override or the decision gave it. `held` is
    a pending triage file's data or a dispatch record, which hold the two values alike. The level is the last effort
    override's, as written; else the one the last no-persona override records, where it records one; else the effort
    decision's, where that is a level; else None, with no source. The dispatch check and the close both read it here,
    so the two agree."""
    if not isinstance(held, dict):
        return None, None
    entries = [o for o in value_of(held, 'overrides') or [] if isinstance(o, dict)]
    chosen = [o for o in entries if o.get('decision') == EFFORT_DECISION]
    if chosen:
        return chosen[-1].get('level_passed'), BY_OVERRIDE
    unnamed = [o for o in entries if o.get('decision') == NO_PERSONA]
    if unnamed and unnamed[-1].get('level_passed'):
        return unnamed[-1]['level_passed'], BY_OVERRIDE
    found = records_of(held, EFFORT_DECISION)
    answer = found[-1].get('answer') if found else None
    return (answer, BY_DECISION) if answer in LEVELS else (None, None)
