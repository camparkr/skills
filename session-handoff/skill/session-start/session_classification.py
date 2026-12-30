#!/usr/bin/env python3
"""Record the session's classification at its start, and again when the work changes, one line a change.

    python3 session_classification.py <label>    the label is public, internal or client-confidential

    exit 0    the line is written, or the label is already in force for this session
    exit 1    refused, nothing written: a label but the three, a bad argument, or a line of the file
              that is not JSON, named by its number
    exit 2    cannot run, nothing written: no git repository, no main checkout, no metrics folder
              under it, or any unexpected error, as one line with no traceback
    exit 3    no session id, nothing written

The file is the table's CLASSIFICATION_RECORD, under the main
checkout of this repository (`paths.main_checkout()` of the root), so a session in a linked worktree writes
the file the subagent ledger's reader opens. Git ignores it. Each line is
`{"session": <id>, "classification": <label>, "at": <UTC time to the second, ending Z>}`, the form the ledger's
`classification.py` reads. The label in force is the one on this session's last line; where the label given is in
force, nothing is written. Otherwise one line is appended, in binary, UTF-8 ending `\n`, in one write, which begins
with a line end where the file's last line has none; no line is ever rewritten or reordered.

The session id is read as the skill's other scripts read it, through `close_stamp.read_session_id()`. No run-time
row is kept, as `branch_check.py` keeps none. Standard library and the skill's `scripts/` modules only.
"""

import sys

SCRIPT = 'session_classification.py'
EXIT_REFUSED = 1
EXIT_CANNOT_RUN = 2
EXIT_ABSENT = 3


def _unexpected(exc):
    """An exception this script does not raise on purpose is 'cannot run': one line on standard error naming its
    type, message, file and line, never a traceback; returns 2."""
    last = exc.__traceback__
    while last is not None and last.tb_next is not None:
        last = last.tb_next
    where = (f'{last.tb_frame.f_code.co_filename}:{last.tb_lineno}' if last is not None
             else 'unknown')
    message = ' '.join(str(exc).split())
    print(f'{SCRIPT}: cannot run: unexpected {type(exc).__name__}: {message} ({where})',
          file=sys.stderr)
    return EXIT_CANNOT_RUN


try:
    import json
    import os
    from datetime import datetime, timezone
    from pathlib import Path

    if 'paths' not in sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
        sys.path.insert(0, str(Path(__file__).resolve().parent.with_name('scripts')))
    import paths
    from close_stamp import Absent, CannotRun, Refused, read_session_id
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    sys.exit(_unexpected(_exc))


# The three labels the subagent ledger takes.
LABELS = ('public', 'internal', 'client-confidential')
# Append only, in binary: on Windows os.open opens in text mode, and a text-mode write would end the line `\r\n`.
APPEND = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, 'O_BINARY', 0)


def stamp(moment):
    """`moment` in UTC to the second, ending Z: cut, not rounded, so a line is never dated after it was written."""
    return moment.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def record_file():
    """The table's CLASSIFICATION_RECORD under the main checkout of the root, whose metrics folder must exist."""
    main = paths.main_checkout(paths.REPO_ROOT)
    if main is None:
        raise CannotRun(f'git names no main checkout for {paths.REPO_ROOT}')
    where = main.joinpath(*paths.relative('CLASSIFICATION_RECORD'))
    if not where.parent.is_dir():
        raise CannotRun(f'{main} has no {where.parent.relative_to(main).as_posix()} folder')
    return where


def label_in_force(where, session_id):
    """The label on this session's last line of the file, or None. A line that is not JSON is refused, naming its
    number, because the ledger's reader would hold every session on it; a blank line is passed over."""
    if not where.exists():
        return None
    found = None
    for number, raw in enumerate(where.read_bytes().split(b'\n'), 1):
        if not raw.strip():
            continue
        try:
            change = json.loads(raw.decode('utf-8'))
        except ValueError:
            raise Refused(f'line {number} of {where} is not JSON; the subagent ledger would hold every session '
                          'on it, so it is put right first')
        if isinstance(change, dict) and change.get('session') == session_id:
            found = change.get('classification')
    return found


def append(where, line):
    """`line` appended to `where` in one write, the file made where it is absent."""
    descriptor = os.open(where, APPEND, 0o666)
    try:
        written = os.write(descriptor, line)
    finally:
        os.close(descriptor)
    if written != len(line):
        raise CannotRun(f'{where}: {written} of {len(line)} bytes written')


def run(label):
    if label not in LABELS:
        raise Refused(f'{label!r} is not a label; give one of {", ".join(LABELS)}, exactly as written')
    session_id = read_session_id()
    where = record_file()
    in_force = label_in_force(where, session_id)
    if in_force == label:
        print(f'classification: {label} already in force for session {session_id[:8]}; nothing written')
        return 0
    line = json.dumps({'session': session_id, 'classification': label, 'at': stamp(datetime.now(timezone.utc))})
    # A last line with no line end is ended in the same write, so the new line is never joined to it.
    lead = b'\n' if where.exists() and where.read_bytes()[-1:] not in (b'', b'\n') else b''
    append(where, lead + (line + '\n').encode('utf-8'))
    print(f'classification: {label} recorded for session {session_id[:8]} in {where}')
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
    parser = paths._Parser(prog=SCRIPT, description="Record the session's classification.")
    parser.add_argument('label', help=', '.join(LABELS))
    args = parser.parse_args(argv)
    try:
        return run(args.label)
    except Refused as exc:
        print(f'{SCRIPT}: refused: {exc}', file=sys.stderr)
        return EXIT_REFUSED
    except CannotRun as exc:
        print(f'{SCRIPT}: cannot run: {exc}', file=sys.stderr)
        return EXIT_CANNOT_RUN
    except Absent as exc:
        print(f'{SCRIPT}: absent: {exc}', file=sys.stderr)
        return EXIT_ABSENT


def main(argv=None):
    try:
        return _run(argv)
    except SystemExit as exc:  # paths exits 2 where no git repository holds the working folder; argparse 1
        return _exit_code(exc)
    except Exception as exc:  # an unexpected error is 'cannot run'
        return _unexpected(exc)


if __name__ == '__main__':
    sys.exit(main())
