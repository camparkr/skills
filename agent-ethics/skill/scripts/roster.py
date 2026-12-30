#!/usr/bin/env python3
"""The roster, printed a part at a time, so an agent never loads `roster.json` whole.

    python3 roster.py cues                 each failure mode's id and its cue: the moment to watch for it
    python3 roster.py definitions [<id> ...]  each failure mode's id and its definition, or only those named
    python3 roster.py virtues              each virtue's id, its definition and its inspection surface
    python3 roster.py mode <id>            one failure mode's or virtue's names, and what counters or what it counters,
                                           as JSON, to copy into a draft item as written

Every form takes `--roster <dir>` (default: the skill's `roster/` folder). It reads the roster and writes nothing.

Exit codes: 0, printed; 1, no failure mode or virtue has an id given; 2, the command was wrong or the roster could not
be read.
"""

import argparse
import json
import sys
from pathlib import Path

ROSTER = Path(__file__).resolve().parent.parent / 'roster'


def main(argv=None):
    parser = argparse.ArgumentParser(description='Print a part of the agent-ethics roster.')
    parser.add_argument('--roster', default=str(ROSTER))
    sub = parser.add_subparsers(dest='part', required=True)
    for name in ('cues', 'virtues'):
        sub.add_parser(name)
    sub.add_parser('definitions').add_argument('ids', nargs='*')
    sub.add_parser('mode').add_argument('id')
    args = parser.parse_args(argv)
    try:
        roster = json.loads((Path(args.roster) / 'roster.json').read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        print('roster.py: cannot read the roster: %s' % error, file=sys.stderr)
        return 2
    modes, virtues = roster['failure_modes'], roster['virtues']
    if args.part == 'cues':
        for m in modes:
            print('%s: %s' % (m['id'], m['cue']))
    elif args.part == 'definitions':
        unknown = sorted(set(args.ids) - set(m['id'] for m in modes))
        if unknown:
            print('roster.py: no failure mode has the id %s' % ', '.join(repr(i) for i in unknown), file=sys.stderr)
            return 1
        for m in modes:
            if not args.ids or m['id'] in args.ids:
                print('%s: %s' % (m['id'], m['definition']))
    elif args.part == 'virtues':
        for v in virtues:
            print('%s: %s Inspection surface: %s' % (v['id'], v['definition'], v['inspection_surface']))
    else:
        found = [x for x in modes + virtues if x['id'] == args.id]
        if not found:
            print('roster.py: no failure mode or virtue has the id %r' % args.id, file=sys.stderr)
            return 1
        x = found[0]
        keys = ('plain_name', 'greek_name', 'computing_term', 'countered_by', 'counters', 'inspection_surface')
        print(json.dumps({k: x[k] for k in keys if k in x}, ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
