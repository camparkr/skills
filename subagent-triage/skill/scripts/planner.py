#!/usr/bin/env python3
"""Write the planner's own pending file and the parent's unaided effort and kind for each piece, before the planner is
dispatched, unless the last closed plan of the pattern those kinds make marked the planner's hop not cited.

    python3 planner.py --ledger <folder> --session <id> --history <folder> [--history <folder> ...]
                       --effort <piece>=<level> --kind <piece>=<kind> [--effort ... --kind ...] [--restore <reason>]

It writes the planner's own pending file, <ledger>/.pending/<session>/planner-<plan-request-id>.json, before the
planner is dispatched, and prints the new plan-request id. The planner's brief names that id, standing alone; the
ledger's capture then records the dispatch as the planner's own and removes the file, unless the gate refused the call.
Its name is its whole content to the capture; it holds the id and the time it was written.

Beside it, it writes the parent's unaided effort file, <ledger>/.pending/<session>/unaided-<plan-request-id>.effort:
for each piece of the delegation --effort names, the level the parent would give it unaided, each stamped from the
clock as it is written, so every stamp precedes the planner's dispatch; and, under `kinds`, the act kind --kind names
for each piece. A piece is named as the parent hands the delegation over, by letters, digits, '.', '_' and '-'; the
level is one of low, medium, high, xhigh and max; the kind is one of the ledger's kinds.json. Each piece --effort
names takes one --kind, and --kind names no other piece. decide.py reads a part's unaided level from this file, by
--plan-request and --piece, so the planner can ask a part's decisions without the parent. Every file the ledger's
captures read or remove in that folder ends in `.json`; this one ends in `.effort`, so no capture takes it or removes
it.

**The next delegation of a pattern.** The pattern is the set of the kinds named, sorted. The script finds the most
recent closed plan of that pattern under the --history folders, as plan.py finds one, subfolders included. Where that
plan marked the planner's hop (kind `plan`) not cited, and no --restore is given, it writes no planner's pending file.
It still issues the plan request and writes the effort file, with `left_out`: that plan's file, plan request and
`closed_at`, stamped; and it says so. The parent then divides the delegation itself, under that plan request, and
writes the plan with plan.py, which then lists no planner's hop. With --restore and its reason the planner runs: the
effort file records `restore` (the reason and that plan, stamped), and plan.py carries it among the plan's changes. A
restore where no such plan left the planner out is refused. A closed plan with no planner's hop left him out of
nothing.

Output: one JSON object. Exit codes: 0 written, the planner run or left out; 1 refused (no --effort, a piece named
twice, a piece name, level or kind it cannot keep, a piece with no kind or a kind for no piece, a restore with no
reason or with nothing to restore); 2 cannot run (the ledger skill's scripts not found). --help prints this text and
exits 0; an argument it cannot read exits 1.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import common  # noqa: E402


class Refused(Exception):
    pass


def pieces_of(given):
    """[(piece, level)] from the --effort values, in the order given, or Refused."""
    if not given:
        raise Refused('name the unaided effort for each piece of the delegation, with --effort <piece>=<level>')
    out, seen = [], set()
    for value in given:
        piece, sign, level = value.partition('=')
        piece, level = piece.strip(), level.strip()
        if not sign or not common.ID.match(piece):
            raise Refused('--effort %r is not <piece>=<level> with a piece named by letters, digits, \'.\', \'_\' '
                          'and \'-\'' % value)
        if level not in common.LEVELS:
            raise Refused('--effort %r: unknown level %r: the levels are %s' % (value, level,
                                                                                 ', '.join(common.LEVELS)))
        if piece in seen:
            raise Refused('the piece %r is named twice' % piece)
        seen.add(piece)
        out.append((piece, level))
    return out


def kinds_of(given, pieces, known):
    """{piece: kind} from the --kind values, one for each piece --effort names, or Refused."""
    out = {}
    for value in given or []:
        piece, sign, kind = value.partition('=')
        piece, kind = piece.strip(), kind.strip()
        if not sign or not common.ID.match(piece):
            raise Refused('--kind %r is not <piece>=<kind> with a piece named by letters, digits, \'.\', \'_\' '
                          'and \'-\'' % value)
        if kind not in known:
            raise Refused('--kind %r: unknown kind %r: the kinds are %s' % (value, kind, ', '.join(known)))
        if piece in out:
            raise Refused('the piece %r is given a kind twice' % piece)
        if piece not in pieces:
            raise Refused('--kind %r names a piece --effort does not name' % value)
        out[piece] = kind
    missing = [piece for piece in pieces if piece not in out]
    if missing:
        raise Refused('name the kind of each piece with --kind <piece>=<kind>: %s has no kind' % ', '.join(missing))
    return dict((piece, out[piece]) for piece in pieces)


def planner(args):
    pieces = pieces_of(args.effort)
    common.ledger_scripts()
    import ledger
    kinds = kinds_of(args.kind, [piece for piece, _ in pieces], common.act_kinds())
    restore = args.restore
    if restore is not None and not common.text(restore):
        raise Refused('a restore gives its reason: --restore <reason>')
    pattern = sorted(set(kinds.values()))
    history, previous = common.last_closed(args.history, pattern)
    locked = common.planner_not_cited(previous)
    if restore is not None and not locked:
        raise Refused('a restore names the planner, but no closed plan of the pattern %s marked his hop not cited, '
                      'so nothing left him out' % ', '.join(pattern))
    request = common.new_request_id()
    root = Path(ledger.ledger_folder(args.ledger))
    folder = root / '.pending' / ledger.pending_name(args.session)
    folder.mkdir(parents=True, exist_ok=True)
    efforts = common.effort_file(root, args.session, request)
    stamped = dict((piece, common.stamped(level)) for piece, level in pieces)
    data = {'plan_request': request, 'pieces': stamped, 'kinds': kinds}
    named = None
    if locked:
        named = {'plan_file': history, 'plan_request': previous.get('plan_request'),
                 'closed_at': previous.get('closed_at')}
        if restore is not None:
            data['restore'] = dict(named, reason=restore.strip(), stamped_at=common.stamp())
        else:
            data['left_out'] = dict(named, stamped_at=common.stamp())
    common.write_json(efforts, data, exclusive=True)
    result = {'plan_request': request, 'effort_file': str(efforts), 'effort_unaided': stamped, 'kinds': kinds,
              'pattern': pattern, 'history_plan': history}
    because = 'the last closed plan of the pattern %s, %s (plan request %s, closed at %s), marked the planner\'s ' \
              'hop not cited' % (', '.join(pattern), history, named['plan_request'], named['closed_at']) \
        if named else None
    if locked and restore is None:
        result.update(pending_file=None, left_out=data['left_out'],
                      planner='left out: %s, and no restore was given. Divide the delegation yourself under plan '
                              'request %s: ask each part\'s decisions with decide.py --plan-request %s, write each '
                              'brief, and write the plan with plan.py --plan-request %s before the first dispatch'
                              % (because, request, request, request))
        return result
    path = folder / ('%s.json' % ledger.pending_name(common.PLANNER_PREFIX + request))
    common.write_json(path, {'plan_request': request, 'written_at': common.stamp()}, exclusive=True)
    result.update(pending_file=str(path),
                  planner='restored, with its reason: %s' % because if restore is not None else 'runs',
                  name_in_brief='name %s, standing alone, in the planner\'s brief' % request)
    if restore is not None:
        result['restore'] = data['restore']
    return result


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = common.parser(__doc__)
    parser.add_argument('--ledger')
    parser.add_argument('--session', required=True)
    parser.add_argument('--effort', action='append')
    parser.add_argument('--kind', action='append')
    parser.add_argument('--history', action='append', required=True)
    parser.add_argument('--restore')
    args, code = common.read_arguments(parser, argv)
    if args is None:
        return code
    try:
        result = planner(args)
    except Refused as exc:
        return common.fail(1, str(exc))
    except common.CannotRun as exc:
        return common.fail(2, str(exc))
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
