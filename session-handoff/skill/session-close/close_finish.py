#!/usr/bin/env python3
"""Run the half of a scripted close that comes after the dispatches, then commit the close's last run
times.


    python3 close_finish.py [--clock <ISO 8601>]

    exit 0    every step ran and exited 0, and the run-time commit is made or nothing differed
    exit 1    refused before any step: close-input.yaml missing, or lacking reviewer-manifest or
              commit-message (the field named); a reflection that is not the text finished on its review, or
              reflection-entries added where the reviewer wrote the memory; in the run-time commit, the lifecycle
              changed under the script or not parsing to the rows (original bytes restored), or a commit
              whose file list is not the lifecycle; or --clock without CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, a step that could not be started, git failing,
              or any unexpected error, as one line with no traceback
    exit 3    a declared absence: no session id
    otherwise the exit code of the step that stopped the run, printed as `stopped at <script>:
              exit <code>`

The steps, in order, each `python3 <paths.script(script)>`, its exit code read from its own
process: close_derive.py first, before the input is read; task_records_create.py, then
records_write.py, which runs the records parts in one
process on one copy of each record and writes each once: envelope_migrate.py,
invocation_records.py, envelope_uncertainties.py, envelope_calls.py, lifecycle_survey.py, task_totals.py and
envelope_sensitive.py, so a refusal stops the close before the queue is written; queue_upsert.py; close_stamp.py
kickoff-authoring started; kickoff_stamp.py,
postbox_entry.py, postbox_close_out.py, postbox_archive.py; close_stamp.py kickoff-authoring
finished; verify_claims.py, remove_briefs.py; commit_paths.py, the close
commit; close_stamp.py close finished; cost_block.py; session_log_entry.py; ledger_prune.py, whose witness line rides
the next commit; catalogue.py and link_check.py, neither
of which ever stops the close, the catalogue's two files riding the next commit; backfill_sha.py, the
second commit; queue_clear.py; commit_session_records.py, this
session's own failure rows and close report; merge_origin.py --before-push;
push_branch.py; and session_start_prompt.py, which runs
whether or not the push did, since the next session needs its prompt either way. The first non-zero exit stops the run.
A close_stamp.py step whose key is
already stamped is skipped with a notice; every other step's re-entry is its own. The two
kickoff-authoring stamps are taken only where a handoff-to item has `kickoff: true`; otherwise session_log_entry.py
writes the phase `not applicable`. Given `--clock`, every step is passed the same `--clock`: every step reads a clock.

An amended reflection. After close_derive.py and before any
other step, the reflection must be the one `reflection-at-close finished` was taken on, as close_prepare.py checks it.
Then, where the entries are not those memory_write.py wrote from, memory_write.py runs again, taking back what it
wrote and writing them as they are now, and close_derive.py after it. Once `close-finished` is stamped the close
commit is made: neither check stops the run and no memory is written; one line says that an amendment goes in the
close report, which commit_session_records.py commits.

The run-time commit. After push_branch.py, this script appends its own row to
run-times.jsonl through run_record.py, with its elapsed time so far and `complete: false`; writes
every row of the file into the closing entry (`commit_paths.write_run_times`); and
commits that lifecycle alone, by path (`close_common.commit`). It is not pushed: the next push
carries it. Its own complete row, written by its `finally`, stays in the scratch file. Where no row
differs, nothing is committed.

The sweep. After a run that exits 0,
and after its own run-time row, the close's scratch folder `close-<session-id>/` is deleted, so nothing the
close wrote to scratch outlives it and a later close of the same session starts from no folder. A run that
stops keeps the folder, so the close can be run again. A folder that cannot be deleted is named, and the
exit code stands.

Each run records its run time through `run_record.py`, `wrote` holding the lifecycle where
the run-time commit wrote it. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'close_finish.py'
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
    import close_prepare
    import close_stamp
    import commit_paths
    import memory_common
    import paths
    import session_log_cost
    import run_record
    import records_common
    from close_stamp import Absent, CannotRun, Refused, read_session_id
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote, in the order written, for its run-time row.
WROTE = []
# The perf_counter reading main() took first, for the provisional row.
STARTED = []

DESCRIPTION = "Run the scripted close's steps after the dispatches, then commit its last run times."
# The order: close_finish.py's half.
STEPS = (
    ('task_records_create.py', ()),
    ('records_write.py', ()),
    ('queue_upsert.py', ()),
    ('close_stamp.py', ('kickoff-authoring', 'started')),
    ('kickoff_stamp.py', ()),
    ('postbox_entry.py', ()),
    ('postbox_close_out.py', ()),
    ('postbox_archive.py', ()),
    ('close_stamp.py', ('kickoff-authoring', 'finished')),
    ('verify_claims.py', ()),
    ('remove_briefs.py', ()),
    ('commit_paths.py', ()),
    ('close_stamp.py', ('close', 'finished')),
    ('cost_block.py', ()),
    ('session_log_entry.py', ()),
    ('ledger_prune.py', ()),
    # The catalogue, then the link check, before the backfill.
    ('catalogue.py', ()),
    ('link_check.py', ()),
    ('backfill_sha.py', ()),
    ('queue_clear.py', ()),
    # The session's own failure rows and close report, then
    # the branch made level with its origin, before the push. Nothing is re-run after the merge.
    ('commit_session_records.py', ()),
    ('merge_origin.py', ('--before-push',)),
    ('push_branch.py', ()),
    ('session_start_prompt.py', ()),
)
# Run before the input is read: commit-message can be read only once reviewer-manifest is in it.
DERIVE = (('close_derive.py', ()),)
KICKOFF_PHASE = 'kickoff-authoring'
BODY = ("Adds the run-time rows written after the close's pushed commits: backfill_sha.py's, "
        "push_branch.py's and this run's own, the last marked complete: false because it is "
        'written before this commit. It changes the run-times block only.')


def title_of(primary):
    return f"Record the close's last run times in the {primary} lifecycle"


def no_task_title(session_id):
    return f"Record the close's last run times in session {session_id[:8]}'s session-log entry"


def body_of(message_body):
    attribution = [line for line in message_body.split('\n') if line.startswith('Co-Authored-By:')]
    return BODY + ('\n\n' + '\n'.join(attribution) if attribution else '')


def read_input(session_id):
    where = paths.close_folder(session_id) / common.INPUT_NAME
    if not where.is_file():
        raise Refused(f'{where} is missing; the parent writes close-input.yaml before the close '
                      'scripts run')
    data = common.merged(where.parent, common.read_yaml(where, 'the parent writes it'))
    records_common.manifest_given(data)
    manifest = common.keeps_memory()
    for field in (*((records_common.MANIFEST_FIELD,) if manifest else ()), 'commit-message'):
        if field not in data or data[field] is None:
            after = (f'{records_common.MANIFEST_FIELD} after the {paths.reviewer()} dispatch returns, and '
                     if manifest else '')
            raise Refused(f'close-input.yaml lacks {field}; the parent adds {after}commit-message where '
                          'close_derive.py could not read it')
    return data


def run_time_commit(session_id, data):
    """The provisional row, the rows into the closing entry, one commit by path."""
    held = common.recorded_tasks(data)
    started = STARTED[0] if STARTED else time.perf_counter()
    run_record.record(SCRIPT, started, 0, [], complete=False)
    _title, body = common.message_of(data)
    if not held:
        # No task held: every row into the session-log entry's handoff-cost block, and the
        # session log alone committed.
        log = paths.SESSION_LOG
        if not session_log_cost.refresh_run_times(log, session_id):
            print('close_finish: no run-time row differs from the session-log entry; nothing '
                  'committed')
            return 0
        WROTE.append(log)
        rel = log.resolve().relative_to(paths.REPO_ROOT.resolve()).as_posix()
        common.commit(paths.REPO_ROOT.resolve(), [rel], no_task_title(session_id),
                      body_of(body))
        print('close_finish: the run-time commit is made and not pushed; the next push carries it')
        return 0
    claims = records_common.claimed_set(data, session_id)
    lifecycle = records_common.record_of(claims, held[0], 'lifecycle')
    if not commit_paths.write_run_times(lifecycle.path, session_id):
        print('close_finish: no run-time row differs from the lifecycle; nothing committed')
        return 0
    WROTE.append(lifecycle.path)
    common.commit(lifecycle.repo, [lifecycle.rel()], title_of(held[0]), body_of(body))
    print('close_finish: the run-time commit is made and not pushed; the next push carries it')
    return 0


def entries_changed(session_id, data):
    """The memory_write.py step to run again where the close's entries are not those it wrote from, or None. Refused
    where the reviewer was dispatched to write the memory and the input has gained entries since: one writer a file.
    With no memory files named there is nothing to write again."""
    if not common.keeps_memory():
        return None
    where = paths.close_folder(session_id) / memory_common.WRITTEN_NAME
    if not where.is_file():
        if data.get(memory_common.INPUT_ENTRIES) is not None:
            raise Refused(f'{paths.reviewer()} was dispatched to write this close\'s memory, and the input now holds '
                          f'{memory_common.INPUT_ENTRIES}, which nothing has written. Take them out, put the change in '
                          f'`reflection`, and dispatch {paths.reviewer()} again')
        return None
    record = common.read_yaml(where, f'{close_prepare.MEMORY_WRITE} writes it')
    given = record.get(memory_common.WRITTEN_ENTRIES)
    if record.get(memory_common.WRITTEN_SOURCE) == memory_common.source_digest(session_id, data, given):
        return None
    return close_prepare.MEMORY_WRITE, ('--entries', given) if given else ()


def amended_step(session_id, data):
    """The checks of an amended reflection, before any step: the memory_write.py step to run, or None. Refused where
    the reflection is not the text its review was finished on. Once the close commit is made, neither refuses."""
    _raw, stamps = close_stamp.read_stamps(paths.stamps_file(session_id))
    committed = stamps.get(close_stamp.CLOSE_FINISHED)
    try:
        close_prepare.check_reflection_finished(session_id, data)
        step = entries_changed(session_id, data)
    except Refused:
        if not committed:
            raise
        step = True
    if step and committed:
        print(f'close_finish: the reflection or its entries have changed since the close commit ({committed}); no '
              'committed file holds the change, and no memory is written again. An amendment goes in the close report, '
              'marked as made after the review; commit_session_records.py commits it', flush=True)
        return None
    return step


def run(args):
    clock = common.clock_now(args) if args.clock is not None else None
    session_id = read_session_id()
    if not (paths.close_folder(session_id) / common.INPUT_NAME).is_file():
        read_input(session_id)
    # The fields a script can read, read again now the reviewer's manifest is in the input.
    code = common.run_steps(DERIVE, clock, session_id, 'close_finish')
    if code != 0:
        return code
    data = read_input(session_id)
    step = amended_step(session_id, data)
    if step is not None:
        print('close_finish: the entries have changed since memory was written; what was written is taken back and the '
              'entries written as they are now', flush=True)
        code = common.run_steps((step,) + DERIVE, clock, session_id, 'close_finish')
        if code != 0:
            return code
        data = read_input(session_id)
    # kickoff-authoring is stamped only where a handoff-to item has kickoff: true. Otherwise neither stamp is taken,
    # and session_log_entry.py writes `kickoff-authoring: not applicable`.
    items = data.get('handoff-to') if isinstance(data.get('handoff-to'), list) else []
    kickoff = any(isinstance(i, dict) and i.get('kickoff') is True for i in items)
    common.say_skipped([script for script, _args in STEPS])
    code = common.run_steps(STEPS, clock, session_id, 'close_finish',
                            skip=() if kickoff else (KICKOFF_PHASE,))
    if code != 0:
        return code
    return run_time_commit(session_id, data)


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
    parser.add_argument('--clock', help='pin the time; tests only, needs CLOSE_TOOLS_TEST=1; '
                        'passed to every step that reads a clock')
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


# Tests that read the close's rows and stamps after a clean run keep its folder; honoured only under the test
# switch, so a real close always sweeps.
KEEP_SCRATCH = 'CLOSE_TEST_KEEP_SCRATCH'


def sweep(session_id):
    """Delete this close's scratch folder; print what went, or why it could not."""
    import os
    import shutil
    folder = paths.close_folder(session_id)
    if not folder.is_dir():
        return
    if os.environ.get(common.TEST_SWITCH) == '1' and os.environ.get(KEEP_SCRATCH) == '1':
        print(f'close_finish: kept {folder} for the test ({KEEP_SCRATCH})')
        return
    if folder.parent.resolve() != paths.CLOSE_SCRATCH.resolve() or not folder.name.startswith('close-'):
        print(f'close_finish: swept nothing: {folder} is not a close folder under the scratch root',
              file=sys.stderr)
        return
    try:
        shutil.rmtree(folder)
        print(f'close_finish: swept {folder}')
    except OSError as exc:
        print(f'close_finish: could not sweep {folder}: {exc}', file=sys.stderr)


def main(argv=None):
    started = time.perf_counter()
    STARTED.append(started)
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


def finish(argv=None):
    """main(), then, on exit 0, the sweep of this close's scratch folder, after its own run-time row. main() keeps
    every close script's shape, which the run-time tests plant against."""
    code = main(argv)
    if code == 0:
        try:
            sweep(read_session_id())
        except (Exception, SystemExit) as exc:
            print(f'close_finish: could not sweep the scratch folder: {exc}', file=sys.stderr)
    return code


if __name__ == '__main__':
    sys.exit(finish())
