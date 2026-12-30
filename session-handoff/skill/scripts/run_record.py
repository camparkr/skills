"""One row per script run, appended to the close's `run-times.jsonl`.

Each script calls `record(<script>, <started>, <exit code>, <wrote>)` from a `finally` around the
whole of its `main()`, with `started` from `time.perf_counter()` taken first thing in `main()` and
`wrote` the record files the run wrote, in the order written. The row is one JSON object on one
line:

    script     the script's file name
    session    the session id, through close_stamp.read_session_id
    at         the wall clock when the row is written, UTC to the second with a Z
    elapsed_s  time.perf_counter() now, less `started`, in seconds to six places
    exit       the exit code the run is about to return
    platform   sys.platform
    python     platform.python_version()
    wrote      the record files the run wrote, in the order written, each relative to the repository's
               root where it lies inside it and absolute otherwise; never a file of the close's scratch
               folder; [] for a run that wrote nothing
    counts     absent on every row but three scripts': `ledger_prune.py`'s,
               `{removed, fingerprinted_from_copies, already_missing, exit}`,
               `catalogue.py`'s, `{outcome, ..., exit}`, and `link_check.py`'s, `{files, pointers,
               new_defects, older_defects, advisory, exit}`; `record(..., counts=…)` writes it,
               after `wrote`
    complete   absent on every row but one: `false` on the row close_finish.py writes of itself
               before its run-time commit, its elapsed time so far. `record(..., complete=False)`
               writes it; any other value writes no field

It goes to `CLOSE_SCRATCH/close-<session-id>/run-times.jsonl`, appended, never re-read. Where
no session id can be read, the run belongs to no close and the row is printed to standard error,
prefixed `run-time (unfiled): `. A row that cannot be written is printed the same way with the
reason. Recording never raises and never changes the exit code. Run times are recorded, never
limited.
"""

import contextlib
import io
import json
import platform
import sys
import time
from pathlib import Path
from datetime import datetime, timezone

FILE_NAME = 'run-times.jsonl'
UNFILED = 'run-time (unfiled): '


def _session_id():
    """The session id, or None. Any failure to read it, a cannot-run exit included, is None, and says nothing: the
    script has already said why it cannot run, so the same line is not printed a second time."""
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            import close_stamp
            return close_stamp.read_session_id()
    except (Exception, SystemExit):
        return None


def _unfiled(row, reason=None):
    line = UNFILED + json.dumps(row, sort_keys=False)
    if reason:
        line += f' (not filed: {reason})'
    try:
        print(line, file=sys.stderr)
    except Exception:
        pass


def as_written(path, session=None):
    """A written file as the row holds it: relative to the repository's root where it lies
    inside it, absolute otherwise, with forward slashes; None for a file of the close's scratch
    folder, which is never a record."""
    import paths
    target = Path(path).resolve()
    if session is not None and paths.is_inside(target, paths.close_folder(session)):
        return None
    if paths.is_inside(target, paths.REPO_ROOT):
        return target.relative_to(paths.REPO_ROOT.resolve()).as_posix()
    return target.as_posix()


def record(script, started, code, wrote, complete=None, counts=None):
    """Write this run's row. Never raises; the caller's exit code stands whatever happens here.
    `complete=False` marks a provisional row; the field is written only as `false`."""
    try:
        session = _session_id()
        row = {'script': script, 'session': session,
               'at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
               'elapsed_s': None, 'exit': code,
               'platform': sys.platform, 'python': platform.python_version(), 'wrote': []}
        listed = []
        for path in wrote or ():
            try:
                shown = as_written(path, session)
            except (Exception, SystemExit):
                shown = str(path)
            if shown is not None and shown not in listed:
                listed.append(shown)
        if complete is False:
            # `complete` stands before `wrote`.
            del row['wrote']
            row['complete'] = False
        row['wrote'] = listed
        if counts is not None:
            row['counts'] = dict(counts)
        row['elapsed_s'] = round(time.perf_counter() - started, 6)
    except Exception as exc:
        _unfiled({'script': script, 'exit': code}, f'the row could not be composed: {exc}')
        return
    if session is None:
        _unfiled(row)
        return
    try:
        import paths
        where = paths.close_folder(session) / FILE_NAME
        where.parent.mkdir(parents=True, exist_ok=True)
        with open(where, 'a', encoding='utf-8', newline='') as out:
            out.write(json.dumps(row, sort_keys=False) + '\n')
    except (Exception, SystemExit) as exc:
        _unfiled(row, exc)
