#!/usr/bin/env python3
"""Write the planner's own pending file and the parent's unaided effort for each piece, before the planner is dispatched.

    python3 planner.py --ledger <folder> --session <id> --effort <piece>=<level> [--effort <piece>=<level> ...]

It writes the planner's own pending file, <ledger>/.pending/<session>/planner-<plan-request-id>.json, before the
planner is dispatched, and prints the new plan-request id. The planner's brief names that id, standing alone; the
ledger's capture then records the dispatch as the planner's own and removes the file. Its name is its whole content
to the capture; it holds the id and the time it was written.

Beside it, it writes the parent's unaided effort file, <ledger>/.pending/<session>/unaided-<plan-request-id>.effort:
for each piece of the delegation --effort names, the level the parent would give it unaided, each stamped from the
clock as it is written, so every stamp precedes the planner's dispatch. A piece is named as the parent hands the
delegation over, by letters, digits, '.', '_' and '-'; the level is one of low, medium, high, xhigh and max.
decide.py reads a part's unaided level from this file, by --plan-request and --piece, so the planner can ask a part's
decisions without the parent. Every file the ledger's captures read or remove in that folder ends in `.json`; this
one ends in `.effort`, so no capture takes it or removes it.

Output: one JSON object. Exit codes: 0 written; 1 refused (no --effort, a piece named twice, a piece name or level
it cannot keep); 2 cannot run (the ledger skill's scripts not found). --help prints this text and exits 0; an argument
it cannot read exits 1.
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


def planner(args):
    pieces = pieces_of(args.effort)
    common.ledger_scripts()
    import ledger
    request = common.new_request_id()
    root = Path(ledger.ledger_folder(args.ledger))
    folder = root / '.pending' / ledger.pending_name(args.session)
    folder.mkdir(parents=True, exist_ok=True)
    efforts = common.effort_file(root, args.session, request)
    stamped = dict((piece, common.stamped(level)) for piece, level in pieces)
    common.write_json(efforts, {'plan_request': request, 'pieces': stamped}, exclusive=True)
    path = folder / ('%s.json' % ledger.pending_name(common.PLANNER_PREFIX + request))
    common.write_json(path, {'plan_request': request, 'written_at': common.stamp()}, exclusive=True)
    return {'plan_request': request, 'pending_file': str(path), 'effort_file': str(efforts),
            'effort_unaided': stamped,
            'name_in_brief': 'name %s, standing alone, in the planner\'s brief' % request}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = common.parser(__doc__)
    parser.add_argument('--ledger')
    parser.add_argument('--session', required=True)
    parser.add_argument('--effort', action='append')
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
