#!/usr/bin/env python3
"""Read from the system the close-input fields a script can read, and write each with its source,
or why it could not be read, to `close-derived.yaml`.

A field the parent types can be wrong or missing, and then a later script stops on it; so whatever a script can
read, this one reads.

    python3 close_derive.py [--clock <ISO 8601>]

    exit 0    close-derived.yaml written, each field printed with its source, or with why it could
              not be read
    exit 1    refused, nothing written: close-input.yaml not a mapping; --clock without
              CLOSE_TOOLS_TEST=1; or an argument refused
    exit 2    cannot run: no git repository, no close-input.yaml, or any unexpected error, as one
              line with no traceback
    exit 3    a declared absence: no session id

What it reads: the queue; git, in every working tree the close looks in (`paths.working_trees`); the pipeline
register through the records tool; `close-stamps.yaml` and `close-facts.yaml` where this close has
written them; and `close-input.yaml`, for the fields it does not read and to know which the parent
gave. A field the input gives is the parent's override and is used as given; the file records it.
Nothing is guessed: where the system does not answer, the field is written under `unread` with the
reason, and the input must give it.

| Field | Read from |
|---|---|
| `held-task-ids` | the queue: each entry whose latest custody postscript shows this session holding it, or this session's own completion or re-hand stamped at or after `close-started` (a re-run); where `close-facts.yaml` of this close exists, its `held`, which close_facts.py checked against the queue. More than one held task: unread, since which is primary is judgement |
| `kickoff-home`, per `handoff-to` item | the item's task's queue entry `branch:`: a branch on this repository alone gives this repository's name; one project repository gives the working tree checked out on that branch, as a path from the workspace root. Several project repositories, or none or several such trees: unread |
| `stage-output`, `artifact`, `phase-artifacts` | the primary held task's commits on its own branch from this session's latest `picked up by` or `opened and held by` postscript to `close-started` (or now, before the close starts), less every commit another branch holds, local or remote (the branch's own remote copies aside), since a branch cut after the pickup carries other sessions' work. Unread where the branch is not the task's own (another queue entry names it for that repository), where it names several project repositories, or where it holds no such commit. `phase-artifacts` maps the envelope phase the register gives the invoking role, or the input's `envelope-phase`, to the artefact |
| `invoking-figure` | the queue: the role named in this session's latest `picked up by` or `opened and held by` postscript on the primary held task. No queued task, or no such postscript: unread |
| `task-line` | the kickoff this session picked up, named by the primary held task's queue `kickoff:` field (where `close-facts.yaml` of this close exists, the kickoff its held task recorded): the task line it carries. No kickoff, or none carried: unread |
| `commit-message` | a template filled from the held tasks, the handoff-to items and the reviewer dispatch's claimed paths, its attribution the `Co-Authored-By` lines of the commits above. Unread where no such commit carries an attribution, said from the first run so that the parent gives it in the input; otherwise unread before `reviewer-manifest` is in the input |

`close_common.checked_branch(value, given)` gives the queue's `branch:` from the same checkout facts, for
queue_upsert.py and kickoff_stamp.py: each `<branch> on <repo>` the entry names, with the one worktree
on it where that is not the main clone, and no other words; then each part the handoff-to item's `branch` names for a
repository the entry does not, so a task working in more than one repository keeps them all.

Reported, never written as values: `stage` and `envelope-phase`, which records_common.py reads from
the register, the input needed only where the register gives the role none; and
`totals`, whose counts task_totals.py reduces from the envelope, leaving `outcome`, `shipping-status` and
`outcome-notes`, which are judgement. `injection-context` is neither read nor reported: no harness records it, and
the records say so.

The next step, said once. The parent writes `kickoff-goal` and `kickoff-task-line`, at the top of
the input or on each `handoff-to` item where the close hands on more than one piece of work, and `fills` records,
with its source, each place they fill where the input gives none: `kickoff-parts.description` (the goal's first
sentence), `kickoff-parts.task-title` (the task line), `kickoff-parts.ground-truth` (`read-order`),
`postbox-heading.brief` (the task line), `postbox-body` (the goal), `queue-notes` for each held task (its task
line), and each `close-out` item's `outcome` for a held task (its task line). A `kickoff-parts` or
`postbox-heading` mapping is filled only where the input gives it, since its other keys are judgement.

`close_common.merged(folder, data)` lays the file over the input for every reader: a field the input gives wins;
a field the file read fills the gap; a `handoff-to` item lacking `kickoff-home` takes the one read for
it; each fill is laid where its place is still empty. The file records the input's sha256, and
`merged` refuses a file read from another version of the input, so a corrected input is never read
through stale values.

Each run records its run time through `run_record.py`, `wrote` empty: the file is scratch.
Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'close_derive.py'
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
    import hashlib
    import os
    import re
    import subprocess
    import time
    from datetime import datetime, timezone

    import yaml

    import close_common as common
    import paths
    import run_record
    from close_stamp import Absent, CannotRun, Refused, read_session_id, read_stamps
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

WROTE = []
DESCRIPTION = 'Read from the system the close-input fields a script can read.'


# ------------------------------------------------------------------ the queue


def kickoff_home(task, entry):
    """`kickoff-home` for the item handing `task` on (module docstring)."""
    repo, branch = common.project_branch(task, entry)
    own = paths.repository_name()
    if repo == own:
        return common.read(own, f'the queue entry of {task}: its branch names {own} alone ({branch} on {own})')
    trees = [t for t in common.trees_of(repo) if common.branch_of(t) == branch]
    if len(trees) != 1:
        shown = ', '.join(t.as_posix() for t in trees) or 'none'
        raise common.Unread(f'{len(trees)} working trees of {repo} under the workspace root are on {branch} '
                            f'({shown}); kickoff-home names the one checkout on the task\'s own branch')
    rel = trees[0].resolve().relative_to(paths.workspace_root().resolve()).as_posix()
    return common.read(rel, f'the queue entry of {task} ({branch} on {repo}) and git: the working tree on '
                            f'{branch} is {rel}')


# ------------------------------------------------------------------ the role and the task line

TASK_LINE = re.compile(r'^Task in one line:[ \t]*(?P<line>\S.*?)\s*$', re.M)


def kickoff_file(pointer):
    """The file a queue `kickoff:` field names: a pointer form queue_upsert.py reads, else a path from
    the repository's root as close_facts.py reads the queue's paths."""
    import handoff_items
    return handoff_items.pointer_file(pointer) or common.repo_path(pointer)


def task_line(task, entry, facts, started):
    """`task-line`: the task line the kickoff this session picked up carries, the kickoff
    the primary held task's queue `kickoff:` field names. Where close-facts.yaml of this close exists,
    the kickoff its held task recorded, read before queue_upsert.py names the next one."""
    import queue_common
    pointer = None
    if (isinstance(facts, dict) and started and str(facts.get('close-started-at')) == started
            and isinstance(facts.get('held'), list)):
        for held in facts['held']:
            if isinstance(held, dict) and held.get('task-id') == task:
                pointer = queue_common.unquote(held.get('kickoff'))
    elif entry is not None:
        pointer = queue_common.unquote(entry['fields'].get('kickoff'))
    if not pointer:
        raise common.Unread(f'the queue entry of {task} names no kickoff')
    where = kickoff_file(pointer)
    if where is None or not where.is_file():
        raise common.Unread(f'the kickoff {pointer} the queue entry of {task} names is not a file')
    match = TASK_LINE.search(where.read_text(encoding='utf-8'))
    if not match:
        raise common.Unread(f'the kickoff {pointer} carries no `Task in one line:`')
    return common.read(match.group('line'), f'the kickoff {pointer}, its `Task in one line:`')


# ------------------------------------------------------------------ the next step, said once

def first_sentence(text):
    text = ' '.join(str(text).split())
    found = re.match(r'(.+?[.!?])(\s|$)', text)
    return found.group(1) if found else text


def fills(data, held):
    """Each place the next step fills where the input gives none, as
    {'item', 'path', 'value', 'source'}: `item` None for the input's top level, else the handoff-to
    item's index; `path` the keys to the place. A single-item close fills its top level, and any item
    carrying its own kickoff-goal or kickoff-task-line; a several-target close fills each item."""
    import handoff_items
    out = []
    items = data.get('handoff-to') if isinstance(data.get('handoff-to'), list) else []
    multi = handoff_items.is_multi(data)
    scopes = [] if multi else [(None, data)]
    for index, raw in enumerate(items):
        if isinstance(raw, dict) and (multi or any(k in raw for k in ('kickoff-goal', 'kickoff-task-line'))):
            scopes.append((index, raw))
    where = {}
    for at, scope in scopes:
        goal, line, order = scope.get('kickoff-goal'), scope.get('kickoff-task-line'), scope.get('read-order')
        named = 'the input' if at is None else f'handoff-to item {at + 1}'
        parts = scope.get('kickoff-parts')
        if isinstance(parts, dict):
            if isinstance(goal, str) and goal.strip() and not common.given(parts.get('description')):
                out.append({'item': at, 'path': ['kickoff-parts', 'description'],
                            'value': first_sentence(goal), 'source': f"{named}'s kickoff-goal, its first sentence"})
            if isinstance(line, str) and line.strip() and not common.given(parts.get('task-title')):
                out.append({'item': at, 'path': ['kickoff-parts', 'task-title'], 'value': line.strip(),
                            'source': f"{named}'s kickoff-task-line"})
            if isinstance(order, list) and order and not common.given(parts.get('ground-truth')):
                out.append({'item': at, 'path': ['kickoff-parts', 'ground-truth'], 'value': list(order),
                            'source': f"{named}'s read-order"})
        heading = scope.get('postbox-heading')
        if (isinstance(heading, dict) and isinstance(line, str) and line.strip()
                and not common.given(heading.get('brief'))):
            out.append({'item': at, 'path': ['postbox-heading', 'brief'], 'value': line.strip(),
                        'source': f"{named}'s kickoff-task-line"})
        if isinstance(goal, str) and goal.strip() and not common.given(scope.get('postbox-body')):
            out.append({'item': at, 'path': ['postbox-body'], 'value': goal,
                        'source': f"{named}'s kickoff-goal"})
        if isinstance(line, str) and line.strip():
            tasks = [str(scope.get('task-id'))] if at is not None and multi else list(held)
            for task in tasks:
                where.setdefault(task, (line.strip(), f"{named}'s kickoff-task-line"))
    notes = data.get('queue-notes')
    if notes is None or isinstance(notes, dict):
        for task in held:
            if task in where and not common.given((notes or {}).get(task)):
                value, source = where[task]
                out.append({'item': None, 'path': ['queue-notes', task], 'value': value, 'source': source})
    close_out = data.get('close-out')
    for item in close_out if isinstance(close_out, list) else []:
        task = item.get('task-id') if isinstance(item, dict) else None
        if task in held and task in where and not common.given(item.get('outcome')):
            value, source = where[task]
            out.append({'item': None, 'path': ['close-out', task, 'outcome'], 'value': value, 'source': source})
    return out


# ------------------------------------------------------------------ the session's commits


def commit_fields(found, where, phase):
    """`artifact`, `stage-output` and `phase-artifacts` from the commits (module docstring)."""
    repo, branch, since = where
    newest = found[0][0][:8]
    artefact = f'{repo} {branch} {newest}'
    count = len(found)
    titles = '; '.join(subject for _sha, _when, subject, _names in found)
    output = (f'{count} commit{"" if count == 1 else "s"} on {branch} on {repo} since this session '
              f'took the task ({since}), newest {newest}: {titles}')
    source = (f'git log of {branch} on {repo} from {since} to the close\'s start: '
              + ', '.join(sha[:8] for sha, _when, _subject, _names in found))
    out = {'artifact': common.read(artefact, source), 'stage-output': common.read(' '.join(output.split()), source)}
    if phase:
        out['phase-artifacts'] = common.read({phase: artefact}, f'{source}; the phase block {phase}')
    return out


def envelope_phase(data):
    import records_common
    figure = str(data.get('invoking-figure') or '').strip().lower()
    row = records_common.register(figure, data)
    return row.get('envelope_phase'), row


def attribution(found):
    lines = []
    for _sha, _when, _subject, names in found:
        for name in names:
            line = f'{common.COAUTHOR}: {name}'
            if line not in lines:
                lines.append(line)
    return lines


# ------------------------------------------------------------------ the commit message

def outcome_of(item, data, held):
    if item.task is None:
        return 'no task held, to triage'
    if data.get('close-status') == 'completed' and item.task in held:
        return f'{item.task} completed, awaiting survey'
    if item.task not in held:
        return f'{item.task} opened as the follow-on, handed to {item.who}'
    return f'{item.task} handed to {item.who}'


def claimed_paths(data, session_id):
    import records_common
    out = []
    for _dispatch, _ids, text in records_common.manifests(data, session_id):
        out += [p for p in records_common.manifest_paths(text) if p not in out]
    return out


def commit_message(data, session_id, held, lines):
    import handoff_items
    # The reason a parent can act on comes first: with no attribution the template is never read, so the first run says
    # to give the message, not to wait.
    if not lines:
        raise common.Unread(f"{lines.reason or 'no attribution read'}; give commit-message in the input")
    renamed = common.renamed_keys()
    if (common.keeps_memory() and data.get('reviewer-manifest') is None
            and not any(renamed.get(key) == 'reviewer-manifest' for key in data)):
        raise common.Unread(f'the {paths.reviewer()} manifest is not yet in the input; read when close_finish.py runs')
    try:
        items = handoff_items.resolve(data)
        written = claimed_paths(data, session_id)
    except Refused as exc:
        raise common.Unread(f'the input does not read for the template: {exc}')
    outcomes = [outcome_of(i, data, held) for i in items]
    title = f'Close session {session_id[:8]}: ' + '; '.join(outcomes)
    invoking = str(data.get('invoking-figure') or '').strip()
    wrote = [*(["the task's records"] if common.keeps_records() else []), 'the queue', 'the kickoffs',
             *(['the postbox entries'] if common.runs('postbox_entry.py') else [])]
    dispatch = (f'; the {paths.reviewer()} dispatch wrote ' + (', '.join(written) if written else 'no file')
                if common.keeps_memory() else '')
    body = (f'The close of session {session_id}, {invoking}: ' + '; '.join(outcomes) + '. The close '
            f"scripts wrote {', '.join(wrote)} and the session log{dispatch}.")
    return common.read({'title': title, 'body': body + '\n\n' + '\n'.join(lines)},
                       'the template in close_derive.py, from the held tasks, the handoff-to items, the '
                       f"{paths.reviewer()} dispatch's claimed paths and the attribution of this session's commits")


class Attribution(list):
    """The attribution lines, or none with the reason."""

    reason = None


# ------------------------------------------------------------------ the whole derivation


def derive(session_id, data, stamps, facts, clock):
    """The document close-derived.yaml holds, built from `data` as the parent wrote it. Each reader
    that cannot answer is recorded under `unread` with its reason; this function raises nothing on
    the system's account."""
    import handoff_items
    started = str(stamps.get('close-started')) if stamps.get('close-started') else None
    got, unread, reported = {}, {}, {}
    entries = common.queue_entries()
    given = sorted(k for k in ('held-task-ids', 'invoking-figure', 'task-line', 'stage-output', 'artifact',
                               'phase-artifacts', 'commit-message') if data.get(k) is not None)

    def attempt(field, call):
        try:
            got[field] = call()
        except common.Unread as exc:
            unread[field] = str(exc)

    attempt('held-task-ids', lambda: common.held_tasks(session_id, started, facts, entries))
    view = dict(data)
    if view.get('held-task-ids') is None and 'held-task-ids' in got:
        view['held-task-ids'] = got['held-task-ids']['value']
    held = [t for t in view.get('held-task-ids') or [] if isinstance(t, str)]
    by_task = {e['fields']['task-id']: e for e in entries}

    # The role and the task line the primary held task's records give.
    for field, reader in (('invoking-figure',
                           lambda: common.invoking_figure(held[0], by_task.get(held[0]), session_id)),
                          ('task-line', lambda: task_line(held[0], by_task.get(held[0]), facts, started))):
        if not held:
            unread[field] = 'the close holds no task, so no queue entry names it'
            continue
        attempt(field, reader)
        if view.get(field) is None and field in got:
            view[field] = got[field]['value']

    homes = []
    try:
        items = handoff_items.resolve(view)
    except Refused as exc:
        items = []
        unread['kickoff-home'] = f'handoff-to does not read: {exc}'
    for item in items:
        record = {'index': item.index, 'task': item.task, 'figure': item.figure}
        if item.home is not None:
            record['given'] = item.home
        elif item.task is None:
            record['unread'] = 'the item hands on no task'
        else:
            try:
                record.update(kickoff_home(item.task, by_task.get(item.task)))
            except common.Unread as exc:
                record['unread'] = str(exc)
        homes.append(record)

    lines = Attribution()
    if held:
        phase = None
        try:
            phase, row = envelope_phase(view) if common.keeps_records() else (None, None)
            reported['stage'] = 'no task records are kept, so no stage' if row is None else (f'the register gives {view.get("invoking-figure")} stage '
                                 f'{row.get("stage")} and phase block {phase}; records_common.py reads '
                                 'them, and the input gives neither' if row.get('named') else
                                 f'the register gives {view.get("invoking-figure")} no row, so the '
                                 'input names stage and envelope-phase')
        except (Refused, CannotRun) as exc:
            reported['stage'] = f'the register could not be read: {exc}'
        try:
            found, where = common.session_commits(held[0], session_id, started, entries)
        except common.Unread as exc:
            for field in ('stage-output', 'artifact', 'phase-artifacts'):
                unread[field] = str(exc)
            lines.reason = (f"no commit of this session carries an attribution to copy: {exc}; the "
                            "harness's attribution is in no record a script reads")
        else:
            got.update(commit_fields(found, where, phase))
            if not phase:
                unread['phase-artifacts'] = ('neither the register nor the input gives the invoking '
                                             'role an envelope phase')
            lines.extend(attribution(found))
            if not lines:
                lines.reason = ("no commit of this session carries a Co-Authored-By line, and the "
                                "harness's attribution is in no record a script reads")
    else:
        for field in ('stage-output', 'artifact', 'phase-artifacts'):
            unread[field] = 'the close holds no task, so no task branch holds its work'
        lines.reason = 'the close holds no task, so no task branch holds its commits'
    attempt('commit-message', lambda: commit_message(view, session_id, held, lines))
    if common.keeps_records():
        reported['totals'] = ('task_totals.py reduces the counts from the envelope; outcome, '
                              'shipping-status and outcome-notes are judgement, so the input gives them '
                              'where the close completes its task')
    return {'written-by': SCRIPT, 'derived-at': clock, 'session-id': session_id,
            'input-given': given, 'read': got, 'unread': unread, 'kickoff-homes': homes,
            'filled': fills(data, held), 'reported': reported}


def lines_of(document):
    """The printed account: each field read with its source, given, or unread with the reason."""
    out = []
    given = document.get('input-given') or []
    for field in given:
        out.append(f'given: {field}: the input gives it, and it is used as given')
    for field, entry in (document.get('read') or {}).items():
        if field not in given:
            out.append(f'read: {field}: {entry["value"]!r} (from {entry["source"]})')
    for home in document.get('kickoff-homes') or []:
        name = f'kickoff-home of handoff-to item {home["index"] + 1}'
        if 'given' in home:
            out.append(f'given: {name}: {home["given"]}')
        elif 'value' in home:
            out.append(f'read: {name}: {home["value"]} (from {home["source"]})')
        else:
            out.append(f'unread: {name}: {home["unread"]}')
    for field, reason in (document.get('unread') or {}).items():
        if field not in given:
            out.append(f'unread: {field}: {reason}')
    for fill in document.get('filled') or []:
        place = '.'.join(str(k) for k in fill['path'])
        if fill.get('item') is not None:
            place = f'{place} of handoff-to item {fill["item"] + 1}'
        out.append(f'filled: {place}: {fill["value"]!r} (from {fill["source"]})')
    for field, text in (document.get('reported') or {}).items():
        out.append(f'reported: {field}: {text}')
    return out


def run(args):
    clock = common.clock_now(args)
    session_id = read_session_id()
    folder = paths.close_folder(session_id)
    data = common.read_yaml(folder / common.INPUT_NAME, 'the parent writes it before the close '
                            'scripts run')
    stamps_path = paths.stamps_file(session_id)
    stamps = read_stamps(stamps_path)[1] if stamps_path.is_file() else {}
    facts_path = folder / common.FACTS_NAME
    facts = None
    if facts_path.is_file():
        try:
            facts = yaml.safe_load(facts_path.read_text(encoding='utf-8'))
        except yaml.YAMLError:
            facts = None
    document = derive(session_id, data, stamps, facts, clock)
    document['input-sha256'] = common.input_digest(folder)
    text = yaml.safe_dump(document, sort_keys=False, allow_unicode=True, width=100)
    where = folder / common.DERIVED_NAME
    partial = folder / (common.DERIVED_NAME + '.partial')
    with open(partial, 'w', encoding='utf-8', newline='') as out:
        out.write(text)
    if yaml.safe_load(partial.read_text(encoding='utf-8')) != document:
        partial.unlink()
        raise Refused(f'{where} would not parse back to the fields read; nothing written')
    os.replace(partial, where)
    for line in lines_of(document):
        print(line)
    print(f'derived: {where}')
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
