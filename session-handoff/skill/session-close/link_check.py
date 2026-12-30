#!/usr/bin/env python3
"""Print the link defects that are new since the close began, in the files this close wrote.

    python3 link_check.py [--clock <ISO 8601>]

    exit 0    checked, whatever it found; or nothing to check; or the checker could not run (recorded)
    exit 1    refused: an argument refused, or --clock without CLOSE_TOOLS_TEST=1
    exit 2    its own unexpected error, one line, no traceback
    exit 3    a declared absence: no session id

The files this close wrote are `records_common.claimed_set(data, session_id)`: every path on the reviewer's manifest's
`files-written:` line and every path in this session's run-time rows' `wrote`,
close briefs left out. The set is read, never composed; the step adds no path and never walks a folder.
Of these it keeps `.md`, `.yaml` and `.yml`. A claimed path that no longer exists prints
`not checked, missing: <path>` and is skipped.

New since the close began. For each file, the defects now and the defects of the same file's
text at the close base, `git -C <its repository> show <base>:<rel>`, the base read as
`commit_paths.base_for(stamps, repo)` reads it. Both are checked at the file's own path against
today's corpus, the base text passed as `LinkValidator.validate_file(path, text=...)`. New defects are
the current messages less the base messages, compared as multisets. A file whose base text cannot be
read (absent at the base, or no base recorded) has every defect new, with one line saying why. Older
defects are counted, never listed.

The checker is imported from `paths.LINK_CHECK_DIR`: one `okf_linkcheck.LinkValidator` per text,
rooted at the file's repository, all inside one `okf_linkcheck.shared_tail_index()`.

It prints `link defect: <path>: <the checker's own message>` for each new defect, then `link check: <f>
files, <p> pointers, <n> new defects, <o> older defects, <a> advisory (not counted)`, and records
`wrote: []` and `counts: {files, pointers, new_defects, older_defects, advisory, exit: 0}`. With no
markdown or YAML file claimed it prints `link check: no markdown or YAML file this close wrote; nothing
checked`, never clean, and records `counts: {files: 0, new_defects: unrecorded (nothing checked), exit:
0}`. Where the checker cannot be imported or raises, or the close's files cannot be read, it prints
`link check: not run (<reason>)`, records it, and exits 0: it never stops the close.

Each run records its run time through `run_record.py`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'link_check.py'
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
    import time
    from collections import Counter

    import close_common as common
    import commit_paths
    import paths
    import run_record
    import records_common
    from close_stamp import Absent, CannotRun, Refused, read_session_id
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote: none.
WROTE = []
# Further fields of this run's row: its counts.
ROW_EXTRA = {}

DESCRIPTION = 'Print the link defects new since the close began, in the files this close wrote.'
SUFFIXES = ('.md', '.yaml', '.yml')
NOTHING = 'nothing checked'


def shown(path):
    """A path as the run-time rows show it: from the repository's root where it lies inside it."""
    return run_record.as_written(path) or path.as_posix()


def not_run(reason, files=None):
    ROW_EXTRA['counts'] = {'files': files if files is not None else f'unrecorded ({reason})',
                           'new_defects': f'unrecorded (not run: {reason})', 'exit': 0}
    print(f'link check: not run ({reason})')
    return 0


def checker():
    """The okf_linkcheck module, loaded by its path in paths.LINK_CHECK_DIR, so that no import goes beyond the standard
    library, PyYAML and the skill."""
    import importlib.util
    where = paths.LINK_CHECK_DIR / 'okf_linkcheck.py'
    spec = importlib.util.spec_from_file_location('okf_linkcheck', str(where))
    if spec is None or spec.loader is None:
        raise ImportError(f'no module at {where}')
    module = importlib.util.module_from_spec(spec)
    sys.modules['okf_linkcheck'] = module
    spec.loader.exec_module(module)
    return module


def base_text(claim, stamps):
    """(the file's text at the close base, '') or (None, the reason it cannot be read)."""
    if claim.repo is None:
        return None, 'it lies in no git repository'
    base = commit_paths.base_for(stamps, claim.repo)
    if not base:
        return None, 'no close base recorded for its repository'
    code, out, err = common.git(claim.repo, 'show', f'{base}:{claim.rel()}')
    if code != 0:
        said = ' '.join(str(err).split()) or f'git exit {code}'
        return None, f'no text at the close base {str(base)[:8]} ({said})'
    return out, ''


def defects_of(module, claim, text=None):
    """(defect messages, advisory count, pointer count) for the file at its own path."""
    validator = module.LinkValidator(str(claim.repo if claim.repo is not None else paths.REPO_ROOT))
    defects, _warnings = validator.validate_file(claim.path.resolve(), text=text)
    return list(defects), len(validator.advisories), validator.pointers_examined


def run(args):
    common.clock_now(args)
    session_id = read_session_id()
    try:
        _session, _folder, _facts, data, stamps = common.read_close(need_facts=False)
        claims = records_common.claimed_set(data, session_id)
    except (Refused, CannotRun) as exc:
        return not_run(f'the files this close wrote could not be read: {exc}')
    kept = [c for c in claims if c.path.suffix.lower() in SUFFIXES]
    present = []
    for claim in kept:
        if claim.path.is_file():
            present.append(claim)
        else:
            print(f'link check: not checked, missing: {shown(claim.path)}')
    if not present:
        ROW_EXTRA['counts'] = {'files': 0, 'new_defects': f'unrecorded ({NOTHING})', 'exit': 0}
        print(f'link check: no markdown or YAML file this close wrote; {NOTHING}')
        return 0
    try:
        module = checker()
    except Exception as exc:  # the checker cannot be imported: recorded, never stopping the close
        return not_run(f'okf_linkcheck could not be imported from {paths.LINK_CHECK_DIR}: '
                       f'{type(exc).__name__}: {exc}', files=len(present))
    pointers = new_total = older_total = advisory = 0
    lines = []
    try:
        with module.shared_tail_index():
            for claim in present:
                now, advised, examined = defects_of(module, claim)
                pointers += examined
                advisory += advised
                text, why = base_text(claim, stamps)
                if text is None:
                    lines.append(f'link check: {shown(claim.path)}: {why}; every defect counted new')
                    before = Counter()
                else:
                    before = Counter(defects_of(module, claim, text)[0])
                new = Counter(now) - before
                new_total += sum(new.values())
                older_total += len(now) - sum(new.values())
                for message in now:
                    if new[message] > 0:
                        new[message] -= 1
                        lines.append(f'link defect: {shown(claim.path)}: {message}')
    except Exception as exc:  # the checker raised on a file: recorded, never stopping the close
        return not_run(f'okf_linkcheck raised {type(exc).__name__}: {exc}', files=len(present))
    for line in lines:
        print(line)
    ROW_EXTRA['counts'] = {'files': len(present), 'pointers': pointers, 'new_defects': new_total,
                           'older_defects': older_total, 'advisory': advisory, 'exit': 0}
    print(f'link check: {len(present)} files, {pointers} pointers, {new_total} new defects, '
          f'{older_total} older defects, {advisory} advisory (not counted)')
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
