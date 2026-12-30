#!/usr/bin/env python3
"""Check the close input once and list every problem the close scripts would refuse, before any of them runs.

Without it a close stops once for each fault, each found only when the script that needs the field runs.

    python3 close_input_check.py [--after-reviewer] [--clock <ISO 8601>]

    exit 0    the input is complete: every check passed
    exit 1    refused: every problem, one line each on standard error as `<owning script>: <its
              refusal>`, the refusal naming its field; or an argument refused, or --clock without
              CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-input.yaml, a check that cannot run, or any
              unexpected error, as one line with no traceback
    exit 3    a declared absence: no session id

The parent runs it at the input check, once the input is written and before close_prepare.py, and again with
--after-reviewer, once the dispatch manifests are in the input and before close_finish.py. It holds no copy of
a rule: it calls the owning scripts' own check functions and collects each Refused, so it cannot
disagree with them, and each script still refuses as before when it runs. Each check lists every
fault it finds, one line each, a field whose later tests need an earlier one to pass stopping at
that field only (close_stamp.Faults), so one run names
every problem.

Before the dispatches: close_facts.py's input checks (`INPUT_CHECKS`, which read_input applies in order;
where `held-task-ids` is not a list the checks after it wait), its held tasks against the queue's
custody (`check_held_custody`), its ruled and peer tasks against the queue (`check_ruled_and_peers`, called as
derive calls it, with the queue as read) and its succession check
(`check_succession`); and, where the held task has no lifecycle yet, so this close creates its first
records, task_records_create.py's input checks (`INPUT_CHECKS`) and its figure-specific check
(`figure_payload`). Whether the records exist is read from the queue entry's branch and the records
home, as task_records_create.py reads them. Where the records home is a project's, at every close,
records_common.check_home_branch, which close_finish.py's first script runs:
the home's checkout must be on the branch the queue entry names for its repository. Then, for every close:
stamp_memory_brief.directions_of and invoking_of; queue_upsert.check_status (`close-status`) and
read_notes (`queue-notes`); handoff_items.resolve, for a single handoff-to item (a list for several
is close_facts.py's to check); and, where the items read, kickoff_stamp.check_input and
postbox_entry.check_input, then its own one rule, check_next_line (below); envelope_sensitive.input_value
(`sensitive-material`); and, where the review stamp_review_brief.py named is on file (stamp_review_brief.review_named),
verify_claims.check_validation on it, the OKF_VALIDATE run Finish gives every claimed .md. With
--after-reviewer, also the dispatch manifests: records_common.manifests (the header's dispatch and session id,
the agent ids, the status), which queue_upsert.py reads first, records_common.check_files_written
for each dispatch, verify_claims.hollow_pass_named (the reviewer dispatch's hollow-pass: line, where m7-discovered is
true), and close_common.message_of (`commit-message`). A check that needs a dispatch's output or the
repositories' state after the dispatches stays with its script.

First it runs close_derive.derive in memory and prints each field it read, or could not read and why,
then checks the input with those fields laid over it.

It then prints, for this repository and, where the held
task's records home is a project's, that repository, the branch, how many commits HEAD is ahead of
origin/<branch> after `git fetch origin <branch>`, and each commit's short id and subject, saying that
the close's own commits come on top. A fetch that fails is printed as unknown; the count refuses
nothing. The parent quotes it when asking for the user's word to push.

It then prints a `plan:` block, one line per decision the
close will make (the reviewer dispatch, custody, each handoff, the records), each read by the function the owning
script uses, or printed as `decided at run time by <script>`. The plan refuses nothing and never
changes the exit code.

A push word holds only on the day it was said: where `push-authorised`
is well formed and its `said-at` falls on an earlier day than the run's clock, the input passes and
it prints `push: will be held: `, the date the words were said, and that the user's word is needed again.

Its own rule, the one rule it holds. Where the input gives no `kickoff-task-line`, kickoff_stamp.py gives the kickoff
`task-line`, the closing session's own line, which tells the next session about work already done. check_next_line
refuses that for every item with `kickoff: true`, a follow-on handed to another role included, naming
`kickoff-task-line` and why, so the parent writes the next session's line before close_finish.py. kickoff_stamp.py
does not refuse it, so a close already past this check runs. check_next_line also refuses every such item with no
`kickoff-goal`, naming it, since the kickoff's goal is `kickoff-goal` alone.

It writes nothing but its run-time row, apart from what `git fetch` updates (origin/<branch>).
Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'close_input_check.py'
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
    import subprocess
    import time

    import yaml

    import close_common as common
    import close_derive
    import close_facts
    import queue_common
    import envelope_sensitive
    import handoff_items
    import kickoff_stamp
    import memory_write
    import paths
    import postbox_entry
    import queue_upsert
    import records_common as records
    import run_record
    import stamp_memory_brief
    import stamp_review_brief
    import task_records_create
    import verify_claims
    from close_stamp import Absent, CannotRun, Faults, Refused, read_session_id, read_stamps
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote, in the order written, for its run-time row: none.
WROTE = []

DESCRIPTION = 'Check the close input once and list every problem the close scripts would refuse.'
FACTS = 'close_facts.py'
RECORDS = 'task_records_create.py'
MANIFESTS = 'verify_claims.py (read first by queue_upsert.py)'
BRIEFS = 'stamp_memory_brief.py'
QUEUE = 'queue_upsert.py'
ITEMS = 'handoff_items.py'
KICKOFF = 'kickoff_stamp.py'
POSTBOX = 'postbox_entry.py'
SENSITIVE = 'envelope_sensitive.py'
CLAIMS = 'verify_claims.py'
COMMIT = 'commit_paths.py'
NEXT_LINE = 'kickoff-task-line'
NEXT_GOAL = 'kickoff-goal'


class Problems:
    """Every refusal the owning scripts' checks raise, in the order run."""

    def __init__(self):
        self.found = []

    def run(self, owner, check, *args):
        """Run one owning check; True where it passed, its refusal kept where it did not."""
        try:
            check(*args)
        except Refused as exc:
            for fault in exc.faults or [str(exc)]:
                self.found.append((owner, ' '.join(fault.split())))
            return False
        return True


def passes(check, *args):
    """True where an owning check passes; its refusal not kept, since another check reports it."""
    try:
        check(*args)
    except Refused:
        return False
    return True


def check_next_line(data):
    """Each item with
    `kickoff: true` whose input as the item sees it (handoff_items.Item.view) has no `kickoff-task-line` is refused
    naming the field: kickoff_stamp.py would give its kickoff `task-line`, the closing session's own line. Every
    item is named. Each such item with no `kickoff-goal` is refused too, naming
    it: the kickoff's goal is `kickoff-goal` alone."""
    faults = Faults()
    for item in handoff_items.resolve(data):
        if item.kickoff is not True:
            continue
        where = f'{item.label()}: ' if item.multi else ''
        seen = item.view(data)
        if seen.get(NEXT_LINE) is None:
            with faults.field():
                raise Refused(f'{where}{NEXT_LINE} is absent, and the kickoff for {item.task} would take task-line, '
                              'the closing session\'s own line (kickoff_stamp.py); give kickoff-task-line, the '
                              'next session\'s line, before close_finish.py')
        if seen.get(NEXT_GOAL) is None:
            with faults.field():
                raise Refused(f'{where}{NEXT_GOAL} is absent, and the kickoff for {item.task} needs it: its goal is '
                              'kickoff-goal alone, goal-restatement retired; give kickoff-goal, the '
                              'next step, before close_finish.py')
    faults.done()


def ruled_and_peers(data, queue_text, session_id):
    """close_facts.check_ruled_and_peers, called as derive calls it: every queue entry by its task, and each entry's
    custody as read_custody reads it, so a peer the queue shows held by none is refused here and not first at
    close_prepare.py."""
    entries = queue_common.queue_entries(queue_text)
    by_task = {e['fields']['task-id']: e for e in entries}
    custody = {task: queue_common.read_custody(entry['items']) for task, entry in by_task.items()}
    close_facts.check_ruled_and_peers(data, by_task, custody, session_id)


def review_front_matter(review):
    """verify_claims.check_validation on the review stamp_review_brief.py named, as Finish runs it on every claimed
    .md, its refusal headed with the review's path, so Finish does not stop on the review's front matter."""
    try:
        verify_claims.check_validation([records.Claim(review, stamp_review_brief.SCRIPT)])
    except Refused as exc:
        raise Refused(f'{stamp_review_brief.shown(review)}: {exc}')


def records_home(data, task):
    """The held task's records home and its queue entry's branch, as records_common reads them: the
    home from the entry's branch and the input's kickoff-home. (None, None) where the queue holds no
    entry for it, which close_facts.py refuses."""
    entries = queue_common.queue_entries(queue_common.queue_text())
    entry = next((e for e in entries if e['fields'].get('task-id') == task), None)
    if entry is None:
        return None, None
    try:
        item = handoff_items.for_task(handoff_items.resolve(data), task)
    except Refused:
        item = None
    branch = entry['fields'].get('branch')
    return records.home_for(task, branch, item.home if item else None), branch


def first_close(data, task):
    """True where the held task's records home holds no lifecycle for it yet, so this close creates its
    first records. False where the queue holds no entry for it, which close_facts.py refuses."""
    home, _branch = records_home(data, task)
    return home is not None and not home.lifecycle(task).is_file()


def stamps_now(session_id):
    """This close's stamps as they stand: none before close_prepare.py."""
    where = paths.stamps_file(session_id)
    return read_stamps(where)[1] if where.is_file() else {}


def derived(session_id, folder, data, clock):
    """The input with the fields close_derive.py reads laid over it, read now and in memory, the
    stamps and facts as they stand (none before close_prepare.py); each field printed with its source,
    or with why it could not be read."""
    stamps = stamps_now(session_id)
    facts = None
    if (folder / common.FACTS_NAME).is_file():
        try:
            facts = yaml.safe_load((folder / common.FACTS_NAME).read_text(encoding='utf-8'))
        except yaml.YAMLError:
            facts = None
    document = close_derive.derive(session_id, data, stamps, facts, clock)
    for line in close_derive.lines_of(document):
        print(line)
    return common.overlay(document, data)


# The user's word to push covers the whole branch as it stands, so before asking, the parent shows how many commits
# each branch is ahead of origin, and lists them.
FETCH_SECONDS = 60


def _git(repo, *args, timeout=None):
    """(exit code, stdout, stderr) of `git -C <repo> <args>`, never prompting; a git that cannot be
    started or runs past `timeout` is a failure here, not an error, since the count refuses nothing."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0')
    try:
        done = subprocess.run(['git', '-C', str(repo)] + list(args), capture_output=True, env=env,
                              timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, '', ' '.join(str(exc).split())
    return (done.returncode, done.stdout.decode('utf-8', 'replace'),
            ' '.join(done.stderr.decode('utf-8', 'replace').split()))


def commits_ahead(repo):
    """Lines for one repository: its branch and how many commits HEAD is ahead of origin/<branch> after
    `git fetch origin <branch>`, then one line per commit, short id and subject, newest first. A fetch
    or count that fails is printed as unknown, never a fault."""
    code, out, err = _git(repo, 'symbolic-ref', '--short', 'HEAD')
    if code != 0:
        return [f'  {repo}: no branch (a detached HEAD); commits ahead of origin unknown']
    branch = out.strip()
    code, _out, err = _git(repo, 'fetch', '--quiet', 'origin', branch, timeout=FETCH_SECONDS)
    if code != 0:
        return [f'  {repo}: branch {branch}; commits ahead of origin/{branch} unknown: git fetch '
                f'origin {branch} failed ({err or f"exit {code}"})']
    span = f'refs/remotes/origin/{branch}..HEAD'
    code, out, err = _git(repo, 'log', '--format=%h %s', span)
    if code != 0:
        return [f'  {repo}: branch {branch}; commits ahead of origin/{branch} unknown: git log '
                f'{span} failed ({err or f"exit {code}"})']
    commits = [line for line in out.splitlines() if line.strip()]
    plural = '' if len(commits) == 1 else 's'
    return ([f'  {repo}: branch {branch}, {len(commits)} commit{plural} ahead of origin/{branch}']
            + [f'    {line}' for line in commits])


def close_repositories(data):
    """This repository, and the held task's records home where it is a project's: the
    repositories the input names that the close will commit to."""
    repos = [paths.REPO_ROOT]
    held = data.get('held-task-ids')
    if isinstance(held, list) and held and isinstance(held[0], str):
        try:
            home, _branch = records_home(data, held[0])
        except (Refused, CannotRun, OSError):
            home = None
        if home is not None and not home.is_agents():
            repos.append(home.repo)
    found = []
    for repo in repos:
        if str(repo) not in [str(r) for r in found]:
            found.append(repo)
    return found


def print_commits_ahead(data):
    """For the parent to quote when asking for the user's word to push."""
    print('commits ahead of origin, before the close (its own commits come on top):')
    for repo in close_repositories(data):
        for line in commits_ahead(repo):
            print(line)


# The close's plan, printed before it starts. Each line is read by the function the owning script uses; where that
# cannot be done without running the script, the line says so. The plan refuses nothing and never changes the exit
# code.
PREPARE = 'close_prepare.py'
# This check's one option, and an older name for it, refused naming this one.
AFTER = '--after-reviewer'
OLD_FLAG = '--after-lanes'
MEMORY = 'memory_write.py'


def reviewer_plan(session_id, data):
    """Whether close_prepare.py runs memory_write.py alone or stamps the brief and dispatches the reviewer: the
    entries file memory_common.entries_file looks for (AGENT_ETHICS_CONFIG, then the workspace config), with
    the config it came from, and the input's m7-discovered, read as close_prepare.py reads it."""
    name, label = paths.reviewer(), paths.reviewer_word()
    if not common.keeps_memory():
        return [f'{label}: not dispatched after the review; the session log keeps the confirmed reflection']
    try:
        kind, where, source = memory_write.source_of(session_id, data)
    except CannotRun as exc:
        return [f'{label}: decided at run time by {PREPARE} ({MEMORY}: {exc})']
    m7 = data.get('m7-discovered') is True
    if kind == 'input':
        if m7:
            return [f'{label}: dispatched; {MEMORY} writes the memory delta from {source}, and m7-discovered '
                    f'is true, so {name} does the hollow-pass correction alone']
        return [f'{label}: {MEMORY} alone, from {source}; m7-discovered is not true, so {name} is not '
                'dispatched']
    if not where.is_file():
        return [f'{label}: dispatched; no agent-ethics entries file at {where} (from {source}), so {PREPARE} '
                f'stamps the {name} brief']
    if m7:
        return [f'{label}: dispatched; {MEMORY} writes the memory delta from {where} (from {source}), and '
                f'm7-discovered is true, so {name} does the hollow-pass correction alone']
    return [f'{label}: {MEMORY} alone, from the entries file at {where} (from {source}); m7-discovered is '
            f'not true, so {name} is not dispatched']


def custody_plan(data, queue_text, session_id, started_at):
    """Holder or peer for each task in held-task-ids and peer-task-ids, as the queue's custody gives
    it (queue_common.read_custody and closed_this_close, as check_held_custody reads it); `no task`
    where held-task-ids is empty."""
    by_task = {e['fields'].get('task-id'): e for e in queue_common.queue_entries(queue_text)}
    lines = []
    for key in ('held-task-ids', 'peer-task-ids'):
        tasks = data.get(key) or []
        if not isinstance(tasks, list):
            lines.append(f'custody: {key}: decided at run time by {FACTS} (not a list)')
            continue
        if key == 'held-task-ids' and not tasks:
            lines.append('custody: no task (held-task-ids is empty)')
        for task in tasks:
            entry = by_task.get(task)
            if entry is None:
                lines.append(f'custody: {task} ({key}): no queue entry')
                continue
            read = queue_common.read_custody(entry['items'])
            holder = read['state']['holder']
            if holder == session_id or queue_common.closed_this_close(read, session_id, started_at):
                lines.append(f'custody: {task} ({key}): holder; the queue shows this session '
                             'holding it')
            else:
                lines.append(f'custody: {task} ({key}): peer; the queue shows '
                             f'{holder or "no session"} holding it')
    return lines


def handoff_plan(data):
    """For each handoff-to item handoff_items.resolve gives: its task and role, whether a kickoff is
    written (kickoff_stamp.py writes one where kickoff is true) and whether a postbox entry is
    (postbox_entry.py writes none for triage or the user, handoff_items.without_inbox); the role as
    postbox_entry.postbox_figure reads `self`."""
    try:
        items = handoff_items.resolve(data)
    except Refused:
        return [f'handoffs: decided at run time by {KICKOFF} and {POSTBOX} (the handoff-to list '
                'does not read)']
    lines = []
    for item in items:
        figure = item.figure
        if handoff_items.has_inbox(figure):
            try:
                figure = postbox_entry.postbox_figure(item.figure, item.view(data))[1]
            except Refused:
                pass
        kickoff = 'kickoff written' if item.kickoff is True else 'no kickoff (kickoff: false)'
        nobody = handoff_items.without_inbox(item.figure)
        postbox = (f'no postbox entry ({nobody})' if nobody
                   else f'postbox entry written ({figure}\'s postbox/open.md)' if handoff_items.has_inbox(item.figure)
                   else 'no postbox entry (no role has a folder)')
        lines.append(f'handoff {item.index + 1}: {item.task or "no task"} to {figure}: {kickoff}; '
                     f'{postbox}')
    return lines


def records_plan(data):
    """Whether this close creates the primary held task's first records (no lifecycle in its records
    home, as first_close and task_records_create.py read it) and the records home."""
    held = data.get('held-task-ids')
    if not isinstance(held, list) or not held or not isinstance(held[0], str):
        return ['records: no task, so no task records']
    if not common.keeps_records():
        return [f"records: {paths.text('SESSION_LOG')} is the record of {held[0]}"]
    task = held[0]
    try:
        home, _branch = records_home(data, task)
    except Refused as exc:
        return [f'records: decided at run time by {RECORDS} ({exc})']
    if home is None:
        return [f'records: decided at run time by {RECORDS} (the queue holds no entry for {task})']
    where = home.lifecycle_rel(task)
    state = (f'its records exist (lifecycle at {where})' if home.lifecycle(task).is_file()
             else f'this close creates its first records (no lifecycle at {where})')
    return [f'records: {task}: {state}; records home {home.key} ({home.store_rel})']


def print_plan(session_id, data):
    """The plan block, one line per decision, before the close starts. A decision that cannot be
    read is printed as decided at run time, never as a fault: the plan refuses nothing."""
    started = stamps_now(session_id).get('close-started')
    started = None if started is None else str(started)

    def custody():
        return custody_plan(data, queue_common.queue_text(), session_id, started)

    print('plan:')
    for name, owner, decide in (
            (paths.reviewer_word(), PREPARE, lambda: reviewer_plan(session_id, data)),
            ('custody', FACTS, custody),
            ('handoffs', f'{KICKOFF} and {POSTBOX}', lambda: handoff_plan(data)),
            ('records', RECORDS, lambda: records_plan(data))):
        try:
            lines = decide()
        except Exception as exc:  # the plan refuses nothing and never changes the exit code
            lines = [f'{name}: decided at run time by {owner} ({type(exc).__name__}: '
                     f'{" ".join(str(exc).split())})']
        for line in lines:
            print(f'  {line}')


# What the checks below need a tool for, as close_common.NEEDS names it.
CHECKED = ('record fields', 'memory_write.py', 'postbox_entry.py', 'kind of work', 'validation')


def problems(after_reviewer, clock=None):
    session_id = read_session_id()
    folder = paths.close_folder(session_id)
    found = Problems()
    try:
        data = close_facts.parse_input(folder)
    except Refused as exc:
        return [(FACTS, str(exc))]
    data = derived(session_id, folder, data, clock)
    print_commits_ahead(data)
    print_plan(session_id, data)
    common.say_skipped(CHECKED)
    # Words of an earlier day pass, and the push will be held.
    earlier = None if clock is None else close_facts.earlier_word(data.get('push-authorised'), clock)
    if earlier is not None:
        print(f'push: will be held; {earlier}')
    where = folder / close_facts.INPUT_NAME
    for check in close_facts.INPUT_CHECKS:
        if not found.run(FACTS, check, data, where) and check is close_facts.check_held:
            return found.found
    held = data['held-task-ids']
    # The held tasks against the queue's custody, as derive checks them, with
    # the close-started stamp where there is one, so a rerun after a partial close_finish.py accepts
    # this close's own custody postscript as derive does; before close_prepare.py there is none.
    started = stamps_now(session_id).get('close-started')
    queue_text = queue_common.queue_text()
    found.run(FACTS, close_facts.check_held_custody, data, queue_text, session_id,
              None if started is None else str(started))
    found.run(FACTS, close_facts.check_invoking_figure, data, queue_text, session_id)
    # The ruled and peer tasks against the queue, as derive checks them. It reads both fields as lists, so it waits
    # where either's own check refuses; that refusal is listed above.
    if passes(close_facts.check_ruled, data, where) and passes(close_facts.check_peers, data, where):
        found.run(FACTS, ruled_and_peers, data, queue_text, session_id)
    if held:
        found.run(FACTS, close_facts.check_succession, data)
        # A project records home on another branch than the queue entry names is refused by close_finish.py's first
        # script; refused here too, at every close.
        home, branch = records_home(data, held[0])
        if home is not None and not home.is_agents():
            found.run(RECORDS, records.check_home_branch, home, held[0], branch)
        if common.keeps_records() and first_close(data, held[0]):
            module = records.tool()
            for check in task_records_create.INPUT_CHECKS:
                found.run(RECORDS, check, module, data)
            figure = str(data.get('invoking-figure') or '').strip()
            found.run(RECORDS, task_records_create.figure_payload, module, records.tool_root(), data,
                      figure)
    # Each further check of a script close_prepare.py or close_finish.py runs that refuses on the input alone.
    if common.keeps_memory():
        found.run(BRIEFS, stamp_memory_brief.directions_of, data)
    found.run(BRIEFS, stamp_memory_brief.invoking_of, data)
    found.run(QUEUE, queue_upsert.check_status, data)
    found.run(QUEUE, queue_upsert.read_notes, data)
    # A list for several pieces of work is close_facts.py's check_handoff_items' to report; a single
    # item is read here. The kickoff and postbox checks read the items, so wait where they do not read.
    if handoff_items.is_multi(data):
        items_read = passes(handoff_items.resolve, data)
    else:
        items_read = found.run(ITEMS, handoff_items.resolve, data)
    if items_read:
        found.run(KICKOFF, kickoff_stamp.check_input, data)
        found.run(POSTBOX, postbox_entry.check_input, data)
        found.run(SCRIPT, check_next_line, data)
    found.run(SENSITIVE, envelope_sensitive.input_value, data)
    # Once the review is on file, its front matter as Finish's verify_claims.py validates it.
    review = stamp_review_brief.review_named(session_id)
    if review is not None and review.is_file() and common.runs('validation'):
        found.run(CLAIMS, review_front_matter, review)
    if after_reviewer:
        manifests_read = found.run(MANIFESTS, records.manifests, data, session_id)
        item = data.get(records.MANIFEST_FIELD)
        text = item.get('manifest') if isinstance(item, dict) else None
        if isinstance(text, str):
            found.run(MANIFESTS, records.check_files_written, paths.reviewer_word(), text)
        if manifests_read:
            found.run(CLAIMS, verify_claims.hollow_pass_named, data)
        found.run(COMMIT, common.message_of, data)
    return found.found


def run(args):
    clock = common.clock_now(args)
    found = problems(args.after_reviewer, clock)
    stage = f'{"after" if args.after_reviewer else "before"} the {paths.reviewer()} dispatch'
    if not found:
        print(f'input check ({stage}): complete; no close script would refuse it')
        return 0
    # The plan is buffered when piped and the refusals are not, so a piped read would put the
    # refusals above the plan and a shortened read lose them. Flushed, they come last, where a tail sees them.
    sys.stdout.flush()
    print(f'input check ({stage}): {len(found)} problem{"" if len(found) == 1 else "s"}',
          file=sys.stderr)
    for owner, message in found:
        print(f'{owner}: {message}', file=sys.stderr)
    return EXIT_REFUSED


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
    parser.add_argument(AFTER, action='store_true',
                        help='also check the reviewer\'s manifest, once it is in the input')
    given = sys.argv[1:] if argv is None else argv
    for old in {OLD_FLAG, f'--after-{paths.reviewer_word()}'} - {AFTER}:
        if old in given:
            print(f'{SCRIPT}: refused: {old} is renamed {AFTER}; run '
                  f'python3 {SCRIPT} {AFTER}', file=sys.stderr)
            return EXIT_REFUSED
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
