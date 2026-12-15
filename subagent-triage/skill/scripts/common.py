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
# The custodian register
# ---------------------------------------------------------------------------

CUSTODIAN_RULE = 'the part works on a unit the register records against other personas only'
# Why custody sends a part back to the parent as a finding where no keep may take its place: the form's builder, or a
# stage's pipeline figure, is not a custodian of every unit the part works on. The custody record names it at
# `sends_back`.
BUILDER_RULE = "the form's builder is not a custodian"
PIPELINE_RULE = "the pipeline's figure is not a custodian"
NO_REGISTER = 'none: no register was read, so no part is bound'
READ_ONLY = 'none: the part has no write set, and custody reaches only a part that would change a capability'
REPOSITORIES_KEY = 'repositories'


def add_register_arguments(made):
    """The options that name a custodian register, where its rows keep each unit and its custodian, the settings file
    that holds the repository-names setting, the folder the register's units are read from and the repository a
    part's write set is read against, as decide.py takes them."""
    made.add_argument('--register')
    made.add_argument('--register-rows-key', default='rows')
    made.add_argument('--unit-key', default='unit')
    made.add_argument('--custodian-key', default='custodian')
    made.add_argument('--register-keys')
    made.add_argument('--unit-root')
    made.add_argument('--repository')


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


def canonical(path):
    """The canonical path: absolute, `~` expanded and every symbolic link resolved, as the worktree check compares
    paths. A path still to be created resolves as far as it exists."""
    return os.path.realpath(os.path.expanduser(str(path)))


def unit_root(args):
    """The folder the register's units are read from: --unit-root, else the current folder."""
    return canonical(args.unit_root or os.getcwd())


def write_root(args):
    """The folder a write set's relative paths are read from: --repository, else the top folder of the git working
    tree the current folder lies in, else the current folder."""
    if args.repository:
        return canonical(args.repository)
    return canonical(git_top(os.getcwd()) or os.getcwd())


def git_top(folder):
    """The top folder of the git working tree `folder`, or the nearest folder above it that exists, lies in; or None
    where it lies in none."""
    import subprocess
    probe = Path(folder)
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    probe = probe if probe.is_dir() else probe.parent
    try:
        done = subprocess.run(['git', '-C', str(probe), 'rev-parse', '--show-toplevel'], capture_output=True,
                              text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 and done.stdout.strip() else None


def read_repository_names(args, root):
    """[(name, canonical folder)] from the repository-names setting: the object at `repositories` in the settings
    file --register-keys names, mapping each name the register's units use for a repository to the list of local
    folders it stands for, each read against `root`. A folder may stand for more than one name. [] where no file is
    named or it holds no such object. A file that cannot be read, or a setting that is not names mapped to lists of
    folders, cannot run."""
    if not args.register_keys:
        return []
    try:
        data = read_structured(args.register_keys)
    except CannotRun:
        raise
    except Exception as exc:
        raise CannotRun('the settings file %s could not be read: %s: %s' % (args.register_keys, type(exc).__name__,
                                                                            exc))
    names = data.get(REPOSITORIES_KEY) if isinstance(data, dict) else None
    if names is None:
        return []
    if not isinstance(names, dict) or not all(
            isinstance(name, str) and name.strip() and isinstance(folders, list) and folders and all(
                isinstance(folder, str) and folder.strip() for folder in folders) for name, folders in names.items()):
        raise CannotRun('the settings file %s holds no repository names at %r: give each name a list of the local '
                        'folders it stands for' % (args.register_keys, REPOSITORIES_KEY))
    return [(name.strip().rstrip('/'), canonical(os.path.join(root, folder.strip())))
            for name, folders in names.items() for folder in folders]


def forms_of(path, names):
    """Every form a canonical path is compared under: the path itself, and, for each name whose folder holds it, the
    name joined to the rest of the path."""
    found = [path]
    for name, folder in names:
        if path == folder:
            found.append(name)
        elif path.startswith(folder.rstrip(os.sep) + os.sep):
            found.append(name + '/' + path[len(folder.rstrip(os.sep)) + 1:].replace(os.sep, '/'))
    return found


def unit_paths(unit, root, names):
    """The canonical paths that exist for a register unit: the unit read against `root`, and, where it begins with a
    repository name, the rest of it read in each folder that name stands for. [] for a unit that is no path."""
    found = []
    for name, folder in names:
        if unit.startswith(name + '/'):
            found.append(os.path.join(folder, unit[len(name) + 1:]))
    found.append(os.path.join(root, unit))
    out = []
    for path in found:
        if os.path.exists(path) and canonical(path) not in out:
            out.append(canonical(path))
    return out


IMPORT_LINE = re.compile(r'^\s*(?:from\s+\.*([A-Za-z_]\w*)[\w.]*\s+import|import\s+([A-Za-z_]\w*))', re.MULTILINE)


def imported_names(path):
    """The first name of each module the Python file at `path` imports, read from its import lines; for a relative
    import with no module (`from . import x`), each name it imports."""
    import ast
    text = Path(path).read_text(encoding='utf-8', errors='replace')
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return [a or b for a, b in IMPORT_LINE.findall(text)]
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [alias.name.split('.')[0] for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                found.append(node.module.split('.')[0])
            elif node.level:
                found += [alias.name for alias in node.names]
    return found


def unit_reach(path):
    """[(canonical path, whether it is a folder)] a unit at the canonical `path` reaches. A `SKILL.md` reaches the
    folder that holds it, subfolders included; a folder reaches itself; a Python script reaches its own file and each
    module in its own folder that it imports, directly or through another such module; any other file reaches
    itself alone."""
    if os.path.isdir(path):
        return [(path, True)]
    if os.path.basename(path) == 'SKILL.md':
        return [(os.path.dirname(path), True)]
    if not path.endswith('.py'):
        return [(path, False)]
    folder, reached, todo = os.path.dirname(path), [path], [path]
    while todo:
        for name in imported_names(todo.pop()):
            module = canonical(os.path.join(folder, name + '.py'))
            if os.path.isfile(module) and module not in reached:
                reached.append(module)
                todo.append(module)
    return [(module, False) for module in reached]


def units_named(text, register):
    """The register's units the text names, in register order. A unit is named where it stands whole: no path
    character joins it on either side, so an absolute path ending in the unit, or the unit with a suffix, is not it."""
    return [unit for unit in register or {}
            if re.search(r'(?<![\w/.~-])' + re.escape(unit) + r'(?![\w/~-])(?!\.\w)', text)]


def custody(register, write_set, text, root, write_from, names, register_path):
    """What custody reads for one part: the units it works on and their custodians, by exact rule.

    `register` is read_register()'s {unit: [custodian]}, or None where none was read: then no part is bound. A part
    with no write set (`write_set` None) changes no capability, so no unit binds it. A writer works on a unit where
    one of its write-set paths (read against `write_from` unless absolute) lies within the unit's reach
    (unit_reach()) or holds that reach or any part of it, or where its text names the unit, standing whole
    (units_named()). Paths are compared by their canonical forms, each also under every repository name (`names`)
    whose folder holds it. A unit that exists, and
    whose every path lies in no git repository, is listed under `no_repository`. The candidates are the personas
    recorded against every unit the part works on, in the first unit's order."""
    if register is None:
        return {'register': NO_REGISTER, 'bound': False}
    out = {'register': str(register_path), 'writer': write_set is not None}
    if write_set is None:
        out.update(units=[], bound=False, reason=READ_ONLY)
        return out
    written = []
    for line in write_set:
        path = os.path.expanduser(line.strip())
        written.append(forms_of(canonical(path if os.path.isabs(path) else os.path.join(write_from, path)), names))
    reached_by, targets = {}, {}
    for unit in register:
        targets[unit] = unit_paths(unit, root, names)
        reach = [(form, folder) for target in targets[unit] for found, folder in unit_reach(target)
                 for form in forms_of(found, names)]
        if any(form == held or (folder and form.startswith(held + '/')) or held.startswith(form.rstrip('/') + '/')
               for forms in written for form in forms for held, folder in reach):
            reached_by[unit] = 'write set'
    for unit in units_named(text, register):
        reached_by[unit] = 'write set and text' if unit in reached_by else 'text'
    units = [unit for unit in register if unit in reached_by]
    candidates = [name for name in (register[units[0]] if units else [])
                  if all(name in register[unit] for unit in units)]
    out.update(units=units, reached_by=dict((unit, reached_by[unit]) for unit in units),
               custodians=dict((unit, list(register[unit])) for unit in units), bound=bool(units),
               candidates=candidates if units else None,
               no_repository=[unit for unit in units if targets[unit] and not any(git_top(path)
                                                                                    for path in targets[unit])])
    return out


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
    override's, as written; else the effort decision's, where that is a level; else None, with no source. The dispatch
    check and the close both read it here, so the two agree."""
    if not isinstance(held, dict):
        return None, None
    chosen = [o for o in value_of(held, 'overrides') or [] if isinstance(o, dict)
              and o.get('decision') == EFFORT_DECISION]
    if chosen:
        return chosen[-1].get('level_passed'), BY_OVERRIDE
    found = records_of(held, EFFORT_DECISION)
    answer = found[-1].get('answer') if found else None
    return (answer, BY_DECISION) if answer in LEVELS else (None, None)


def custody_record(data):
    """The custody record the file's last persona record holds (its exact evidence's `custody`), or None."""
    found = records_of(data, PERSONA_DECISION)
    exact = found[-1].get('exact_evidence') if found else None
    held = exact.get('custody') if isinstance(exact, dict) else None
    return held if isinstance(held, dict) else None


def parent_outside_custody(data, held=None):
    """Why custody restrains the parent's keep of the part, or None: the part works on units the register records,
    and the parent's own persona, the file's `sender`, is not among the custodians of every one. Where the sender is
    unrecorded, the parent is no custodian. The comparison chooses no figure; no decision reads it."""
    held = custody_record(data) if held is None else held
    binds = value_of(data, 'custody_binds')
    if binds is None and isinstance(held, dict):
        binds = held.get('bound')
    if not binds:
        return None
    custodians = value_of(data, 'custodians')
    if not isinstance(custodians, list):
        custodians = (held or {}).get('candidates') or []
    sender = value_of(data, 'sender')
    if text(sender) and not sender.startswith('unrecorded (') and sender in custodians:
        return None
    units = (held or {}).get('units') or []
    kept_by = (held or {}).get('custodians') or {}
    named = '; '.join('%s, kept by %s' % (unit, ' and '.join(kept_by.get(unit) or [])) for unit in units)
    who = sender if text(sender) and not sender.startswith('unrecorded (') else 'the parent, which gave no persona,'
    return '%s is not a custodian of every unit the part works on (%s): custody binds the part, so it goes only to ' \
           'one of %s, and is never kept' % (who, named or 'units the register records', ', '.join(custodians) or
                                             'no persona')
