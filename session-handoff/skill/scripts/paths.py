#!/usr/bin/env python3
"""The repository root, found one way, and the one table every close script builds its paths from.

    python3 paths.py      print the root and the table; exit 0
                          exit 1: an argument refused
                          exit 2: no git repository holds the working folder, or an
                                  unexpected error (one line, no traceback)

The root. `git rev-parse --show-toplevel`, run in the working folder of the process: git is
given no working folder of its own. So the root is the repository the command is run from, its main
checkout or a worktree of it, wherever this file sits. Outside any repository git exits 128, and this
module turns that into its own exit 2 naming the folder.

Nothing happens at import. The root is found the first time any name of the table is read,
`paths.REPO_ROOT` or `paths.QUEUE` alike, and kept, so a run calls git for it once. A script that
reads the table exits 2 on the same conditions at that moment.

No close script calls `cwd()` or `getcwd()`, reads `PWD` or a variable naming the root, or counts folders
upwards: git alone finds the root from the working folder. To rehearse against a clone, run the
scripts with the clone as the working folder. The skill's own folders are not looked for under the
root: they are the step folders beside this file's folder (`STEP_FOLDERS`).

Paths are compared only through `is_inside`, which resolves both sides first. On the Mac git
reports a root reached as `/tmp/...` as `/private/tmp/...`, so a string-prefix comparison gives the
wrong answer.

Each run as a program records its run time through `run_record.py`.
"""

import sys

SCRIPT = 'paths.py'
EXIT_REFUSED = 1
EXIT_CANNOT_RUN = 2


def _unexpected(exc):
    """An exception this script does not raise on purpose is 'cannot run'. One line
    on standard error naming its type, message, file and line, never a traceback; returns 2."""
    last = exc.__traceback__
    while last is not None and last.tb_next is not None:
        last = last.tb_next
    where = (f'{last.tb_frame.f_code.co_filename}:{last.tb_lineno}' if last is not None
             else 'unknown')
    message = ' '.join(str(exc).split())
    print(f'{SCRIPT}: cannot run: unexpected {type(exc).__name__}: {message} ({where})',
          file=sys.stderr)
    return EXIT_CANNOT_RUN


def _import_failed(exc):
    """A failed import is an unexpected error too: its one line, then the run-time row where
    `run_record.py` itself imports, then exit 2."""
    import time as clock
    started = clock.perf_counter()
    code = _unexpected(exc)
    try:
        import run_record as recorder
    except Exception:
        sys.exit(code)
    recorder.record(SCRIPT, started, code, [])
    sys.exit(code)


try:
    import argparse
    import json
    import subprocess
    import tempfile
    import time
    from pathlib import Path, PureWindowsPath

    import run_record
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)


# Every script of the skill sits in one of these folders, which are this file's folder and its siblings, never under
# the root. A script outside scripts/ finds this file as its own folder's sibling `scripts`; on import this file puts
# every step folder on the import path (no subprocess, no file read), so a script imports another by its name alone,
# and `script(name)` gives the one file a runner starts.
STEP_FOLDERS = ('scripts', 'session-start', 'session-reflection', 'session-review', 'session-ledger',
                'session-handover', 'session-close')


def _on_path():
    here = Path(__file__).resolve().parent
    for folder in STEP_FOLDERS:
        place = str(here.with_name(folder))
        if place not in sys.path:
            sys.path.append(place)


_on_path()


# The table: each name, and its place under the root where the settings file names none. None: no place, and what needs
# it is skipped. A `paths` key of the settings file is a name here in lower case with hyphens (`key_of`), so
# `session-log` sets SESSION_LOG. Every path a close script uses is built from the table and nowhere else.
DEFAULTS = {
    # Records, each made where it is not there yet.
    'QUEUE': ('session-handoff', 'queue.md'),
    'SESSION_LOG': ('session-handoff', 'session-log.md'),
    'CLOSE_REPORTS': ('session-handoff', 'reports'),
    # The kickoffs, where no role has a folder of its own (ROLES_DIR).
    'KICKOFFS_DIR': ('session-handoff', 'kickoffs'),
    # Each task's lifecycle and envelope live in `<TASK_DIR>/<task-id>/`, under the names RECORD_NAMES gives.
    'TASK_DIR': ('session-handoff', 'tasks'),
    # Another repository's own records, from that repository's root: its `kickoffs/`, `lifecycles/` and `envelopes/`
    # (records_common.Home).
    'PROJECT_RECORDS_DIR': ('session-handoff',),
    'ETHICS_ENTRIES_DIR': ('.agent-ethics',),
    'RECORDS_DIR': None,
    'FIGURE_LOG_DIR': None,
    'TASK_LEDGER': None,
    'CATALOGUE_JSON': None,
    'CATALOGUE_BRIEFING': None,
    'SUBAGENT_LEDGER_DIR': None,
    'FAILURE_LEDGER': None,
    # The next two lie under the main checkout (main_checkout()), whichever tree a script runs in.
    'FAILURE_ROWS': None,
    'CLASSIFICATION_RECORD': None,
    # Documents and folders of them.
    'ROLES_DIR': None,
    'WORK_KINDS_DIR': None,
    'ETHOS_DIR': None,
    'CONSTITUTION_DIR': None,
    'ROUTING_VIEW': None,
    'ENVELOPE_TEMPLATE': None,
    'PLAIN_WRITING': None,
    'AUSTRALIAN_ENGLISH': None,
    'CLOSE_SHEETS_DIR': None,
    'GOTCHAS': None,
    'GOTCHAS_INDEX': None,
    'LESSONS': None,
    'LESSONS_INDEX': None,
    'HARNESSES_DIR': None,
    'ENVIRONMENT_DIR': None,
    # Tools, and folders of them.
    'LEGACY_TOOLS': None,
    'HARNESS_CONTRACT': None,
    'TASK_RECORDS_TOOL': None,
    'STAMPER': None,
    'OKF_VALIDATE': None,
    'GROUP_READER': None,
    'LINK_CHECK_DIR': None,
    'SESSION_SKILLS': None,
    'ETHICS_CONFIG': None,
    'CALLS_ADAPTER': None,
    # Read as a name, CALL_READER is `call_reader()`: the first of the ledger-scripts places that holds it.
    'CALL_READER': None,
    'AGGREGATOR': None,
}
# The places for records. The first record makes one; every other place the settings name must be there.
RECORDS = ('QUEUE', 'SESSION_LOG', 'CLOSE_REPORTS', 'KICKOFFS_DIR', 'TASK_DIR', 'PROJECT_RECORDS_DIR',
           'ETHICS_ENTRIES_DIR', 'RECORDS_DIR', 'FIGURE_LOG_DIR', 'TASK_LEDGER', 'CATALOGUE_JSON', 'CATALOGUE_BRIEFING',
           'SUBAGENT_LEDGER_DIR', 'FAILURE_LEDGER', 'FAILURE_ROWS', 'CLASSIFICATION_RECORD')
# The names a task's lifecycle and envelope take inside the task's folder, `task/<task-id>/`.
RECORD_NAMES = {'lifecycle': 'lifecycle.yaml', 'envelope': 'envelope.yaml'}
STAMPS_NAME = 'close-stamps.yaml'

# The settings file, at the repository's root. Every key is optional; no file and `{}` do the same.
SETTINGS_NAME = 'session-handoff.json'
# Each key that takes one text, and its default. The three that name a document are given from the root, as a place is.
TEXTS = {'user': 'the user', 'reviewer': 'Reviewer', 'branch': None, 'time-zone': None, 'start-notes': None,
         'close-notes': None, 'prompt': None}
DOCUMENTS = ('start-notes', 'close-notes', 'prompt')
# The one time zone the settings may name; with none, a record takes the machine's own day.
TIME_ZONES = ('Australia/Sydney',)
# The words the records use for three fields.
RECORD_WORDS = {'front-matter': 'x-session', 'group': 'group', 'work-kind': 'work-kind'}

_found = {}


def _cannot_run(message):
    print(f'paths.py: cannot run: {message}', file=sys.stderr)
    sys.exit(EXIT_CANNOT_RUN)


def find_root(folder=None):
    """The repository holding `folder` (default: the working folder of the process), or exit 2."""
    # With no folder given, git is given no working folder, so it runs in the process's own.
    where = None if folder is None else str(folder)
    named = Path('.').resolve() if folder is None else folder
    try:
        done = subprocess.run(['git', 'rev-parse', '--show-toplevel'], cwd=where,
                              capture_output=True)
    except OSError as exc:
        _cannot_run(f'git could not be started from {named}: {exc}')
    if done.returncode != 0:
        said = done.stderr.decode('utf-8', 'replace').strip()
        _cannot_run(f'{named} is not inside a git repository '
                    f'(git exit {done.returncode}: {said})')
    return Path(done.stdout.decode('utf-8').strip()).resolve()


def _root():
    if 'root' not in _found:
        _found['root'] = find_root()
        _settings()
    return _found['root']


# ------------------------------------------------------------------ the settings file

def key_of(name):
    """The settings key of a name in the table: SESSION_LOG is `session-log`."""
    return name.lower().replace('_', '-')


def parts_of(value):
    """The parts of a place the settings name from the root, or None where the value names none: not text, empty, or
    leading out of the repository. Either slash divides them."""
    if not isinstance(value, str) or not value.strip():
        return None
    named = PureWindowsPath(value.strip())
    return None if named.anchor or '..' in named.parts or not named.parts else named.parts


def _wrong_value(key):
    _cannot_run(f"{SETTINGS_NAME} gives '{key}' a value it does not take. The README's 'Settings' says what each key "
                'sets.')


def _known(given, keys):
    for key in given:
        if key not in keys:
            _cannot_run(f"{SETTINGS_NAME} has an unknown key, '{key}'. The README's 'Settings' lists the keys.")


def read_settings(root):
    """What `root`'s settings file holds, {} where there is none; exit 2 where it does not parse as one mapping."""
    where = root / SETTINGS_NAME
    if not where.is_file():
        return {}
    line = column = 1
    try:
        given = json.loads(where.read_text(encoding='utf-8-sig'))
        if isinstance(given, dict):
            return given
    except json.JSONDecodeError as exc:
        line, column = exc.lineno, exc.colno
    _cannot_run(f'{SETTINGS_NAME} cannot be read at line {line}, column {column}. Correct it and run this again.')


def checked_settings(root, given):
    """What a settings file holds, checked against `root`, with every default filled: {each key of TEXTS: text or
    None, 'ground-truth-roles': names in lower case or None, 'record-names': the three words, 'paths': {name of
    DEFAULTS: parts or None}, 'given': whether the file sets anything}. Exit 2, naming the fault, where it holds a key
    or a value it does not take, or names a tool or a document that is not there."""
    _known(given, (*TEXTS, 'ground-truth-roles', 'record-names', 'paths'))
    for key in ('record-names', 'paths'):
        if not isinstance(given.get(key, {}), dict):
            _wrong_value(key)
    names = {key_of(name): name for name in DEFAULTS}
    _known(given.get('record-names', {}), RECORD_WORDS)
    _known(given.get('paths', {}), names)

    found = {'given': bool(given), 'record-names': dict(RECORD_WORDS, **given.get('record-names', {}))}
    for key, default in TEXTS.items():
        found[key] = given.get(key, default)
        if key in given and not (isinstance(given[key], str) and given[key].strip() and '\n' not in given[key].strip()):
            _wrong_value(key)
    for key, word in found['record-names'].items():
        if not isinstance(word, str) or not word.strip():
            _wrong_value(key)
    if found['time-zone'] not in (None, *TIME_ZONES):
        _wrong_value('time-zone')
    roles = given.get('ground-truth-roles')
    if 'ground-truth-roles' in given and not (isinstance(roles, list) and all(isinstance(r, str) for r in roles)):
        _wrong_value('ground-truth-roles')
    found['ground-truth-roles'] = None if roles is None else tuple(r.strip().lower() for r in roles)

    places = dict(DEFAULTS)
    must_be_there = [(key, given[key]) for key in DOCUMENTS if key in given]
    for key, value in given.get('paths', {}).items():
        places[names[key]] = parts_of(value)
        if names[key] not in RECORDS:
            must_be_there.append((key, value))
        elif places[names[key]] is None:
            _wrong_value(key)
    found['paths'] = places
    for key, value in must_be_there:
        parts = parts_of(value)
        if parts is None:
            _wrong_value(key)
        if not root.joinpath(*parts).exists() and not (key == key_of('CALL_READER') and _in_main(root, parts)):
            _cannot_run(f"{SETTINGS_NAME} names {'/'.join(parts)} as '{key}', and there is no such file. Correct the "
                        'path, or take the key out to skip that step.')
    return found


def _in_main(root, parts):
    """Whether the main checkout holds a place this worktree of it does not: the call reader's, which may lie behind a
    link that leads nowhere from a worktree elsewhere (`ledger_scripts`)."""
    main = main_checkout(root)
    return main is not None and main.joinpath(*parts).exists()


def _settings():
    """This repository's settings, read once, when its root is found."""
    if 'settings' not in _found:
        root = _root()
        if 'settings' not in _found:
            _found['settings'] = checked_settings(root, read_settings(root))
    return _found['settings']


def setting(key):
    """One setting's value, its default where the file gives none."""
    return _settings()[key]


def user():
    """The person who decides, as the messages name them."""
    return setting('user')


def reviewer():
    """The second agent, as the messages and the records name it."""
    return setting('reviewer')


def reviewer_word():
    """The reviewer's name as one lower-case word, as a key and a file name hold it."""
    return '-'.join(reviewer().lower().split())


def record_word(key):
    """The word the records use for `front-matter`, `group` or `work-kind`."""
    return setting('record-names')[key]


def tool_variables(**values):
    """The environment variables a tool the settings name reads, each under the prefix the front matter's word gives:
    with `x-notes`, HARNESSES is `NOTES_HARNESSES`."""
    prefix = record_word('front-matter').removeprefix('x-').upper().replace('-', '_')
    return {f'{prefix}_{name}': value for name, value in values.items()}


def named(*names):
    """Whether every one of these names of the table has a place. What needs one that has none is skipped."""
    return all(_settings()['paths'][name] is not None for name in names)


def relative(name):
    """The parts of a name's place under the root. Exit 2 where it has none: a script asks `named` first."""
    parts = _settings()['paths'][name]
    if parts is None:
        _cannot_run(f"{SETTINGS_NAME} does not name '{key_of(name)}', and this step needs it. Add its path and run "
                    'this again.')
    return parts


def text(name):
    """A name's place under the root, as text with forward slashes."""
    return '/'.join(relative(name))


def document(key):
    """The document a setting of DOCUMENTS names, or None where it names none."""
    value = setting(key)
    return None if value is None else _root().joinpath(*parts_of(value))


def settings_line():
    """Whether this repository has settings, said at each start and at the close's first script: without them the
    records go to their default places."""
    return (f'settings: {SETTINGS_NAME}' if setting('given')
            else f'settings: none; records go in {DEFAULTS["QUEUE"][0]}/')


def _scratch():
    """Outside the repository, under the temporary folder ($TMPDIR, or TEMP and TMP on Windows)."""
    if 'scratch' not in _found:
        _found['scratch'] = Path(tempfile.gettempdir())
    return _found['scratch']


def __getattr__(name):
    """The table's names, resolved on first read and kept, so that nothing happens at import."""
    if name == 'REPO_ROOT':
        return _root()
    if name == 'CALL_READER':
        return call_reader()
    if name in DEFAULTS:
        return _root().joinpath(*relative(name))
    if name == 'CLOSE_SCRATCH':
        return _scratch()
    if name == 'TABLE':
        table = {'REPO_ROOT': _root()}
        table.update((key, _root().joinpath(*parts)) for key, parts in _settings()['paths'].items() if parts is not None)
        if named('CALL_READER'):
            table['CALL_READER'] = call_reader()
        table['CLOSE_SCRATCH'] = _scratch()
        return table
    raise AttributeError(f'module paths has no attribute {name!r}')


def workspace_root():
    """The folder holding this repository's main working tree.

    `git -C <root> rev-parse --path-format=absolute --git-common-dir`, asked from the root,
    not from the folder holding this file, which may lie in another repository, prints
    the main tree's `.git` folder from the main tree and from any worktree alike; the main tree is
    that folder's parent, and the workspace root is the folder holding the main tree. Found on first use and
    kept. Exits 2 as `find_root` does when git cannot answer."""
    if 'workspace' not in _found:
        here = _root()
        command = ['git', '-C', str(here), 'rev-parse', '--path-format=absolute', '--git-common-dir']
        try:
            done = subprocess.run(command, capture_output=True)
        except OSError as exc:
            _cannot_run(f'git could not be started from {here}: {exc}')
        if done.returncode != 0:
            said = done.stderr.decode('utf-8', 'replace').strip()
            _cannot_run(f'{here}: git could not name the common folder '
                        f'(git exit {done.returncode}: {said})')
        common = Path(done.stdout.decode('utf-8').strip()).resolve()
        _found['workspace'] = common.parent.parent
    return _found['workspace']


# Where the *subagent-ledger* skill's scripts are looked for: the one rule every script that runs or imports them calls.
# A repository's `skills/` links may be relative to the folder above it, so in a worktree elsewhere they point nowhere;
# the main checkout's resolve.
SCRIPTS_VARIABLE = 'SUBAGENT_LEDGER_SCRIPTS'
ROOT_LABEL = '<repository>/'
MAIN_LABEL = '<main checkout>/'


def main_checkout(root):
    """The main working tree of the repository `root` lies in, resolved, or None where git cannot name it.

    `git -C <root> rev-parse --path-format=absolute --git-common-dir` prints the main tree's `.git` folder from the
    main tree and from any worktree alike, as `workspace_root` reads it; the main tree is its parent. None where
    git cannot run or exits non-zero (no repository), or where the common folder is not named `.git` (a bare
    repository has no main tree)."""
    command = ['git', '-C', str(root), 'rev-parse', '--path-format=absolute', '--git-common-dir']
    try:
        done = subprocess.run(command, capture_output=True)
    except OSError:
        return None
    if done.returncode != 0:
        return None
    common = Path(done.stdout.decode('utf-8', 'replace').strip())
    return common.parent.resolve() if common.name == '.git' else None


def repository_name():
    """This repository's name, as the queue and the kickoffs write it: its main checkout's folder, so a worktree gives
    the same one. The first part of a path written from the workspace root."""
    if 'name' not in _found:
        _found['name'] = (main_checkout(_root()) or _root()).name
    return _found['name']


def ledger_scripts(root, variable=True):
    """The folders the subagent-ledger scripts are looked for in, yielded in order as (folder, label) pairs.

    `$SUBAGENT_LEDGER_SCRIPTS` where it is set and `variable` is true; `<root>/skills/subagent-ledger/scripts`; and
    the same path under the main checkout (`main_checkout(root)`) where `root` is a worktree of it, so not where
    `root` is the main tree itself. With `root` None, its caller could not find its own root, and the variable
    alone. The label names each place alike in every copy of the tree: the variable's value as given,
    `<repository>/...` and `<main checkout>/...`. Nothing here checks that a place holds anything: each caller
    tries the places in turn for the script it needs, stops at the first that holds it, and where none does names
    every place it tried. git is asked for the main checkout only when a caller reaches that place, so a lookup
    the variable or the root answers makes no git call."""
    import os
    value = os.environ.get(SCRIPTS_VARIABLE) if variable else None
    if value:
        yield Path(value), value
    if root is None:
        return
    place = relative('CALL_READER')[:-1]
    yield Path(root).joinpath(*place), ROOT_LABEL + '/'.join(place)
    main = main_checkout(root)
    if main is not None and main != Path(root).resolve():
        yield main.joinpath(*place), MAIN_LABEL + '/'.join(place)


def call_reader():
    """`calls.py` in the first ledger-scripts place under this root that holds it, the variable not read: it is
    `envelope_calls.py` that passes this reader's folder to the adapter as the variable. Where no place holds it,
    the root's own place, as before, so `ledger_prune.py` names it absent."""
    first = None
    for folder, _label in ledger_scripts(_root(), variable=False):
        reader = folder / relative('CALL_READER')[-1]
        if reader.is_file():
            return reader
        first = first or reader
    return first


# Folders never searched for working trees: not repositories, and large.
NOT_SEARCHED = ('.git', 'node_modules', '__pycache__', '.venv', 'venv')
SEARCH_DEPTH = 6


def _git_text(folder, *args):
    """git's stdout as text, or None where git cannot run or exits non-zero."""
    try:
        done = subprocess.run(['git', '-C', str(folder)] + list(args), capture_output=True)
    except OSError:
        return None
    if done.returncode != 0:
        return None
    return done.stdout.decode('utf-8', 'replace').replace('\r\n', '\n')


def working_trees():
    """Every git working tree a close looks in, resolved. This repository's own is always among them, with each
    worktree `git worktree list` names for it. Where the settings name a task-records tool, whose list of projects says
    that the repositories beside this one belong to the same work, so is each under the workspace root: a folder
    holding `.git`, a folder or a worktree's file, found to SEARCH_DEPTH levels without descending into a working tree
    or following a link, and its worktrees that lie under that root. With no such tool, the folder above this
    repository is never searched."""
    import os
    root = workspace_root()
    found = {_root()}
    beside = named('TASK_RECORDS_TOOL')
    for folder, names, files in os.walk(root) if beside else ():
        here = Path(folder)
        depth = len(here.relative_to(root).parts)
        if '.git' in names or '.git' in files:
            found.add(here.resolve())
            names[:] = []
            continue
        names[:] = [n for n in names if n not in NOT_SEARCHED and depth < SEARCH_DEPTH
                    and not (here / n).is_symlink()]
    for tree in sorted(found):
        listing = _git_text(tree, 'worktree', 'list', '--porcelain') or ''
        for line in listing.splitlines():
            if line.startswith('worktree '):
                other = Path(line[len('worktree '):].strip()).resolve()
                if other.is_dir() and (not beside or is_inside(other, root)):
                    found.add(other)
    return sorted(found)


def tree_heads():
    """{working tree, resolved, as a forward-slash path: its HEAD} for every working tree under the
    workspace root (`working_trees`); a tree with no commit yet is left out, and so reads as new."""
    heads = {}
    for tree in working_trees():
        head = _git_text(tree, 'rev-parse', '--verify', '--quiet', 'HEAD')
        if head and head.strip():
            heads[tree.as_posix()] = head.strip()
    return heads


def project_folder(home):
    """The project repository `home` names from the workspace root, such as
    `projects/get-back-records`, or None where that folder lies outside the workspace root or is
    not a repository's top: its
    `git -C <folder> rev-parse --show-toplevel`, resolved, must equal the folder resolved.
    The caller refuses None with exit 1, naming the folder."""
    folder = (workspace_root() / home).resolve()
    # A home outside the workspace root, absolute or by `..` or a link, is no project of this workspace.
    if not folder.is_dir() or not is_inside(folder, workspace_root()):
        return None
    try:
        asked = ['git', '-C', str(folder), 'rev-parse', '--show-toplevel']
        done = subprocess.run(asked, capture_output=True)
    except OSError:
        return None
    if done.returncode != 0:
        return None
    top = Path(done.stdout.decode('utf-8').strip()).resolve()
    return folder if top == folder else None


def script(name):
    """The one file `name` of the skill, in whichever step folder beside this file's folder holds it, never a file
    under the root; exit 2 where none or several do."""
    here = Path(__file__).resolve().parent
    found = [here.with_name(folder) / name for folder in STEP_FOLDERS if (here.with_name(folder) / name).is_file()]
    if len(found) != 1:
        _cannot_run(f'{name} is in {len(found)} of the step folders under {here.parent}, not one')
    return found[0]


def is_inside(path, root):
    """True when `path` is `root` or lies beneath it, both sides resolved first, never by prefix."""
    target, base = Path(path).resolve(), Path(root).resolve()
    return target == base or target.is_relative_to(base)


def close_folder(session_id):
    """`CLOSE_SCRATCH/close-<session-id>/`, where a close's files live."""
    return _scratch() / f'close-{session_id}'


LEDGER_VARIABLE = 'SUBAGENT_LEDGER_DIR'


def ledger_file(session_id):
    """The session's subagent ledger, `<folder>/<session-id>.jsonl`, which may be absent. The folder
    is `$SUBAGENT_LEDGER_DIR` where set, as the skill's ledger_folder() reads it first, so the close
    and the skill name the same file; otherwise SUBAGENT_LEDGER_DIR of
    the table. The caller decides what a folder outside the repository means."""
    import os
    given = os.environ.get(LEDGER_VARIABLE)
    folder = Path(given) if given else _root().joinpath(*relative('SUBAGENT_LEDGER_DIR'))
    return folder / f'{session_id}.jsonl'


# A role's postbox and kickoffs live in its own folder, `ROLES_DIR/<group>/<role>/`, found from the role's name.
POSTBOX_FOLDER = 'postbox'
POSTBOX_OPEN = 'open.md'
POSTBOX_ARCHIVE = 'archive.md'
KICKOFF_FOLDER = 'kickoff'


def figure_folder(figure):
    """`ROLES_DIR/<group>/<role>/`, the one folder of that name under the roles folder. Refused where
    there is none, or more than one: the close never guesses a role's group."""
    from close_stamp import Refused
    name = str(figure or '').strip()
    found = [f for f in sorted(_root().joinpath(*relative('ROLES_DIR')).glob(f'*/{name}')) if f.is_dir()] \
        if name and '/' not in name else []
    if len(found) != 1:
        where = text('ROLES_DIR')
        raise Refused(f'{name or "an empty role name"} has {"no" if not found else len(found)} folder'
                      f'{"" if len(found) < 2 else "s"} under {where}/<group>/; a role\'s postbox and kickoffs '
                      'live in its own folder, and the close does not guess one')
    return found[0]


def postbox_file(figure):
    """The role's open postbox, `<role folder>/postbox/open.md`, which may not exist yet."""
    return figure_folder(figure) / POSTBOX_FOLDER / POSTBOX_OPEN


def postbox_archive_file(figure):
    """The role's postbox archive, `archive.md` beside its open postbox."""
    return figure_folder(figure) / POSTBOX_FOLDER / POSTBOX_ARCHIVE


def kickoff_folder(figure):
    """The role's kickoff folder, `<role folder>/kickoff/`; KICKOFFS_DIR, for every role, where no role has a
    folder of its own."""
    if not named('ROLES_DIR'):
        return _root().joinpath(*relative('KICKOFFS_DIR'))
    return figure_folder(figure) / KICKOFF_FOLDER


def postbox_figure(path):
    """The role whose open postbox `path` is, or None: `ROLES_DIR/<group>/<role>/postbox/open.md`."""
    target = Path(path).resolve()
    if not named('ROLES_DIR'):
        return None
    base = _root().joinpath(*relative('ROLES_DIR')).resolve()
    if target.name != POSTBOX_OPEN or target.parent.name != POSTBOX_FOLDER or not target.is_relative_to(base):
        return None
    parts = target.relative_to(base).parts
    return parts[1] if len(parts) == 4 else None


def stamps_file(session_id):
    """`close-stamps.yaml` for this session, written only by `close_stamp.py`."""
    return close_folder(session_id) / STAMPS_NAME


class _Parser(argparse.ArgumentParser):
    """An argument error is a refusal on input, exit 1, not argparse's exit 2."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print(f'{self.prog}: refused: {message}', file=sys.stderr)
        sys.exit(EXIT_REFUSED)


def _exit_code(exc):
    """The code a SystemExit carries, as the process would report it."""
    if exc.code is None:
        return 0
    return exc.code if isinstance(exc.code, int) else 1


def _run(argv):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except (AttributeError, ValueError):
        pass
    parser = _Parser(prog=SCRIPT, description='Print the repository root and the path table.')
    parser.parse_args(argv)
    for name, value in __getattr__('TABLE').items():
        print(f'{name}: {value}')
    return 0


def main(argv=None):
    started = time.perf_counter()
    code = 1
    try:
        code = _run(argv)
    except SystemExit as exc:
        code = _exit_code(exc)
    except Exception as exc:  # an unexpected error is 'cannot run'
        code = _unexpected(exc)
    finally:
        run_record.record(SCRIPT, started, code, [])
    return code


if __name__ == '__main__':
    sys.exit(main())
