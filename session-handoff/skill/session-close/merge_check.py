#!/usr/bin/env python3
"""Say whether a merge of a branch's origin can be written here, and name what stands in the way.

    python3 merge_check.py [--repo <folder>]...

    exit 0    every repository is clear: this process can write each path the merge would change
    exit 1    a path stands in the way, or a --repo names no repository (each path printed)
    exit 2    cannot run: no merge base, no origin branch as last fetched, no git repository, or any
              unexpected error, as one line with no traceback

For each repository it reads the branch from `git symbolic-ref --short HEAD` against
`refs/remotes/origin/<branch>` as last fetched. It lists each path that differs between the merge base and
that ref, as `git diff --no-renames --name-only` gives them, so a rename counts at both its paths. A path
stands in the way where this process cannot write it: the file itself, where it exists, or the nearest
existing folder above it, fails `os.access(<path>, os.W_OK)`. Git writes a merge by replacing files in
their folders, so a folder this process cannot write stops it as surely as a file. On Windows os.access does
not know whether a folder can be written, so there the check makes an empty file in it and removes it.

It leaves nothing changed and fetches nothing. `merge_origin.py` calls `blocked` before it starts a merge. As a
command, each --repo is a repository's folder, absolute or from the working folder; with none, it reads
this repository. It needs no close in progress, so it reads no session id and writes no run-time row."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'merge_check.py'
EXIT_REFUSED = 1
EXIT_CANNOT_RUN = 2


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


try:
    import argparse
    import os
    import uuid
    from pathlib import Path

    import close_common as common
    import paths
    from close_stamp import CannotRun, Refused
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    sys.exit(_unexpected(_exc))

DESCRIPTION = "Say whether a merge of this branch's origin can be written here."


def upstream_of(branch):
    return f'refs/remotes/origin/{branch}'


def changed_paths(repo, upstream):
    """Each path that differs between the merge base of HEAD and `upstream` and `upstream`, relative to
    the top of `repo`, a rename at both its paths. Raises CannotRun where git cannot say."""
    code, base, err = common.git(repo, 'merge-base', 'HEAD', upstream)
    if code != 0:
        raise CannotRun(f'{repo}: no merge base of HEAD and {upstream} (exit {code}): {err}')
    code, out, err = common.git(repo, 'diff', '--no-renames', '--name-only', '-z', base.strip(), upstream)
    if code != 0:
        raise CannotRun(f'{repo}: git diff of {upstream} exited {code}: {err}')
    return [name for name in out.split('\0') if name]


def takes_a_file(folder):
    """True where this process can make a file in `folder`. On Windows os.access reads only a folder's read-only
    attribute, which stops nothing, so there a file is made and removed; where `folder` is a file, which the merge
    makes a folder, it is made beside it. Not with tempfile, which on Windows tries again when it is refused."""
    if os.name != 'nt':
        return os.access(folder, os.W_OK)
    trial = (folder if folder.is_dir() else folder.parent) / f'merge-check-{uuid.uuid4().hex}'
    try:
        trial.touch(exist_ok=False)
        trial.unlink()
    except OSError:
        return False
    return True


def stands_in_the_way(repo, relative):
    """True where this process cannot write `relative`: the file, where it exists, or the nearest
    existing folder above it."""
    target = Path(repo) / relative
    if os.path.lexists(target) and not os.access(target, os.W_OK):
        return True
    folder = target.parent
    while not folder.exists() and folder != folder.parent:
        folder = folder.parent
    return not takes_a_file(folder)


def blocked(repo, upstream):
    """The paths a merge of `upstream` into `repo`'s HEAD could not write here; [] where it is clear."""
    return [name for name in changed_paths(repo, upstream) if stands_in_the_way(repo, name)]


def branch_of(repo):
    code, out, err = common.git(repo, 'symbolic-ref', '--short', 'HEAD')
    if code != 0:
        raise Refused(f'{repo}: HEAD is detached ({err}); there is no branch to merge into')
    return out.strip()


def check(repo):
    """The blocked paths for `repo`'s branch against its origin as last fetched."""
    branch = branch_of(repo)
    upstream = upstream_of(branch)
    if common.git(repo, 'rev-parse', '--verify', '-q', upstream)[0] != 0:
        raise CannotRun(f'{repo}: no {upstream}; fetch it first')
    return blocked(repo, upstream)


def repositories(folders):
    if not folders:
        return [paths.REPO_ROOT.resolve()]
    found = []
    for folder in folders:
        where = Path(folder).resolve()
        code, top, _err = common.git(where, 'rev-parse', '--show-toplevel') if where.is_dir() else (1, '', '')
        if code != 0 or Path(top.strip()).resolve() != where:
            raise Refused(f'--repo {folder} names no repository')
        found.append(where)
    return found


def run(args):
    in_the_way = False
    for repo in repositories(args.repo):
        names = check(repo)
        if not names:
            print(f'merge check: {repo}: clear')
            continue
        in_the_way = True
        for name in names:
            print(f'merge check: {repo}: cannot be written here: {name}')
    return EXIT_REFUSED if in_the_way else 0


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
                        help="a repository's folder; with none, this repository")
    args = parser.parse_args(argv)
    try:
        return run(args)
    except Refused as exc:
        print(f'{SCRIPT}: refused: {exc}', file=sys.stderr)
        return EXIT_REFUSED
    except CannotRun as exc:
        print(f'{SCRIPT}: cannot run: {exc}', file=sys.stderr)
        return EXIT_CANNOT_RUN


def main(argv=None):
    try:
        return _run(argv)
    except SystemExit as exc:
        return _exit_code(exc)
    except Exception as exc:  # an unexpected error is 'cannot run'
        return _unexpected(exc)


if __name__ == '__main__':
    sys.exit(main())
