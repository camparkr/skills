#!/usr/bin/env python3
"""Run the catalogue's aggregator once for this close and record what it wrote; never stop the close on it.

    python3 catalogue.py [--clock <ISO 8601>] [--catalogue-timeout <s>]

    exit 0    the catalogue was written; or it failed or timed out and its outcome is recorded; or it
              already ran this close
    exit 1    refused: an argument refused, or --clock or --catalogue-timeout without CLOSE_TOOLS_TEST=1
    exit 2    its own unexpected error, one line, no traceback

Re-entry first. Where this session's run-time rows hold a catalogue.py row since `close-started-at`
(close-facts.yaml) whose `counts.outcome` is `written`, it prints `catalogue: already run this close`
with those counts and exits 0 without running the aggregator. A row from an earlier close does not
count. With no session id or no close facts, it runs.

The run. `python3 <paths.AGGREGATOR> --workspace <paths.workspace_root()> --repo <paths.REPO_ROOT>`,
working folder the repository root, the close's child environment, its own exit code read. So a
close in a worktree catalogues that worktree, never the main tree. Its standard output and
standard error go to two temporary files in the close's scratch folder, removed afterwards, and it
starts as its own process group. Past CATALOGUE_TIMEOUT_S, 60 s, the whole
group is ended by its process id, never a program by its image name: `os.killpg` on POSIX,
`taskkill /T /F /PID <pid>` on Windows. No other step of a close is limited; this one is because its result can wait for
the next close. `--catalogue-timeout <s>` sets the bound for tests only and needs
CLOSE_TOOLS_TEST=1, as `--clock` does.

Before the run it reads both outputs' bytes, `paths.CATALOGUE_JSON` and `paths.CATALOGUE_BRIEFING`, where
they exist, and takes the start reading the freshness check uses: the modification time of a marker it
writes in the close's scratch folder just before the aggregator starts, so the start reading and the
outputs' times come from the file system's own clock.

Success is all of: exit 0; CATALOGUE_JSON parses as JSON with the top-level keys in KEYS, and no `_errors`; both
files' modification times at or after the start reading. It prints `catalogue: written; sessions <n>, open tasks <n>`
and, for each row
of `meta.accounting.discovery`, `catalogue: missing on this machine: <project> <kind> (<reason>)`.
It records `wrote`, the two files, and `counts: {outcome: written,
changed, sessions_counted, open_tasks, paths_matching_nothing, missing_projects, exit: 0}`, `changed`
false where both files' bytes equal those read before.

On any failure it puts both files back to their earlier bytes, or removes a file that did not exist
before, prints `catalogue: not written (<reason>)` with the aggregator's first line of standard
error, records `wrote: []` and `counts: {outcome: unrecorded (<reason>), exit: <the aggregator's exit, or
not started>}`, and exits 0. The reasons, `<name>` being CATALOGUE_JSON's file name: `aggregator exit <n>`,
`aggregator could not be started`,
`timed out after <n> s`, `<name> does not parse`, `<name> not regenerated`, `briefing not
written`. A JSON document missing a key or holding `_errors` is `<name> does not parse`, its
detail on the next line.

The outputs ride backfill_sha.py's commit: the claimed set holds every path in this session's run-time
rows' `wrote` (records_common.claimed_set).

Each run records its run time through `run_record.py`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'catalogue.py'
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
    import json
    import os
    import signal
    import subprocess
    import tempfile
    import time
    from pathlib import Path

    import close_common as common
    import paths
    import run_record
    from close_stamp import Absent, CannotRun, Refused, child_env, child_text, read_session_id
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote, in the order written, for its run-time row.
WROTE = []
# Further fields of this run's row: its counts.
ROW_EXTRA = {}

DESCRIPTION = "Run the catalogue's aggregator once for this close and record what it wrote; never stop the close."

# The aggregator's bound, in seconds. A run over about a thousand sessions took under 4 s on a laptop. A bound on a
# child process, the script exiting 0 past it.
CATALOGUE_TIMEOUT_S = 60
# How long to wait for the aggregator to exit once its group is ended.
REAP_S = 10
KEYS = ('meta', 'summary', 'projects', 'open_tasks', 'roles', 'sessions', 'graph')
WRITTEN = 'written'


def earlier_row():
    """The counts of this session's last catalogue.py row since the close started whose outcome is
    `written`, or None: no session id, no close facts, or no such row."""
    try:
        session_id = read_session_id()
    except Exception:
        return None
    where = paths.close_folder(session_id) / 'close-facts.yaml'
    if not where.is_file():
        return None
    import yaml
    started = str((yaml.safe_load(where.read_text(encoding='utf-8')) or {}).get('close-started-at') or '')
    if not started:
        return None
    rows = [r for r in common.session_rows(session_id)
            if r.get('script') == SCRIPT and str(r.get('at') or '') >= started
            and isinstance(r.get('counts'), dict) and r['counts'].get('outcome') == WRITTEN]
    return rows[-1]['counts'] if rows else None


def group_options():
    """The aggregator starts as its own process group, so the whole of it can be ended."""
    if os.name == 'nt':
        return {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP}
    return {'start_new_session': True}


def end_group(process):
    """End the aggregator's whole process group, by its process id, never by a program's image name;
    '' where it ended, else the reason. Windows: `taskkill /T /F /PID`, which ends the tree by id."""
    try:
        if os.name == 'nt':
            done = subprocess.run(['taskkill', '/T', '/F', '/PID', str(process.pid)],
                                  capture_output=True)
            if done.returncode != 0 and process.poll() is None:
                said = child_text(done.stderr).strip() or child_text(done.stdout).strip()
                return f'taskkill exited {done.returncode}: {said}'
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except OSError as exc:
        return str(exc)
    try:
        process.wait(timeout=REAP_S)
    except subprocess.TimeoutExpired:
        return f'the aggregator had not exited {REAP_S} s after its group was ended'
    return ''


def scratch_folder():
    """The close's scratch folder where the session is known, else the temporary folder."""
    try:
        where = paths.close_folder(read_session_id())
    except Exception:
        return Path(tempfile.gettempdir())
    where.mkdir(parents=True, exist_ok=True)
    return where


def first_line(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[0] if lines else ''


class Run:
    """One run of the aggregator: (exit code or None, the reason it did not finish or '', its first
    line of standard error)."""

    def __init__(self, code, reason, said):
        self.code, self.reason, self.said = code, reason, said


def start_reading(where):
    """The file system's clock now: the modification time of a marker written in `where` and removed."""
    handle = tempfile.NamedTemporaryFile(dir=str(where), prefix='catalogue-start-', delete=False)
    marker = Path(handle.name)
    try:
        handle.write(b'start')
        handle.close()
        return marker.stat().st_mtime_ns
    finally:
        try:
            marker.unlink()
        except OSError:
            pass


def bounded_run(command, where, bound):
    """Run the aggregator with its output in two files and its process group ended past `bound`."""
    made = []
    try:
        handles = []
        for suffix in ('.out', '.err'):
            handle = tempfile.NamedTemporaryFile(dir=str(where), prefix='catalogue-',
                                                 suffix=suffix, delete=False)
            made.append(Path(handle.name))
            handles.append(handle)
        try:
            process = subprocess.Popen(command, cwd=str(paths.REPO_ROOT), stdin=subprocess.DEVNULL,
                                       stdout=handles[0], stderr=handles[1], env=child_env(),
                                       **group_options())
        except OSError as exc:
            return Run(None, 'aggregator could not be started', str(exc))
        finally:
            for handle in handles:
                handle.close()
        try:
            code = process.wait(timeout=bound)
        except subprocess.TimeoutExpired:
            problem = end_group(process)
            reason = f'timed out after {bound} s'
            if problem:
                reason += f"; the aggregator's processes could not all be ended: {problem}"
            return Run(process.returncode, reason, first_line(child_text(made[1].read_bytes())))
        return Run(code, '', first_line(child_text(made[1].read_bytes())))
    finally:
        for path in made:
            try:
                path.unlink()
            except OSError:
                pass


def read_before(path):
    return path.read_bytes() if path.is_file() else None


def put_back(path, before):
    """The file as it was before the run: its earlier bytes, or no file where there was none."""
    if before is None:
        if path.exists():
            path.unlink()
        return
    if path.is_file() and path.read_bytes() == before:
        return
    path.write_bytes(before)


def judged(run_, started_ns):
    """The reason the run did not write the catalogue, with its detail, or ('', '', document)."""
    if run_.reason:
        return run_.reason, '', None
    if run_.code != 0:
        return f'aggregator exit {run_.code}', '', None
    if not paths.named('CATALOGUE_JSON', 'CATALOGUE_BRIEFING'):
        return '', '', {}
    catalogue, briefing = paths.CATALOGUE_JSON, paths.CATALOGUE_BRIEFING
    name = catalogue.name
    if not catalogue.is_file() or catalogue.stat().st_mtime_ns < started_ns:
        return f'{name} not regenerated', '', None
    try:
        document = json.loads(catalogue.read_text(encoding='utf-8'))
    except ValueError as exc:
        return f'{name} does not parse', str(exc), None
    if not isinstance(document, dict):
        return f'{name} does not parse', 'its top level is not an object', None
    if '_errors' in document:
        return f'{name} does not parse', f"it holds _errors: {first_line(str(document['_errors']))}", None
    missing = [key for key in KEYS if key not in document]
    if missing:
        return f'{name} does not parse', f"no top-level {', '.join(missing)}", None
    if not briefing.is_file() or briefing.stat().st_mtime_ns < started_ns:
        return 'briefing not written', '', None
    return '', '', document


def run(args):
    common.clock_now(args)
    if args.catalogue_timeout is not None and os.environ.get(common.TEST_SWITCH) != '1':
        raise Refused(f'--catalogue-timeout sets the bound for tests only and needs {common.TEST_SWITCH}=1')
    earlier = earlier_row()
    if earlier is not None:
        ROW_EXTRA['counts'] = earlier
        print(f"catalogue: already run this close; sessions {earlier.get('sessions_counted')}, "
              f"open tasks {earlier.get('open_tasks')}")
        return 0
    bound = CATALOGUE_TIMEOUT_S if args.catalogue_timeout is None else args.catalogue_timeout
    # Where the settings name no place for the two outputs, the tool's own exit code is all there is to judge.
    outputs = ((paths.CATALOGUE_JSON, paths.CATALOGUE_BRIEFING)
               if paths.named('CATALOGUE_JSON', 'CATALOGUE_BRIEFING') else ())
    before = [read_before(path) for path in outputs]
    where = scratch_folder()
    command = [sys.executable, str(paths.AGGREGATOR), '--workspace', str(paths.workspace_root()),
               '--repo', str(paths.REPO_ROOT)]
    written = False
    run_ = Run(None, 'aggregator could not be started', '')
    try:
        started_ns = start_reading(where)
        run_ = bounded_run(command, where, bound)
        reason, detail, document = judged(run_, started_ns)
        written = not reason
    finally:
        if not written:
            for path, earlier_bytes in zip(outputs, before):
                put_back(path, earlier_bytes)
    if not written:
        ROW_EXTRA['counts'] = {'outcome': f'unrecorded ({reason})',
                               'exit': run_.code if run_.code is not None else 'not started'}
        print(f'catalogue: not written ({reason})')
        if detail:
            print(f'catalogue: {detail}')
        if run_.said:
            print(f"catalogue: the aggregator's first line of standard error: {run_.said}")
        return 0
    WROTE.extend(outputs)
    summary = document.get('summary') or {}
    rows = ((document.get('meta') or {}).get('accounting') or {}).get('discovery') or []
    changed = any(path.read_bytes() != earlier_bytes for path, earlier_bytes in zip(outputs, before))
    ROW_EXTRA['counts'] = {
        'outcome': WRITTEN, 'changed': changed,
        'sessions_counted': summary.get('sessions_counted'), 'open_tasks': summary.get('open_tasks'),
        'paths_matching_nothing': summary.get('paths_matching_nothing'),
        'missing_projects': sorted({str(row.get('project')) for row in rows}), 'exit': 0}
    print(f"catalogue: written; sessions {summary.get('sessions_counted')}, "
          f"open tasks {summary.get('open_tasks')}" if document else 'catalogue: written')
    for row in rows:
        print(f"catalogue: missing on this machine: {row.get('project')} {row.get('kind')} "
              f"({row.get('reason')})")
    return 0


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
    parser = _Parser(prog=SCRIPT, description=DESCRIPTION)
    parser.add_argument('--clock', help='pin the time; tests only, needs CLOSE_TOOLS_TEST=1')
    parser.add_argument('--catalogue-timeout', type=int,
                        help='the aggregator bound in seconds; tests only, needs CLOSE_TOOLS_TEST=1')
    args = parser.parse_args(argv)
    try:
        return run(args)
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
    started = time.perf_counter()
    code = 1
    try:
        code = _run(argv)
    except SystemExit as exc:
        code = _exit_code(exc)
    except Exception as exc:  # an unexpected error is 'cannot run'
        code = _unexpected(exc)
    finally:
        run_record.record(SCRIPT, started, code, WROTE, **ROW_EXTRA)
    return code


if __name__ == '__main__':
    sys.exit(main())
