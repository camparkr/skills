#!/usr/bin/env python3
"""Tell a session, at its start, when this repository's checkout is not on the working branch.

    python3 branch_check.py            check the repository of the working folder
    python3 branch_check.py <folder>   check the repository holding <folder> (rehearsal)

First it says whether the repository has a settings file, which is where its records go. Then, on the branch
the settings name, or where they name none, it prints `branch: <name>`. On another branch, or a detached HEAD,
it prints one WARNING line. Where the branch cannot be read it prints `branch: unknown (<reason>)`. Last, where
the settings name `start-notes`, it prints `read next: <path>`. A branch check never fails a session start: it
exits 0, but for settings that cannot be read, exit 2. Standard library only, plus the skill's `paths`.
"""

import os
import subprocess
import sys
from pathlib import Path


def skill_paths():
    """The skill's `paths`, through the preamble every step script carries."""
    if 'paths' not in sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
        sys.path.insert(0, str(Path(__file__).resolve().parent.with_name('scripts')))
    import paths
    return paths


def current_branch(folder):
    """The folder's current branch name, '' for a detached HEAD. Raises RuntimeError with the
    reason where git cannot answer."""
    try:
        done = subprocess.run(['git', '-C', str(folder), 'branch', '--show-current'],
                              capture_output=True)
    except OSError as exc:
        raise RuntimeError(f'git could not be started: {exc}')
    if done.returncode != 0:
        said = ' '.join(done.stderr.decode('utf-8', 'replace').split())
        raise RuntimeError(said or f'git exit {done.returncode}')
    return done.stdout.decode('utf-8', 'replace').strip()


def is_linked_worktree(folder):
    """True where `folder` is a linked worktree: its git dir differs from the common git dir.
    Raises RuntimeError with the reason where git cannot answer."""
    try:
        done = subprocess.run(['git', '-C', str(folder), 'rev-parse', '--path-format=absolute',
                               '--git-dir', '--git-common-dir'], capture_output=True)
    except OSError as exc:
        raise RuntimeError(f'git could not be started: {exc}')
    lines = done.stdout.decode('utf-8', 'replace').splitlines()
    if done.returncode != 0 or len(lines) != 2:
        said = ' '.join(done.stderr.decode('utf-8', 'replace').split())
        raise RuntimeError(said or f'git exit {done.returncode}')
    return Path(lines[0]).resolve() != Path(lines[1]).resolve()


def message(folder, wanted, name):
    """The one line on the branch of `folder`: `wanted` the branch the settings name, or None; `name` the
    repository's."""
    try:
        branch = current_branch(folder)
        linked = is_linked_worktree(folder)
    except RuntimeError as exc:
        return f'branch: unknown ({exc})'
    if linked:
        # A linked worktree is on its own branch by design (every build runs in one).
        return f'branch: {branch or "a detached HEAD"} (a linked worktree; not checked)'
    shown = branch or 'a detached HEAD'
    if wanted in (None, branch):
        return f'branch: {shown}'
    return (f'WARNING: {name} is on {shown}, not {wanted}; '
            'work committed here will not reach the shared branch')


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except (AttributeError, ValueError):
        pass
    paths = skill_paths()
    try:
        if argv:
            os.chdir(argv[0])
        paths.find_root()
    except SystemExit:  # `paths` exits 2 when no repository holds the working folder
        print('branch: unknown (repository root not found)')
        return 0
    except OSError as exc:
        print(f'branch: unknown ({exc})')
        return 0
    print(paths.settings_line())  # exits 2 where the settings cannot be read
    try:
        print(message(paths.REPO_ROOT, paths.setting('branch'), paths.repository_name()))
    except Exception as exc:  # never fail a session start
        reason = ' '.join(str(exc).split()) or type(exc).__name__
        print(f'branch: unknown ({reason})')
    notes = paths.document('start-notes')
    if notes is not None:
        print(f'read next: {notes}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
