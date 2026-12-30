#!/usr/bin/env python3
"""Write the kickoff for each `handoff-to` item with `kickoff: true`, if there is one.

    python3 kickoff_stamp.py [--clock <ISO 8601>]

    exit 0    the kickoff written, its path printed; or no item asks for one; or the file already
              holds what this run would write but its timestamp (a re-entry, skipped)
    exit 1    refused, nothing left on disk: a handoff-to list handoff_items.py refuses; `triage`
              with `kickoff: true`; a kickoff part missing, empty or of the wrong shape; a tag
              list holding `kickoff` or the role; a stopping line, goal restatement or
              uncertainty line failing the lint; `okf_validate.py` refusing the file; a project
              kickoff-home that is not a repository's top; another kickoff already at the path that
              git does not hold as it stands (one it holds is replaced);
              or --clock without CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-facts.yaml or close-input.yaml, or any
              unexpected error, as one line with no traceback
    exit 3    a declared absence: no session id

What it reads: `close-facts.yaml` (`session-date`, `held`, `succession`), `close-input.yaml`
(`invoking-figure`, `handoff-to`, `held-task-ids`, `follow-on-task-id`, `read-order`, `task-line`,
`flagged-uncertainties`, `kickoff-parts`, `kickoff-goal`, the kickoff's goal, and the optional
`kickoff-task-line`, which the kickoff takes in place of `task-line` where given) and the clock. The path is
`handoff_items.kickoff_path()`'s, so the queue's pointer and the file agree. The kickoff's task is
the follow-on where it differs from the primary held task, otherwise the primary. Its uncertainty
lines are `close_common.numbered_uncertainties`, the one numbering the envelope and the session log
take; in a succession they keep the primary task's ids. The
uncertainty lint takes `- <t>-U<n> — <claim>` for any `<t>` among the close's held tasks and
follow-on. Every part is written as the input holds it; lists stay one item
per line.

Several items: one kickoff per item with `kickoff: true`, each for its own
task from its own parts (handoff_items.Item.view), all composed and linted before any is written.

Each run records its run time through `run_record.py`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'kickoff_stamp.py'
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
    import subprocess

    import yaml

    import close_common as common
    import handoff_items
    import paths
    import run_record
    from close_stamp import Absent, CannotRun, Faults, Refused, child_env, child_text
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote, in the order written, for its run-time row.
WROTE = []

DESCRIPTION = 'Write the kickoff for each handoff-to item with kickoff: true.'

BANNED = ('do not', "don't", 'watch out', 'be careful', 'would be a mistake')
REQUIRED_TEXT = ('description', 'track', 'task-title')
REQUIRED_LISTS = ('tags', 'stopping-conditions', 'output-shape', 'tools-required', 'tools-excluded')


def receiving():
    """The line that closes the ground truth: a role is a figure where the settings name a folder of roles, and an agent
    elsewhere."""
    who = 'figure' if paths.named('ROLES_DIR') else 'agent'
    return (f'The receiving {who} states its understanding of each item in one sentence before beginning substantive '
            'work.')


def carries_ground_truth(figure):
    """Whether this role's kickoffs carry the ground-truth block: every role's, where the settings name none."""
    roles = paths.setting('ground-truth-roles')
    return roles is None or figure.lower() in roles


def capital(figure):
    return figure[:1].upper() + figure[1:]


def the_item(data):
    """The input's one handoff-to item, as a mapping; a close naming more is read item by item
    (handoff_items.py), and this reader refuses it."""
    items = handoff_items.resolve(data)
    if len(items) != 1:
        raise Refused(f'handoff-to holds {len(items)} items, and this reader takes one')
    return items[0].raw


def kickoff_task(data):
    """The follow-on where it differs from the primary held task, otherwise the primary."""
    held = data.get('held-task-ids') or []
    primary = held[0] if held else None
    follow_on = data.get('follow-on-task-id')
    if follow_on and follow_on != primary:
        return follow_on, True
    if primary is None:
        raise Refused('held-task-ids is empty, so there is no task for a kickoff')
    return primary, False


def parts_of(data):
    parts = data.get('kickoff-parts')
    if not isinstance(parts, dict):
        raise Refused('kickoff-parts is absent or not a mapping, and a kickoff is written')
    faults = Faults()
    for key in REQUIRED_TEXT:
        with faults.field():
            if not isinstance(parts.get(key), str) or not parts[key].strip():
                raise Refused(f'kickoff-parts: {key} is absent or empty, and a kickoff is written')
    for key in REQUIRED_LISTS + ('ground-truth',):
        value = parts.get(key)
        if value is None and key == 'ground-truth':
            continue
        with faults.field():
            if not isinstance(value, list) or not all(isinstance(x, str) and x.strip() for x in value):
                raise Refused(f'kickoff-parts: {key} must be a list of non-empty items')
            if not value and key != 'ground-truth':
                raise Refused(f'kickoff-parts: {key} is empty, and a kickoff is written')
    faults.done()
    return parts


def a_list(data, key):
    value = data.get(key)
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(x, str) and x.strip() for x in value):
        raise Refused(f'{key} must be a list, one item per line')
    return value


def scope_tasks(data):
    """The close's held tasks and its follow-on, the tasks whose ids a kickoff may carry."""
    tasks = list(data.get('held-task-ids') or [])
    follow = data.get('follow-on-task-id')
    if follow and follow not in tasks:
        tasks.append(follow)
    return tasks


def bullets(items):
    return [f'- {item}' for item in items]


def text_parts(data):
    """(read-order, the task line, the goal) a kickoff's body takes from the input, each refused
    naming its field where absent or empty; every fault listed."""
    faults = Faults()
    read_order = None
    with faults.field():
        read_order = a_list(data, 'read-order')
        if not read_order:
            raise Refused('read-order is absent or empty, and a kickoff is written')
    # The follow-on's `kickoff-task-line` where given, otherwise the closing
    # task's `task-line`. The goal is `kickoff-goal` alone.
    task_key = 'kickoff-task-line' if data.get('kickoff-task-line') is not None else 'task-line'
    task_line = data.get(task_key)
    with faults.field():
        if not isinstance(task_line, str) or not task_line.strip():
            raise Refused(f'{task_key} is absent or empty, and a kickoff is written')
    goal_key = 'kickoff-goal'
    goal = data.get(goal_key)
    with faults.field():
        if not isinstance(goal, str) or not goal.strip() or goal.strip() == 'None':
            raise Refused(f'{goal_key} must be non-empty prose: not a boolean, not None')
    faults.done()
    return read_order, task_line, goal


def body_parts(figure, task, branch, data, parts, items):
    """The kickoff's body in order, each part from its source."""
    track = parts['track'].strip()
    branch_line = branch if branch.endswith('.') else branch + '.'
    read_order, task_line, goal = text_parts(data)
    flagged = items
    out = [f'You are {capital(figure)}, the holder session of task `{task}`. Triage: {track}.',
           f'Branch: {branch_line}',
           '\n'.join(['Read in order:', ''] + bullets(read_order)),
           f'Task in one line: {task_line.strip()}',
           f'Goal restatement: {goal.strip()}']
    if carries_ground_truth(figure):
        facts = parts.get('ground-truth') or []
        out.append('\n'.join(['## Technical Ground Truth', '']
                             + (bullets(facts) if facts else ['- None']) + ['', receiving()]))
    lines = common.uncertainty_lines(flagged)
    out.append('\n'.join(['## Flagged Uncertainties', ''] + (lines if lines else ['None'])))
    out.append('\n'.join(['Stopping conditions:', ''] + bullets(parts['stopping-conditions'])))
    out.append('\n'.join(['Output shape:', ''] + bullets(parts['output-shape'])))
    out.append('\n'.join(['Tools and skills required:', ''] + bullets(parts['tools-required'])))
    out.append('\n'.join(['Tools and skills excluded:', ''] + bullets(parts['tools-excluded'])))
    return out, flagged, lines, goal


def lint_stopping(parts):
    """The stopping lines' lint: each reads "Stop and ask
    the user when …." and holds no banned phrase. Each line is checked, every fault listed."""
    faults = Faults()
    asked = f'Stop and ask {paths.user()} when '
    for line in parts['stopping-conditions']:
        with faults.field():
            if not re.match(rf'^{re.escape(asked)}.+\.$', line):
                raise Refused(f'stopping line {line!r} does not read "{asked}…."')
            lowered = line.lower()
            for phrase in BANNED:
                if phrase in lowered:
                    raise Refused(f'stopping line {line!r} holds {phrase!r}, which a stopping line never does')
    faults.done()


def lint(parts, goal, tasks, lines):
    """Pattern-decidable lint only."""
    lint_stopping(parts)
    if not isinstance(goal, str) or not goal.strip() or goal.strip() == 'None':
        raise Refused('the kickoff\'s goal (kickoff-goal) is not prose')
    scope = '|'.join(re.escape(t) for t in tasks)
    pattern = re.compile(r'^- (?:' + scope + r')-U\d+ — .+')
    for line in lines:
        if not pattern.match(line):
            raise Refused(f'uncertainty line {line!r} does not read "- <t>-U<n> — <claim>", <t> one '
                          f'of the close\'s tasks: {", ".join(tasks)}')


def check_tags(parts, figure):
    """kickoff-parts' tags hold neither `kickoff` nor the role, which the script adds itself."""
    for clash in ('kickoff', figure):
        if clash in parts['tags']:
            raise Refused(f'kickoff-parts: tags holds {clash!r}, which the script adds itself')


def frontmatter(task_title, session_date, figure, parts, clock):
    tags = list(parts['tags'])
    check_tags(parts, figure)
    meta = {'type': 'kickoff', 'title': f'{session_date} {task_title.strip()} for {capital(figure)}',
            'description': parts['description'].strip(), 'tags': ['kickoff'] + tags + [figure],
            'timestamp': clock, paths.record_word('front-matter'): {'tier': 'record'}}
    return meta, '---\n' + yaml.safe_dump(meta, sort_keys=False, allow_unicode=True,
                                          width=100) + '---\n'


def without_timestamp(text):
    return re.sub(r"(?m)^timestamp: .*$", 'timestamp:', text, count=1)


def file_for(pointer, home):
    if home is not None and home != paths.repository_name():
        if paths.project_folder(home) is None:
            raise Refused(f'kickoff-home {home} names {paths.workspace_root() / home}, which is not '
                          'the top of a repository under the workspace root')
    where = handoff_items.pointer_file(pointer)
    if where is None:
        raise Refused(f'the kickoff pointer {pointer} names no file a rule reads')
    return where


def validate(where):
    """`okf_validate.py` on the file, its own exit code read."""
    try:
        done = subprocess.run([sys.executable, str(paths.OKF_VALIDATE), str(where)],
                              cwd=str(paths.REPO_ROOT), capture_output=True, env=child_env())
    except OSError as exc:
        raise CannotRun(f'okf_validate.py could not be started: {exc}')
    said = child_text(done.stdout + done.stderr).strip()
    return done.returncode, said


def kickoff_figure(item, data):
    """(the invoking role, the kickoff's role) for `item`, `data` the input as the item sees it;
    refused where the item names triage, the role is not one word, or no task is held."""
    handoff = item.figure
    if handoff == 'triage':
        raise Refused('handoff-to names triage with kickoff: true; triage takes no kickoff')
    invoking = str(data.get('invoking-figure') or '').strip()
    figure = invoking if handoff == 'self' else handoff
    faults = Faults()
    with faults.field():
        if not figure or ' ' in figure:
            raise Refused(f'the kickoff role {figure!r} is not one word')
    with faults.field():
        if item.task is None:
            raise Refused('held-task-ids is empty, so there is no task for a kickoff')
    faults.done()
    return invoking, figure


def check_input(data):
    """Every rule of a kickoff that reads the input alone, for each handoff-to item with kickoff:
    true: its role and task, kickoff-parts, the tags, the read-order, task line and goal, and the
    stopping lines' lint. Every fault of every item is raised together,
    each naming the item in a close handing on more than one piece of work, as run() names it; the
    tags and the stopping lines wait where the role or kickoff-parts do not read. What needs the
    facts or the disk (the pointer, the file, the uncertainty lines' lint) stays with run().
    compose() and lint() call the same functions, and close_input_check.py calls this."""
    faults = Faults()
    for item in handoff_items.resolve(data):
        if item.kickoff is not True:
            continue
        view = item.view(data)
        own = Faults(item.label() if item.multi else None)
        figure = parts = None
        with own.field():
            figure = kickoff_figure(item, view)[1]
        with own.field():
            parts = parts_of(view)
        if figure is not None and parts is not None:
            with own.field():
                check_tags(parts, figure)
        with own.field():
            text_parts(view)
        if parts is not None:
            with own.field():
                lint_stopping(parts)
        faults.found += own.found
    faults.done()


def compose(item, data, facts, clock):
    """The plan of the kickoff for `item`, `data` the input as the item sees it
    (handoff_items.Item.view): its pointer, file, text, frontmatter and the lint's arguments; None
    where that file already holds it (a re-entry)."""
    handoff = item.figure
    invoking, figure = kickoff_figure(item, data)
    task = item.task
    session_date = facts.get('session-date')
    held = facts.get('held') or []
    if not isinstance(session_date, str) or not held:
        raise CannotRun('close-facts.yaml lacks session-date or held; run close_facts.py again')
    # The task's own branch where it is held; a follow-on takes its source's, as the queue's does.
    fact = next((h for h in held if h.get('task-id') == task), held[0])
    branch = fact.get('branch')
    if not isinstance(branch, str) or not branch.strip():
        raise CannotRun(f'close-facts.yaml holds no branch for {fact.get("task-id")}')
    # The branch from this close's checkout facts, as queue_upsert.py writes it,
    # with the repositories the item's `branch` adds.
    branch = common.checked_branch(branch, item.branch) or branch
    home = item.home
    pointer = handoff_items.kickoff_path(handoff, invoking, session_date, task, home)
    where = file_for(pointer, home)
    parts = parts_of(data)
    meta, front = frontmatter(parts['task-title'], session_date, figure, parts, clock)
    out, _flagged, lines, goal = body_parts(figure, task, branch.strip(), data, parts,
                                            common.numbered_uncertainties(facts, data))
    text = front + '\n' + '\n\n'.join(out) + '\n'
    first = replaces = None
    if where.exists():
        held_text = where.read_text(encoding='utf-8')
        if without_timestamp(held_text) == without_timestamp(text):
            print(f'kickoff: {pointer} already holds this kickoff (re-entry); skipped')
            return None
        # A kickoff written before the close is replaced by the close's own
        # only where git holds it as it stands, so nothing is lost; otherwise refused.
        if common.committed_text(where) != held_text:
            raise Refused(f'{where} already exists, holds another kickoff and is not committed in git '
                          'as it stands; commit it so the close may replace it, or take it out')
        first, replaces = where.read_bytes(), common.head_commit(where)
    return {'pointer': pointer, 'where': where, 'text': text, 'meta': meta, 'first': first,
            'replaces': replaces, 'lint': (parts, goal, scope_tasks(data), lines),
            'label': item.label() if item.multi else None}


def run(args):
    clock = common.clock_now(args)
    _session, _folder, facts, data, _stamps = common.read_close()
    items = handoff_items.resolve(data)
    plans = []
    for item in items:
        if item.kickoff is not True:
            named = f' for {item.label()}' if item.multi else ''
            print(f'kickoff: none written{named}: the handoff-to item has kickoff: false')
            continue
        try:
            plan = compose(item, item.view(data), facts, clock)
        except Refused as exc:
            raise Refused(f'{item.label()}: {exc}' if item.multi else str(exc))
        if plan is not None:
            plans.append(plan)
    for plan in plans:
        try:
            lint(*plan['lint'])
        except Refused as exc:
            raise Refused(f'{plan["label"]}: {exc}' if plan['label'] else str(exc))
    written = []
    try:
        for plan in plans:
            where, text, meta = plan['where'], plan['text'], plan['meta']

            def check(_old, new, where=where, text=text, meta=meta):
                if new != text:
                    raise Refused(f'{where} does not read back as written')
                end = new.find('\n---\n', 3)
                if yaml.safe_load(new[4:end + 1]) != meta:
                    raise Refused(f'{where}: the frontmatter does not parse back to what was written')

            common.save_checked(where, plan['first'], text, check)
            written.append(plan)
            code, said = validate(where) if common.runs('validation') else (0, '')
            if code != 0:
                raise Refused(f'okf_validate.py exited {code} on the kickoff {where.name}, which is '
                              f'removed: {said}')
    except Refused:
        # Nothing left on disk: every kickoff this run wrote goes with the one refused, and a
        # kickoff it replaced is put back as it was.
        for plan in written:
            if plan['first'] is not None:
                plan['where'].write_bytes(plan['first'])
            elif plan['where'].exists():
                plan['where'].unlink()
        raise
    for plan in plans:
        WROTE.append(plan['where'])
        print(f'kickoff: {plan["pointer"]}')
        print(f'file: {plan["where"]}')
        if plan['first'] is not None:
            print(f'kickoff: {plan["pointer"]} replaces the earlier version committed at '
                  f'{plan["replaces"]}, which git keeps')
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
