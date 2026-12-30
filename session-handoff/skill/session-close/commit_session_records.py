#!/usr/bin/env python3
"""Commit this session's own failure rows and close report, and nothing of anyone else's.

    python3 commit_session_records.py [--clock <ISO 8601>]

    exit 0    the commit made and its file list proved; or nothing of this session's to commit here, each
              failure file that waits in the main checkout named
    exit 1    refused: something already staged (named, nothing committed); the commit's file list
              not the paths intended (each difference named); or --clock without CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, git failing, or any unexpected error, as one line
              with no traceback
    exit 3    a declared absence: no session id

Run at the opening, before `merge_origin.py`, and in Finish after `queue_clear.py`.

The old ledger's rows. Lines of the working FAILURE_LEDGER that are not in `HEAD`'s
version, counted as a multiset, whose parsed `session_id` or `session` is this session's. A line that
does not parse is left alone and named. The staged text is `HEAD`'s bytes plus those lines in file
order, put in by `git hash-object -w --stdin` and `git update-index --cacheinfo`, so other sessions'
rows stay in the working tree, uncommitted.

The session's failure files. The agent-ethics writer keeps each session's rows in a file of its own,
`<FAILURE_ROWS>/<session id>.jsonl`, in the main checkout
(`close_common.session_failure_files`). Each of this session's that `git status --porcelain` shows as
changed or untracked is added whole, since every line in it is this session's. In a linked worktree none
is committed, whether or not the worktree holds a copy: the main checkout's file is still being written,
so each is named, to be carried into the worktree once `close_finish.py` has pushed.

The report. Each file under CLOSE_REPORTS that `git status --porcelain` shows as changed
or untracked and whose front matter's `generated.by` ends `/<session id>`, with
that folder's `index.md` where it is changed and a report of this session's goes in.

The commit. Before it, `git diff --cached --name-only` must be empty. It is the one commit a close
makes with no pathspec, because git has no by-path form for part of a file.
After it, `git show --name-only --format= HEAD` must equal the paths intended. Titled `Record session
<first 8>'s failure rows and close report`, with a body and the input's `Co-Authored-By` lines where
an input exists. The title, the body and the printed line name the rows and the report each only where the commit
holds them. Nothing to commit prints that and exits 0, so a re-run does nothing.

`wrote` stays `[]`: a path there would join the claimed set, and `commit_paths.py` would then
commit the whole ledger, other sessions' rows with it. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'commit_session_records.py'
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
    import json
    import subprocess
    import time
    from collections import Counter

    import yaml

    import close_common as common
    import paths
    import run_record
    from close_stamp import Absent, CannotRun, Refused, read_session_id, read_stamps
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# Never a path here: the ledger in `wrote` would be committed whole by commit_paths.py.
WROTE = []

DESCRIPTION = "Commit this session's own failure rows and close report, and nothing of anyone else's."
INDEX_NAME = 'index.md'
ROWS, REPORT = 'failure rows', 'close report'
OTHERS = "Other sessions' rows stay in the working tree, uncommitted. "
MADE = ('It is the one close commit made with no pathspec, because git has no by-path form for part of a '
        'file.')


def rel(name):
    return paths.text(name)


def title_of(session_id, held):
    """`held` is what the commit holds: ROWS, REPORT or both."""
    return f"Record session {session_id[:8]}'s {common.listed(held)}"


def body_of(held):
    return f"Commits this session's own {' and its own '.join(held)}. {OTHERS if ROWS in held else ''}{MADE}"


def git_ok(repo, *args):
    code, out, err = common.git(repo, *args)
    if code != 0:
        raise CannotRun(f'git {" ".join(args)} in {repo} exited {code}: {err}')
    return out


def own_rows(repo, session_id):
    """(HEAD's bytes, this session's new lines in file order, the lines that do not parse)."""
    if not paths.named('FAILURE_LEDGER'):
        return b'', [], []
    ledger = rel('FAILURE_LEDGER')
    where = repo / ledger
    if not where.is_file():
        return b'', [], []
    code, _out, _err = common.git(repo, 'cat-file', '-e', f'HEAD:{ledger}')
    head = (subprocess.run(['git', '-C', str(repo), 'show', f'HEAD:{ledger}'], capture_output=True).stdout
            if code == 0 else b'')
    committed = Counter(head.decode('utf-8').splitlines())
    mine, unread = [], []
    for line in where.read_bytes().decode('utf-8').splitlines():
        if committed[line] > 0:
            committed[line] -= 1
            continue
        if not line.strip():
            continue
        found = common.session_of(line)
        if found is None:
            unread.append(line)
        elif found == session_id:
            mine.append(line)
    return head, mine, unread


def stage_rows(repo, head, lines):
    """HEAD's bytes plus `lines`, into the index alone: the working file is not touched."""
    ledger = rel('FAILURE_LEDGER')
    text = head + (b'\n' if head and not head.endswith(b'\n') else b'')
    text += ''.join(line + '\n' for line in lines).encode('utf-8')
    done = subprocess.run(['git', '-C', str(repo), 'hash-object', '-w', '--stdin'], input=text,
                          capture_output=True)
    if done.returncode != 0:
        raise CannotRun(f'git hash-object in {repo} exited {done.returncode}: '
                        f'{common.child_text(done.stderr).strip()}')
    blob = common.child_text(done.stdout).strip()
    listed = git_ok(repo, 'ls-files', '-s', '--', ledger).split()
    mode = listed[0] if listed else '100644'
    git_ok(repo, 'update-index', '--add', '--cacheinfo', f'{mode},{blob},{ledger}')
    return ledger


def own_reports(repo, session_id):
    """This session's changed or untracked close reports, with the folder's index where it changed."""
    folder = rel('CLOSE_REPORTS')
    out = git_ok(repo, 'status', '--porcelain', '--untracked-files=all', '--', folder)
    changed = [line[3:].strip().strip('"') for line in out.splitlines() if len(line) > 3]
    index = f'{folder}/{INDEX_NAME}'
    found = [name for name in changed if name != index and name.endswith('.md')
             and (common.generated_by(repo / name) or '').endswith(f'/{session_id}')]
    if found and index in changed:
        found.append(index)
    return found


def own_failure_files(repo, session_id):
    """This session's failure-row files with a change to commit, as paths from `repo`. In a linked worktree there are
    none: the files lie in the main checkout, still being written, and each is named, to be carried after the push."""
    found = []
    for where in common.session_failure_files(session_id):
        home = repo if paths.is_inside(where, repo) else paths.main_checkout(repo)
        name = where.resolve().relative_to(home.resolve()).as_posix()
        if not git_ok(home, 'status', '--porcelain', '--untracked-files=all', '--', name).strip():
            continue
        if home == repo:
            found.append(name)
        else:
            print(f'session records: not committed yet: {name} is in the main checkout; copy it into this worktree '
                  "with the session's ledger, once close_finish.py has pushed (session-close-worktree.md)")
    return found


def commit_records(repo, session_id, attribution):
    """Stage and commit this session's rows and report in `repo`; print what was done."""
    staged = [line for line in git_ok(repo, 'diff', '--cached', '--name-only').splitlines() if line.strip()]
    if staged:
        raise Refused('something is already staged, and this commit takes the whole index: '
                      + ', '.join(staged) + '; unstage it or commit it by path first')
    head, mine, unread = own_rows(repo, session_id)
    for line in unread:
        print(f'session records: a ledger line that does not parse is left alone: {line[:120]}')
    files = own_failure_files(repo, session_id)
    reports = own_reports(repo, session_id)
    intended = []
    if mine:
        intended.append(stage_rows(repo, head, mine))
    if files or reports:
        git_ok(repo, 'add', '--', *files, *reports)
        intended += files + reports
    if not intended:
        print(f'session records: nothing of session {session_id[:8]}\'s to commit')
        return 0
    held = [name for name, there in ((ROWS, mine or files), (REPORT, reports)) if there]
    body = body_of(held) + ('\n\n' + '\n'.join(attribution) if attribution else '')
    # No pathspec, since part of a file is staged.
    git_ok(repo, 'commit', '-q', '-m', title_of(session_id, held), '-m', body)
    shown = [line for line in git_ok(repo, 'show', '--name-only', '--format=', 'HEAD').splitlines()
             if line.strip()]
    if sorted(shown) != sorted(intended):
        extra = sorted(set(shown) - set(intended))
        missing = sorted(set(intended) - set(shown))
        raise Refused('the commit\'s file list is not the paths intended: '
                      + '; '.join([f'committed, not intended: {p}' for p in extra]
                                  + [f'intended, not committed: {p}' for p in missing]))
    counts = ((mine, 'row(s) of the old failure ledger'), (files, 'failure-row file(s)'), (reports, 'report file(s)'))
    print(f'session records: committed {common.listed([f"{len(found)} {what}" for found, what in counts if found])} '
          f'at {git_ok(repo, "rev-parse", "--short", "HEAD").strip()}')
    return 0


def attribution_of(session_id):
    """The `Co-Authored-By` lines of the input's commit-message body, where an input exists."""
    where = paths.close_folder(session_id) / common.INPUT_NAME
    if not where.is_file():
        return []
    data = common.read_yaml(where, 'the parent writes it')
    message = data.get('commit-message')
    body = message.get('body') if isinstance(message, dict) else None
    if not isinstance(body, str):
        return []
    return [line.strip() for line in body.split('\n') if line.strip().startswith('Co-Authored-By:')]


def say_opening(session_id):
    """At the opening, where no close has started: whether the repository has settings, and the user's own notes for
    a close."""
    if 'close-started' in read_stamps(paths.stamps_file(session_id))[1]:
        return
    print(paths.settings_line())
    notes = paths.document('close-notes')
    if notes is not None:
        print(f'read next: {notes}')


def run(args):
    common.clock_now(args)
    session_id = read_session_id()
    say_opening(session_id)
    return commit_records(paths.REPO_ROOT.resolve(), session_id, attribution_of(session_id))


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
