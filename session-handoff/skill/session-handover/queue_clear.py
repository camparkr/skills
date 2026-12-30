#!/usr/bin/env python3
"""Clear a finished task from the queue. Where the workspace keeps task records it clears a surveyed task: its
postscript trail to the lifecycle, then the entry and its Contents line. Where it keeps none, it clears each finished
task: the session log and git's history are its record.


    python3 queue_clear.py [--clock <ISO 8601>]

    exit 0    cleared and committed; or nothing to do: no held task, a
              close-status other than completed, or, where records are kept, no survey-answers in the input; or already
              cleared (a rerun), nothing written
    exit 1    refused, nothing written (or every save restored): this close's session-log entry does not
              read completed; the queue holds no entry and the lifecycle no copied trail; a file changed
              under the script, or a write not parsing to the intended change; or --clock without
              CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-input.yaml or close-facts.yaml, a git command
              failing, or any unexpected error, as one line with no traceback
    exit 3    a declared absence: no session id

It runs only where the input's `close-status` is `completed` and it holds a task, and this session's newest
session-log entry reads `**Close status:** completed` (session_log_entry.py).

Where records are kept, the input must also carry `survey-answers`; without them it prints that there is nothing to
clear and exits 0. It clears the primary held task, in order, each save read again before writing, written, parsed back
and restored on a mismatch:
  1. the lifecycle (at the task's records home): this close's closing entry gains `queue-postscripts`, the
     entry's stamped postscripts verbatim; the top-level `status` becomes `completed`, and `summary.closed`
     the close's date and `summary.outcome` the input's `totals.outcome`, each where the lifecycle carries it;
  2. the queue: the entry's block and its Contents line removed in one save, by the Contents rule in
     session-handover/queue-rules.md. Where the queue save fails, the lifecycle is
     restored, so both saves prove or both restore.
Then it commits the two files by path, titled `Clear <task> from the queue after its task-close survey`.

Where no records are kept, each held task the queue shows awaiting its survey has its entry and Contents line removed,
and the queue is committed by path, titled `Clear <task> from the queue`. A finished task then leaves no trace but the
session log's entry and git's history of the queue, which are its record.

close_finish.py runs it after backfill_sha.py and before push_branch.py: after the close's own commits, since
its precondition is the session-log entry session_log_entry.py writes and backfill_sha.py commits, and before
the push, which carries it. A rerun finds the entry gone, writes nothing and commits
nothing it has not written.

Each run records its run time through `run_record.py`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'queue_clear.py'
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

    import close_common as common
    import paths
    import queue_upsert
    import records_common as records
    import run_record
    import session_log_cost
    from close_stamp import Absent, CannotRun, Refused
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote, in the order written, for its run-time row.
WROTE = []

DESCRIPTION = 'Clear a surveyed, completed task from the queue after copying its postscript trail.'
TRAIL = 'queue-postscripts'
COMPLETED = 'completed'
LOG_COMPLETED = '**Close status:** completed'
BODY = ("Copies the task's queue postscripts into its lifecycle's closing entry, marks the lifecycle completed, "
        'and removes the queue entry and its Contents line in one save, after the task-close survey. Commit '
        'after the close\'s own commits.')


def title_of(task):
    return f'Clear {task} from the queue after its task-close survey'


def log_reads_completed(session_id):
    """Whether this session's newest session-log entry reads `**Close status:** completed`."""
    lines = paths.SESSION_LOG.read_text(encoding='utf-8').split('\n')
    mine = [(s, e) for s, e in session_log_cost.entry_spans(lines)
            if any(session_log_cost.slot(session_id) in line for line in lines[s:e])]
    if not mine:
        return False
    start, end = mine[0]
    return any(LOG_COMPLETED in line for line in lines[start:end])


def trail_of(task):
    """The entry's stamped postscripts, verbatim, from the queue as it stands; None where it holds no entry."""
    queue = queue_upsert.Queue(paths.QUEUE.read_bytes().decode('utf-8'))
    chunk = queue.entries.get(task)
    return None if chunk is None else queue_upsert.postscripts(chunk)


def copy_trail(task, where, first, document, key, index, values):
    """The lifecycle with the trail in this close's closing entry and its status completed, saved;
    (path, first bytes) where written, None where it already stands."""
    trail = trail_of(task)
    if trail is None:
        raise Refused(f'{task}: the queue holds no entry to copy the postscript trail from')
    entry = document[key][index]
    text = first.decode('utf-8')
    changes = []
    if entry.get(TRAIL) != trail:
        text = records.set_in_mapping(text, [key, index], TRAIL, trail)
        changes.append(lambda d: d[key][index].__setitem__(TRAIL, trail))
    if 'status' in document and document['status'] != COMPLETED:
        text = records.set_in_mapping(text, [], 'status', COMPLETED)
        changes.append(lambda d: d.__setitem__('status', COMPLETED))
    summary = document.get('summary')
    if isinstance(summary, dict):
        for name in ('closed', 'outcome'):
            if name in summary and summary[name] != values[name]:
                text = records.set_in_mapping(text, ['summary'], name, values[name])
                changes.append(lambda d, n=name: d['summary'].__setitem__(n, values[n]))
    if not changes:
        return None
    expected = records.expect(document, lambda d: [change(d) for change in changes])
    records.save_proved(where, first, text, expected, 'the queue trail and the completed status')
    WROTE.append(where)
    print(f'queue clear: {where}: trail of {len(trail)} postscripts copied')
    return where, first


def clear_entry(task):
    """The queue less the entry's block and its Contents line, in one save; (path, first bytes)."""
    where = paths.QUEUE
    first = where.read_bytes()
    queue = queue_upsert.Queue(first.decode('utf-8'))
    chunk = queue.entries.get(task)
    if chunk is None:
        raise Refused(f'{task}: the queue holds no entry to clear')
    category, line = queue.find_line(task)
    queue.chunks = [c for c in queue.chunks if c is not chunk]
    if line is not None:
        queue.set_items(category, [i for i in queue.items(category) if i != line])
    new_text = queue.text()
    old = queue_upsert.Queue(first.decode('utf-8'))

    def check(_old, written):
        after = queue_upsert.Queue(written)
        if task in after.entries:
            raise Refused(f'{task}: the entry still stands after the write')
        if any(after.entries.get(t) != c for t, c in old.entries.items() if t != task):
            raise Refused('an entry this clear does not remove changed')
        want = [(c, i) for c in queue_upsert.CATEGORIES for i in old.items(c) if i != line]
        if [(c, i) for c in queue_upsert.CATEGORIES for i in after.items(c)] != want:
            raise Refused(f'the Contents block is not the block before less {task}\'s line')

    common.save_checked(where, first, new_text, check)
    WROTE.append(where)
    print(f'queue clear: {where}: {task}: entry and Contents line removed')
    return where, first


def restore(saved):
    for item in reversed([s for s in saved if s is not None]):
        where, first = item
        where.write_bytes(first)


def commit(task, home, body):
    """The two files by path, where either differs from HEAD; a repository at a time."""
    queue_rel = paths.QUEUE.resolve().relative_to(paths.REPO_ROOT.resolve()).as_posix()
    life = home.lifecycle(task).resolve()
    groups = {}
    groups.setdefault(paths.REPO_ROOT.resolve(), []).append(queue_rel)
    life_repo = home.repo.resolve()
    groups.setdefault(life_repo, []).append(life.relative_to(life_repo).as_posix())
    done = False
    for repo, rels in groups.items():
        if common.changed(repo, rels):
            common.commit(repo, rels, title_of(task), body)
            done = True
    if not done:
        print('queue clear: nothing differs from HEAD; nothing committed')


def clear_finished(held, attribution):
    """Where no record of a task is kept, each held task the close marked completed leaves the queue, with no survey to
    wait for: the session log and git's history are its record."""
    def queue():
        return queue_upsert.Queue(paths.QUEUE.read_bytes().decode('utf-8'))

    before = queue()
    for task in held:
        if task in before.entries and before.find_line(task)[0] == 'Awaiting survey':
            clear_entry(task)
    left = queue().entries
    gone = [task for task in held if task not in left]
    rel = paths.QUEUE.resolve().relative_to(paths.REPO_ROOT.resolve()).as_posix()
    if gone and common.changed(paths.REPO_ROOT.resolve(), [rel]):
        common.commit(paths.REPO_ROOT.resolve(), [rel], f'Clear {", ".join(gone)} from the queue',
                      'Removes the finished work\'s queue entry and its Contents line. The session log keeps its record.'
                      + attribution)
    else:
        print('queue clear: nothing differs from HEAD; nothing committed')
    return 0


def run(args):
    clock = common.clock_now(args)
    session_id, _folder, facts, data, stamps = common.read_close()
    held = list(data.get('held-task-ids') or [])
    if not held:
        print('queue clear: no held task; nothing to clear')
        return 0
    if common.keeps_records() and data.get('survey-answers') is None:
        print('queue clear: the input carries no survey-answers; nothing to clear')
        return 0
    if data.get('close-status') != COMPLETED:
        print(f'queue clear: close-status is {data.get("close-status")!r}, not completed; nothing to clear')
        return 0
    task = held[0]
    if not log_reads_completed(session_id):
        raise Refused(f'{task}: this session\'s session-log entry does not read completed '
                      f'({LOG_COMPLETED!r}); the task is not cleared')
    _title, message = common.message_of(data)
    lines = [line for line in message.split('\n') if line.startswith('Co-Authored-By:')]
    attribution = '\n\n' + '\n'.join(lines) if lines else ''
    if not common.keeps_records():
        return clear_finished(held, attribution)
    home = records.records_home(facts, data)
    where = home.lifecycle(task)
    life_first = records.read_bytes(where)
    if life_first is None:
        raise Refused(f'no lifecycle at {where}; the trail has nowhere to go')
    document = records.parsed(life_first, where)
    mine = records.own_indexes(document, records.at_base(stamps, records.claim_of(where)), session_id)
    if not mine:
        raise Refused(f'{where} holds no entry of this close to carry the trail')
    key, entries = records.list_of(document)
    index = mine[-1]
    body = BODY + attribution
    if trail_of(task) is None:
        if entries[index].get(TRAIL):
            print(f'queue clear: {task}: already cleared; the trail stands in {where}')
            commit(task, home, body)
            return 0
        raise Refused(f'{task}: the queue holds no entry and {where} no copied trail')
    totals = data.get('totals') if isinstance(data.get('totals'), dict) else {}
    values = {'closed': common.record_date(clock), 'outcome': totals.get('outcome') or COMPLETED}
    saved = []
    try:
        saved.append(copy_trail(task, where, life_first, document, key, index, values))
        saved.append(clear_entry(task))
    except Refused as exc:
        restore(saved)
        raise Refused(f'{exc}; every save of this run restored')
    commit(task, home, body)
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
