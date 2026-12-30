#!/usr/bin/env python3
"""Write this close's task records once: the seven records parts in one process, on one copy of each file.

A long task's envelope takes seconds to parse, and seven scripts parsing it in turn made most of a close's time. The
parts are those seven scripts, each imported and run in turn, in this order:

    envelope_migrate.py, invocation_records.py, envelope_uncertainties.py, envelope_calls.py,
    lifecycle_survey.py, task_totals.py, envelope_sensitive.py

    python3 records_write.py [--clock <ISO 8601>]

    exit 0    every part exited 0; each changed file written once and proved, or nothing changed
    exit 1    a part refused, or a file changed under the run or did not read back as written: nothing written
              (every file as it was); the part is named
    exit 2    cannot run: a part could not run, or any unexpected error, as one line with no traceback
    exit 3    a declared absence: no session id
    otherwise a part's own exit code, the part named

While it runs, close_common's overlay is on: each part reads and writes through `records.read_bytes` and
`common.save_checked` as before, and its own checks run as before, but on the text in memory. A part that refuses
stops the run and nothing reaches disk, so a rerun starts from the files as they were. Then each file whose text
changed is written once: read again first and refused if another writer changed it, written, read back, and
refused unless the bytes are those intended, every file restored on any refusal.

`task_records_create.py` stays a step of its own before this one: it creates the records at a task's first close
through an outside tool, and the parts read its run-time rows.

Each run records its run time through `run_record.py`: `wrote` the files written, `counts` each part's
elapsed seconds. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'records_write.py'
EXIT_REFUSED = 1
EXIT_CANNOT_RUN = 2
EXIT_ABSENT = 3

PARTS = ('envelope_migrate', 'invocation_records', 'envelope_uncertainties', 'envelope_calls',
         'lifecycle_survey', 'task_totals', 'envelope_sensitive')


def _unexpected(exc):
    """One line naming the type, message, file and line, never a traceback; returns 2."""
    last = exc.__traceback__
    while last is not None and last.tb_next is not None:
        last = last.tb_next
    where = (f'{last.tb_frame.f_code.co_filename}:{last.tb_lineno}' if last is not None else 'unknown')
    message = ' '.join(str(exc).split())
    print(f'{SCRIPT}: cannot run: unexpected {type(exc).__name__}: {message} ({where})', file=sys.stderr)
    return EXIT_CANNOT_RUN


def _import_failed(exc):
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
    import importlib
    import time

    import close_common as common
    import run_record
    from close_stamp import Absent, CannotRun, Refused
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

WROTE = []
COUNTS = {}
DESCRIPTION = "Write this close's task records once: the seven records parts in one process."


def run_part(name, argv):
    """A part's own `_run`, as its command line ran it; its exit code."""
    try:
        module = importlib.import_module(name)
    except Exception as exc:
        raise CannotRun(f'{name}.py could not be imported: {type(exc).__name__}: {" ".join(str(exc).split())}')
    try:
        return module._run(argv)
    except SystemExit as exc:
        return module._exit_code(exc)
    except Exception as exc:  # the part's own 'cannot run', in its own words
        return module._unexpected(exc)


def write_out(taken):
    """Each changed file once: read again, write, read back; restore every file on any refusal."""
    done = []
    try:
        for key in sorted(taken):
            path, new = taken[key]
            first = FIRSTS.get(key)
            if new == first:
                continue
            now = path.read_bytes() if path.is_file() else None
            if now != first:
                raise Refused(f'{path} changed while the records were written in memory; nothing written '
                              '(another writer got there first)')
            path.parent.mkdir(parents=True, exist_ok=True)
            if new is None:
                path.unlink()
            else:
                path.write_bytes(new)
            done.append((path, first))
            back = path.read_bytes() if path.is_file() else None
            if back != new:
                raise Refused(f'{path} does not read back as written')
            if new is not None and path.suffix in ('.yaml', '.yml'):
                common.load(new.decode('utf-8'))
            WROTE.append(path)
    except Exception:
        for path, first in reversed(done):
            if first is None:
                if path.exists():
                    path.unlink()
            else:
                path.write_bytes(first)
        WROTE.clear()
        raise


FIRSTS = {}


def run(args):
    argv = ['--clock', args.clock] if args.clock is not None else []
    common.overlay_on()
    original_save = common.save_checked

    def remember_first(path, first, new_text, check):
        FIRSTS.setdefault(common._key(path), first)
        return original_save(path, first, new_text, check)

    common.save_checked = remember_first
    try:
        for name in PARTS:
            began = time.perf_counter()
            code = run_part(name, argv)
            COUNTS[name + '.py'] = round(time.perf_counter() - began, 3)
            if code != 0:
                common.overlay_off()
                print(f'{SCRIPT}: stopped at {name}.py: exit {code}; nothing written', file=sys.stderr)
                return code
    finally:
        common.save_checked = original_save
    taken = common.overlay_off()
    began = time.perf_counter()
    write_out(taken)
    COUNTS['write'] = round(time.perf_counter() - began, 3)
    for path in WROTE:
        print(f'records: wrote {path}')
    if not WROTE:
        print('records: every part stands; nothing written')
    return 0


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        print(f'{self.prog}: refused: {message}', file=sys.stderr)
        sys.exit(EXIT_REFUSED)


def _exit_code(exc):
    if exc.code is None:
        return 0
    return exc.code if isinstance(exc.code, int) else 1


def _run(argv):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except (AttributeError, ValueError):
        pass
    parser = _Parser(prog=SCRIPT, description=DESCRIPTION)
    parser.add_argument('--clock', help='pin the time; tests only, needs CLOSE_TOOLS_TEST=1; passed to every part')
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
        run_record.record(SCRIPT, started, code, WROTE, counts=COUNTS or None)
    return code


if __name__ == '__main__':
    sys.exit(main())
