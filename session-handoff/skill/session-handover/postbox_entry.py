#!/usr/bin/env python3
"""Prepend the delegation entry for each `handoff-to` item naming a role.

    python3 postbox_entry.py [--clock <ISO 8601>]

    exit 0    the entry written at the top of the role's `postbox/open.md`; or the item hands to triage or
              to the user, who take none; or this close's own entry is already at the top (a re-entry, skipped)
    exit 1    refused, nothing written: a handoff-to list handoff_items.py refuses; no postbox
              file for the role (a new inbox is not this script's to create); no
              postbox-heading or postbox-body; an open entry this close's role wrote for the task
              before the close that git does not hold (one it holds is replaced); the file changed under the
              script; the written file
              not parsing to the intended change (original bytes restored); or --clock without
              CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-facts.yaml or close-input.yaml, or any
              unexpected error, as one line with no traceback
    exit 3    a declared absence: no session id

The entry's form:

    ## From <Invoking> (<context>) — <brief>

    **Status:** open
    **Date:** <clock>
    **Task-id:** <task-id>
    **For:** <role>[ (<environment>)]

    Kickoff: `<kickoff path>`          (only where the item has kickoff: true)

    <postbox-body>

    ---

`<Invoking>` is the input's `invoking-figure`, first letter capitalised; `<context>` and `<brief>`
come from `postbox-heading`; the task is the kickoff's task (the follow-on where it differs from the
primary held task), and the kickoff path is `handoff_items.kickoff_path()`'s. It goes immediately
before the file's first entry, or at the end of a file holding none; the proof is the
parse: the new entry, then every entry before it, byte for byte.

Each run records its run time through `run_record.py`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'postbox_entry.py'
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
    import re
    import time
    from kickoff_stamp import capital
    import close_common as common
    import handoff_items
    import paths
    import run_record
    from close_stamp import Absent, CannotRun, Faults, Refused
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote, in the order written, for its run-time row.
WROTE = []

DESCRIPTION = 'Prepend the delegation entry for each handoff-to item naming a figure.'


def entry_text(invoking, heading, clock, task, figure, environment, pointer, body):
    lines = [f'## From {capital(invoking)} ({heading["context"].strip()}) — {heading["brief"].strip()}',
             '',
             '**Status:** open',
             f'**Date:** {clock}',
             f'**Task-id:** {task}',
             f'**For:** {figure}' + (f' ({environment})' if environment else ''),
             '']
    if pointer is not None:
        lines += [f'Kickoff: `{pointer}`', '']
    lines += [body.strip('\n'), '', '---', '', '']
    return '\n'.join(lines)


def is_reentry(entry, new, started):
    """An open entry at the top whose heading, Task-id and For equal this run's, dated no
    earlier than close-started-at, is this close's own."""
    return (entry.status == 'open' and entry.heading == new.heading and entry.task == new.task
            and entry.fields.get('For') == new.fields.get('For')
            and str(entry.date or '') >= started)


FROM = re.compile(r'^## From (?P<figure>\S+)')


def for_figure(entry):
    return str(entry.fields.get('For') or '').split(' ')[0]


def is_earlier(entry, new, started):
    """An open entry from the same role, for the same
    task and the same role, dated before close-started-at, is one the parent wrote ahead of the
    close; this close's entry replaces it, where git holds it."""
    own, theirs = FROM.match(new.heading), FROM.match(entry.heading)
    return (entry.status == 'open' and entry.task == new.task and own is not None
            and theirs is not None and theirs.group('figure') == own.group('figure')
            and for_figure(entry) == for_figure(new) and str(entry.date or '') < started)


def postbox_figure(handoff, data):
    """(the invoking role, the role whose postbox takes the entry); refused where that role is
    not one word."""
    invoking = str(data.get('invoking-figure') or '').strip()
    figure = invoking if handoff == 'self' else handoff
    if not figure or ' ' in figure:
        raise Refused(f'the postbox role {figure!r} is not one word')
    return invoking, figure


def entry_parts(item, data):
    """(postbox-heading, postbox-body) for `item`, `data` the input as the item sees it; refused
    naming the field where either is absent or misshapen, or where no task is held; every fault
    listed."""
    faults = Faults()
    heading = data.get('postbox-heading')
    with faults.field():
        if (not isinstance(heading, dict) or set(heading) != {'context', 'brief'}
                or not all(isinstance(heading[k], str) and heading[k].strip() for k in heading)):
            raise Refused('postbox-heading must be {context, brief}, both non-empty text')
    body = data.get('postbox-body')
    with faults.field():
        if not isinstance(body, str) or not body.strip():
            raise Refused('postbox-body is absent or empty')
    with faults.field():
        if item.task is None:
            raise Refused('held-task-ids is empty, so there is no task for a postbox entry')
    faults.done()
    return heading, body


def check_input(data):
    """Every rule of a postbox entry that reads the input alone, for each handoff-to item naming a
    role, not triage or the user: the role, the heading, the body and the task. Every fault of every
    item is raised together, each named as run() names it. Whether the
    postbox file exists stays with run(). planned() calls the same functions, and
    close_input_check.py calls this."""
    faults = Faults()
    for item in handoff_items.resolve(data):
        if not handoff_items.has_inbox(item.figure):
            continue
        view = item.view(data)
        own = Faults(item.label() if item.multi else None)
        with own.field():
            postbox_figure(item.figure, view)
        with own.field():
            entry_parts(item, view)
        faults.found += own.found
    faults.done()


def planned(item, data, facts, clock):
    """(postbox file, entry text, task) for `item`, `data` the input as the item sees it
    (handoff_items.Item.view); None for an item naming triage or the user."""
    handoff = item.figure
    nobody = handoff_items.without_inbox(handoff)
    if nobody:
        named = f' for {item.label()}' if item.multi else ''
        print(f'postbox: none written{named}: the handoff-to item names {nobody}')
        return None
    invoking, figure = postbox_figure(handoff, data)
    where = paths.postbox_file(figure)
    if not where.is_file():
        raise Refused(f'{where} does not exist; every role has one inbox, and creating '
                      'a new one is not this script\'s')
    heading, body = entry_parts(item, data)
    pointer = None
    if item.kickoff is True:
        pointer = handoff_items.kickoff_path(handoff, invoking, facts.get('session-date'), item.task,
                                             item.home)
    text = entry_text(invoking, heading, clock, item.task, figure, item.environment, pointer, body)
    return where, text, item.task


def run(args):
    clock = common.clock_now(args)
    _session, _folder, facts, data, _stamps = common.read_close()
    items = handoff_items.resolve(data)
    by_file = {}
    for item in items:
        try:
            plan = planned(item, item.view(data), facts, clock)
        except Refused as exc:
            raise Refused(f'{item.label()}: {exc}' if item.multi else str(exc))
        if plan is not None:
            by_file.setdefault(plan[0], []).append(plan[1:])
    started = str(facts.get('close-started-at') or '')
    for where, plans in by_file.items():
        first = where.read_bytes()
        box = common.Postbox(common.file_text(first))
        new = []
        earlier = []
        for text, task in plans:
            entry = common.Entry(text)
            if any(is_reentry(e, entry, started) for e in box.entries):
                print(f'postbox: {where.name}: this close\'s entry for {task} is already there '
                      '(re-entry); skipped')
                continue
            new.append((text, task))
            earlier += [(e, task) for e in box.entries if is_earlier(e, entry, started)]
        if not new:
            continue
        if earlier:
            committed = common.committed_text(where) or ''
            for e, task in earlier:
                if e.text not in committed:
                    raise Refused(f'{where}: an entry for {task} written before the close '
                                  f'({e.heading!r}) is not committed in git; commit it so the '
                                  "close's entry may replace it, or take it out")
            gone = [e for e, _task in earlier]
            box.entries = [e for e in box.entries if all(e is not g for g in gone)]
            base = common.head_commit(where)
        before = box.texts()
        box.entries[0:0] = [common.Entry(text) for text, _task in new]
        if len(box.entries) == len(new) and box.head and not box.head.endswith('\n'):
            box.head += '\n'
        new_text = box.text()
        head = box.head
        texts = [text for text, _task in new]

        def check(_old, written, where=where, texts=texts, before=before, head=head):
            after = common.Postbox(written)
            if after.texts() != texts + before or after.head != head:
                raise Refused(f'{where} does not parse to the new entries followed by every entry '
                              'before them, byte for byte')

        common.save_checked(where, first, new_text, check)
        WROTE.append(where)
        for _text, task in new:
            print(f'postbox: {where.name}: entry written for {task}')
        for e, task in earlier:
            print(f'postbox: {where.name}: the entry for {task} replaces the earlier entry '
                  f'{e.heading!r}, committed at {base}, which git keeps')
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
