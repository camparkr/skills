#!/usr/bin/env python3
"""Write the close commit's SHA into this session's lifecycle entries, then commit by path.

    python3 backfill_sha.py [--clock <ISO 8601>]

    exit 0    each `[pending]` of this session set and the run-time rows refreshed, committed by
              path; or nothing to do (no claimed path differs from HEAD); or HEAD is already this
              close's backfill commit with no `[pending]` left (a re-entry, skipped)
    exit 1    refused: commit-message misshapen; a held task with no lifecycle in the claimed set;
              a lifecycle changed between this script's read and its write, or not parsing to the
              intended change (original bytes restored); a commit whose file list differs from the
              claimed paths that differ from HEAD; or --clock without CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-input.yaml, git failing, or any unexpected
              error, as one line with no traceback
    exit 3    a declared absence: no session id

For each held task's lifecycle the close commit is `git -C <repository> log -1 --format=%h --
<lifecycle>`, the latest commit to touch that file. Every entry of this session whose `git_commit`
is `[pending]` takes it; another session's `[pending]` is left. Then the run-time rows are refreshed in the primary
task's lifecycle. Every claimed path that
differs from HEAD, in each repository of the claimed set, is committed by path, so cost_block.py's
keys and the session-log entry ride this commit, with the title `Backfill the close commit's SHA in
the <primary task-id> lifecycle`, a body, then every `Co-Authored-By:` line of the input's
commit message. The file-list check compares the commit with that set.

The catalogue's two files, CATALOGUE_JSON and CATALOGUE_BRIEFING, are in the claimed
set through catalogue.py's run-time row, so they ride this commit where they differ from
HEAD, and the body gains one sentence naming those that are in it.

The session's subagent ledger, `<SUBAGENT_LEDGER_DIR>/<session-id>.jsonl`, rides the same commit in this repository, by
path, where it differs from HEAD, so the call ids a failure row cites are in git, and the
file-list check names it beside the claimed paths. Absent, the commit goes on and one line says so.
The copies folder beside it and every other session's ledger are never committed.

A close holding no task sets no SHA: it refreshes the run-times: of its
session-log entry's handoff-cost block (`session_log_cost.py`), then commits every claimed path that
differs from HEAD, the session log, with the session's ledger, by path, titled `Record session <id's
first 8>'s session log and cost readings`. Re-entry: HEAD is already that commit, skipped.

The words name only what the commit holds. Where the settings name no cost tool, neither title nor body names cost
readings; the body of a close holding no task names the survey and the ledger only where there is one. A re-run knows
its commit by either title.

Each run records its run time through `run_record.py`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'backfill_sha.py'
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
    import copy
    from pathlib import Path

    import yaml

    import commit_paths
    import session_log_cost
    import verify_claims
    import records_common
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

DESCRIPTION = "Write the close commit's SHA into this session's lifecycle entries, then commit."
PENDING = '[pending]'


def title_of(primary):
    return f"Backfill the close commit's SHA in the {primary} lifecycle"


def attribution_of(message_body):
    lines = [line for line in message_body.split('\n') if line.startswith('Co-Authored-By:')]
    return '\n\n' + '\n'.join(lines) if lines else ''


def no_task_title(session_id, costs):
    return f"Record session {session_id[:8]}'s session log" + (' and cost readings' if costs else '')


def no_task_body(survey, costs, ledger):
    """The body, naming the survey, the cost readings and the ledger each only where the commit holds one."""
    held = [name for name, there in (('survey', survey), ('cost readings', costs), ('run-time rows', True)) if there]
    return (f"Adds this close's session-log entry, with its {common.listed(held)}"
            + (", and the session's subagent ledger" if ledger else '') + '. Second commit of the close.')


def no_task_backfill(session_id, data, body):
    """A close holding no task sets no SHA. It refreshes the entry's
    run-times: in the session log, then commits every claimed path that differs from HEAD (the
    session log) with the session's ledger, by path. Re-entry: HEAD is already this commit."""
    costs = common.runs('costs')
    title = no_task_title(session_id, costs)
    agents = paths.REPO_ROOT.resolve()
    head = commit_paths.head_title(agents)
    if head in (title, no_task_title(session_id, not costs)):
        print(f'backfill: HEAD is already "{head}" (re-entry); skipped')
        return 0
    if session_log_cost.refresh_run_times(paths.SESSION_LOG, session_id):
        WROTE.append(paths.SESSION_LOG)
    claims = records_common.present_set(data, session_id)
    agents, ledger = ledger_of(session_id)
    repos = verify_claims.repositories(claims)
    if agents not in repos:
        repos.insert(0, agents)
    differing = []
    for repo in repos:
        rels = [c.rel() for c in claims if c.repo == repo]
        also = ledger if repo == agents else []
        if common.changed(repo, rels) or also:
            differing.append((repo, rels, also))
    if not differing:
        print('backfill: no claimed path differs from HEAD; nothing committed')
        return 0
    for repo, rels, also in differing:
        common.commit(repo, rels, title, no_task_body(data.get('survey-answers'), costs, also)
                      + catalogue_sentence(repo, rels) + attribution_of(body), also=also)
    return 0


def catalogue_sentence(repo, rels):
    """One sentence naming the catalogue's files where they are in this commit, else ''."""
    if Path(repo).resolve() != paths.REPO_ROOT.resolve():
        return ''
    root = paths.REPO_ROOT.resolve()
    named = [p.resolve().relative_to(root).as_posix()
             for p in (getattr(paths, name) for name in ('CATALOGUE_JSON', 'CATALOGUE_BRIEFING') if paths.named(name))]
    named = [rel for rel in named if rel in rels]
    differing = set(common.changed(repo, named)) if named else set()
    found = [rel for rel in named if rel in differing]
    if not found:
        return ''
    return (f" It carries the close's catalogue, {' and '.join(found)}, as catalogue.py wrote it.")


def body_of(sha, message_body, extra=''):
    attribution = [line for line in message_body.split('\n') if line.startswith('Co-Authored-By:')]
    costs = 'cost readings and ' if common.runs('costs') else ''
    text = (f"Sets git_commit in this session's lifecycle entries to {sha}, the close commit, adds "
            f"the close's {costs}session-log entry, and refreshes the run-time rows. "
            'Second commit of the close.') + extra
    return text + ('\n\n' + '\n'.join(attribution) if attribution else '')


def pending_values(text, session_id):
    """[(list key, index, value node)] for this session's entries whose git_commit is [pending]."""
    root = yaml.compose(text)
    found = []
    for key, value in root.value if isinstance(root, yaml.MappingNode) else []:
        if key.value not in common.LIST_KEYS or not isinstance(value, yaml.SequenceNode):
            continue
        for index, item in enumerate(value.value):
            if not isinstance(item, yaml.MappingNode):
                continue
            fields = {k.value: v for k, v in item.value}
            session = fields.get('session')
            commit = fields.get('git_commit')
            if (session is not None and session.value == session_id and commit is not None
                    and isinstance(commit, yaml.ScalarNode) and commit.value == PENDING):
                found.append((key.value, index, commit))
    return found


def with_sha(text, session_id, sha):
    """The text with each of this session's [pending] values replaced by "<sha>"."""
    found = pending_values(text, session_id)
    out = text
    for _key, _index, node in sorted(found, key=lambda f: f[2].start_mark.index, reverse=True):
        out = out[:node.start_mark.index] + f'"{sha}"' + out[node.end_mark.index:]
    return out, found


def run(args):
    common.clock_now(args)
    session_id, _folder, _facts, data, _stamps = common.read_close(need_facts=False)
    _title, body = common.message_of(data)
    held = common.recorded_tasks(data)
    if not held:
        return no_task_backfill(session_id, data, body)
    claims = records_common.present_set(data, session_id)
    lifecycles = [records_common.record_of(claims, task, 'lifecycle') for task in held]
    title = title_of(held[0])
    pending_left = any(pending_values(c.path.read_text(encoding='utf-8'), session_id)
                       for c in lifecycles)
    if not pending_left and all(commit_paths.head_title(c.repo) == title for c in lifecycles):
        print(f'backfill: HEAD is already "{title}" and no [pending] is left (re-entry); skipped')
        return 0
    shas, written = {}, []
    for claim in lifecycles:
        code, out, err = common.git(claim.repo, 'log', '-1', '--format=%h', '--', claim.rel())
        if code != 0 or not out.strip():
            raise CannotRun(f'git log for {claim.path} exited {code}: {err}')
        sha = out.strip()
        shas[claim.path] = sha
        first = claim.path.read_bytes()
        text = first.decode('utf-8')
        new_text, found = with_sha(text, session_id, sha)
        if not found:
            print(f'backfill: {claim.path}: no [pending] of this session')
            continue
        expected = copy.deepcopy(yaml.safe_load(text))
        for list_key, index, _node in found:
            expected[list_key][index]['git_commit'] = sha

        def check(_old, written_text, expected=expected, where=claim.path):
            if yaml.safe_load(written_text) != expected:
                raise Refused(f'{where} does not parse to the lifecycle before with only this '
                              "session's git_commit values set")

        common.save_checked(claim.path, first, new_text, check)
        WROTE.append(claim.path)
        written.append(claim)
        print(f'backfill: {claim.path}: {len(found)} git_commit set to {sha}')
    primary = lifecycles[0]
    if commit_paths.write_run_times(primary.path, session_id):
        WROTE.append(primary.path)
    # Every claimed path that differs from HEAD rides this commit,
    # in each repository of the claimed set: the lifecycles, with cost_block.py's keys, and the
    # session log, which session_log_entry.py wrote after the close commit.
    # The session's subagent ledger rides this commit too, so the call ids
    # a failure row cites are in git. That one file only, by path, where it differs from HEAD.
    agents, ledger = ledger_of(session_id)
    repos = verify_claims.repositories(claims)
    if ledger and agents not in repos:
        repos.insert(0, agents)
    differing = []
    for repo in repos:
        rels = [c.rel() for c in claims if c.repo == repo]
        also = ledger if repo == agents else []
        if common.changed(repo, rels) or also:
            differing.append((repo, rels, also))
    if not differing:
        print('backfill: no claimed path differs from HEAD; nothing committed')
        return 0
    for repo, rels, also in differing:
        message = body_of(shas[primary.path], body, catalogue_sentence(repo, rels))
        common.commit(repo, rels, title, message, also=also)
    return 0


def ledger_of(session_id):
    """(this repository, [the session ledger's path in it]): the list is empty where the file
    is absent, printing one line, or where it does not differ from HEAD."""
    agents = paths.REPO_ROOT.resolve()
    if not paths.named('SUBAGENT_LEDGER_DIR'):
        return agents, []
    where = paths.ledger_file(session_id)
    if not where.is_file():
        print(f'backfill: no subagent ledger for this session at {where.as_posix()}; '
              'committed without it')
        return agents, []
    if not paths.is_inside(where, agents):
        print(f'backfill: the subagent ledger {where.as_posix()} lies outside {agents.as_posix()}; '
              'committed without it')
        return agents, []
    rel = where.resolve().relative_to(agents).as_posix()
    differs = common.changed(agents, [rel])
    if differs:
        print(f'backfill: the session\'s subagent ledger rides this commit: {where.as_posix()}')
    return agents, differs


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
