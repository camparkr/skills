#!/usr/bin/env python3
"""Move closed entries from each postbox file this close wrote to its `archive.md`, beside its `open.md`.

    python3 postbox_archive.py [--clock <ISO 8601>]

    exit 0    every closed entry the archive did not hold appended to it, then every closed entry
              the archive holds deleted from the live file; or nothing to move
    exit 1    refused: a file changed under the script, or a written file not parsing to the
              intended change (original bytes restored); or --clock without CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-input.yaml, or any unexpected error, as
              one line with no traceback
    exit 3    a declared absence: no session id

Which files: the postbox files named in the `wrote` fields of this session's `postbox_entry.py` and
`postbox_close_out.py` run-time rows. Which entries: those whose `Status:` is
exactly `closed`; a `Status:` that starts `closed` and carries more is not in the entry's form, and is reported
and left. The key is `Date:` and `Task-id:` (an entry with no `Task-id:`, `Date:` and its heading).

Order: read both files; append to the archive every closed entry it does not already hold,
creating it with frontmatter where absent; read the archive again; then delete from the live file
only the closed entries the archive now holds. No commit between the two. A run stopped between
them leaves an entry in both files, and the next run deletes it from the live file without
appending it again. Duplicates already in the archive count as one and are never removed. Each file
is read again just before it is written, and proved by parsing.

Each run records its run time through `run_record.py`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'postbox_archive.py'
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
    import os
    import time
    import yaml
    import close_common as common
    import paths
    import run_record
    from close_stamp import Absent, CannotRun, Refused
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote, in the order written, for its run-time row.
WROTE = []

DESCRIPTION = 'Move closed entries from the postbox files this close wrote to their archives.'
WRITERS = ('postbox_entry.py', 'postbox_close_out.py')
# Tests only (CLOSE_TOOLS_TEST=1): stop after the append, before the delete, as a crash would.
TEST_STOP = 'POSTBOX_ARCHIVE_TEST_STOP'


def live_files(session_id):
    """The live postbox files this close wrote, in first-seen order."""
    found = []
    for row in common.session_rows(session_id):
        if row.get('script') not in WRITERS:
            continue
        for rel in row.get('wrote') or []:
            path = common.repo_file(rel)
            if paths.postbox_figure(path) is not None and path not in found:
                found.append(path)
    return found


def archive_head(figure):
    meta = {'type': 'postbox', 'title': f'Postbox archive — for {figure[:1].upper() + figure[1:]}',
            'description': f'Closed postbox entries moved from {figure}\'s open.md by postbox_archive.py at the close.',
            'tags': ['postbox', 'archive', figure], paths.record_word('front-matter'): {'tier': 'record'}}
    front = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True, width=100)
    title = meta['title']
    return (f'---\n{front}---\n\n# {title}\n\nClosed entries moved here from '
            f'`{paths.postbox_file(figure).relative_to(paths.REPO_ROOT).as_posix()}` by `postbox_archive.py` at the close. Record only, not read '
            'at session start.\n\n---\n\n')


def appended(archive_text, entries):
    """The archive's text with `entries` at its end, each ending in a newline, after a blank line.
    The file ends in one newline: blank lines an entry carried from the live file, where another
    entry followed it, are not written after the last."""
    text = archive_text
    if text and not text.endswith('\n'):
        text += '\n'
    if text and not text.endswith('\n\n'):
        text += '\n'
    added = ''.join(common.ending(e.text) for e in entries)
    return text + added.rstrip('\n') + '\n' if added.strip() else text + added


def append_closed(archive, figure, closed):
    """First: append to the archive every closed entry it does not already hold."""
    archive_first = archive.read_bytes() if archive.exists() else None
    archive_text = (common.file_text(archive_first) if archive_first is not None
                    else archive_head(figure))
    held = {e.key() for e in common.Postbox(archive_text).entries}
    to_append = []
    for entry in closed:
        if entry.key() not in held and entry.key() not in {e.key() for e in to_append}:
            to_append.append(entry)
    if not to_append:
        return
    new_archive = appended(archive_text, to_append)
    before = [e.key() for e in common.Postbox(archive_text).entries]

    def check(_old, written):
        # The archive's first bytes unchanged, and its entries those before plus exactly the
        # appended ones. A blank line added before the first appended entry belongs, by the
        # entry rule, to the last entry before it, so the bytes are compared as a prefix.
        after = [e.key() for e in common.Postbox(written).entries]
        if not written.startswith(archive_text) or after != before + [e.key() for e in to_append]:
            raise Refused(f'{archive} does not parse to its entries before plus the appended ones '
                          'at its end')

    common.save_checked(archive, archive_first, new_archive, check)
    WROTE.append(archive)
    for entry in to_append:
        print(f'archive: appended to {archive.name}: {entry.heading}')


def stop_hook():
    """Tests only: the crash between the append and the delete."""
    if os.environ.get(TEST_STOP) == 'after-append' and os.environ.get(common.TEST_SWITCH) == '1':
        raise CannotRun('test hook: stopped after the append, before the delete')


def archived_keys(archive):
    """Second: the archive read again; duplicates count as one."""
    if not archive.exists():
        return set()
    return {e.key() for e in common.Postbox(archive.read_text(encoding='utf-8')).entries}


def delete_archived(live, live_first, box, closed, held):
    """Third: delete from the live file only the closed entries the archive holds."""
    deleted = [e for e in closed if e.key() in held]
    if not deleted:
        return
    kept = [e for e in box.entries if e not in deleted]
    expected = [e.text for e in kept]
    if kept and not kept[-1].text.endswith('\n'):
        expected[-1] += '\n'
    head = box.head

    def check(_old, written):
        after = common.Postbox(written)
        if after.texts() != expected or after.head != head:
            raise Refused(f'{live} does not parse to its entries less exactly the archived ones')

    common.save_checked(live, live_first, head + ''.join(expected), check)
    WROTE.append(live)
    for entry in deleted:
        print(f'archive: deleted from {live.name}: {entry.heading}')


def move(live):
    figure = paths.postbox_figure(live)
    archive = live.with_name(paths.POSTBOX_ARCHIVE)
    live_first = live.read_bytes()
    box = common.Postbox(common.file_text(live_first))
    for entry in box.entries:
        if entry.status and entry.status != 'closed' and entry.status.startswith('closed'):
            print(f'archive: Status not exactly closed, not moved: {entry.heading}')
    closed = [e for e in box.entries if e.status == 'closed']
    if not closed:
        print(f'archive: {live.name}: no closed entry')
        return
    append_closed(archive, figure, closed)
    stop_hook()
    delete_archived(live, live_first, box, closed, archived_keys(archive))


def run(args):
    common.clock_now(args)
    session_id, _folder, _facts, _data, _stamps = common.read_close(need_facts=False)
    files = live_files(session_id)
    if not files:
        print('archive: no postbox file written by this close')
        return 0
    for live in files:
        move(live)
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
        run_record.record(SCRIPT, started, code, WROTE)
    return code


if __name__ == '__main__':
    sys.exit(main())
