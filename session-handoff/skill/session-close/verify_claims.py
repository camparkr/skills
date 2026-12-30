#!/usr/bin/env python3
"""Check the close's claimed files before anything is committed; write nothing.

    python3 verify_claims.py [--clock <ISO 8601>]

    exit 0    every check passed; the claimed set printed
    exit 1    refused: a claimed .yaml or .yml file that does not parse; reviewer-manifest
              misshapen, naming another session or not complete; a files-written list in a form
              the reader does not take, or none at all; a
              conflict in a repository of the claimed set (listed); a claimed path missing (named
              with its claimant) or in no repository; a kickoff pointer naming a missing file or a
              form no rule reads; okf_validate.py refusing a claimed .md (its output printed); an
              id minted this close that the fetched tip also holds (a duplicate); a task with no
              lifecycle or envelope in the set, or more than one; a claimed path under
              CONSTITUTION_DIR (named with its claimant); where m7-discovered is
              true, the reviewer dispatch's hollow-pass: line absent or unreadable, a part of it that names no
              file, a file it names unclaimed, or a deferral naming no postbox site (the
              hollow-pass gate); or --clock without
              CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-input.yaml, no close base, a failed
              `git fetch origin` (the repository and git's message named), or any unexpected
              error, as one line with no traceback
    exit 3    a declared absence: no session id

The claimed set, which the later scripts import (`records_common.claimed_set`): every path on each manifest's
`files-written:` line, the value split on `; ` outside brackets and each item's trailing
parenthesised note removed, its brackets matched by balance; then every path in the
`wrote` field of this session's run-time rows. A relative path
is read against the repository's root, or from the workspace root in the form
`projects/<repo>/…`; a manifest path outside the workspace root is refused; every path is
resolved; its repository is `git -C <its folder> rev-parse --show-toplevel`, a worktree being
a repository of its own here, committed and pushed on its own branch. Close briefs (`*-close-brief-*.md`) are never in
the set. A path under CONSTITUTION_DIR is refused as the set is read, naming it and its
claimant, before any other check, since no close changes the constitution. A task's lifecycle is the one claimed path
that `records_common.is_record_path` reads as it: `<task-id>/lifecycle.yaml` under this repository's task folder, or
`<task-id>.yaml` in a project's `lifecycles` folder; its envelope likewise, with `envelope.yaml` and `envelopes`.

The hollow-pass gate runs next, before the fetch: where the
input's `m7-discovered` is true, the reviewer dispatch's `hollow-pass:` line is read and checked against the set;
see `check_hollow_pass`.

In order: (1) `git fetch origin` in every repository of the set, then any conflict stops the close;
(2) every claimed path exists; (3) each kickoff pointer of an entry `queue_upsert.py` writes is null
or names a file; (4) `okf_validate.py` once on every claimed `.md`; (5) no id minted this close is a
duplicate of one on the fetched tip, for the stores in `STORES`.

Each run records its run time through `run_record.py`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'verify_claims.py'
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
    from pathlib import Path

    import yaml

    import queue_common
    import close_common as common
    import paths
    import records_common as records
    import run_record
    from close_stamp import Absent, CannotRun, Refused, child_env, child_text
    import handoff_items
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote, in the order written, for its run-time row.
WROTE = []

DESCRIPTION = "Check the close's claimed files before anything is committed; write nothing."
CONFLICTS = ('DD', 'AU', 'UD', 'UA', 'DU', 'AA', 'UU')
IN_PROGRESS = ('MERGE_HEAD', 'rebase-merge', 'rebase-apply')


# The hollow-pass gate.
HOLLOW_PASS = 'hollow-pass'
OUTCOME = re.compile(r'^(?P<outcome>made|deferred)\s*[—–-]\s*(?P<rest>.*)$')
NOT_MADE = 'hollow-pass correction required but not made'


def postbox_sites(text):
    """Each role's open postbox a text names, `<roles-dir>/<group>/<role>/postbox/open.md`."""
    if not paths.named('ROLES_DIR'):
        return []
    roles = r'[\\/]'.join(re.escape(part) for part in paths.relative('ROLES_DIR'))
    return re.findall(rf'[^\s;,()`]*{roles}[\\/][a-z-]+[\\/][a-z-]+[\\/]postbox[\\/]open\.md', text)


def hollow_pass_named(data):
    """(outcome, [path]) from the reviewer dispatch's `hollow-pass:` line where the input's `m7-discovered` is true;
    None where it is not. Refused where the line is absent or reads as
    neither outcome; where `made` names no file, or names a part that is no file; or where a
    deferral names no postbox site. Each part of `made` is read as files-written's are: split on
    '; ' outside brackets, a trailing bracketed note removed, a list of several files in one folder
    split; a part that then names no file is refused as such, quoted, saying where its words belong: a sentence beside
    the paths would otherwise read as a path no one claimed.
    reviewer-manifest's shape is checked first by manifests(). check_hollow_pass() and
    close_input_check.py --after-reviewer both call it."""
    if data.get('m7-discovered') is not True or not common.keeps_memory():
        return None
    name = paths.reviewer()
    text = records.manifest_given(data)['manifest']
    value = records.manifest_value(text, HOLLOW_PASS)
    if value is None:
        raise Refused(f'{NOT_MADE}: m7-discovered is true and the {name} dispatch\'s manifest carries no '
                      f'hollow-pass: line; the {name} dispatch declares `hollow-pass: made — <files>` or '
                      '`hollow-pass: deferred — <each site and whether it applies>`')
    match = OUTCOME.match(value)
    if not match:
        raise Refused(f'{NOT_MADE}: the {name} dispatch\'s hollow-pass: line reads {value!r}, which is neither '
                      '`made — <files>` nor `deferred — <each site and whether it applies>`')
    outcome, rest = match.group('outcome'), match.group('rest').strip()
    if outcome == 'made':
        parts = records.item_paths(records.outside_brackets(rest))
        if not parts:
            raise Refused(f'{NOT_MADE}: the {name} dispatch\'s `hollow-pass: made` names no file; it names the '
                          "correction note's, the gotchas entry's, the worked example's and the "
                          "roles' memory files")
        prose = [p for p in parts if not common.repo_file(p).is_file()]
        if prose:
            raise Refused(f'{NOT_MADE}: the {name} dispatch\'s `hollow-pass: made` line holds '
                          + '; '.join(f'{p!r}, which names no file' for p in prose)
                          + f". The line takes paths only, separated by '; ', each a file the {name} dispatch wrote; any "
                            "explanation belongs on the manifest's notes: line")
        named = [common.repo_file(p) for p in parts]
    else:
        named = [common.repo_file(p) for p in postbox_sites(rest)]
        if not named:
            raise Refused(f'{NOT_MADE}; the deferral names no postbox site '
                          f'({paths.text("ROLES_DIR")}/<group>/<role>/postbox/open.md), so there is no deferral '
                          f'flag {paths.user()} can see')
    return outcome, named


def check_hollow_pass(data, claims):
    """The hollow-pass gate: a correction to how checks are made must reach every file it names.
    Where the input's `m7-discovered` is true, the reviewer's manifest carries one line, `hollow-pass:
    made — <path>; <path>; …` or `hollow-pass: deferred — <each site and whether it applies>`.
    Refused where hollow_pass_named() refuses the line, or where a file it
    names is not in the claimed set. The reviewer dispatch judges whether the correction is whole; this checks what
    is mechanical. Where `m7-discovered` is not true, nothing is read and a stray line is ignored."""
    # claimed_set has checked reviewer-manifest's shape already.
    found = hollow_pass_named(data)
    if found is None:
        return
    outcome, named = found
    held = {c.path for c in claims}
    missing = [p for p in named if p not in held]
    if missing:
        raise Refused(f'{NOT_MADE}: ' + '; '.join(
            f'{p.as_posix()} is named on the {paths.reviewer()} dispatch\'s hollow-pass: line but not claimed by any '
            'manifest or run-time row' for p in missing))
    if outcome == 'made':
        print(f'hollow-pass: made, {len(named)} files named, each claimed')
    else:
        print(f'hollow-pass: deferred, postbox site{"s" if len(named) > 1 else ""} '
              + ', '.join(p.as_posix() for p in named) + ' claimed')


def repositories(claims):
    """The repositories of the set, this repository first, the rest in name order."""
    found = sorted({c.repo for c in claims if c.repo is not None},
                   key=lambda r: (r != paths.REPO_ROOT.resolve(), str(r)))
    return found


def fetch_and_conflicts(repos):
    for repo in repos:
        if not common.has_origin(repo):
            print(f'fetch: {repo} has no remote named origin; not fetched')
            continue
        code, _out, err = common.git(repo, 'fetch', 'origin')
        if code != 0:
            raise CannotRun(f'git fetch origin in {repo} exited {code}: {err}')
    found = []
    for repo in repos:
        code, out, err = common.git(repo, 'status', '--porcelain=v1')
        if code != 0:
            raise CannotRun(f'git status in {repo} exited {code}: {err}')
        for line in out.splitlines():
            if line[:2] in CONFLICTS:
                found.append(f'{repo}: {line}')
        for name in IN_PROGRESS:
            code, out, _err = common.git(repo, 'rev-parse', '--git-path', name)
            where = Path(out.strip())
            where = where if where.is_absolute() else repo / where
            if code == 0 and where.exists():
                found.append(f'{repo}: {name} exists (a merge or rebase in progress)')
    if found:
        raise Refused('conflicts, before anything else runs:\n  ' + '\n  '.join(found))


def check_exist(claims):
    records.check_present(claims)
    for claim in claims:
        if claim.repo is None:
            raise Refused(f'claimed path in no repository: {claim.path}')


def check_parse(claims):
    """Every claimed .yaml or .yml file parses, so a broken
    record is refused here, naming the file and the parser's line, and never reaches a commit."""
    found = []
    for claim in claims:
        if claim.path.suffix not in ('.yaml', '.yml'):
            continue
        try:
            yaml.safe_load(claim.path.read_text(encoding='utf-8'))
        except yaml.YAMLError as exc:
            mark = getattr(exc, 'problem_mark', None)
            where = f'line {mark.line + 1}' if mark is not None else 'an unknown line'
            problem = getattr(exc, 'problem', None) or str(exc).split('\n')[0]
            found.append(f'{claim.path} does not parse as YAML at {where}: {problem} (claimed by '
                         f'{", ".join(claim.claimants)})')
    if found:
        raise Refused('claimed records that do not parse:\n  ' + '\n  '.join(found))


def check_pointers(data, facts):
    """(3) Each kickoff pointer of an entry queue_upsert.py writes: null, or a file that exists."""
    tasks = list(data.get('held-task-ids') or [])
    follow = data.get('follow-on-task-id')
    if follow and follow not in tasks:
        tasks.append(follow)
    tasks += [i['task-id'] for i in facts.get('completed-on-ruling') or []]
    entries = {e['fields']['task-id']: e for e in
               queue_common.queue_entries(queue_common.queue_text())}
    for task in tasks:
        if task not in entries:
            raise Refused(f'kickoff pointer: {task}: no queue entry')
        pointer = queue_common.unquote(entries[task]['fields'].get('kickoff'))
        if pointer is None:
            continue
        where = handoff_items.pointer_file(pointer)
        if where is None:
            raise Refused(f'kickoff pointer: {task}: {pointer} is in no form a rule reads')
        if not where.is_file():
            raise Refused(f'kickoff pointer: {task}: {pointer} names no file ({where})')


def check_validation(claims):
    if not common.runs('validation'):
        return
    files = [str(c.path) for c in claims if c.path.suffix == '.md']
    if not files:
        print('validation: no claimed .md')
        return
    try:
        done = subprocess.run([sys.executable, str(paths.OKF_VALIDATE)] + files,
                              cwd=str(paths.REPO_ROOT), capture_output=True, env=child_env())
    except OSError as exc:
        raise CannotRun(f'okf_validate.py could not be started: {exc}')
    said = child_text(done.stdout + done.stderr).strip()
    if done.returncode != 0:
        raise Refused(f'okf_validate.py exited {done.returncode} on the claimed .md files:\n{said}')
    print(f'validation: okf_validate.py exit 0 on {len(files)} claimed .md files')


def check_duplicates(figure, close_base, claims, data, session_id):
    code, branch, err = common.git(paths.REPO_ROOT, 'symbolic-ref', '--short', 'HEAD')
    branch = branch.strip()
    tip = f'refs/remotes/origin/{branch}'
    for claim in claims:
        if claim.path.name == 'lessons.md' and claim.repo != paths.REPO_ROOT.resolve():
            print(f'ids: {claim.path}: a project lessons file, not checked')
    if code != 0:
        print(f'ids: no branch ({err}); not checked')
        return
    code, _out, _err = common.git(paths.REPO_ROOT, 'rev-parse', '--verify', '--quiet', tip)
    if code != 0:
        print(f'ids: no fetched tip for {branch}; not checked')
        return
    # A re-run after this close's own commit reached origin: where the fetched tip is in HEAD's history, every id
    # the tip holds is one this close's own history holds, so none is another session's.
    code, _out, _err = common.git(paths.REPO_ROOT, 'merge-base', '--is-ancestor', tip, 'HEAD')
    if code == 0:
        print(f'ids: {tip} is in HEAD\'s history; no other session\'s id to collide with')
        return
    stores = records.store_files(figure)
    minted = records.minted_ids(figure, close_base, stores)
    duplicates = []
    for rel, pattern in stores:
        on_tip = records.ids_at(tip, rel, pattern) - records.ids_at(close_base, rel, pattern)
        for found in sorted(minted.get(rel, set()) & on_tip):
            duplicates.append(f'{found} in {rel}')
    if duplicates:
        raise Refused('ids minted this close that the fetched tip also holds (renumbering is a '
                      f'{paths.reviewer()} re-dispatch): ' + '; '.join(duplicates))
    print(f'ids: no duplicate against {tip}')


def run(args):
    common.clock_now(args)
    session_id, _folder, facts, data, stamps = common.read_close()
    close_base = stamps.get('close-base')
    if not close_base:
        raise CannotRun('close-stamps.yaml holds no close-base')
    claims = records.claimed_set(data, session_id)
    check_hollow_pass(data, claims)
    fetch_and_conflicts(repositories([c for c in claims if c.repo is not None]))
    check_exist(claims)
    check_parse(claims)
    check_pointers(data, facts)
    check_validation(claims)
    check_duplicates(str(data.get('invoking-figure') or '').strip(), str(close_base), claims, data,
                     session_id)
    for claim in claims:
        print(f'claimed: {claim.path} ({", ".join(claim.claimants)})')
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
