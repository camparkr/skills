"""What the close's scripts share: the close's own files, the proved save and the postbox entry.

A module, not a script: it is imported, never run, and does nothing at import.

    read_close()            the session id, the close's folder, the facts, the input and the stamps;
                            the input with close_derive.py's fields laid over it
    clock_now(args)         the clock, or the pinned clock where --clock is given under the test switch
    session_rows(...)       this session's rows of `run-times.jsonl`, in file order
    save_checked(...)       read again just before writing, write, prove by parsing, restore on a
                            mismatch
    committed_text(path)    the file as its repository's HEAD holds it, or None: whether a version
                            written before the close is committed
    Postbox                 a postbox file as its head and its entries
    run_steps(...)          each step a subprocess of a script of this skill, its own exit code read;
                            the first non-zero exit stops the run; a close_stamp.py step whose key is
                            already stamped is skipped
    numbered_uncertainties  the input's flagged uncertainties, numbered once
    uncertainty_lines(...)  each rendered on one line for a kickoff, a session log or a brief
    environment()           the machine the close runs on: the folder under ENVIRONMENT_DIR
                            whose machine.json names this operating system
    declared_environment(w) `w` where it is a folder the machine declarations give, else a refusal
                            naming them: the one check on a named machine
    frontmatter, repo_path, moment_of
                            a file's front matter, a queue path, a time as a UTC moment
    merged(folder, data)    close-derived.yaml laid over the input, refused where it was read from
                            another version of the input
    checked_branch(...)     the queue's `branch:` from this close's checkout facts
    Unread, queue_entries(), held_tasks, invoking_figure, session_commits
                            the readers close_derive.py and stamp_review_brief.py share
    commit, changed, message_of, closing_entry, last_line
                            a commit of named paths and the lifecycle's closing entry
    generated_by, session_of
                            a record's writing session
"""

import hashlib
import json
import os
import re
import subprocess
from datetime import datetime, timezone

import yaml

import paths
from close_stamp import (CannotRun, Refused, child_env, child_text, clock_text, pinned_clock,
                         read_session_id, read_stamps)

FACTS_NAME = 'close-facts.yaml'
INPUT_NAME = 'close-input.yaml'
ROWS_NAME = 'run-times.jsonl'
TEST_SWITCH = 'CLOSE_TOOLS_TEST'
# Tests only (CLOSE_TOOLS_TEST=1): text another writer appends to the named file between a script's
# first read and its write, so the second read must catch it.
TEST_APPEND = 'CLOSE_TEST_APPEND'
TEST_APPEND_TO = 'CLOSE_TEST_APPEND_TO'


# The C loader where libyaml is installed: the same data and node positions, about thirteen times faster
# on a 1.3 MB envelope; the pure-Python loader where it is not.
LOADER = getattr(yaml, 'CSafeLoader', yaml.SafeLoader)


def load(text):
    """`yaml.safe_load`, through the C loader where it is installed."""
    return yaml.load(text, Loader=LOADER)


# The records writer's overlay (records_write.py). While it is on, save_checked keeps each
# write in memory instead of on disk, and current_bytes and restore read and undo from it, so the records
# parts run in one process on one copy of each file and records_write.py writes each changed file once.
OVERLAY = None


def overlay_on():
    global OVERLAY
    OVERLAY = {}


def overlay_off():
    global OVERLAY
    taken, OVERLAY = OVERLAY, None
    return taken or {}


def _key(path):
    return str(path.resolve())


def current_bytes(path):
    """The file's bytes as the overlay holds them while it is on, else as on disk; None for no file."""
    if OVERLAY is not None and _key(path) in OVERLAY:
        return OVERLAY[_key(path)][1]
    return path.read_bytes() if path.is_file() else None


def restore(path, first):
    """Put a file back to `first` (None: no file), in the overlay while it is on."""
    if OVERLAY is not None:
        OVERLAY[_key(path)] = (path, first)
        return
    if first is None:
        if path.exists():
            path.unlink()
    else:
        path.write_bytes(first)


def read_yaml(where, what):
    if not where.is_file():
        raise CannotRun(f'{where} does not exist; {what}')
    try:
        data = load(where.read_text(encoding='utf-8'))
    except yaml.YAMLError as exc:
        raise CannotRun(f'{where} does not parse as YAML: {exc}')
    if not isinstance(data, dict):
        raise CannotRun(f'{where} is not a mapping')
    return data


def read_close(need_facts=True):
    """(session id, folder, facts, input, stamps): the four files of this close that its scripts read."""
    session_id = read_session_id()
    folder = paths.close_folder(session_id)
    facts = (read_yaml(folder / FACTS_NAME, 'close_facts.py writes it first') if need_facts
             else {})
    data = read_yaml(folder / INPUT_NAME, 'the parent writes it before the close scripts run')
    # The fields close_derive.py read from the system, where the input gives none.
    data = merged(folder, data)
    _raw, stamps = read_stamps(paths.stamps_file(session_id))
    return session_id, folder, facts, data, stamps


def clock_now(args):
    from datetime import datetime, timezone
    if getattr(args, 'clock', None) is not None:
        return pinned_clock(args.clock, os.environ)
    return clock_text(datetime.now(timezone.utc))


# Every date a close script writes into a record comes from this one function, so a close and its records agree on the
# day whatever the machine's own time zone. New South Wales's daylight saving rule since 2008: UTC+11 from 02:00
# standard time on the first Sunday in October to 03:00 summer time on the first Sunday in April, and UTC+10 otherwise.
# Both changes fall at 16:00 UTC on the Saturday before. Computed here because Python on Windows has no time-zone data;
# the tests check it against the time-zone database where a machine has one.
SYDNEY_RULE_FROM = 2008


def sydney_date(moment):
    """The Sydney date, `YYYY-MM-DD`, of an aware datetime or an ISO 8601 stamp carrying its offset. A stamp with no
    offset, or one before the rule began, cannot be dated here and is CannotRun, naming why; it never falls back to
    UTC."""
    from datetime import datetime, timedelta, timezone
    if isinstance(moment, datetime):
        when = moment
    else:
        try:
            when = datetime.fromisoformat(str(moment).strip().replace('Z', '+00:00'))
        except ValueError:
            raise CannotRun(f'{moment!r} is not an ISO 8601 time; the Sydney date cannot be derived')
    if when.tzinfo is None:
        raise CannotRun(f'{moment!r} carries no offset; the Sydney date cannot be derived')
    utc = when.astimezone(timezone.utc)
    if utc.year < SYDNEY_RULE_FROM:
        raise CannotRun(f'{moment!r} is before {SYDNEY_RULE_FROM}, when the daylight saving rule this script applies '
                        'began; the Sydney date cannot be derived')

    def change(month):
        first = datetime(utc.year, month, 1, 16, tzinfo=timezone.utc)
        sunday = first + timedelta(days=(6 - first.weekday()) % 7)
        return sunday - timedelta(days=1)

    hours = 11 if utc < change(4) or utc >= change(10) else 10
    return (utc + timedelta(hours=hours)).date().isoformat()


def session_rows(session_id):
    """This session's run-time rows, in file order; [] where none were written."""
    where = paths.close_folder(session_id) / ROWS_NAME
    if not where.is_file():
        return []
    found = []
    for line in where.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get('session') == session_id:
            found.append(row)
    return found


def record_date(moment):
    """The date, `YYYY-MM-DD`, a record takes for an aware datetime or an ISO 8601 stamp: the Sydney day where the
    settings name that time zone, else the machine's own."""
    if paths.setting('time-zone') is not None:
        return sydney_date(moment)
    when = moment if isinstance(moment, datetime) else moment_of(moment)
    if when is None:
        raise CannotRun(f'{moment!r} is not an ISO 8601 time; no date can be read from it')
    return when.astimezone().date().isoformat()


def repo_file(rel):
    """A path as a run-time row or a manifest holds it, read against the repository's root where it is relative.

    Some lists give paths from the workspace root, where the first part is this repository's own folder name, so a
    relative path is read in both forms. The repository's reading wins where it names an existing path; otherwise a
    path beginning with that folder name is read with it removed, whether or not it then exists, so a missing path is
    named in the repository's form.

    A path in the workspace form for another repository, such as `projects/<repo>/…`, is read from the workspace root
    where the repository's reading names nothing, its first part is a folder of the workspace root, and this
    repository holds no such first part."""
    from pathlib import Path
    path = Path(rel)
    if path.is_absolute():
        return path.resolve()
    direct = paths.REPO_ROOT / path
    if path.parts[:1] == (paths.repository_name(),) and len(path.parts) > 1 and not direct.exists():
        return paths.REPO_ROOT.joinpath(*path.parts[1:]).resolve()
    if (len(path.parts) > 1 and path.parts[0] not in ('.', '..') and not direct.exists()
            and not (paths.REPO_ROOT / path.parts[0]).exists()
            and (paths.workspace_root() / path.parts[0]).is_dir()):
        return (paths.workspace_root() / path).resolve()
    return direct.resolve()


def git(folder, *args):
    """(exit code, stdout, stderr) of `git -C <folder> <args>`, its own code read."""
    try:
        done = subprocess.run(['git', '-C', str(folder)] + list(args), capture_output=True)
    except OSError as exc:
        raise CannotRun(f'git could not be started in {folder}: {exc}')
    return (done.returncode, child_text(done.stdout), child_text(done.stderr).strip())


def repository_of(path):
    """The top of the git repository holding `path`, from its nearest existing folder, or None."""
    folder = path if path.is_dir() else path.parent
    while not folder.exists() and folder != folder.parent:
        folder = folder.parent
    code, out, _err = git(folder, 'rev-parse', '--show-toplevel')
    if code != 0:
        return None
    from pathlib import Path
    return Path(out.strip()).resolve()


def committed_text(path):
    """The text of `path` as its repository's HEAD commit holds it, line ends as git stores them; None where it is in
    no repository or HEAD holds no such file. kickoff_stamp.py and postbox_entry.py replace a version written before
    the close only where this shows it committed, so nothing is lost."""
    repo = repository_of(path)
    if repo is None:
        return None
    rel = path.resolve().relative_to(repo).as_posix()
    try:
        done = subprocess.run(['git', '-C', str(repo), 'show', f'HEAD:{rel}'], capture_output=True)
    except OSError as exc:
        raise CannotRun(f'git could not be started in {repo}: {exc}')
    if done.returncode != 0:
        return None
    return done.stdout.decode('utf-8').replace('\r\n', '\n')


def head_commit(path):
    """The short sha of HEAD in the repository holding `path`, or None."""
    repo = repository_of(path)
    if repo is None:
        return None
    code, out, _err = git(repo, 'rev-parse', '--short', 'HEAD')
    return out.strip() if code == 0 else None


def common_folder(repo):
    """The git common folder of the repository whose working tree is `repo`, resolved: the same for
    a main clone and every worktree of it; None where git cannot name it."""
    from pathlib import Path
    code, out, _err = git(repo, 'rev-parse', '--path-format=absolute', '--git-common-dir')
    if code != 0 or not out.strip():
        return None
    return Path(out.strip()).resolve()


def place_in_repository(path):
    """(common folder, path within the working tree) for `path`, from its nearest existing folder;
    None where no repository holds it. Two paths with equal places name one file of one repository,
    in a main clone or any worktree of it."""
    from pathlib import Path
    path = Path(path).resolve()
    top = repository_of(path)
    if top is None or not paths.is_inside(path, top):
        return None
    common = common_folder(top)
    if common is None:
        return None
    return common, path.relative_to(top).as_posix()


def _test_hook(path):
    text = os.environ.get(TEST_APPEND)
    if (text and os.environ.get(TEST_SWITCH) == '1'
            and os.environ.get(TEST_APPEND_TO) == path.name):
        with open(path, 'a', encoding='utf-8', newline='') as out:
            out.write(text)


def save_checked(path, first, new_text, check):
    """`first` is the file's bytes as first read (None for a new file). Read again just before
    writing; write; parse back with `check(old_text, new_text)`, which raises Refused on a
    mismatch; on a mismatch restore the original bytes (or remove a new file) and refuse. While the
    records writer's overlay is on, the same checks run on the text in memory and nothing touches disk."""
    if OVERLAY is not None:
        now = current_bytes(path)
        if now != first:
            raise Refused(f'{path} changed between its first read and this write; nothing written '
                          '(another writer got there first)')
        check('' if first is None else first.decode('utf-8'), new_text)
        OVERLAY[_key(path)] = (path, new_text.encode('utf-8'))
        return
    if first is not None:
        _test_hook(path)
        now = path.read_bytes()
        if now != first:
            raise Refused(f'{path} changed between its first read and this write; nothing written '
                          '(another writer got there first)')
    elif path.exists():
        raise Refused(f'{path} appeared between its first read and this write; nothing written')
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='') as out:
        out.write(new_text)
    try:
        check('' if first is None else first.decode('utf-8'), path.read_bytes().decode('utf-8'))
    except Refused as exc:
        if first is None:
            path.unlink()
            raise Refused(f'{exc}; the new file is removed')
        path.write_bytes(first)
        raise Refused(f'{exc}; the original bytes are restored')


# ------------------------------------------------------------------ the postbox entry

ENTRY_HEADING = re.compile(r'^## ')
FIELD = re.compile(r'^\*\*(?P<name>Status|Date|Task-id|For|Outcome):\*\*[ \t]?(?P<value>.*)$')


class Entry:
    """One postbox entry: it begins at a `## ` heading with a `**Status:**` line before the next
    `## ` heading, and ends where the next such heading begins."""

    def __init__(self, text):
        self.text = text
        self.heading = text.split('\n', 1)[0]
        self.fields = {}
        for line in text.split('\n')[1:]:
            match = FIELD.match(line)
            if match and match.group('name') not in self.fields:
                self.fields[match.group('name')] = match.group('value').strip()

    @property
    def status(self):
        return self.fields.get('Status')

    @property
    def date(self):
        return self.fields.get('Date')

    @property
    def task(self):
        return self.fields.get('Task-id')

    def key(self):
        """The entry's key: `Date` and `Task-id`; an entry with no `Task-id` keys on `Date` and its heading."""
        return (self.date, self.task) if self.task else (self.date, self.heading)


def _starts_entry(lines, index):
    if not ENTRY_HEADING.match(lines[index]):
        return False
    for line in lines[index + 1:]:
        if ENTRY_HEADING.match(line):
            return False
        if line.startswith('**Status:**'):
            return True
    return False


class Postbox:
    """A postbox file as its head (everything before the first entry) and its entries, each the
    exact text it holds, so `text()` gives back the file byte for byte."""

    def __init__(self, text):
        lines = text.split('\n')
        starts = [i for i in range(len(lines)) if _starts_entry(lines, i)]
        if not starts:
            self.head, self.entries = text, []
            return
        self.head = '\n'.join(lines[:starts[0]]) + '\n'
        self.entries = []
        bounds = starts + [len(lines)]
        for n, start in enumerate(starts):
            chunk = '\n'.join(lines[start:bounds[n + 1]])
            if n + 1 < len(starts):
                chunk += '\n'
            self.entries.append(Entry(chunk))

    def text(self):
        return self.head + ''.join(e.text for e in self.entries)

    def texts(self):
        return [e.text for e in self.entries]


def file_text(raw):
    """A postbox or queue file's bytes as text with '\n' line ends: a checkout with Windows line ends must read as
    git stores the file, so headings match git's copy and a write keeps one line-end style."""
    return raw.decode('utf-8').replace('\r\n', '\n')


def ending(text):
    """The text with a newline at its end, so an entry moved or appended keeps its last line."""
    return text if text.endswith('\n') else text + '\n'


# ------------------------------------------------------------------ the runners

STAMP_SCRIPT = 'close_stamp.py'

# What a close does only where the settings name the tool or the documents for it: (what the skipped line calls it, the
# scripts or checks that do it, the names of paths.py's table they need). Finish, Prepare and the input check read it,
# and each prints one line naming what it skipped (`say_skipped`). A row with no label is skipped unsaid: where no
# ledger is kept there is nothing to prune.
NEEDS = (
    ('task records', ('task_records_create.py', 'records_write.py', 'cost_block.py', 'record fields'),
     ('TASK_RECORDS_TOOL',)),
    ('inbox entries', ('postbox_entry.py', 'postbox_close_out.py', 'postbox_archive.py', 'remove_briefs.py'),
     ('ROLES_DIR',)),
    ('session cost', ('cost_block.py', 'costs'), ('LEGACY_TOOLS', 'HARNESSES_DIR')),
    (None, ('ledger_prune.py',), ('CALL_READER', 'SUBAGENT_LEDGER_DIR')),
    ('catalogue', ('catalogue.py',), ('AGGREGATOR',)),
    ('link check', ('link_check.py',), ('LINK_CHECK_DIR',)),
    ('memory', ('memory_write.py', 'stamp_memory_brief.py'), ('GOTCHAS', 'STAMPER')),
    ('kinds of work', ('kind of work',), ('WORK_KINDS_DIR',)),
    ('validation', ('validation',), ('OKF_VALIDATE',)),
)


# What a record says for a role only a tool the settings do not name could give.
NO_TOOL = 'unrecorded (no tool named)'


def listed(names):
    """`a`, `a and b` or `a, b and c`, for a message naming what is there."""
    return ' and '.join(part for part in (', '.join(names[:-1]), *names[-1:]) if part)


def runs(what):
    """Whether the settings name everything a script or a check needs (NEEDS); one with no row needs nothing."""
    return all(paths.named(*needs) for _label, held, needs in NEEDS if what in held)


def keeps_records():
    """Whether a held task has records of its own, a lifecycle and an envelope. Where it has none, the close of a held
    task takes the path of a close holding none, and the session log is the record."""
    return runs('records_write.py')


def has_origin(repo):
    """Whether `repo` has a remote named origin. Where it has none there is nothing to fetch, merge or push."""
    return git(repo, 'remote', 'get-url', 'origin')[0] == 0


def recorded_tasks(data):
    """The held tasks that have records of their own (`keeps_records`), primary first."""
    return list(data.get('held-task-ids') or []) if keeps_records() else []


def keeps_memory():
    """Whether the reflection's entries go into memory files, and so whether a close needs the manifest of who wrote
    them. Where they do not, the session log carries the confirmed reflection."""
    return runs('memory_write.py')


def say_skipped(whats):
    """The one line naming what of `whats` is skipped, printed where anything is."""
    left_out = [label for label, held, needs in NEEDS
                if label and set(held) & set(whats) and not paths.named(*needs)]
    if left_out:
        print(f'skipped, no tool named: {", ".join(left_out)}', flush=True)


def step_command(script, args, clock):
    """`python3 <paths.script(script)> <args>`, the script in its step folder, with `--clock <clock>` where a
    clock is pinned; every step reads one."""
    import sys
    command = [sys.executable, str(paths.script(script))] + list(args)
    if clock is not None:
        command += ['--clock', clock]
    return command


def run_steps(steps, clock, session_id, prefix, skip=()):
    """Run `steps`, each `(script, args)`, in order, as subprocesses from the repository root, each
    one's exit code read from its own process. A close_stamp.py step whose key
    (`<phase>-<event>`) is already in close-stamps.yaml prints `<phase> <event> already stamped at
    <clock>; not stamped again` and the run goes on. The first non-zero exit stops the run: it
    prints `stopped at <script>: exit <code>` and returns that code. 0 when every step ran. A
    close_stamp.py step whose phase is in `skip` is not run, and says so; a step the settings name no tool for is not
    run, and the runner has said so (`say_skipped`)."""
    import sys
    for script, args in steps:
        if not runs(script):
            continue
        if script == STAMP_SCRIPT and args[0] in skip:
            print(f'{prefix}: {args[0]} {args[1]} not stamped: the phase does not run at this close',
                  flush=True)
            continue
        if script == STAMP_SCRIPT:
            phase, event = args
            _raw, stamps = read_stamps(paths.stamps_file(session_id))
            key = f'{phase}-{event}'
            if key in stamps:
                print(f'{prefix}: {phase} {event} already stamped at {stamps[key]}; not stamped '
                      'again', flush=True)
                continue
        command = step_command(script, args, clock)
        print(f'{prefix}: running {script}' + (f' {" ".join(args)}' if args else ''), flush=True)
        sys.stderr.flush()
        try:
            done = subprocess.run(command, cwd=str(paths.REPO_ROOT), env=child_env())
        except OSError as exc:
            raise CannotRun(f'{script} could not be started: {exc}')
        if done.returncode != 0:
            print(f'stopped at {script}: exit {done.returncode}', file=sys.stderr, flush=True)
            return done.returncode
    return 0


# ------------------------------------------------------------------ the uncertainties, numbered once

UNCERTAINTY_ID = re.compile(r'^(?P<task>.+)-U(?P<n>\d+)$')


def id_number(value, task):
    """The `<n>` of `<task>-U<n>`, or None where `value` is not an id of `task`."""
    match = UNCERTAINTY_ID.match(str(value or ''))
    if not match or match.group('task') != task:
        return None
    return int(match.group('n'))


def numbered_uncertainties(facts, data):
    """The input's `flagged-uncertainties`, each with its `u_id`: an item's own
    `u-id` kept; each new one numbered in input order from the facts' `next-uncertainty-id` for the
    primary held task, or from one above the highest number among the input's own `u-id`s of that
    task, whichever is higher, so a carried id no envelope holds is never minted twice.
    `flagged_by` is the invoking role. Each item is `{u_id, claim, why_unverifiable,
    resolution_path, flagged_by}`; `u_id` is None where the close holds no task to number under."""
    given = data.get('flagged-uncertainties') or []
    held = list(data.get('held-task-ids') or [])
    figure = str(data.get('invoking-figure') or '').strip()
    primary = held[0] if held else None
    first = 1
    if primary is not None:
        fact = next((h for h in facts.get('held') or [] if h.get('task-id') == primary), {})
        value = fact.get('next-uncertainty-id')
        if not isinstance(value, str):
            raise CannotRun(f'close-facts.yaml holds no next-uncertainty-id for {primary}; run '
                            'close_facts.py again')
        if not value.startswith('absent'):
            number = id_number(value, primary)
            if number is None:
                raise CannotRun(f'close-facts.yaml: next-uncertainty-id {value!r} is not '
                                f'{primary}-U<n>')
            first = number
        carried = [id_number(item.get('u-id'), primary) for item in given if isinstance(item, dict)]
        carried = [n for n in carried if n is not None]
        if carried:
            first = max(first, max(carried) + 1)
    out, n = [], first
    for item in given:
        if not isinstance(item, dict):
            raise Refused('flagged-uncertainties must be a list of {claim, why-unverifiable, '
                          'resolution-path} mappings')
        u_id = item.get('u-id')
        if u_id is None and primary is not None:
            u_id = f'{primary}-U{n}'
            n += 1
        out.append({'u_id': u_id, 'claim': item.get('claim'),
                    'why_unverifiable': item.get('why-unverifiable'),
                    'resolution_path': item.get('resolution-path'), 'flagged_by': figure})
    return out


def uncertainty_lines(items):
    """One line per item: `- <u-id> — <claim> (why unverifiable: <…>; resolution path: <…>)`, which
    passes the kickoff lint's `- <task>-U<n> — <claim>` and keeps one item to a line."""
    lines = []
    for item in items:
        claim = ' '.join(str(item['claim']).split())
        why = ' '.join(str(item['why_unverifiable']).split())
        path = ' '.join(str(item['resolution_path']).split())
        head = f'- {item["u_id"]} — ' if item.get('u_id') else '- '
        lines.append(f'{head}{claim} (why unverifiable: {why}; resolution path: {path})')
    return lines


def disposition_lines(data):
    """`uncertainty-dispositions`, one line per item: `- <u-id>: <disposition> — <basis>`."""
    lines = []
    for item in data.get('uncertainty-dispositions') or []:
        if isinstance(item, dict):
            basis = ' '.join(str(item.get('basis')).split())
            lines.append(f'- {item.get("u-id")}: {item.get("disposition")} — {basis}')
    return lines


ABSENT_MARK = 'absent:'


# ------------------------------------------------------------------ the machine

MACHINE_FILE = 'machine.json'
WORKSPACE_ROOT = 'workspace-root'


def machine_declarations():
    """[(folder name, declaration)] for each folder under config/environment/ holding a
    machine.json, in name order. A declaration that is not a JSON object naming its `system` cannot
    run, naming the file."""
    home = paths.ENVIRONMENT_DIR
    if not home.is_dir():
        raise CannotRun(f'{home} does not exist; the machine declarations live there')
    found = []
    for folder in sorted(p for p in home.iterdir() if p.is_dir() and not p.name.startswith('.')):
        where = folder / MACHINE_FILE
        if not where.is_file():
            continue
        try:
            data = json.loads(where.read_text(encoding='utf-8'))
        except ValueError as exc:
            raise CannotRun(f'{where} is not readable JSON: {exc}')
        if not isinstance(data, dict) or not isinstance(data.get('system'), str) \
                or not data['system'].strip():
            raise CannotRun(f'{where} names no system')
        found.append((folder.name, data))
    return found


def declared_environment(word):
    """`word`, stripped, where it is the name of a folder machine_declarations() gives; else a
    refusal naming the declared folders. The one check on a machine a close is told, such as a
    `handoff-to` item's `environment`: a group's name or an undeclared spelling is no machine."""
    given = word.strip() if isinstance(word, str) else word
    if not paths.named('ENVIRONMENT_DIR'):
        if isinstance(given, str) and given and not set('()\n') & set(given):
            return given
        raise Refused(f"environment {word!r} cannot be used. Give this machine's name on one line, without brackets.")
    declared = [name for name, _data in machine_declarations()]
    if isinstance(given, str) and given in declared:
        return given
    raise Refused(f'environment {word!r} is no declared machine; the machine declarations under '
                  f'{paths.ENVIRONMENT_DIR} give {", ".join(declared) or "none"}')


def environment():
    """The record field `environment`: the name of the folder under ENVIRONMENT_DIR whose
    machine.json names the operating system this close runs on, as Python's platform.system()
    reports it. It reads no working
    directory and no input, so a close run from any folder finds its machine. Where two
    declarations name the system, the one whose `workspace-root` holds the close's repository wins;
    a close in neither, or in both, refuses naming them. A system no declaration names refuses,
    naming it."""
    import platform
    from pathlib import Path
    system = platform.system()
    if not paths.named('ENVIRONMENT_DIR'):
        return system
    declared = machine_declarations()
    named = [(name, data) for name, data in declared if data['system'].strip() == system]
    if not named:
        listed = ', '.join(f'{name} ({data["system"]})' for name, data in declared) or 'none'
        raise Refused(f'environment: no machine declaration under {paths.ENVIRONMENT_DIR} names the '
                      f'system {system!r}; the declarations name {listed}')
    if len(named) == 1:
        return named[0][0]
    names = ', '.join(name for name, _data in named)
    holding = []
    for name, data in named:
        root = data.get(WORKSPACE_ROOT)
        if not isinstance(root, str) or not root.strip():
            raise Refused(f'environment: {names} each name the system {system!r}, and {name} names no '
                          f'{WORKSPACE_ROOT} to tell them apart')
        if paths.is_inside(paths.REPO_ROOT, Path(os.path.expanduser(root.strip()))):
            holding.append(name)
    if len(holding) == 1:
        return holding[0]
    raise Refused(f'environment: {names} each name the system {system!r}, and the workspace-root '
                  f'of {"both" if holding else "neither"} holds this close\'s repository '
                  f'({paths.REPO_ROOT})')


# ------------------------------------------------------------------ the input's older keys

def renamed_keys():
    """{an input key's older name: the name it has now}. Two of the older names were a workspace's own words, the ones
    its settings still give for the reviewer and for a kind of work, so each is built from the setting and stands here
    only where it differs from the new name."""
    older = {'lane-manifests': 'reviewer-manifest', f'{paths.reviewer_word()}-manifest': 'reviewer-manifest',
             paths.record_word('work-kind'): 'work-kind'}
    return {old: new for old, new in older.items() if old != new}


# ------------------------------------------------------------------ files and times, from close_facts.py

def repo_path(text):
    """A path as the queue writes it, relative to this repository: a leading `<repository>/` is the
    same repository named from the folder above it."""
    text = text.strip().strip('`')
    candidate = paths.REPO_ROOT / text
    prefix = f'{paths.repository_name()}/'
    if not candidate.exists() and text.startswith(prefix):
        candidate = paths.REPO_ROOT / text[len(prefix):]
    return candidate


def frontmatter(path):
    text = path.read_text(encoding='utf-8')
    if not text.startswith('---'):
        return {}
    end = text.find('\n---', 3)
    if end == -1:
        return {}
    try:
        data = yaml.safe_load(text[3:end])
    except yaml.YAMLError:
        return {}
    return data if isinstance(data, dict) else {}


def moment_of(text):
    """An ISO 8601 time as an aware datetime, or None where it is not one."""
    try:
        when = datetime.fromisoformat(str(text).strip().replace('Z', '+00:00'))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


# ------------------------------------------------------------------ close-derived.yaml, from close_derive.py

DERIVED_NAME = 'close-derived.yaml'


def given(value):
    return value is not None


def laid_in(data, fill):
    """`data` with one fill laid in, where the place is still empty; the mappings on its path copied."""
    out = dict(data)
    path = fill['path']
    if path[0] == 'close-out':
        out['close-out'] = [dict(i, outcome=fill['value']) if isinstance(i, dict) and i.get('task-id') == path[1]
                            and not given(i.get('outcome')) else i for i in out.get('close-out') or []]
        return out
    target = out
    for key in path[:-1]:
        inner = target.get(key)
        target[key] = dict(inner) if isinstance(inner, dict) else {}
        target = target[key]
    if not given(target.get(path[-1])):
        target[path[-1]] = fill['value']
    return out


def input_digest(folder):
    where = folder / INPUT_NAME
    return hashlib.sha256(where.read_bytes()).hexdigest() if where.is_file() else None


def overlay(document, data):
    """`data` with the document's values where the input gives none (module docstring)."""
    out = dict(data)
    for field, entry in (document.get('read') or {}).items():
        if out.get(field) is None and isinstance(entry, dict) and 'value' in entry:
            out[field] = entry['value']
    homes = {h.get('index'): h for h in document.get('kickoff-homes') or [] if isinstance(h, dict)}
    items = out.get('handoff-to')
    if isinstance(items, list):
        laid = []
        for index, item in enumerate(items):
            home = homes.get(index)
            if (isinstance(item, dict) and item.get('kickoff-home') is None and home
                    and 'value' in home):
                item = dict(item, **{'kickoff-home': home['value']})
            laid.append(item)
        out['handoff-to'] = laid
    # The next step's places, where the input gives none.
    for fill in document.get('filled') or []:
        if not isinstance(fill, dict) or not fill.get('path'):
            continue
        if fill.get('item') is None:
            out = laid_in(out, fill)
        elif isinstance(out.get('handoff-to'), list) and fill['item'] < len(out['handoff-to']):
            items = list(out['handoff-to'])
            items[fill['item']] = laid_in(items[fill['item']], fill)
            out['handoff-to'] = items
    return out


def merged(folder, data):
    """`data` with close-derived.yaml laid over it, where the file exists; refused as cannot-run where
    it was read from another version of close-input.yaml."""
    where = folder / DERIVED_NAME
    if not where.is_file():
        return data
    try:
        document = yaml.safe_load(where.read_text(encoding='utf-8')) or {}
    except yaml.YAMLError as exc:
        raise CannotRun(f'{where} does not parse as YAML: {exc}')
    if not isinstance(document, dict):
        raise CannotRun(f'{where} is not a mapping')
    if document.get('input-sha256') != input_digest(folder):
        raise CannotRun(f'{where} was read from another version of close-input.yaml; run '
                        'close_derive.py again')
    return overlay(document, data)


# ------------------------------------------------------------------ checkout facts, from close_derive.py

def trees_of(repo):
    """Every working tree under the workspace root of the repository the queue calls `repo`."""
    import handoff_items
    if repo == paths.repository_name():
        agents = common_folder(paths.REPO_ROOT)
        return [t for t in paths.working_trees() if common_folder(t) == agents]
    return [t for t in paths.working_trees() if repo in handoff_items.repository_names(t)]


def branch_of(tree):
    code, out, _err = git(tree, 'symbolic-ref', '--short', 'HEAD')
    return out.strip() if code == 0 else None


def checked_part(repo, branch):
    """`<branch> on <repo>`, with ` (worktree <path from the workspace root>)` where one working tree
    under the workspace root is on that branch and it is not the repository's main clone."""
    part = f'{branch} on {repo}'
    trees = [t for t in trees_of(repo) if branch_of(t) == branch]
    if len(trees) == 1:
        main = common_folder(trees[0])
        if (main is not None and trees[0].resolve() != main.parent.resolve()
                and paths.is_inside(trees[0], paths.workspace_root())):
            rel = trees[0].resolve().relative_to(paths.workspace_root().resolve()).as_posix()
            part += f' (worktree {rel})'
    return part


def checked_branch(value, given=None):
    """The queue `branch:` value rewritten from this close's checkout facts: each `<branch> on <repo>` the value names,
    in order, joined by `; `; where one working tree under the workspace root is on that branch and it is not the
    repository's main clone, ` (worktree <path from the workspace root>)` after it. Any other words go: they are an
    earlier session's, which no close read. None where the value names no `<branch> on <repo>`, so the field is left
    as it stands, and None where any `;` part does not read `<branch> on <repo>` (such as 'a new branch on
    notes-app'), since a rewrite would drop what it names.

    `given`, the handoff-to item's `branch`: each `<branch> on <repo>` it names for a repository the value does not is
    added after the value's parts, checked the same way; a repository the value names keeps the value's part. Where
    the value cannot be rewritten, it stands as it is and the added parts follow it."""
    import handoff_items
    named = handoff_items.named_branches(value)
    rewritten = None
    if named and all(
            not part.strip() or handoff_items.BRANCH_ON.match(
                handoff_items.AND.split(part.split(' — ')[0])[0])
            for part in handoff_items.without_notes(str(value)).split(';')):
        rewritten = '; '.join(checked_part(repo, branch) for repo, branch in named.items())
    added = [checked_part(repo, branch)
             for repo, branch in handoff_items.named_branches(given).items() if repo not in named]
    if not added:
        return rewritten
    stands = rewritten if rewritten is not None else str(value or '').strip()
    return '; '.join(([stands] if stands else []) + added)


# ------------------------------------------------------------------ the queue and git, from close_derive.py

TAKING = ('picked up by', 'opened and held by')
COAUTHOR = 'Co-Authored-By'


class Unread(Exception):
    """A field the system does not answer, with the reason."""


def read(value, source):
    return {'value': value, 'source': source}


def queue_entries():
    import queue_common
    return queue_common.queue_entries(queue_common.queue_text())


def held_tasks(session_id, started, facts, entries):
    """`held-task-ids` (module docstring)."""
    import queue_common
    if (isinstance(facts, dict) and started and str(facts.get('close-started-at')) == started
            and isinstance(facts.get('held'), list)):
        held = [h.get('task-id') for h in facts['held'] if isinstance(h, dict)]
        return read(held, 'close-facts.yaml of this close, whose held tasks close_facts.py checked '
                          'against the queue')
    found = []
    for entry in entries:
        custody = queue_common.read_custody(entry['items'])
        if custody['state']['holder'] == session_id or (
                started and queue_common.closed_this_close(custody, session_id, started)):
            found.append(entry['fields']['task-id'])
    if len(found) > 1:
        raise Unread(f'the queue shows {len(found)} tasks held by this session ({", ".join(found)}); '
                     'which is primary is judgement, so the input names held-task-ids, primary first')
    shown = found[0] if found else 'none'
    return read(found, f'the queue: the entries whose latest custody postscript shows session '
                       f'{session_id} holding them ({shown})')


def branches_of(entry):
    import handoff_items
    return handoff_items.named_branches(entry['fields'].get('branch'))


def project_branch(task, entry):
    """(repository, branch) the entry's `branch:` names for its work: the one project repository, or
    this repository where it names this one alone. Unread otherwise."""
    if entry is None:
        raise Unread(f'{task} has no queue entry')
    named = branches_of(entry)
    if not named:
        raise Unread(f'the queue entry of {task} names no `<branch> on <repository>` in its branch: '
                     f'{entry["fields"].get("branch")!r}')
    own = paths.repository_name()
    projects = {repo: branch for repo, branch in named.items() if repo != own}
    if len(projects) > 1:
        raise Unread(f'the queue entry of {task} names {len(projects)} project repositories '
                     f'({", ".join(sorted(projects))}); which one holds the work is judgement')
    if projects:
        return next(iter(projects.items()))
    return own, named[own]


def invoking_figure(task, entry, session_id):
    """`invoking-figure`: the role named in this session's latest `picked up by` or
    `opened and held by` postscript on the primary held task's queue entry."""
    import queue_common
    if entry is None:
        raise Unread(f'{task} has no queue entry')
    found = None
    for text in entry['items']:
        if any(text.startswith(verb) for verb in TAKING) and queue_common.last_group(text) == session_id:
            found = text
    figure = (queue_common.figure_of(found) or '').strip().lower() if found else ''
    if not figure:
        raise Unread(f'the queue entry of {task} holds no `picked up by` or `opened and held by` of '
                     f'session {session_id}, so it names no role for this session')
    return read(figure, f'the queue entry of {task}: this session\'s latest postscript, {found!r}')


def taken_at(entry, session_id):
    """The stamp of this session's latest `picked up by` or `opened and held by` on the entry."""
    import queue_common
    found = None
    for text in entry['items']:
        if any(text.startswith(verb) for verb in TAKING) and queue_common.last_group(text) == session_id:
            stamp = queue_common.STAMP_AT.search(text)
            if stamp:
                found = stamp.group(1)
    return found


def moment(text):
    try:
        when = datetime.fromisoformat(str(text).strip().replace('Z', '+00:00'))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def own_log(tree, branch, since):
    """git log of the commits on `branch` since `since` that no other branch holds, local or remote
    (its own remote copies aside): a branch cut from another after the session took the task carries
    that branch's commits, which are other sessions' work. A symbolic ref, such as
    `refs/remotes/origin/HEAD`, is passed over: it names a branch already listed, and where it names
    this one it would drop every pushed commit."""
    code, out, err = git(tree, 'for-each-ref', '--format=%(refname) %(symref)', 'refs/heads',
                         'refs/remotes')
    if code != 0:
        raise Unread(f'git for-each-ref in {tree} exited {code}: {err}')
    own = f'refs/heads/{branch}'
    refs = [line.split()[0] for line in out.splitlines() if len(line.split()) == 1]
    others = [r for r in refs if r != own and not (r.startswith('refs/remotes/')
                                                   and r.split('/', 3)[-1] == branch)]
    revisions = '\n'.join([own] + [f'^{r}' for r in others]) + '\n'
    try:
        done = subprocess.run(['git', '-C', str(tree), 'log', '--stdin', f'--since={since}',
                               '--format=%H%x1f%cI%x1f%s%x1f%(trailers:key=' + COAUTHOR
                               + ',valueonly,separator=%x1d)%x1e'],
                              input=revisions.encode('utf-8'), capture_output=True)
    except OSError as exc:
        raise Unread(f'git could not be started in {tree}: {exc}')
    if done.returncode != 0:
        said = done.stderr.decode('utf-8', 'replace').strip()
        raise Unread(f'git log of {branch} in {tree} exited {done.returncode}: {said}')
    return done.stdout.decode('utf-8', 'replace')


def session_commits(task, session_id, until, entries):
    """[(sha, committed at, subject, [attributions])] newest first, and (repository, branch, since):
    the commits on the task's own branch since this session took it (module docstring)."""
    by_task = {e['fields']['task-id']: e for e in entries}
    entry = by_task.get(task)
    repo, branch = project_branch(task, entry)
    sharing = sorted(t for t, e in by_task.items() if t != task and branches_of(e).get(repo) == branch)
    if sharing:
        raise Unread(f'{branch} on {repo} is not {task}\'s own branch: the queue entries of '
                     f'{", ".join(sharing)} name it too, so its commits may be another session\'s')
    since = taken_at(entry, session_id)
    if since is None or moment(since) is None:
        raise Unread(f'the queue entry of {task} holds no `picked up by` or `opened and held by` of '
                     f'session {session_id}, so the session\'s start on the task is not recorded')
    trees = trees_of(repo)
    if not trees:
        raise Unread(f'no working tree of {repo} lies under the workspace root')
    out = own_log(trees[0], branch, since)
    start, end = moment(since), moment(until) if until else None
    found = []
    for record in out.split('\x1e'):
        record = record.strip('\n')
        if not record:
            continue
        sha, when, subject, trailers = (record.split('\x1f') + ['', '', '', ''])[:4]
        at = moment(when)
        if at is None or at < start or (end is not None and at > end):
            continue
        names = [t.strip() for t in trailers.split('\x1d') if t.strip()]
        found.append((sha, when, subject.strip(), names))
    if not found:
        shown = f' and {until}' if until else ' and now'
        raise Unread(f'{branch} on {repo} holds no commit between {since} (session {session_id} took '
                     f'{task}){shown}')
    return found, (repo, branch, since)


# ------------------------------------------------------------------ commits, from commit_paths.py

LIST_KEYS = ('lifecycle', 'entries')


def message_of(data):
    message = data.get('commit-message')
    if (not isinstance(message, dict) or set(message) != {'title', 'body'}
            or not all(isinstance(message[k], str) and message[k].strip() for k in message)):
        raise Refused('commit-message must be {title, body}, both non-empty')
    return message['title'].strip(), message['body'].strip()


def last_line(node, lines):
    """The last line holding content of a block node, marks read from the composed node."""
    last = node.start_mark.line
    stack = [node]
    while stack:
        current = stack.pop()
        if isinstance(current, yaml.ScalarNode) or getattr(current, 'flow_style', False):
            end = current.end_mark
            last = max(last, end.line if end.column > 0 else end.line - 1)
        elif isinstance(current, yaml.MappingNode):
            for key, value in current.value:
                stack += [key, value]
        elif isinstance(current, yaml.SequenceNode):
            stack += list(current.value)
    while last > node.start_mark.line and not lines[last].strip():
        last -= 1
    return last


def closing_entry(root, session_id):
    """(document list key, index, entry node): the last entry whose `session` is this session's."""
    if not isinstance(root, yaml.MappingNode):
        raise Refused('the lifecycle is not a mapping')
    for key, value in root.value:
        if key.value in LIST_KEYS and isinstance(value, yaml.SequenceNode):
            found = [(n, item) for n, item in enumerate(value.value)
                     if isinstance(item, yaml.MappingNode)
                     and any(k.value == 'session' and v.value == session_id for k, v in item.value)]
            if found:
                return key.value, found[-1][0], found[-1][1]
    raise Refused(f'no closing entry for session {session_id} under lifecycle: or entries:; the task-records dispatch '
                  'writes it')


def changed(repo, rels):
    code, out, err = git(repo, 'status', '--porcelain=v1', '--untracked-files=all', '--', *rels)
    if code != 0:
        raise CannotRun(f'git status in {repo} exited {code}: {err}')
    found = []
    for line in out.splitlines():
        if len(line) > 3:
            path = line[3:].split(' -> ')[-1].strip('"')
            found.append(path)
    return found


def commit(repo, rels, title, body, also=()):
    """`git add` then `git commit -m <title> -m <body> -- <paths>`; the file list checked.

    `also` names unclaimed paths the caller adds, each already found to differ from HEAD:
    backfill_sha.py's session ledger. They ride with the changed claimed paths and the file-list
    check holds them to the same rule."""
    differing = changed(repo, rels)
    for rel in rels:
        if rel not in differing:
            print(f'claimed, unchanged: {repo / rel}')
    # Each named file alone: a folder in `also` lets nothing beneath it ride.
    extra_named = ([rel for rel in changed(repo, list(also)) if rel in also and rel not in differing]
                   if also else [])
    differing = differing + extra_named
    code, _out, err = git(repo, 'add', '--', *differing)
    if code != 0:
        raise CannotRun(f'git add in {repo} exited {code}: {err}')
    code, _out, err = git(repo, 'commit', '-m', title, '-m', body, '--', *differing)
    if code != 0:
        raise CannotRun(f'git commit in {repo} exited {code}: {err}')
    code, out, err = git(repo, 'show', '--name-only', '--format=', 'HEAD')
    listed = sorted(line for line in out.splitlines() if line.strip())
    if sorted(differing) != listed:
        extra = sorted(set(listed) - set(differing))
        missing = sorted(set(differing) - set(listed))
        beside = f' (beside them only {sorted(also)})' if also else ''
        raise Refused(f'the commit in {repo} holds other than the changed claimed paths{beside}: '
                      f'committed but not claimed {extra}; claimed but not committed {missing}')
    code, sha, _err = git(repo, 'rev-parse', '--short', 'HEAD')
    print(f'committed: {repo}: {sha.strip()}: {len(listed)} paths')


# ------------------------------------------------------------------ a record's session, from commit_session_records.py

SESSION_KEYS = ('session_id', 'session')


def session_of(line):
    """The row's session, from `session_id` or `session`; None where the line does not parse."""
    try:
        row = json.loads(line)
    except ValueError:
        return None
    if not isinstance(row, dict):
        return None
    for key in SESSION_KEYS:
        if isinstance(row.get(key), str):
            return row[key]
    return ''


SHORTEST_PREFIX = 8


def session_failure_files(session_id):
    """This session's files of agent-ethics failure rows, sorted: `<session>.jsonl` in `paths.FAILURE_ROWS` under the
    main checkout, where the recording rule's one config path puts them. A name matches as the skill's rows.py matches
    it: equal, or one a prefix of the other and the shorter of eight characters or more. The capture log beside them,
    `failure-capture.jsonl`, is shared by every session and holds no row: its name matches no session's id."""
    if not paths.named('FAILURE_ROWS'):
        return []
    main = paths.main_checkout(paths.REPO_ROOT) or paths.REPO_ROOT

    def ours(name):
        shorter, longer = sorted((name, session_id), key=len)
        return name == session_id or (len(shorter) >= SHORTEST_PREFIX and longer.startswith(shorter))
    return sorted(p for p in main.joinpath(*paths.relative('FAILURE_ROWS')).glob('*.jsonl') if ours(p.stem))


def generated_by(where):
    """The front matter's `generated.by`, or None."""
    try:
        text = where.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError):
        return None
    if not text.startswith('---'):
        return None
    parts = text.split('\n---', 1)
    try:
        front = yaml.safe_load(parts[0].lstrip('-').lstrip('\n'))
    except yaml.YAMLError:
        return None
    made = front.get('generated') if isinstance(front, dict) else None
    by = made.get('by') if isinstance(made, dict) else None
    return by if isinstance(by, str) else None
