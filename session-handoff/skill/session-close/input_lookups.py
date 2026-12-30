#!/usr/bin/env python3
"""Print what a parent looks up by hand before it writes the close's input.

    python3 input_lookups.py --task <task-id> --figure <role> [--branch <the queue entry's branch>]

    exit 0    the lookups printed, each with where it was read, or why it could not be read
    exit 1    an argument refused
    exit 2    cannot run: no git repository, or any unexpected error, as one line with no traceback

Without it a parent finds these by reading files. It prints, for the task's records home (`records_common.home_for`):

    work-kind             the values the input's `work-kind` may take, as `close_facts.check_work_kind` reads them
    open uncertainties    each `u_id` in the task's envelope with no disposition, for `uncertainty-dispositions`
    last stage            the `lifecycle_stage` of the role's newest entry in the task's lifecycle, with its session

Where the records are read from. With no `--branch`, or a branch naming this repository alone, its own store. With a
branch naming one project repository, the checkout `close_derive.kickoff_home` finds for `kickoff-home`: the one
working tree on that branch, a worktree or the main clone, given to `home_for` as
`kickoff_home`. Where `kickoff_home` leaves it unread, as with no tree or several on the branch, the main clone is read,
and the envelope and lifecycle lines end `; kickoff-home unread: <why>; read from the main clone`.

It reads and prints. It writes nothing and needs no close in progress. Each run records its run time through
`run_record.py`, filed to the close where a session id can be read and printed unfiled otherwise. The envelope phase is
not printed: no record holds it apart from the input that named it."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'input_lookups.py'
EXIT_REFUSED = 1
EXIT_CANNOT_RUN = 2


def kind_names(folder, not_values):
    """The file names under `folder` that name a kind of work, sorted."""
    return sorted(path.stem for path in folder.glob('*.md') if path.stem not in not_values)


def open_uncertainties(envelope, holders):
    """Each `u_id` in the envelope's `flagged_uncertainties` lists whose `disposition` is null, in file order."""
    found = []
    for _keys, listed in holders(envelope):
        for entry in listed:
            if isinstance(entry, dict) and entry.get('u_id') and entry.get('disposition') is None:
                found.append(entry['u_id'])
    return found


def last_stage(lifecycle, figure):
    """(lifecycle_stage, session) of the role's newest entry, or None where it has none."""
    entries = lifecycle.get('lifecycle') if isinstance(lifecycle, dict) else None
    for entry in reversed(entries if isinstance(entries, list) else []):
        if isinstance(entry, dict) and entry.get('figure') == figure and 'lifecycle_stage' in entry:
            return entry.get('lifecycle_stage'), entry.get('session')
    return None


def parsed(path):
    """(document, None), or (None, why) where the file is absent or does not parse."""
    import yaml
    if not path.is_file():
        return None, f'no file {path}'
    try:
        return yaml.safe_load(path.read_text(encoding='utf-8')), None
    except (yaml.YAMLError, UnicodeDecodeError, OSError) as exc:
        return None, f'{path} does not read: {type(exc).__name__}'


def lookups(task, figure, branch):
    """The printed lines."""
    import close_common as common
    import close_facts
    import paths
    import records_common
    lines = []
    if common.runs('kind of work'):
        names = kind_names(paths.WORK_KINDS_DIR, close_facts.KINDS_NOT_VALUES)
        lines.append(f'work-kind: one of {", ".join(names)} (from {paths.WORK_KINDS_DIR})' if names
                     else f'work-kind: unread: no file of a kind of work under {paths.WORK_KINDS_DIR}')
    common.say_skipped(('kind of work', 'records_write.py'))
    if not common.keeps_records():
        return lines
    checkout, note = records_checkout(task, branch)
    home = records_common.home_for(task, branch, checkout)
    envelope, why = parsed(home.envelope(task))
    if why or not isinstance(envelope, dict):
        lines.append(f'open uncertainties: unread: {why or "the envelope is not a mapping"}{note}')
    else:
        found = open_uncertainties(envelope, records_common.holders)
        lines.append(f'open uncertainties: {", ".join(found) if found else "none"} '
                     f'(from {home.envelope(task)}){note}')
    lifecycle, why = parsed(home.lifecycle(task))
    if why:
        lines.append(f'last stage: unread: {why}{note}')
    else:
        got = last_stage(lifecycle, figure)
        lines.append((f'last stage: {got[0]!r}, recorded by session {got[1]} (from {home.lifecycle(task)})' if got
                      else f'last stage: none: {home.lifecycle(task)} holds no entry by {figure}') + note)
    return lines


def records_checkout(task, branch):
    """(kickoff-home, note): the checkout `close_derive.kickoff_home` finds from the queue entry's branch and the
    working trees on it, and '' as the note; or, where it leaves kickoff-home unread, (None, why), so `home_for`
    reads the main clone and the line says why. No branch given: (None, ''), this repository's own home."""
    if branch is None:
        return None, ''
    import close_derive
    import close_common as common
    try:
        return close_derive.kickoff_home(task, {'fields': {'branch': branch}})['value'], ''
    except common.Unread as exc:
        return None, f'; kickoff-home unread: {exc}; read from the main clone'


def main(argv=None):
    import time
    started = time.perf_counter()
    code = EXIT_CANNOT_RUN
    try:
        code = _run(argv)
        return code
    finally:
        try:
            import run_record
            run_record.record(SCRIPT, started, code, [])
        except Exception:
            pass


def _run(argv):
    import argparse
    parser = argparse.ArgumentParser(prog=SCRIPT, description='Print the lookups a parent needs before it writes '
                                                              "the close's input.")
    parser.add_argument('--task', required=True, help='the held task')
    parser.add_argument('--figure', required=True, help='the invoking figure')
    parser.add_argument('--branch', help="the task's queue entry's branch value, where its records are a project's")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return EXIT_REFUSED if exc.code else 0
    import handoff_items
    if args.branch is not None and not handoff_items.ON_REPOSITORY.search(args.branch):
        # A bare branch reads this repository's store, where a project task's records are not.
        print(f"{SCRIPT}: refused: --branch {args.branch!r} names no repository; give the queue entry's value, "
              'each branch as <branch> on <repo>', file=sys.stderr)
        return EXIT_REFUSED
    try:
        for line in lookups(args.task, args.figure, args.branch):
            print(line)
    except Exception as exc:  # an unexpected error is 'cannot run', as one line
        print(f'{SCRIPT}: cannot run: {type(exc).__name__}: {" ".join(str(exc).split())}', file=sys.stderr)
        return EXIT_CANNOT_RUN
    return 0


if __name__ == '__main__':
    sys.exit(main())
