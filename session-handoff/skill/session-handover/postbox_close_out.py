#!/usr/bin/env python3
"""Close the postbox entry that commissioned each task this close completes or re-hands.

    python3 postbox_close_out.py [--clock <ISO 8601>]

    exit 0    each chosen entry closed and moved below every open entry; tasks with no candidate
              reported and passed over; an entry this close already closed skipped
    exit 1    refused, nothing written: several candidates and none, or more than one, naming the
              queue's pointer, with no close-out.date (the candidates are printed with the
              question); a close-out.date matching no candidate; a completed-on-ruling task whose
              heading hands to self, triage or the user with no close-out.postbox (asked as a
              question); a file changed under the script; a written file not parsing to the intended change
              (original bytes restored); or --clock without CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-facts.yaml, close-input.yaml or close base,
              git unable to read the close base, or any unexpected error, as one line with no
              traceback
    exit 3    a declared absence: no session id

Which tasks: each held task, in its postbox, the invoking role's `postbox/open.md`, and each
completed-on-ruling task, in the postbox of the role its queue heading hands to, from the facts.
A held task's entry is closed on completion, or
where this close writes a new postbox entry for the next holder (a handoff to a role or self). A
continuing task handed to triage or the user keeps its entry open, printed as `close-out: <task>: kept open: …`.

Which entry. The candidates are the entries whose `Status:` is exactly `open` and whose
`Task-id:` is the task's, and which also stand in the same file at the close base (heading, `Date:`
and `Task-id:` equal), so an entry a dispatch wrote during this close is never one. A `close-out.date`
always picks the candidate whose `Date:` it equals. Otherwise one candidate is closed; of several,
the one whose text names the queue entry's `kickoff:` or one of its `commission:` paths at the close
base, each with any leading `<repository>/` removed. An open entry with no `Task-id:` whose text names a
held task is reported, never matched on its name.

Nothing left to close. Where an open entry
carrying the task's id stood in the file at the close base and is gone from it now, `postbox_entry.py`
replaced it with this close's entry, as it replaces the role's own earlier entry for the task: the entry
close-out would close. Without a `close-out.date`, the task is reported, `close-out: <task>: nothing left to
close in <file>: …`, and nothing is closed; the peer notes still open are not candidates for it.

The write. `**Status:** open` becomes `**Status:** closed`; a `close-out.outcome` becomes an
`**Outcome:**` line after `**For:**` (after `**Task-id:**` where there is no `**For:**`), unless the
entry has one, which is kept; the entry then moves to just after the last open entry. Every other
entry keeps its bytes and order, and the parse proves it.

Each run records its run time through `run_record.py`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'postbox_close_out.py'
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
    import re

    import queue_common
    import close_common as common
    import handoff_items
    import paths
    import run_record
    from close_stamp import Absent, CannotRun, Refused
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote, in the order written, for its run-time row.
WROTE = []

DESCRIPTION = 'Close the postbox entry that commissioned each task this close completes or re-hands.'


def base_text(close_base, rel):
    """A file as the close base holds it; '' where the close base has no such file."""
    code, out, err = common.git(paths.REPO_ROOT, 'show', f'{close_base}:{rel}')
    if code == 0:
        return out
    if 'does not exist' in err or 'exists on disk, but not in' in err:
        return ''
    raise CannotRun(f'git show {close_base}:{rel} exited {code}: {err}')


def pointers_at_base(close_base):
    """{task-id: [pointer, …]} from the queue at the close base: each entry's `kickoff:` and every
    path of its `commission:`, with any leading `<repository>/` removed."""
    found = {}
    for entry in queue_common.queue_entries(base_text(close_base, paths.text('QUEUE'))):
        fields = entry['fields']
        values = [queue_common.unquote(fields.get('kickoff'))]
        values += [t for t in re.split(r'[,;]\s*', queue_common.unquote(fields.get('commission')) or '')]
        clean = []
        for value in values:
            value = (value or '').strip().strip('`').strip()
            value = value.removeprefix(f'{paths.repository_name()}/')
            if value and value not in clean:
                clean.append(value)
        found[fields['task-id']] = clean
    return found


def postbox_of(task, invoking, ruled, close_out):
    """(role, why) for a task's commissioning postbox."""
    if task not in ruled:
        return invoking
    figure = ruled[task].get('handoff-to')
    if figure in ('self', None) or handoff_items.without_inbox(figure):
        named = (close_out.get(task) or {}).get('postbox')
        if not named:
            raise Refused(f'Whose postbox holds the entry that commissioned {task}? Set postbox on '
                          'its close-out item.')
        return named.strip()
    return figure


def choose(task, rel, candidates, pointers, item):
    """The one candidate to close, or None where there is none."""
    date = item.get('date')
    if date is not None:
        chosen = [e for e in candidates if e.date == date.strip()]
        if len(chosen) != 1:
            raise Refused(f'close-out: {task}: close-out.date {date} matches {len(chosen)} of the '
                          f'open entries carrying its Task-id in {rel}; set date to one of: '
                          + '; '.join(f'{e.heading} (Date: {e.date})' for e in candidates))
        return chosen[0]
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]
    naming = [e for e in candidates if any(p in e.text for p in pointers)]
    if len(naming) == 1:
        return naming[0]
    listing = '\n'.join(f'  {e.heading} (Date: {e.date})' for e in candidates)
    raise Refused(f'close-out: {task}: {len(candidates)} open entries in {rel} carry its Task-id '
                  f'and {len(naming)} name the queue\'s kickoff or commission path:\n{listing}\n'
                  f'Which entry commissioned {task}? Set date on its close-out item.')


def outcome_added(text, outcome, task, messages):
    lines = text.split('\n')
    if any(line.startswith('**Outcome:**') for line in lines):
        messages.append(f'close-out: {task}: the entry already has an Outcome line, kept; not '
                        f'written: {outcome}')
        return text
    anchor = next((i for i, line in enumerate(lines) if line.startswith('**For:**')), None)
    if anchor is None:
        anchor = next(i for i, line in enumerate(lines) if line.startswith('**Task-id:**'))
    lines.insert(anchor + 1, f'**Outcome:** {outcome.strip()}')
    return '\n'.join(lines)


def closed_text(entry, outcome, task, messages):
    lines = entry.text.split('\n')
    index = next(i for i, line in enumerate(lines) if line.startswith('**Status:**'))
    lines[index] = '**Status:** closed'
    text = '\n'.join(lines)
    if outcome is not None:
        text = outcome_added(text, outcome, task, messages)
    return common.ending(text)


def moved(box, chosen, new_text):
    """The file's entries with `chosen` taken out and put, as `new_text`, just after the last open
    entry; first where none is open, since closed entries stand below every open one."""
    rest = [e for e in box.entries if e is not chosen]
    last_open = max((i for i, e in enumerate(rest) if e.status == 'open'), default=-1)
    if last_open >= 0 and not rest[last_open].text.endswith('\n'):
        rest[last_open] = common.Entry(rest[last_open].text + '\n')
    return rest[:last_open + 1] + [common.Entry(new_text)] + rest[last_open + 1:]


def keeps_open(data, task=None):
    """The reason a held task's commissioning entry stays open, or None.
    It is closed on completion, or wherever this close writes a new postbox entry for the next holder
    (a handoff to a role or to self). A continuing task handed to triage or the user gets no new entry, so
    closing the old one would leave the next holder no open entry. Where the close hands on more
    than one piece of work, the item handing `task` on is read."""
    items = data.get('handoff-to') if isinstance(data.get('handoff-to'), list) else []
    if handoff_items.is_multi(data):
        found = handoff_items.for_task(handoff_items.resolve(data), task)
        items = [found.raw] if found is not None else []
    names = [handoff_items.without_inbox(i.get('figure')) for i in items if isinstance(i, dict)]
    completed = (data.get('close-status') == 'completed'
                 or data.get('source-task-disposition') in ('completed', 'superseded'))
    if completed or not names or None in names:
        return None
    return (f'the task continues and is handed to {" and ".join(names)}, so this close writes no new postbox entry '
            'for the next holder; the commissioning entry stays their open entry')


def run(args):
    common.clock_now(args)
    session_id, _folder, facts, data, stamps = common.read_close()
    close_base = stamps.get('close-base')
    if not close_base:
        raise CannotRun('close-stamps.yaml holds no close-base; close_stamp.py close started '
                        'records it')
    invoking = str(data.get('invoking-figure') or '').strip()
    held = list(data.get('held-task-ids') or [])
    ruled = {i['task-id']: i for i in facts.get('completed-on-ruling') or []}
    close_out = {i['task-id']: i for i in data.get('close-out') or [] if isinstance(i, dict)}
    pointers = pointers_at_base(close_base)
    messages, plans = [], {}
    for task in held + list(ruled):
        keep = keeps_open(data, task)
        if task in held and keep:
            messages.append(f'close-out: {task}: kept open: {keep}')
            continue
        figure = postbox_of(task, invoking, ruled, close_out)
        try:
            where = paths.postbox_file(figure)
        except Refused as exc:
            messages.append(f'close-out: {task}: no postbox: {exc}')
            continue
        rel = where.relative_to(paths.REPO_ROOT).as_posix()
        if not where.is_file():
            messages.append(f'close-out: {task}: no postbox file {rel}')
            continue
        if where not in plans:
            first = where.read_bytes()
            plans[where] = {'first': first, 'box': common.Postbox(common.file_text(first)),
                            'changes': [], 'rel': rel}
        plan = plans[where]
        base_box = common.Postbox(base_text(close_base, rel))
        at_base = {(e.heading, e.date, e.task): e.status for e in base_box.entries}
        now = {(e.heading, e.date, e.task) for e in plan['box'].entries}
        replaced = [k for k, status in at_base.items() if status == 'open' and k[2] == task and k not in now]
        if replaced and (close_out.get(task) or {}).get('date') is None:
            messages.append(f'close-out: {task}: nothing left to close in {rel}: this close\'s postbox entry '
                            f'replaced {replaced[0][0]!r}, the entry it would close')
            continue
        candidates = [e for e in plan['box'].entries if e.status == 'open' and e.task == task
                      and (e.heading, e.date, e.task) in at_base]
        chosen = choose(task, rel, candidates, pointers.get(task, []), close_out.get(task) or {})
        if chosen is None:
            done = [e for e in plan['box'].entries if e.status == 'closed' and e.task == task
                    and at_base.get((e.heading, e.date, e.task)) == 'open']
            if done:
                messages.append(f'close-out: {task}: {rel}: already closed by this close '
                                f'(re-entry); skipped: {done[0].heading}')
            else:
                messages.append(f'close-out: {task}: no open entry carrying its Task-id in {rel}')
            continue
        plan['changes'].append((task, chosen))
    for where, plan in plans.items():
        for entry in plan['box'].entries:
            if entry.status == 'open' and not entry.task and any(t in entry.text for t in held):
                messages.append(f'close-out: no Task-id, not matched: {plan["rel"]}: {entry.heading}')
    for message in messages:
        print(message)
    for where, plan in plans.items():
        if not plan['changes']:
            continue
        box, notes = plan['box'], []
        for task, chosen in plan['changes']:
            new_text = closed_text(chosen, (close_out.get(task) or {}).get('outcome'), task, notes)
            box.entries = moved(box, chosen, new_text)
        for line in notes:
            print(line)
        expected, head = box.texts(), box.head

        def check(_old, written, expected=expected, head=head, where=where):
            after = common.Postbox(written)
            if after.texts() != expected or after.head != head:
                raise Refused(f'{where} does not parse to the close-out alone: every other entry '
                              'byte for byte and in order')

        common.save_checked(where, plan['first'], box.text(), check)
        WROTE.append(where)
        for task, chosen in plan['changes']:
            print(f'close-out: {task}: {plan["rel"]}: closed: {chosen.heading}')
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
