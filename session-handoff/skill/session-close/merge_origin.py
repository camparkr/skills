#!/usr/bin/env python3
"""Bring this branch level with its origin, at the close's opening and once more before the push.

    python3 merge_origin.py [--repo <folder>]... [--clock <ISO 8601>]
    python3 merge_origin.py --before-push [--clock <ISO 8601>]

    exit 0    every repository level, or merged; or the fetch failed (printed: the push says so if
              it matters); or, before the push, `merge: skipped, the push is held`
    exit 1    refused: a detached HEAD; a merge already in progress there, left as it is;
              a path of the merge this process cannot write (each printed, nothing
              changed); a conflict (the merge aborted, each conflicted path printed);
              a merge git would not start, such as uncommitted changes it would overwrite (git's
              own list printed, nothing changed); a --repo naming no project repository; or --clock
              without CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, or any unexpected error, as one line with no
              traceback
    exit 3    a declared absence: no session id

At the opening it runs on this repository and each project repository `--repo` names, from the
workspace root as the queue writes it (`paths.project_folder`), before `close_stamp.py
procedure-read`. Where the merge changed the procedure that stamp hashes, the skill's
`session-close/session-close.md`, it prints `read session-close/session-close.md again`: the file's digest
(`close_stamp.procedure_digest`) is taken before `git merge` and after it, since the skill may be kept in another
repository than the one merged. With `--before-push` it runs on the repositories
`push_branch.py` will push, read as that script reads them, and only where `push-authorised` holds
the user's words with their date, said on the day of the run's clock (`close_facts.push_words`);
otherwise it prints `merge: skipped, the push is held`. Nothing is re-run after this merge.

For each repository: the branch from `git symbolic-ref --short HEAD`. Before the push, origin's branch
is the one `push_branch.target` names, so where a close opened from a worktree runs on its side branch
`close-<session-id>` it is the branch close-facts.yaml's `held` records for the repository; at the opening it is
HEAD's own. Then `git fetch origin <branch>`
within close_input_check.py's bound; where origin has no such branch, or nothing to bring in, `level`.
Otherwise `merge_check.blocked` names each path of the merge this process cannot write, and where any
stands in the way it refuses before `git merge` starts. Else `git merge -m <title> -m <body>
origin/<branch>`, its own exit code read. A conflict runs `git merge --abort` before anything else, so no merge is left
in progress and no file with conflict markers is ever committed. Then `close_input_check.commits_ahead` for each
repository, the list the user is asked about before the push.

It writes no file: its run-time row's `wrote` is `[]`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'merge_origin.py'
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
    import close_facts
    import close_input_check
    import close_stamp
    import merge_check
    import paths
    import push_branch
    import run_record
    import verify_claims
    import records_common
    from close_stamp import Absent, CannotRun, Refused, read_session_id
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# It writes no file: `wrote` stays empty.
WROTE = []

DESCRIPTION = 'Bring this branch level with its origin, at the opening and before the push.'
OPENING = 'the opening'
BEFORE_PUSH = 'before the push'
BODIES = {
    OPENING: ("Made by merge_origin.py when the close opened, before the procedure is read, so the close "
              'runs the merged scripts and its close base is the merged commit.'),
    BEFORE_PUSH: ('Made by merge_origin.py in the close\'s Finish, just before the push, so the push is not '
                  'refused for being behind its origin. Nothing was re-run after it.'),
}
# git's words where `git fetch origin <branch>` finds no such branch on origin.
NO_REMOTE_BRANCH = "couldn't find remote ref"


def merge(repo, moment, target=None):
    """Bring `repo`'s branch level with origin's; print what happened. `target(repo, head_branch)`, where
    given, names origin's branch to merge; otherwise it is HEAD's own. Raises Refused on a detached
    HEAD, a path this process cannot write (before any merge starts), a merge already in progress (left as
    it is), a conflict (after `git merge --abort`) or a merge git would not start."""
    code, out, err = common.git(repo, 'symbolic-ref', '--short', 'HEAD')
    if code != 0:
        raise Refused(f'{repo}: HEAD is detached ({err}); there is no branch to merge into')
    if not common.has_origin(repo):
        print(f'merge: {repo} has no remote named origin; nothing to merge')
        return 'no remote'
    head_branch = out.strip()
    branch = head_branch if target is None else target(repo, head_branch)
    code, _out, err = close_input_check._git(repo, 'fetch', '--quiet', 'origin', branch,
                                             timeout=close_input_check.FETCH_SECONDS)
    if code != 0:
        if NO_REMOTE_BRANCH in (err or ''):
            print(f'merge: {repo}: level (origin has no branch {branch})')
            return 'level'
        print(f'merge: {repo}: git fetch origin {branch} failed ({err or f"exit {code}"}); not merged, '
              'and the push will say so if origin matters')
        return 'fetch failed'
    upstream = f'refs/remotes/origin/{branch}'
    code, _out, _err = common.git(repo, 'merge-base', '--is-ancestor', upstream, 'HEAD')
    if code == 0:
        print(f'merge: {repo}: level with origin/{branch}')
        return 'level'
    stuck = merge_check.blocked(repo, upstream)
    if stuck:
        raise Refused(f'{repo}: merging origin/{branch} cannot be written here, so no merge was started and '
                      'nothing has changed. This process cannot write:\n  ' + '\n  '.join(stuck))
    code, short, err = common.git(repo, 'rev-parse', '--short', upstream)
    if code != 0:
        raise CannotRun(f'git rev-parse --short {upstream} in {repo} exited {code}: {err}')
    before = close_stamp.procedure_digest()
    title = f'Merge origin/{branch} ({short.strip()}) into {head_branch}'
    if common.git(repo, 'rev-parse', '-q', '--verify', 'MERGE_HEAD')[0] == 0:
        raise Refused(f'{repo}: a merge is already in progress there, so this one was not started and nothing has '
                      "changed. It may be another session's, part resolved: leave it alone")
    code, out, err = common.git(repo, 'merge', '--no-edit', '-m', title, '-m', BODIES[moment],
                                f'origin/{branch}')
    if code != 0:
        _code, unmerged, _err = common.git(repo, 'diff', '--name-only', '--diff-filter=U')
        conflicted = [line for line in unmerged.splitlines() if line.strip()]
        in_progress = common.git(repo, 'rev-parse', '-q', '--verify', 'MERGE_HEAD')[0] == 0
        if conflicted or in_progress:
            # Abort before anything else; no merge is left in progress.
            abort, _out, abort_err = common.git(repo, 'merge', '--abort')
            if abort != 0:
                raise CannotRun(f'{repo}: git merge --abort exited {abort}: {abort_err}')
            raise Refused(f'{repo}: merging origin/{branch} conflicts; the merge is aborted and nothing '
                          'is committed. Conflicted:\n  ' + '\n  '.join(conflicted or ['(none named)']))
        said = '\n  '.join(line for line in (out + '\n' + err).splitlines() if line.strip())
        raise Refused(f'{repo}: git would not merge origin/{branch} (exit {code}); nothing changed. '
                      f'git said:\n  {said}')
    print(f'merge: {repo}: merged origin/{branch} ({short.strip()}) into {head_branch}')
    if close_stamp.procedure_digest() != before:
        print(f'read {close_stamp.procedure_rel()} again')
    return 'merged'


def merge_all(repos, moment, target=None):
    for repo in repos:
        merge(repo, moment, target)
    print('commits ahead of origin, for the push:')
    for repo in filter(common.has_origin, repos):
        for line in close_input_check.commits_ahead(repo):
            print(line)
    return 0


def before_push(data, repositories, clock, target=None):
    """The merge before the push, where `push-authorised` holds the user's words with their date, said on
    the day of `clock`, the run's time. `repositories` is called only then, so a held push reads
    nothing. `target` names origin's branch for each repository, as `merge` reads it."""
    if close_facts.push_words(data.get('push-authorised'), clock) is None:
        print('merge: skipped, the push is held')
        return 0
    return merge_all(repositories(), BEFORE_PUSH, target)


def opening_repositories(homes):
    repos = [paths.REPO_ROOT.resolve()]
    for home in homes:
        folder = paths.project_folder(home)
        if folder is None:
            raise Refused(f'--repo {home} names no project repository under the workspace root '
                          f'{paths.workspace_root()}')
        if folder not in repos:
            repos.append(folder)
    return repos


def run(args):
    clock = common.clock_now(args)
    if args.before_push:
        if args.repo:
            raise Refused('--before-push takes no --repo: it merges the repositories push_branch.py pushes')
        session_id, folder, _facts, data, _stamps = common.read_close(need_facts=False)
        return before_push(data, lambda: verify_claims.repositories(
            records_common.claimed_set(data, session_id)), clock,
            lambda repo, branch: push_branch.target(repo, branch, session_id, folder))
    read_session_id()
    return merge_all(opening_repositories(args.repo), OPENING)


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
    parser.add_argument('--repo', action='append', default=[],
                        help='a project repository the session wrote to, from the workspace root')
    parser.add_argument('--before-push', action='store_true',
                        help="the merge in Finish, on the repositories push_branch.py pushes")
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
