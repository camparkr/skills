#!/usr/bin/env python3
"""Write the plan file from the proposal the parent approved, before the first dispatch.

    python3 plan.py --proposal <file> --out <plan file> [--plan-request <id>] [--history <folder> ...]
                    [--main <folder>] [--ledger <folder>] [--session <id>]

It writes the plan file from the proposal the parent approved, a JSON object with these keys and no others:
`task`, `members`, `parallel`, `synthesiser`, and optionally `plan_request`, `hops`, `changes` and `restore`. Each
member entry holds `member`, `part`, `act_kind`, `persona`, `brief`, `repository` and `write_set`, and optionally
`attempt` and `redispatch_reason`, and nothing else: the plan is an input to the calls, not their record, so it holds
no effort, decision value, override or check result. The plan file has the fields of references/plan-format.md:
`plan_request` (--plan-request, else the proposal's, else a new id), `task`, `written_at` from the clock, `pattern`
(the set of its parts' kinds, sorted), `members`, `parallel`, `synthesiser`, `hops` (each with `cited` null) and
`changes`. With no `hops`, each member's return to the parent is a hop, `synthesis` for a member that writes the
synthesis and `return` for the rest.

The planner's hop. Where a plan request is given (--plan-request, or the proposal's), the script reads its unaided
effort file, `unaided-<plan request>.effort`, from the pending folder of the ledger (--ledger, else as the ledger skill
finds it) in whichever session holds it. Where the file does not mark the planner left out, the planner ran: the plan
lists his hop first, from the plan request to the parent, of kind `plan`, and where the file records a restore, a
change records it as restored, with its reason. Where the file marks him left out (planner.py's `left_out`), the plan
lists no such hop, and a change records it left out, naming the plan that marked his hop not cited. With no plan
request given, the planner did not run, and the plan lists no hop of his. A proposal's own hops never take the kind
`plan`, and the planner's hop is neither left out nor restored by the proposal: the effort file decides it.

A plan written in a worktree. --main names the checkout the plan's files come home to, the top folder of a git working
tree. Where it is given, each brief that lies in another working tree of the same repository, such as the worktree
the planner writes in, is recorded at the same path relative to --main's top folder: the path it has once its worktree
is merged. The brief must still exist where it was written. A brief in no working tree, or in --main's own, is
recorded as given.

Refused, with exit 1 and nothing written: a key the format does not hold; a member id a pending file's name cannot keep;
attempts that are not 1, 2, ... for each member, or an attempt after the first with no reason; a kind not in the
ledger's kinds.json; a brief that is not an existing file by absolute path; a write set that is neither `none` nor a
list of relative paths, or whose repository is `none` (or a read-only member's that is not); a parallel order that
does not hold each member once; a synthesiser that is neither `parent` nor a member; a hop naming no member; a change
lacking its part, what was proposed, what was chosen or why; an out path that already exists; a --main that is not a
git working tree's top folder; a brief in a working tree of another repository than --main's; a plan request
given for which the ledger holds no unaided effort file, or whose file cannot be read; and a member the parent kept
under the plan request given, by a kept record naming it or a pending triage file marked kept that names it, in the
session that holds the request's effort file; or, with no plan request, a member the parent kept in the session
--session names (else CLAUDE_CODE_SESSION_ID), by a kept record or a pending triage file marked kept, whatever request
it names: a kept part is no member of the plan. The output's `kept_check` says which check was made, or that none was,
with neither a plan request nor a session.

The next plan of a pattern: the most recent plan, by `closed_at`, found as a JSON file under the --history folders
(by default the out path's folder), that carries the same `pattern` and has been closed. Each hop that plan marked
`cited: false` is matched by its kind and the kinds of its two ends (`parent` for the parent); a hop of the new plan
that matches one is left out, and a change records it, unless the proposal's `restore` names it (`from`, `to`, `kind`)
with a reason, when it stays and a change records the restoring. A restore naming no hop that would be left out is
refused. A closed plan's planner's hop matches no member's hop.

Output: one JSON object, {"plan_file", "plan_request", "pattern", "left_out", "history_plan", "planner_hop",
"planner"}: `planner_hop` is the planner's hop the plan lists, or null, and `planner` says why. Exit codes: 0
written; 1 refused; 2 cannot run (the ledger skill's scripts not found). --help prints this text and exits 0; an
argument it cannot read exits 1.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import common  # noqa: E402

ID = common.ID
PLAN_KEYS = ('plan_request', 'task', 'members', 'parallel', 'synthesiser', 'hops', 'changes', 'restore')
MEMBER_KEYS = common.MEMBER_KEYS
MEMBER_REQUIRED = ('member', 'part', 'act_kind', 'persona', 'brief', 'repository', 'write_set')
HOP_KINDS = ('return', 'synthesis')
CHANGE_KEYS = ('part', 'proposed', 'chosen', 'reason')
NONE = 'none'
PARENT = 'parent'


class Refused(Exception):
    pass


def check_member(entry, known_kinds):
    if not isinstance(entry, dict):
        raise Refused('a member entry is not an object: %r' % (entry,))
    extra = sorted(set(entry) - set(MEMBER_KEYS))
    if extra:
        raise Refused('a member entry holds %s: the plan holds no value that belongs on a record' % ', '.join(extra))
    missing = [key for key in MEMBER_REQUIRED if key not in entry]
    if missing:
        raise Refused('member %s lacks %s' % (entry.get('member'), ', '.join(missing)))
    member = entry['member']
    if not isinstance(member, str) or not ID.match(member):
        raise Refused('the member id %r holds a character a pending file\'s name cannot keep' % (member,))
    for key in ('part', 'persona'):
        if not common.text(entry[key]):
            raise Refused('member %s has an empty %s' % (member, key))
    if entry['act_kind'] not in known_kinds:
        raise Refused('member %s: unknown kind %r; the kinds are %s' % (member, entry['act_kind'],
                                                                          ', '.join(known_kinds)))
    brief = entry['brief']
    if not isinstance(brief, str) or not os.path.isabs(brief) or not Path(brief).is_file():
        raise Refused('member %s: the brief %s is not an existing file by absolute path' % (member, brief))
    write_set, repository = entry['write_set'], entry['repository']
    if write_set == NONE:
        if repository != NONE:
            raise Refused('member %s writes nothing, so its repository is `none`, not %r' % (member, repository))
    elif isinstance(write_set, list) and write_set and all(common.text(p) and not os.path.isabs(p) for p in write_set):
        if not common.text(repository) or repository == NONE:
            raise Refused('member %s has a write set, so it names the repository the set lies in' % member)
    else:
        raise Refused('member %s: the write set is `none` or a list of paths relative to the repository: %r'
                      % (member, write_set))


def check_attempts(members):
    seen = {}
    for entry in members:
        attempt = entry.setdefault('attempt', 1)
        if isinstance(attempt, bool) or not isinstance(attempt, int):
            raise Refused('member %s: the attempt %r is not a whole number' % (entry['member'], attempt))
        expected = seen.get(entry['member'], 0) + 1
        if attempt != expected:
            raise Refused('member %s: attempt %d where %d comes next' % (entry['member'], attempt, expected))
        if attempt > 1 and not common.text(entry.get('redispatch_reason')):
            raise Refused('member %s: attempt %d gives no redispatch_reason' % (entry['member'], attempt))
        seen[entry['member']] = attempt
    return list(seen)


def check_order(proposal, ids):
    parallel = proposal.get('parallel')
    if not isinstance(parallel, list) or not all(isinstance(g, list) and g for g in parallel):
        raise Refused('the parallel order is a list of groups, each a list of member ids')
    listed = [member for group in parallel for member in group]
    unknown = sorted(set(listed) - set(ids))
    twice = sorted(set(m for m in listed if listed.count(m) > 1))
    absent = [member for member in ids if member not in listed]
    if unknown or twice or absent:
        raise Refused('the parallel order holds each member once: %s' % '; '.join(
            part for part in ('unknown %s' % ', '.join(unknown) if unknown else '',
                              'twice %s' % ', '.join(twice) if twice else '',
                              'missing %s' % ', '.join(absent) if absent else '') if part))
    synthesiser = proposal.get('synthesiser')
    if synthesiser != PARENT and synthesiser not in ids:
        raise Refused('the synthesiser is `parent` or a member id, not %r' % (synthesiser,))


def git_read(folder, *arguments):
    """git's standard output in `folder`, stripped, or None where git fails or prints nothing."""
    try:
        done = subprocess.run(['git', '-C', str(folder)] + list(arguments), capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    out = done.stdout.strip()
    return out if done.returncode == 0 and out else None


def common_dir(folder):
    found = git_read(folder, 'rev-parse', '--path-format=absolute', '--git-common-dir')
    return os.path.realpath(found) if found else None


def brought_home(members, main):
    """Record each member's brief at its path under `main`, where it lies in another working tree of the same
    repository (--main). Raises Refused for a --main that is not a working tree's top folder, or a brief in a working
    tree of another repository."""
    top = git_read(main, 'rev-parse', '--show-toplevel')
    if not top or os.path.realpath(top) != os.path.realpath(main):
        raise Refused('--main %s is not the top folder of a git working tree' % main)
    shared = common_dir(main)
    for entry in members:
        brief = entry['brief']
        tree = git_read(os.path.dirname(brief), 'rev-parse', '--show-toplevel')
        if not tree or os.path.realpath(tree) == os.path.realpath(main):
            continue
        if common_dir(tree) != shared:
            raise Refused('member %s: the brief %s lies in a working tree of another repository than --main %s'
                          % (entry['member'], brief, main))
        inside = os.path.relpath(os.path.realpath(brief), os.path.realpath(tree))
        entry['brief'] = os.path.join(os.path.abspath(main), inside)


def default_hops(ids, synthesiser):
    return [{'from': member, 'to': PARENT, 'kind': 'synthesis' if member == synthesiser else 'return', 'cited': None}
            for member in ids]


def check_hops(hops, ids):
    if not isinstance(hops, list):
        raise Refused('the hops are a list')
    out = []
    for hop in hops:
        if not isinstance(hop, dict) or set(hop) - {'from', 'to', 'kind', 'cited'}:
            raise Refused('a hop holds `from`, `to` and `kind` only: %r' % (hop,))
        if hop.get('from') not in ids or (hop.get('to') != PARENT and hop.get('to') not in ids) \
                or hop.get('kind') not in HOP_KINDS or hop.get('cited') is not None:
            raise Refused('a hop names a member, `parent` or a member, and a kind of %s, and is not yet cited: %r'
                          % (' or '.join(HOP_KINDS), hop))
        out.append({'from': hop['from'], 'to': hop['to'], 'kind': hop['kind'], 'cited': None})
    return out


def check_changes(changes):
    if not isinstance(changes, list):
        raise Refused('the changes are a list')
    for change in changes:
        if not isinstance(change, dict) or set(change) != set(CHANGE_KEYS) or not all(common.text(change[k])
                                                                                     for k in CHANGE_KEYS):
            raise Refused('a change holds its part, what was proposed, what was chosen and why, each as text: %r'
                          % (change,))
    return list(changes)


def end_kind(plan_members, member):
    if member == PARENT:
        return PARENT
    for entry in plan_members:
        if entry.get('member') == member:
            return entry.get('act_kind')
    return None


def signature(members, hop):
    return (hop.get('kind'), end_kind(members, hop.get('from')), end_kind(members, hop.get('to')))


def leave_out(hops, members, history, restore):
    """(the hops kept, the hops left out, the changes made). Raises Refused for a restore naming no left-out hop."""
    path, previous = history
    restore = restore or []
    if not isinstance(restore, list) or not all(isinstance(r, dict) and set(r) == {'from', 'to', 'kind', 'reason'}
                                                and common.text(r['reason']) for r in restore):
        raise Refused('each restore names a hop by `from`, `to` and `kind`, with a `reason`')
    if previous is None:
        if restore:
            raise Refused('a restore names a hop, but no closed plan of this pattern left one out')
        return hops, [], []
    dropped = set(signature(previous['members'], hop) for hop in previous['hops'] if hop.get('cited') is False)
    kept, left, changes, used = [], [], [], []
    for hop in hops:
        if signature(members, hop) not in dropped:
            kept.append(hop)
            continue
        named = [r for r in restore if (r['from'], r['to'], r['kind']) == (hop['from'], hop['to'], hop['kind'])]
        shown = 'hop %s to %s (%s)' % (hop['from'], hop['to'], hop['kind'])
        because = 'marked not cited when plan %s closed at %s (%s)' % (previous['plan_request'], previous['closed_at'],
                                                                        path)
        if named:
            used.append(named[0])
            kept.append(hop)
            changes.append({'part': hop['from'], 'proposed': 'left out: %s' % because, 'chosen': 'restored',
                            'reason': named[0]['reason']})
        else:
            left.append({'from': hop['from'], 'to': hop['to'], 'kind': hop['kind']})
            changes.append({'part': hop['from'], 'proposed': shown, 'chosen': 'left out', 'reason': because})
    stray = [r for r in restore if r not in used]
    if stray:
        raise Refused('a restore names a hop that is not left out: %s' % ', '.join(
            '%s to %s (%s)' % (r['from'], r['to'], r['kind']) for r in stray))
    return kept, left, changes


def planners_hop(request, ledger_folder):
    """(the planner's hop or None, why, the changes it makes) for the plan request `request`, from its unaided effort
    file. Raises Refused where the ledger holds no such file, or it cannot be read."""
    import ledger
    folder = ledger.ledger_folder(ledger_folder)
    try:
        path = common.find_effort_file(folder, request)
        data = common.read_effort_file(path) if path is not None else None
    except ValueError as exc:
        raise Refused(str(exc))
    if data is None:
        raise Refused('the ledger %s holds no unaided effort file for the plan request %s, so whether the planner '
                      'ran cannot be read: name the ledger with --ledger, or give the plan request planner.py issued'
                      % (folder, request))
    left, restore = data.get('left_out'), data.get('restore')
    if isinstance(left, dict):
        because = 'marked not cited when plan %s closed at %s (%s)' % (left.get('plan_request'),
                                                                       left.get('closed_at'), left.get('plan_file'))
        return None, 'left out: the effort file %s marks the planner left out, %s' % (path, because), [
            {'part': request, 'proposed': "the planner's hop to the parent (%s)" % common.PLAN_HOP,
             'chosen': 'left out', 'reason': because}]
    hop = {'from': request, 'to': PARENT, 'kind': common.PLAN_HOP, 'cited': None}
    if isinstance(restore, dict):
        if not common.text(restore.get('reason')):
            raise Refused('the effort file %s records a restore with no reason' % path)
        because = 'marked not cited when plan %s closed at %s (%s)' % (restore.get('plan_request'),
                                                                       restore.get('closed_at'),
                                                                       restore.get('plan_file'))
        return hop, 'restored: the effort file %s records a restore' % path, [
            {'part': request, 'proposed': "left out: the planner's hop, %s" % because, 'chosen': 'restored',
             'reason': restore.get('reason')}]
    return hop, 'ran: the effort file %s does not mark the planner left out' % path, []


def kept_members(request, ledger_folder, members, session=None):
    """The member entries of `members` the parent has kept, each 'member, attempt n'. Under the plan request `request`:
    a kept record naming the request, or a pending triage file marked kept that names it, in the session whose
    pending folder holds the request's unaided effort file. With no request, in the session `session`: a kept record
    or a pending triage file marked kept, whatever request it names, since a member and attempt name one part in a
    session. A kept part is no member of the plan."""
    import ledger
    folder = ledger.ledger_folder(ledger_folder)
    if request is not None:
        try:
            path = common.find_effort_file(folder, request)
        except ValueError as exc:
            raise Refused(str(exc))
        if path is None:
            return []
        pending_folder = path.parent
    else:
        pending_folder = Path(folder) / '.pending' / session
    named = (lambda row: common.named_request(row) == request) if request is not None else (lambda row: True)
    kept = set((row.get('member'), row.get('attempt')) for row in common.ledger_rows(folder, pending_folder.name)
               if row.get('record') == 'kept' and named(row))
    found = []
    for entry in members:
        pair = (entry['member'], entry.get('attempt', 1))
        pending = pending_folder / ('%s.json' % ledger.pending_name('triage-%s-%s' % pair))
        try:
            data = json.loads(pending.read_text(encoding='utf-8')) if pending.is_file() else None
        except (OSError, ValueError):
            data = None
        if pair in kept or (isinstance(data, dict) and 'kept' in data and named(data)):
            found.append('%s, attempt %s' % pair)
    return found


def write(args):
    try:
        proposal = json.loads(Path(args.proposal).read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise Refused('the proposal could not be read: %s' % exc)
    if not isinstance(proposal, dict):
        raise Refused('the proposal is not a JSON object')
    extra = sorted(set(proposal) - set(PLAN_KEYS))
    if extra:
        raise Refused('the proposal holds %s: the plan holds no value that belongs on a record' % ', '.join(extra))
    out = Path(args.out)
    if out.exists() or out.is_symlink():
        raise Refused('the plan file %s already exists: write a re-dispatch with `redispatch`' % out)
    if not common.text(proposal.get('task')):
        raise Refused('the proposal names no task')
    members = proposal.get('members')
    if not isinstance(members, list) or not members:
        raise Refused('the proposal lists no member')
    known = common.act_kinds()
    for entry in members:
        check_member(entry, known)
    ids = check_attempts(members)
    if args.main:
        brought_home(members, args.main)
    check_order(proposal, ids)
    request = args.plan_request or proposal.get('plan_request') or common.new_request_id()
    if not isinstance(request, str) or not ID.match(request):
        raise Refused('the plan request id %r holds a character a pending file\'s name cannot keep' % (request,))
    hops = check_hops(proposal['hops'], ids) if 'hops' in proposal else default_hops(ids, proposal['synthesiser'])
    changes = check_changes(proposal.get('changes', []))
    pattern = sorted(set(entry['act_kind'] for entry in members))
    folders = args.history or [str(out.parent)]
    history = common.last_closed(folders, pattern, exclude=out)
    hops, left, made = leave_out(hops, members, history, proposal.get('restore'))
    given = args.plan_request or proposal.get('plan_request')
    kept = kept_members(request, args.ledger, members) if given else []
    if kept:
        raise Refused('the plan lists %s, which the parent kept under the plan request %s: a kept part is no member '
                      'of the plan' % ('; '.join(kept), request))
    kept = kept_members(None, args.ledger, members, args.session) if not given and args.session else []
    if kept:
        raise Refused('the plan lists %s, which the parent kept in session %s: a kept part is no member of the plan'
                      % ('; '.join(kept), args.session))
    mine, why, noted = planners_hop(request, args.ledger) if given else (
        None, 'none: no plan request was given, so the planner did not run', [])
    hops = ([mine] if mine else []) + hops
    plan = {'plan_request': request, 'task': proposal['task'], 'written_at': common.stamp(), 'pattern': pattern,
            'members': [dict((key, entry[key]) for key in MEMBER_KEYS if key in entry) for entry in members],
            'parallel': proposal['parallel'], 'synthesiser': proposal['synthesiser'], 'hops': hops,
            'changes': changes + made + noted}
    try:
        common.write_json(out, plan, exclusive=True)
    except FileExistsError:
        raise Refused('the plan file %s already exists' % out)
    return {'plan_file': str(out), 'plan_request': request, 'pattern': pattern, 'left_out': left,
            'history_plan': history[0], 'planner_hop': mine, 'planner': why,
            'kept_check': ('under the plan request %s' % request if given else 'in session %s' % args.session
                           if args.session else 'not made: no plan request and no session')}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = common.parser(__doc__)
    parser.add_argument('--proposal', required=True)
    parser.add_argument('--out', required=True)
    parser.add_argument('--plan-request')
    parser.add_argument('--history', action='append')
    parser.add_argument('--main')
    parser.add_argument('--ledger')
    parser.add_argument('--session')
    args, code = common.read_arguments(parser, argv)
    if args is None:
        return code
    args.session = args.session or os.environ.get('CLAUDE_CODE_SESSION_ID')
    try:
        result = write(args)
    except Refused as exc:
        return common.fail(1, str(exc))
    except common.CannotRun as exc:
        return common.fail(2, str(exc))
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
