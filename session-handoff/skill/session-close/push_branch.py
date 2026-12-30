#!/usr/bin/env python3
"""Push every repository the close committed to, and prove each push reached its remote.

    python3 push_branch.py [--clock <ISO 8601>]

    exit 0    `push-authorised` does not hold the user's words with their date, or holds words of an
              earlier day: `push: held`, nothing pushed; or every repository pushed, its remote's head equal to
              local HEAD
    exit 1    refused: a detached HEAD; `git push` failing (git's message named); a remote whose
              head does not equal local HEAD after a push git reported done; or --clock without
              CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-input.yaml, a repository with no
              `origin`, or any unexpected error, as one line with no traceback
    exit 3    a declared absence: no session id

For each repository the claimed set names,
this repository first: `<branch>` from `git symbolic-ref --short HEAD`, or, where that is the
side branch `close-<session-id>` of a close opened from a worktree, the branch close-facts.yaml's
`held` records for the repository (a held task's queue `branch:`); `git push origin
HEAD:refs/heads/<branch>`, its own exit code read; then `git ls-remote origin
refs/heads/<branch>` must print the hash `git rev-parse HEAD` gives. Run last, so one
push carries the close commit and the backfill commit.

It pushes only where `push-authorised` is a mapping of
`words` (the user's words, quoted) and `said-at` (the ISO 8601 date or date-time they were said), as
close_facts.push_words reads it; `false`, an absent field, a bare `true` or any other shape holds the
push. Where it pushes, it prints the words and their date once, before the first push. A push word holds
only on the day it was said: where `said-at` falls on an earlier
day than the run's clock, `--clock` where pinned, it holds the push, names the date the words were said
and asks for the user's word again.

Each run records its run time through `run_record.py`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'push_branch.py'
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
    import verify_claims
    import records_common
    import close_common as common
    import close_facts
    import paths
    import run_record
    from close_stamp import Absent, CannotRun, Refused
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote, in the order written, for its run-time row.
WROTE = []

DESCRIPTION = 'Push every repository the close committed to, and prove each push.'


def target(repo, branch, session_id, folder):
    """The branch the push lands on: HEAD's own, or, where the close runs on its side branch
    `close-<session-id>` (session-close.md § Open the close), the branch close-facts.yaml records for this
    repository in a held task's queue `branch:`."""
    if branch != f'close-{session_id}':
        return branch
    import handoff_items
    facts = common.read_yaml(folder / common.FACTS_NAME, 'close_facts.py writes it first')
    if common.common_folder(repo) == common.common_folder(paths.REPO_ROOT):
        names = {paths.repository_name()}
    else:
        names = handoff_items.repository_names(repo)
    for held in facts.get('held') or []:
        named = handoff_items.named_branches(held.get('branch') if isinstance(held, dict) else None)
        for name in sorted(names):
            if name in named:
                return named[name]
    raise Refused(f'{repo}: HEAD is on the side branch {branch}, and close-facts.yaml records no branch '
                  'for this repository in a held task\'s queue `branch:`; there is no branch to push to')


def push(repo, session_id, folder):
    code, branch, err = common.git(repo, 'symbolic-ref', '--short', 'HEAD')
    if code != 0:
        raise Refused(f'{repo}: HEAD is detached ({err}); there is no branch to push')
    branch = target(repo, branch.strip(), session_id, folder)
    code, _out, err = common.git(repo, 'remote', 'get-url', 'origin')
    if code != 0:
        raise CannotRun(f'{repo} has no origin: {err}')
    code, _out, err = common.git(repo, 'push', 'origin', f'HEAD:refs/heads/{branch}')
    if code != 0:
        raise Refused(f'git push origin HEAD:refs/heads/{branch} in {repo} exited {code}: {err}')
    code, local, err = common.git(repo, 'rev-parse', 'HEAD')
    if code != 0:
        raise CannotRun(f'git rev-parse HEAD in {repo} exited {code}: {err}')
    code, remote, err = common.git(repo, 'ls-remote', 'origin', f'refs/heads/{branch}')
    if code != 0:
        raise Refused(f'git ls-remote origin in {repo} exited {code}: {err}')
    remote_head = remote.split()[0] if remote.split() else ''
    if remote_head != local.strip():
        raise Refused(f'{repo}: the push was reported done, but origin\'s refs/heads/{branch} is '
                      f'{remote_head or "absent"}, not HEAD {local.strip()}')
    print(f'pushed: {repo}: {branch} at {local.strip()}, proved by ls-remote')


def run(args):
    clock = common.clock_now(args)
    session_id, folder, _facts, data, _stamps = common.read_close(need_facts=False)
    # Only the user's words, quoted, with their date, push; and only on the day they were said.
    authorised = close_facts.push_words(data.get('push-authorised'), clock)
    if authorised is None:
        earlier = close_facts.earlier_word(data.get('push-authorised'), clock)
        print(f'push: held; {earlier or f"{paths.user()} has not said to push"}')
        return 0
    claims = records_common.claimed_set(data, session_id)
    print(f"push: on {paths.user()}'s word, said {authorised[1]}: '{authorised[0]}'")
    for repo in verify_claims.repositories(claims):
        push(repo, session_id, folder)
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
