#!/usr/bin/env python3
"""The one reader of a session's failure rows, and the folder and config rules the writer shares with it.

Use it as a module:

    import rows
    found = rows.read_rows('<session id>')     # {"rows": [...], "skipped": [...], "after_cutover": [...]}

or as a command:

    python3 rows.py --session <id> [--ledger <folder>] [--config <file>]

which prints one JSON line per row, then one line `{"rows": <n>, "skipped": [...], "after_cutover": [...]}`, so a
session with no rows prints `"rows": 0`. Exit codes: 0, read; 1, the read stopped, naming the file and line; 2, the
command was wrong, no folder could be named, or a ledger or the configured reader could not be read.

A session matches a file `<folder>/<name>.jsonl` when one id is a prefix of the other and the shorter has eight
characters or more; otherwise only an exact match counts. Every matching file is read, in name order, its rows in
file order; `failure-capture.jsonl` is never read as rows. A missing file or folder gives zero rows. A line that is
not RFC 8259 JSON, or that fails `failure-row.schema.json`, stops the read: the writer writes only valid rows, so
such a line is damage.

The folder is, in order: the `ledger` argument (`--ledger`); `$AGENT_ETHICS_LEDGER_DIR`; the config's
`ledger_folder`; `.agent-ethics/failures/` in the git top-level folder of the working folder. The config is the file
named by the `config` argument (`--config`) or `$AGENT_ETHICS_CONFIG`; with neither, the defaults apply. Paths in it
are relative to its own folder. A writer asks for the folder with `make`: where the order above reaches the default,
`.agent-ethics/` is then made, readable by its owner only, with a `.gitignore` holding `*` where it has none, so git
tracks nothing in it. A folder the user names gains nothing. Where the config names a `reader`
(`{"module": <path>, "function": <name>}`), that function is loaded by path and called in place of this reader, with the
session, the `ledger` argument and the config's resolved path, and must return the same shape.
"""

import argparse
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import schemas  # noqa: E402

LEDGER_VARIABLE = 'AGENT_ETHICS_LEDGER_DIR'
CONFIG_VARIABLE = 'AGENT_ETHICS_CONFIG'
SKILL_FOLDER = Path('.agent-ethics')
DEFAULT_FOLDER = SKILL_FOLDER / 'failures'
CAPTURE_LOG = 'failure-capture.jsonl'
SHORTEST_PREFIX = 8
# The device names Windows keeps, which no file may take as its name.
WINDOWS_DEVICE = re.compile(r'^(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\.|$)', re.IGNORECASE)


class ReadStopped(Exception):
    """The read must stop: a line could not be read as a row. The message names the file and the line."""
    exit_code = 1


class ReadFailed(Exception):
    """The read could not be made: no folder, a file that could not be opened, or a configuration error."""
    exit_code = 2


def same_session(value, session):
    """True when the ids are equal, or one is a prefix of the other and the shorter has eight characters or more."""
    if not isinstance(value, str) or not isinstance(session, str) or not value or not session:
        return False
    if value == session:
        return True
    shorter, longer = sorted((value, session), key=len)
    return len(shorter) >= SHORTEST_PREFIX and longer.startswith(shorter)


def file_name(session):
    """The session file's name, valid on macOS, Linux and Windows: letters, digits, '.', '_' and '-' kept, anything
    else '_', and a Windows device name given a leading '_'. A session id of the usual shape is unchanged."""
    safe = re.sub(r'[^A-Za-z0-9._-]', '_', session)[:200]
    return ('_' + safe[:199] if WINDOWS_DEVICE.match(safe) else safe) + '.jsonl'


def config_path(explicit=None):
    """The config file's path, from the argument or the variable, or None for the defaults."""
    named = explicit or os.environ.get(CONFIG_VARIABLE)
    return Path(named).expanduser() if named else None


def load_config(explicit=None):
    """(the config's keys, its path) or ({}, None). An unreadable config raises ReadFailed naming its path."""
    path = config_path(explicit)
    if path is None:
        return {}, None
    try:
        data = schemas.read_json(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise ReadFailed('the config %s could not be read: %s' % (path, exc))
    if not isinstance(data, dict):
        raise ReadFailed('the config %s is not a JSON object' % path)
    return data, path


def relative_to_config(value, path):
    """A path the config gives, resolved against the config file's folder."""
    named = Path(value).expanduser()
    return named if named.is_absolute() else path.resolve().parent / named


def git_top(start):
    for folder in [start] + list(start.parents):
        if (folder / '.git').exists():
            return folder
    return None


def make_default_folder(top):
    """The skill's default folder at the repository's top level, made where it is missing, readable by its owner only,
    and given a `.gitignore` holding `*` where it has none. A folder or a `.gitignore` already there is unchanged."""
    folder = top / SKILL_FOLDER
    folder.mkdir(mode=0o700, exist_ok=True)
    try:
        with open(folder / '.gitignore', 'x', encoding='utf-8') as handle:
            handle.write('*\n')
    except FileExistsError:
        pass
    return folder


def ledger_folder(explicit=None, config=None, make=False):
    """The failure ledger's folder, by the order in this module's docstring. Raises ReadFailed when none can be named.

    `config` is a config path, or None for `$AGENT_ETHICS_CONFIG` or the defaults. With `make`, which a writer gives,
    the skill's default folder is made where the order reaches it; a folder the user names is left to the user.
    """
    if explicit:
        return Path(explicit).expanduser()
    named = os.environ.get(LEDGER_VARIABLE)
    if named:
        return Path(named).expanduser()
    data, path = load_config(config)
    if data.get('ledger_folder'):
        if not isinstance(data['ledger_folder'], str):
            raise ReadFailed('the config %s gives ledger_folder as something other than a path' % path)
        return relative_to_config(data['ledger_folder'], path)
    top = git_top(Path(os.getcwd()).resolve())
    if top is None:
        raise ReadFailed('no failure ledger folder could be named: no --ledger, no $%s, no ledger_folder in a '
                         'config, and the working folder is in no git repository' % LEDGER_VARIABLE)
    if make:
        make_default_folder(top)
    return top / DEFAULT_FOLDER


def lines_of(data):
    """(line number, text) for each line of a file's bytes: split at '\\n', one final '\\r' removed.

    A line that is not UTF-8, or holds any other '\\r', comes back as None, so the caller refuses it.
    """
    parts = data.split(b'\n')
    if parts and parts[-1] == b'':
        parts.pop()
    out = []
    for number, raw in enumerate(parts, 1):
        if raw.endswith(b'\r'):
            raw = raw[:-1]
        try:
            text = raw.decode('utf-8')
        except UnicodeDecodeError:
            text = None
        if text is not None and '\r' in text:
            text = None
        out.append((number, text))
    return out


def session_files(folder, session, named=None):
    """The files `<folder>/<name>.jsonl` whose name matches the session by the prefix rule, in name order, never the
    capture log. `named` turns the session into the name to match; by default it is this ledger's `file_name`."""
    wanted = (named or (lambda s: file_name(s)[:-len('.jsonl')]))(session)
    try:
        paths = sorted(Path(folder).glob('*.jsonl'), key=lambda p: p.name)
    except OSError:
        return []
    return [p for p in paths if p.name != CAPTURE_LOG and p.is_file() and same_session(p.name[:-len('.jsonl')], wanted)]


def _row_schema():
    return schemas.load('failure-row')


def default_read_rows(session, ledger=None, config=None):
    """This reader itself, never a configured one: the public ledger's rows for the session."""
    if not isinstance(session, str) or not session:
        raise ReadFailed('no session was given')
    folder = ledger_folder(ledger, config)
    found = {'rows': [], 'skipped': [], 'after_cutover': []}
    if not folder.is_dir():
        return found
    schema = _row_schema()
    for path in session_files(folder, session):
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise ReadFailed('%s could not be read: %s' % (path, exc))
        for number, text in lines_of(data):
            where = '%s line %d' % (path, number)
            if text is None:
                raise ReadStopped('%s: not a UTF-8 line with at most one carriage return, at its end' % where)
            try:
                row = schemas.read_json(text)
            except ValueError as exc:
                raise ReadStopped('%s: not RFC 8259 JSON (%s)' % (where, exc.__class__.__name__))
            problems = schemas.validate(row, schema)
            if problems:
                raise ReadStopped('%s: does not match the failure-row schema: %s' % (where, '; '.join(problems)))
            found['rows'].append(row)
    return found


def _configured_reader(data, path):
    named = data.get('reader')
    if not named:
        return None
    if not isinstance(named, dict) or not isinstance(named.get('module'), str) or \
            not isinstance(named.get('function'), str):
        raise ReadFailed('the config %s gives reader as something other than {"module", "function"}' % path)
    module_path = relative_to_config(named['module'], path)
    name = Path(module_path).stem
    # A configured reader that imports this module gets this copy, so the two share one set of errors.
    sys.modules.setdefault('rows', sys.modules[__name__])
    try:
        spec = importlib.util.spec_from_file_location(name, str(module_path))
        if spec is None or spec.loader is None:
            raise ImportError('not a Python file')
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        function = getattr(module, named['function'])
    except Exception as exc:
        raise ReadFailed('the configured reader %s:%s could not be loaded: %s' % (module_path, named['function'],
                                                                                 exc))
    return function


def read_rows(session, ledger=None, config=None):
    """The session's rows, from the configured reader where the config names one, else from this reader."""
    data, path = load_config(config)
    function = _configured_reader(data, path)
    if function is None:
        return default_read_rows(session, ledger=ledger, config=path)
    found = function(session, ledger=ledger, config=str(path))
    if not (isinstance(found, dict) and all(isinstance(found.get(k), list)
                                            for k in ('rows', 'skipped', 'after_cutover'))):
        raise ReadFailed('the configured reader returned something other than rows, skipped and after_cutover')
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(prog='rows.py', description="Print a session's failure rows.")
    parser.add_argument('--session', required=True)
    parser.add_argument('--ledger')
    parser.add_argument('--config')
    try:
        args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    try:
        found = read_rows(args.session, ledger=args.ledger, config=args.config)
    except Exception as exc:
        code = getattr(exc, 'exit_code', None)
        if code not in (1, 2):
            code, exc = 2, 'the read could not be made: %s: %s' % (exc.__class__.__name__, exc)
        print('rows.py: %s' % exc, file=sys.stderr)
        return code
    for row in found['rows']:
        print(json.dumps(row, ensure_ascii=False))
    print(json.dumps({'rows': len(found['rows']), 'skipped': found['skipped'],
                      'after_cutover': found['after_cutover']}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
