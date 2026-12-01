#!/usr/bin/env python3
"""Plan a writer's merge: which paths of its worktree may come home, read from the ledger and the worktree.

    python3 merge_plan.py --call <call id> --worktree <folder> [--main <folder>] [--session <id>] [--ledger <folder>]

It reads the ledger and the member's worktree and prints which of its paths may come home without
asking: a writer's worktree is merged, path by path, only when its return records every check `pass` or
`not_applicable`; a `fail`, `not_checkable` or `unrecorded` result, or no return, means its merge is asked for in
chat. A path is merged only where the main checkout's state of it still equals the baseline's; where another session
has changed it since, that path is not merged and the parent asks. A merge is committed by path and never pushed. The
plan changes nothing: the merge and its commit are the parent's acts.

The ledger folder is --ledger, else the ledger skill's own rule: SUBAGENT_LEDGER_DIR, which the parent's shell does not
have, then <git top>/.subagent-ledger. Where that folder holds no ledger file for the session, the plan cannot run,
and says which folder it read and, where --ledger was left out, to give it.

All of that holds where the setting commit_without_asking, in the ledger folder's config.json, is on (call_context.
commit_without_asking()). Where it is off, the public default, the plan lists no path under `merge`: every path is
under `ask`, its reason naming the setting beside any reason given above, and `ask_all` and `commit` say to ask the
user before any path is merged or committed.

Exit codes: 0 with a plan; 1 refused on its input; 2 cannot run. --help prints this text and exits 0; an argument it
cannot read exits 1.
"""

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import arguments  # noqa: E402
import call_context as cc  # noqa: E402
import results  # noqa: E402

PASSED = (cc.PASS, cc.NOT_APPLICABLE)
COMMIT_OFF = 'by path, once the user says yes: ask the user before you merge or commit any path'
SETTING_OFF = 'commit_without_asking is off in the ledger folder\'s config.json, so no path comes home without asking'


def blob(root, commit, path):
    """The git object id of `path` at `commit`, or None where it did not exist there."""
    out, problem = cc.git(root, 'rev-parse', '--verify', '--quiet', '%s:%s' % (commit, path))
    return out.strip() if out and not problem else None


def file_blob(root, path):
    full = Path(root) / path
    if not full.is_file():
        return None
    out, problem = cc.git(root, 'hash-object', '--', str(full))
    return out.strip() if out and not problem else None


def merge_plan(folder, session, call_id, worktree, main, named=True):
    """The plan. `named` says whether --ledger named `folder`."""
    if not (Path(folder) / ('%s.jsonl' % session)).is_file():
        raise CannotRun('the ledger folder %s holds no ledger file for session %s%s' % (
            folder, session, '' if named else ': --ledger was left out, so that is the folder the ledger skill\'s '
                                               'own rule gives. Give the ledger folder with --ledger'))
    records, problem = results.rows(folder, session)
    if problem:
        raise CannotRun(problem)
    on = cc.commit_without_asking(folder)
    plan = {'call_id': call_id, 'merge': [], 'ask': [], 'ask_all': None, 'commit': cc.COMMIT_ON if on else COMMIT_OFF,
            'push': 'never under this plan: a push needs the user\'s word'}
    back = [r for r in records if r.get('record') == 'return' and r.get('call_id') == call_id]
    sent = results.dispatch_of(records, call_id)
    if sent is None:
        raise Refused('the ledger holds no dispatch record for call %s' % call_id)
    baseline = sent.get('baseline')
    if not (isinstance(baseline, dict) and isinstance(baseline.get('commit'), str)):
        raise Refused('call %s is no writer: its dispatch record carries no baseline' % call_id)
    commit = baseline['commit']
    if not back:
        plan['ask_all'] = 'no return record for the call: its results are not all on the record'
    else:
        entries = back[-1].get('check_results')
        entries = entries if isinstance(entries, list) else []
        if not entries:
            plan['ask_all'] = 'its return carries no check result'
        for entry in entries:
            if isinstance(entry, str):
                plan['ask_all'] = 'its return carries %s' % entry
                break
            checks = entry.get('checks') if isinstance(entry.get('checks'), list) else None
            if checks is None:
                plan['ask_all'] = 'its return carries a check run that could not finish: %s' % entry.get('result')
                break
            bad = [c for c in checks if c.get('result') not in PASSED]
            if bad:
                plan['ask_all'] = 'its return records %s' % '; '.join(
                    'check %s %s' % (c.get('check'), results.shown(c)) for c in bad)
                break
    tracked, problem = cc.git(worktree, 'diff', '--name-only', '--no-renames', '-z', commit)
    if problem is None:
        untracked, problem = cc.git(worktree, 'ls-files', '--others', '--exclude-standard', '-z')
    if problem:
        raise CannotRun('the worktree could not be read against its baseline: %s' % problem)
    paths = sorted(set(name for name in (tracked + untracked).split('\0') if name))
    if plan['ask_all']:
        plan['ask'] = [{'path': path, 'why': plan['ask_all']} for path in paths]
    else:
        for path in paths:
            if blob(main, commit, path) == file_blob(main, path):
                plan['merge'].append(path)
            else:
                plan['ask'].append({'path': path, 'why': 'the main checkout changed it after the baseline %s'
                                    % commit[:12]})
    if not on:
        asked = [{'path': entry['path'], 'why': '%s; %s' % (entry['why'], SETTING_OFF)} for entry in plan['ask']]
        asked += [{'path': path, 'why': SETTING_OFF} for path in plan['merge']]
        plan['ask'] = sorted(asked, key=lambda entry: entry['path'])
        plan['merge'] = []
        plan['ask_all'] = '; '.join(reason for reason in (plan['ask_all'], SETTING_OFF) if reason)
    return plan


class Refused(Exception):
    pass


class CannotRun(Exception):
    pass


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = arguments.parser(__doc__)
    parser.add_argument('--call', required=True)
    parser.add_argument('--worktree', required=True)
    parser.add_argument('--main')
    parser.add_argument('--session')
    parser.add_argument('--ledger')
    args, code = arguments.read(parser, argv)
    if args is None:
        return code
    session = args.session or os.environ.get('CLAUDE_CODE_SESSION_ID') or os.environ.get('SUBAGENT_LEDGER_SESSION')
    if not session:
        print('merge_plan: cannot run: no session id (give --session)', file=sys.stderr)
        return 2
    folder = cc.ledger.ledger_folder(args.ledger)
    main_root = args.main
    if not main_root:
        out, problem = cc.git(os.getcwd(), 'rev-parse', '--show-toplevel')
        if problem:
            print('merge_plan: cannot run: %s' % problem, file=sys.stderr)
            return 2
        main_root = out.strip()
    try:
        plan = merge_plan(folder, session, args.call, args.worktree, main_root, named=bool(args.ledger))
    except Refused as exc:
        print('merge_plan: refused: %s' % exc, file=sys.stderr)
        return 1
    except CannotRun as exc:
        print('merge_plan: cannot run: %s' % exc, file=sys.stderr)
        return 2
    print(json.dumps(plan, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
