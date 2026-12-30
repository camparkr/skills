#!/usr/bin/env python3
"""Stamp a close phase's start or finish from the clock, into `close-stamps.yaml`.

    python3 close_stamp.py <phase> started|finished [--clock <ISO 8601>]
    python3 close_stamp.py reflection-at-close surfaced [--clock <ISO 8601>]
    python3 close_stamp.py procedure-read [--clock <ISO 8601>]

    exit 0    the stamp is written, and printed
    exit 1    refused, nothing written: a second stamp of the same kind for a phase, a `finished`
              with no `started`, a `reflection-at-close finished` with no review on file, any stamp in
              the folder of a close that has ended,
              `--clock` without CLOSE_TOOLS_TEST=1, or an argument refused
    exit 2    cannot run: no git repository, or the harness contract cannot be loaded;
              or any unexpected error, from the first import on, as one line with no
              traceback
    exit 3    a declared absence: no harness declares a session id this process can read

The file is `close-stamps.yaml` in `CLOSE_SCRATCH/close-<session-id>/`, outside the
repository, and this script is its only writer. Each stamp is one key, `<phase>-started` or
`<phase>-finished`, holding the clock in UTC to the second with a `Z`. At `close started` it also
records `close-base`, `git rev-parse HEAD` in this repository: the commit the close measures
changes from; and `repository-bases`, the HEAD of every git working tree the close looks in
(`paths.working_trees`), keyed by its resolved path, which records_common.py reads as each record's
base. Stamped once: close_prepare.py run again skips this stamp, so the bases stand.

Facts are read, never typed: the time from the clock, the session id from the harness's own variable
or its declared `evidence.self-identification` through the HARNESS_CONTRACT tool, the close base
from git. `--clock` pins the time for a replay and is refused unless CLOSE_TOOLS_TEST=1.

The write is an append, checked by parsing: the file is re-read just before writing and must
not have changed since it was read; afterwards it must parse to the document before plus the new
keys, key count included, or the original bytes are restored and the script exits 1.

The procedure-read stamp. `close_stamp.py procedure-read`, taken as the
parent opens the skill's `session-close/session-close.md`, records `procedure-read`,
the clock, and `procedure-read-sha256`, the sha256 of the file's bytes as they are now.
`close_prepare.py` refuses a close whose stamp is missing or names another version. Stamped again
for the same version, it writes nothing and exits 0 with a notice; stamped again after the file
changed, it replaces both keys, the whole file rewritten and checked by parsing. It takes
no `started` or `finished`.

The surfaced stamp. `close_stamp.py reflection-at-close surfaced`, taken as the parent puts the
reflection to the user, records `reflection-at-close-surfaced`: before it the parent composed, after
it the user read and confirmed, so the user's own time can be told from the session's. Refused for
any other phase, before `started`, after `finished`, or a second time.

The review gate. `close_stamp.py reflection-at-close finished`, which every path stamps, is refused
while the reviewer's review is not on file at the path `stamp_review_brief.py` set in its run-time
row. `surfaced` does not check it.

What was reviewed. With `reflection-at-close-finished` go
`reflection-at-close-sha256`, the digest of the reflection (memory_common.reflection_digest), and
`reflection-at-close-review`, the path of the review it was finished on. `finished` is taken again only where the
reflection has changed since and another review is on file; the three keys are then replaced.

An ended close's folder. Where close-stamps.yaml holds `close-finished`, every stamp is refused: the
folder's base, facts and run-time rows are that close's, and another close starts from no folder.

Each run records its run time through `run_record.py`, whatever its exit code.
"""

import sys

SCRIPT = 'close_stamp.py'
EXIT_REFUSED = 1
EXIT_CANNOT_RUN = 2
EXIT_ABSENT = 3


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
    import hashlib
    import importlib.util
    import os
    import re
    import subprocess
    import time
    from datetime import datetime, timezone
    from pathlib import Path

    import yaml

    import paths
    import run_record
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)


EVENTS = ('started', 'surfaced', 'finished')
# The one phase with a point between its two stamps: the reflection put to the user.
SURFACED_PHASE = 'reflection-at-close'
PHASE = re.compile(r'^[a-z][a-z0-9]*(-[a-z0-9]+)*$')
SESSION_ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]*$')
REFLECTION_FINISHED = f'{SURFACED_PHASE}-finished'
REFLECTION_DIGEST = f'{SURFACED_PHASE}-sha256'
REFLECTION_REVIEW = f'{SURFACED_PHASE}-review'
CLOSE_FINISHED = 'close-finished'
CLOSE_BASE = 'close-base'
REPOSITORY_BASES = 'repository-bases'
PROCEDURE_READ = 'procedure-read'
PROCEDURE_DIGEST = 'procedure-read-sha256'
TEST_SWITCH = 'CLOSE_TOOLS_TEST'


class Refused(Exception):
    """Exit 1, nothing written. `faults` holds each fault it names: one, or every fault a check
    collected (`Faults`), the message then those faults joined by `; `."""

    def __init__(self, *args):
        super().__init__(*args)
        self.faults = [str(args[0])] if args else []


def refused_all(faults):
    """One Refused naming every fault in `faults`, a list of messages."""
    exc = Refused('; '.join(faults))
    exc.faults = list(faults)
    return exc


class Faults:
    """Every fault a check finds, so one run names them all. Each field's tests run in `with faults.field():`; its
    first Refused ends that field only, and the check goes on to the next. `done()` raises one Refused holding them
    all, or returns. `prefix` goes before each fault, as an item's label does."""

    def __init__(self, prefix=None):
        self.prefix = prefix
        self.found = []

    def add(self, exc):
        for fault in getattr(exc, 'faults', None) or [str(exc)]:
            self.found.append(f'{self.prefix}: {fault}' if self.prefix else fault)

    def field(self):
        return _Field(self)

    def done(self):
        if self.found:
            raise refused_all(self.found)


class _Field:
    def __init__(self, faults):
        self.faults = faults

    def __enter__(self):
        return self

    def __exit__(self, kind, exc, _trace):
        if kind is not None and issubclass(kind, Refused):
            self.faults.add(exc)
            return True
        return False


class CannotRun(Exception):
    """Exit 2."""


class Absent(Exception):
    """Exit 3."""


def clock_text(moment):
    return moment.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def pinned_clock(text, environ):
    """The test clock: refused unless CLOSE_TOOLS_TEST=1."""
    if environ.get(TEST_SWITCH) != '1':
        raise Refused(f'--clock pins the time for tests only and needs {TEST_SWITCH}=1')
    try:
        moment = datetime.fromisoformat(text.replace('Z', '+00:00'))
    except ValueError:
        raise Refused(f'--clock {text!r} is not an ISO 8601 time')
    if moment.tzinfo is None:
        raise Refused(f'--clock {text!r} carries no time zone; write it in UTC with a Z')
    return clock_text(moment)


def load_harness_contract():
    """`harness_contract.py`, loaded by its path from the table."""
    where = paths.HARNESS_CONTRACT
    if not where.is_file():
        raise CannotRun(f'the harness contract is not at {where}')
    spec = importlib.util.spec_from_file_location('harness_contract', str(where))
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        raise CannotRun(f'the harness contract at {where} would not load: {exc}')
    return module


# The session id where the settings name no harness contract: the user's own variable first, else the one a harness
# sets.
OWN_SESSION = 'SESSION_HANDOFF_ID'
HARNESS_SESSIONS = ('CLAUDE_CODE_SESSION_ID', 'CODEX_THREAD_ID')


def session_variable(environ=None):
    """The session id from the environment alone, or a declared absence where no variable, or more than one harness's,
    holds it."""
    environ = os.environ if environ is None else environ
    if environ.get(OWN_SESSION):
        return environ[OWN_SESSION]
    held = [name for name in HARNESS_SESSIONS if environ.get(name)]
    if not held:
        raise Absent(f'No session id found. Set {OWN_SESSION} to one value for the whole session, then run this again.')
    if len(held) > 1:
        raise Absent(f"{' and '.join(held)} are both set. Set {OWN_SESSION} to this session's id, then run this again.")
    return environ[held[0]]


def read_session_id(environ=None):
    """The session id from the harness's declared self-identification, or a declared absence. Where the settings
    name no harness contract, from the environment (`session_variable`)."""
    if paths.named('HARNESS_CONTRACT'):
        contract = load_harness_contract()
        found = contract.caller_session(environ=environ, directory=str(paths.HARNESSES_DIR))
        value = found.get('caller_session')
        if not isinstance(value, str):
            reason = value.get('reason') if isinstance(value, dict) else value
            raise Absent(f'no session id: {reason}')
    else:
        value = session_variable(environ)
    if not SESSION_ID.match(value):
        raise Refused(f'the declared session id {value!r} cannot name a folder')
    return value


def read_stamps(where):
    """(the file's bytes, its document) or (None, {}) when it does not exist yet."""
    if not where.exists():
        return None, {}
    raw = where.read_bytes()
    try:
        document = yaml.safe_load(raw.decode('utf-8'))
    except (UnicodeDecodeError, yaml.YAMLError) as exc:
        raise Refused(f'{where} does not parse as YAML: {exc}')
    if document is None:
        document = {}
    if not isinstance(document, dict):
        raise Refused(f'{where} is not a mapping of stamps')
    return raw, document


def child_text(raw):
    """Another process's output as text, its line ends '\n': a Windows child writes '\r\n' to a
    text-mode stdout, which the readers' patterns and the records they write must not carry."""
    return raw.decode('utf-8', 'replace').replace('\r\n', '\n')


def child_env(base=None):
    """The environment for a Python child a close script starts: `base` (default the process's own)
    with PYTHONIOENCODING=utf-8 and PYTHONUTF8=1, so the child reads, writes and prints UTF-8 on
    Windows as on the Mac."""
    import os
    env = dict(os.environ if base is None else base)
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUTF8'] = '1'
    return env


def git_head():
    try:
        done = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=str(paths.REPO_ROOT),
                              capture_output=True)
    except OSError as exc:
        raise CannotRun(f'git could not be started: {exc}')
    if done.returncode != 0:
        said = done.stderr.decode('utf-8', 'replace').strip()
        raise CannotRun(f'git rev-parse HEAD exited {done.returncode} in {paths.REPO_ROOT}: {said}')
    return child_text(done.stdout).strip()


# The procedure the parent reads as the close opens, and whose sha256 the stamp records: one of the skill's own
# files, found in its step folder. The other steps' procedures are read when their step is reached.
PROCEDURE = 'session-close.md'


def procedure_digest():
    """The sha256 of the procedure's bytes, in hex; cannot run where it is missing."""
    where = paths.script(PROCEDURE)
    try:
        return hashlib.sha256(where.read_bytes()).hexdigest()
    except OSError as exc:
        raise CannotRun(f'the parent procedure {where} cannot be read: {exc}')


def procedure_rel():
    """The procedure as a message names it: its step folder and its name, since it is not under the root."""
    where = paths.script(PROCEDURE)
    return f'{where.parent.name}/{where.name}'


def replace_checked(where, before_raw, document, entries):
    """Write `document` with `entries` set, whole: re-read, write, parse, compare; restore
    on a mismatch. For a stamp that may be taken again: procedure-read, and `reflection-at-close finished`."""
    now_raw = where.read_bytes() if where.exists() else None
    if now_raw != before_raw:
        raise Refused(f'{where} changed between its read and this write; nothing written')
    expected = dict(document)
    expected.update(entries)
    where.parent.mkdir(parents=True, exist_ok=True)
    with open(where, 'w', encoding='utf-8', newline='') as out:
        out.write(yaml.safe_dump(expected, sort_keys=False, default_flow_style=False,
                                 allow_unicode=True))
    after = yaml.safe_load(where.read_text(encoding='utf-8')) or {}
    if after != expected:
        if before_raw is None:
            where.unlink()
        else:
            where.write_bytes(before_raw)
        raise Refused(f'{where} did not parse to its document with the new stamp after the write; '
                      'the original bytes are restored')


def stamp_procedure_read(where, before_raw, document, clock):
    """The procedure-read stamp: nothing written where it already names this version."""
    digest = procedure_digest()
    if document.get(PROCEDURE_DIGEST) == digest:
        print(f'{PROCEDURE_READ} already stamped at {document.get(PROCEDURE_READ)} for this version '
              f'of {procedure_rel()} ({digest}); not stamped again')
        return 0
    entries = {PROCEDURE_READ: clock, PROCEDURE_DIGEST: digest}
    if PROCEDURE_DIGEST in document or PROCEDURE_READ in document:
        replace_checked(where, before_raw, document, entries)
    else:
        append_checked(where, before_raw, document, entries)
    print(f'stamped: {where}')
    for key, value in entries.items():
        print(f'{key}: {value}')
    return 0


def refuse_ended(session_id, stamps):
    """Refused where `stamps` are those of a close that has ended: its folder holds that close's base, facts and
    run-time rows, so no other close starts in it."""
    if stamps.get(CLOSE_FINISHED):
        raise Refused(f'{paths.close_folder(session_id)} is the folder of a close that ended at {stamps[CLOSE_FINISHED]}. '
                      'Where that close still has a step to run, go on with it: close_finish.py, or push_branch.md '
                      'after a conflict. Where it has none, delete the folder and open this close from its first step')


def entries_for(phase, event, document, clock):
    """The keys this stamp adds, or a refusal naming why it may not be added."""
    key = f'{phase}-{event}'
    if key in document:
        raise Refused(f'{key} is already stamped ({document[key]}); a phase is stamped once')
    if event == 'surfaced':
        if phase != SURFACED_PHASE:
            raise Refused(f'only {SURFACED_PHASE} is stamped surfaced, not {phase}')
        if f'{phase}-started' not in document:
            raise Refused(f'{phase}-started is absent, so {phase} cannot be stamped surfaced')
        if f'{phase}-finished' in document:
            raise Refused(f'{phase} is already finished ({document[phase + "-finished"]}); surfaced comes before it')
    if event == 'finished' and f'{phase}-started' not in document:
        raise Refused(f'{phase}-started is absent, so {phase} cannot be stamped finished')
    entries = {key: clock}
    if phase == 'close' and event == 'started':
        if CLOSE_BASE in document:
            raise Refused(f'{CLOSE_BASE} is already recorded ({document[CLOSE_BASE]})')
        entries[CLOSE_BASE] = git_head()
        # The HEAD of every working tree the close looks in, which records_common.py reads as each record's base.
        entries[REPOSITORY_BASES] = paths.tree_heads()
    return entries


REVIEW_SCRIPT = 'stamp_review_brief.py'
# The review's file name ends so.
REVIEW_SUFFIX = '-close-review.md'


def review_on_file(session_id):
    """The path of the reviewer's review of the close's prose, as the run-time row gives it. `reflection-at-close
    finished` is refused while it is not on file. The review's path is the one stamp_review_brief.py set: the last
    path ending in its REVIEW_SUFFIX in the `wrote` of its latest exit-0 run-time row, read as verify_claims.py reads
    that row."""
    import close_common as common  # here, not at the top: close_common imports this module
    rows = [r for r in common.session_rows(session_id)
            if r.get('script') == REVIEW_SCRIPT and r.get('exit') == 0]
    named = [w for w in (rows[-1].get('wrote') or []) if str(w).endswith(REVIEW_SUFFIX)] if rows else []
    if not named:
        raise Refused(f'{REVIEW_SCRIPT} has not stamped the review brief, so no review is on file; have the '
                      'authored prose reviewed before the reflection is stamped finished')
    if not common.repo_file(named[-1]).is_file():
        raise Refused(f'the review is not on file at {named[-1]}; have {paths.reviewer()} write it before the '
                      'reflection is stamped finished')
    return str(named[-1])


def finish_reflection(session_id, where, before_raw, document, clock):
    """Write `reflection-at-close finished` with the digest of the reflection and the review it was finished on; the
    keys written. Taken again only where the reflection has changed since and the review on file is another one."""
    import close_common as common  # here, not at the top: both import this module
    import memory_common
    entries = entries_for(SURFACED_PHASE, 'finished',
                          {k: v for k, v in document.items() if k != REFLECTION_FINISHED}, clock)
    place = paths.close_folder(session_id) / common.INPUT_NAME
    data = common.read_yaml(place, 'the parent writes it') if place.is_file() else {}
    digest = memory_common.reflection_digest(session_id, data)
    again = REFLECTION_FINISHED in document
    if again and document.get(REFLECTION_DIGEST) == digest:
        raise Refused(f'{REFLECTION_FINISHED} is already stamped ({document[REFLECTION_FINISHED]}) and the reflection '
                      'has not changed since')
    review = review_on_file(session_id)
    if again and document.get(REFLECTION_REVIEW) == review:
        raise Refused(f'the reflection has changed since it was finished at {document[REFLECTION_FINISHED]} on the '
                      f'review at {review}; stamp the review brief again ({REVIEW_SCRIPT}) and have the changed prose '
                      'reviewed before it is stamped finished again')
    entries.update({REFLECTION_DIGEST: digest, REFLECTION_REVIEW: review})
    (replace_checked if again else append_checked)(where, before_raw, document, entries)
    return entries


def append_checked(where, before_raw, document, entries):
    """Append `entries` to `where`: re-read, write, parse, compare; restore on a mismatch."""
    now_raw = where.read_bytes() if where.exists() else None
    if now_raw != before_raw:
        raise Refused(f'{where} changed between its read and this write; nothing written')
    old_text = before_raw.decode('utf-8') if before_raw is not None else ''
    if old_text and not old_text.endswith('\n'):
        old_text += '\n'
    added = yaml.safe_dump(entries, sort_keys=False, default_flow_style=False,
                           allow_unicode=True)
    where.parent.mkdir(parents=True, exist_ok=True)
    with open(where, 'w', encoding='utf-8', newline='') as out:
        out.write(old_text + added)
    after = yaml.safe_load(where.read_text(encoding='utf-8')) or {}
    expected = dict(document)
    expected.update(entries)
    if after != expected or len(after) != len(document) + len(entries):
        if before_raw is None:
            where.unlink()
        else:
            where.write_bytes(before_raw)
        raise Refused(f'{where} did not parse to its document plus the new stamps after the '
                      'write; the original bytes are restored')


class _Parser(argparse.ArgumentParser):
    """An argument error is a refusal on input, exit 1, not argparse's exit 2."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print(f'{self.prog}: refused: {message}', file=sys.stderr)
        sys.exit(EXIT_REFUSED)


def run(args):
    if not PHASE.match(args.phase):
        raise Refused(f'phase {args.phase!r} is not lower-case words joined by hyphens')
    if args.phase == PROCEDURE_READ and args.event is not None:
        raise Refused(f'{PROCEDURE_READ} takes no started or finished')
    if args.phase != PROCEDURE_READ and args.event is None:
        raise Refused(f'{args.phase} needs started or finished')
    clock = pinned_clock(args.clock, os.environ) if args.clock is not None else None
    session_id = read_session_id()
    where = paths.stamps_file(session_id)
    before_raw, document = read_stamps(where)
    if clock is None:
        clock = clock_text(datetime.now(timezone.utc))
    refuse_ended(session_id, document)
    if args.phase == PROCEDURE_READ:
        return stamp_procedure_read(where, before_raw, document, clock)
    if args.phase == SURFACED_PHASE and args.event == 'finished':
        entries = finish_reflection(session_id, where, before_raw, document, clock)
    else:
        entries = entries_for(args.phase, args.event, document, clock)
        append_checked(where, before_raw, document, entries)
    print(f'stamped: {where}')
    for key, value in entries.items():
        print(f'{key}: {value}')
    return 0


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
    parser = _Parser(prog=SCRIPT,
                     description="Stamp a close phase's start or finish from the clock.")
    parser.add_argument('phase', help='the close phase, such as close or reflection-at-close')
    parser.add_argument('event', nargs='?', choices=EVENTS,
                        help='started, surfaced (reflection-at-close only) or finished; none for procedure-read')
    parser.add_argument('--clock', help=f'pin the time; tests only, needs {TEST_SWITCH}=1')
    args = parser.parse_args(argv)
    try:
        return run(args)
    except Refused as exc:
        print(f'close_stamp.py: refused: {exc}', file=sys.stderr)
        return EXIT_REFUSED
    except CannotRun as exc:
        print(f'close_stamp.py: cannot run: {exc}', file=sys.stderr)
        return EXIT_CANNOT_RUN
    except Absent as exc:
        print(f'close_stamp.py: absent: {exc}', file=sys.stderr)
        return EXIT_ABSENT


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
