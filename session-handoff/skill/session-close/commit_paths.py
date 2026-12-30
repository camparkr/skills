#!/usr/bin/env python3
"""Commit exactly the claimed paths, one commit per repository, after copying the run-time rows.

    python3 commit_paths.py [--clock <ISO 8601>]

    exit 0    each repository of the claimed set committed, or already committed by an earlier run
              (no claimed path differs from HEAD and HEAD's title is the input's: skipped)
    exit 1    refused: commit-message misshapen; a repository with nothing to commit that no
              earlier run committed; no closing entry for this session in the lifecycle; the
              lifecycle changed under the script, or not parsing to the intended change (original
              bytes restored); a commit whose file list differs from the changed claimed paths
              (each difference named); or --clock without CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-input.yaml, git failing, or any unexpected
              error, as one line with no traceback
    exit 3    a declared absence: no session id

For each repository, this one first and the rest in name order: the re-entry check first; then, where the primary held
task's lifecycle is in that repository, this session's
run-time rows copied into its closing entry's `handoff-cost: run-times:`; then
`git add -- <claimed paths>` (a new file cannot be committed by path alone) and
`git commit -m <title> -m <body> -- <claimed paths>`. A claimed path with no change is printed
`claimed, unchanged: <path>`. After the commit `git show --name-only --format= HEAD` must equal the
changed claimed paths exactly. Another session's edit inside a claimed file still
rides in with that file; only unclaimed files are kept out.

The run-time rows: the closing entry is the last entry under `lifecycle:` or `entries:` whose
`session` is this session's; the block is one flow mapping per row, in file
order, each written by `yaml.safe_dump(row, default_flow_style=True)` so every value keeps its
type; on a re-run it is replaced whole. The proof parses the lifecycle: the block's rows equal the
JSON rows, and every other key is unchanged.

Each run records its run time through `run_record.py`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'commit_paths.py'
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

DESCRIPTION = 'Commit exactly the claimed paths, one commit per repository.'


def row_text(row):
    return yaml.safe_dump(row, default_flow_style=True, sort_keys=False, allow_unicode=True,
                          width=1000000).strip()


def with_rows(text, session_id, rows):
    """The lifecycle text with this session's run-time block written; the text where it holds them."""
    root = yaml.compose(text)
    list_key, index, entry = common.closing_entry(root, session_id)
    lines = text.split('\n')
    cost = next((v for k, v in entry.value if k.value == 'handoff-cost'), None)
    if cost is not None and not isinstance(cost, yaml.MappingNode):
        raise Refused('the closing entry\'s handoff-cost is not a mapping')
    if cost is not None:
        indent = cost.value[0][0].start_mark.column if cost.value else None
        old = next(((k, v) for k, v in cost.value if k.value == 'run-times'), None)
        if old is not None:
            start, end = old[0].start_mark.line, common.last_line(old[1], lines)
            del lines[start:end + 1]
            at = start
        else:
            at = common.last_line(cost, lines) + 1
        block = [' ' * indent + 'run-times:'] + [' ' * (indent + 2) + '- ' + row_text(r)
                                                  for r in rows]
    else:
        indent = entry.value[0][0].start_mark.column
        at = common.last_line(entry, lines) + 1
        block = ([' ' * indent + 'handoff-cost:', ' ' * (indent + 2) + 'run-times:']
                 + [' ' * (indent + 4) + '- ' + row_text(r) for r in rows])
    lines[at:at] = block
    return '\n'.join(lines), list_key, index


def write_run_times(lifecycle, session_id):
    """Copy this session's rows into the closing entry; True where the file changed."""
    rows = common.session_rows(session_id)
    first = lifecycle.read_bytes()
    text = first.decode('utf-8')
    before = yaml.safe_load(text)
    new_text, list_key, index = with_rows(text, session_id, rows)
    if yaml.safe_load(new_text) == before:
        return False
    expected = copy.deepcopy(before)
    expected[list_key][index].setdefault('handoff-cost', {})
    if expected[list_key][index]['handoff-cost'] is None:
        expected[list_key][index]['handoff-cost'] = {}
    expected[list_key][index]['handoff-cost']['run-times'] = rows

    def check(_old, written):
        after = yaml.safe_load(written)
        if after != expected:
            raise Refused(f'{lifecycle} does not parse to the lifecycle before plus the run-time '
                          'rows; every other key unchanged')
        if after[list_key][index]['handoff-cost']['run-times'] != rows:
            raise Refused(f'{lifecycle}: the run-time rows do not read back as the JSON rows')

    common.save_checked(lifecycle, first, new_text, check)
    return True


def head_title(repo):
    code, out, _err = common.git(repo, 'log', '-1', '--format=%s')
    return out.strip() if code == 0 else None


def committed_already(repo, rels, title, close_base):
    """The close commit this close already made in `repo`, or None. A commit titled with the close's title whose
    file list lies inside the claimed set: since the close base in this repository, where the
    stamps name it, and since the base the start stamp recorded for any other working tree; HEAD alone where none is
    recorded. The claimed set may hold more than the close commit did, since cost_block.py and session_log_entry.py
    write after it; so 'inside', not 'equal'."""
    if close_base:
        code, out, _err = common.git(repo, 'log', '--format=%H%x09%s', f'{close_base}..HEAD')
    else:
        code, out, _err = common.git(repo, 'log', '-1', '--format=%H%x09%s')
    if code != 0:
        return None
    for line in out.splitlines():
        sha, _tab, subject = line.partition('\t')
        if subject != title:
            continue
        code, files, _err = common.git(repo, 'show', '--name-only', '--format=', sha)
        listed = {f for f in files.splitlines() if f.strip()}
        if code == 0 and listed and listed <= set(rels):
            return sha
    return None


def base_for(stamps, repo):
    """The base the close's re-entry check searches from in `repo`: the close base in this working tree, the base
    recorded in `repository-bases` for any other, or None."""
    if Path(repo).resolve() == paths.REPO_ROOT.resolve():
        return stamps.get('close-base')
    return (stamps.get('repository-bases') or {}).get(Path(repo).resolve().as_posix())


def run(args):
    common.clock_now(args)
    session_id, _folder, _facts, data, stamps = common.read_close(need_facts=False)
    title, body = common.message_of(data)
    claims = records_common.present_set(data, session_id)
    held = common.recorded_tasks(data)
    lifecycle = records_common.record_of(claims, held[0], 'lifecycle') if held else None
    for repo in verify_claims.repositories(claims):
        rels = [c.rel() for c in claims if c.repo == repo]
        # A close run again whole after its close commit commits nothing here, even
        # where later steps have since changed claimed paths; backfill_sha.py commits those.
        done = committed_already(repo, rels, title, base_for(stamps, repo))
        if done:
            print(f'committed already: {repo}: {done[:8]} is "{title}" and holds only claimed paths '
                  '(re-entry); skipped')
            continue
        if not common.changed(repo, rels):
            if head_title(repo) == title:
                print(f'committed already: {repo}: HEAD is "{title}" and no claimed path differs '
                      '(re-entry); skipped')
                continue
            raise Refused(f'{repo}: no claimed path differs from HEAD, and HEAD is not this '
                          "close's commit; nothing to commit")
        if lifecycle is not None and lifecycle.repo == repo:
            if write_run_times(lifecycle.path, session_id):
                WROTE.append(lifecycle.path)
        common.commit(repo, rels, title, body)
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
