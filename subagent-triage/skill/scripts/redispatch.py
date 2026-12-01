#!/usr/bin/env python3
"""List a re-dispatch in a plan not yet closed.

    python3 redispatch.py --plan <file> --member <id> --brief <path> --reason <text> [--persona <name>]

It adds a re-dispatch to a plan not yet closed: a new entry under the member, with the next attempt, the new brief,
the reason and, where --persona is given, the persona; the rest copied from the member's last entry. It never
replaces an entry.

Refused, with exit 1 and the plan unchanged: a plan that cannot be read, is not a plan file or is closed; an empty
reason; a member the plan does not list; and a brief that is not an existing file by absolute path.

Output: one JSON object. Exit codes: 0 written; 1 refused. --help prints this text and exits 0; an argument it cannot
read exits 1.
"""

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import common  # noqa: E402


class Refused(Exception):
    pass


def redispatch(args):
    path = Path(args.plan)
    try:
        plan = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise Refused('the plan could not be read: %s' % exc)
    if not common.is_plan(plan):
        raise Refused('%s is not a plan file' % path)
    if plan.get('closed_at'):
        raise Refused('the plan was closed at %s: a closed plan takes no re-dispatch' % plan['closed_at'])
    if not common.text(args.reason):
        raise Refused('a re-dispatch gives its reason')
    entries = [entry for entry in plan['members'] if entry.get('member') == args.member]
    if not entries:
        raise Refused('the plan lists no member %s' % args.member)
    if not os.path.isabs(args.brief) or not Path(args.brief).is_file():
        raise Refused('the brief %s is not an existing file by absolute path' % args.brief)
    last = entries[-1]
    entry = dict((key, last[key]) for key in common.MEMBER_KEYS if key in last and key != 'redispatch_reason')
    entry.update(attempt=max(e.get('attempt', 1) for e in entries) + 1, brief=args.brief,
                 redispatch_reason=args.reason)
    if args.persona:
        entry['persona'] = args.persona
    plan['members'].append(entry)
    common.write_json(path, plan)
    return {'plan_file': str(path), 'entry': entry}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = common.parser(__doc__)
    for name in ('--plan', '--member', '--brief', '--reason'):
        parser.add_argument(name, required=True)
    parser.add_argument('--persona')
    args, code = common.read_arguments(parser, argv)
    if args is None:
        return code
    try:
        result = redispatch(args)
    except Refused as exc:
        return common.fail(1, str(exc))
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
