#!/usr/bin/env python3
"""Close a plan: the skill's last step, run once the team's work is done. It runs the step's two scripts in turn.

    python3 close.py --plan <plan file> --session <id> [--ledger <folder>] [--transcript <parent transcript>]
                     [--parent <persona>] [--history <folder> ...]
    python3 close.py --plan-request <id> --session <id> --history <folder> [--history <folder> ...]
                     [--ledger <folder>]

It runs mark_hops.py, which marks each hop cited or not cited and so closes the plan, and then team_report.py, which
reports what the team's records show. It does neither task itself: it passes each its options and prints the two
objects they print as one, the hops first. Where mark_hops.py does not close the plan, team_report.py is not run, and
its object and exit code are close.py's. --history, the folders that hold the plan files, goes to team_report.py
only. Each script's own docstring says what it reads, writes and reports.

Given --plan-request in place of --plan, for a plan request whose effort file marks the planner left out and for which
no plan file was written, there is no plan to close: it runs team_report.py alone, with --plan-request and --history,
and prints its object and exit code. That report lists each dispatch naming the plan request as a fault.

Exit codes: 0 closed with no fault; 3 closed, with faults reported; 1 refused (a plan unreadable or already closed, no
transcript, neither or both of --plan and --plan-request, or a plan request team_report.py refuses); 2 cannot run (the
ledger or return skill not found). --help prints this text and exits 0; an argument it cannot read exits 1.
"""

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import common  # noqa: E402

MARK_HOPS = HERE / 'mark_hops.py'
TEAM_REPORT = HERE / 'team_report.py'


def run(script, arguments):
    """(exit code, the one object the script printed)."""
    done = subprocess.run([sys.executable, str(script)] + arguments, capture_output=True, text=True)
    try:
        out = json.loads(done.stdout)
    except ValueError:
        out = {'error': '%s printed no JSON object (exit %d): %s' % (script.name, done.returncode,
                                                                     ' '.join((done.stderr or '').split())[:300])}
    return done.returncode, out


def main(argv=None):
    parser = common.parser(__doc__)
    parser.add_argument('--plan')
    parser.add_argument('--plan-request')
    parser.add_argument('--session', required=True)
    parser.add_argument('--ledger')
    parser.add_argument('--transcript')
    parser.add_argument('--parent')
    parser.add_argument('--history', action='append')
    args, code = common.read_arguments(parser, sys.argv[1:] if argv is None else argv)
    if args is None:
        return code
    if bool(args.plan) == bool(args.plan_request):
        return common.fail(1, 'give the plan file with --plan, or, where no plan file was written, the plan request '
                              'with --plan-request: one of them')
    ledger = ['--session', args.session] + (['--ledger', args.ledger] if args.ledger else [])
    history = [x for folder in args.history or [] for x in ('--history', folder)]
    if args.plan_request:
        code, report = run(TEAM_REPORT, ['--plan-request', args.plan_request] + ledger + history)
        print(json.dumps(report, indent=1, ensure_ascii=False))
        return code
    shared = ['--plan', args.plan] + ledger
    code, hops = run(MARK_HOPS, shared + (['--transcript', args.transcript] if args.transcript else []))
    if code != 0:
        print(json.dumps(hops, indent=1, ensure_ascii=False))
        return code
    code, report = run(TEAM_REPORT, shared + (['--parent', args.parent] if args.parent else []) + history)
    joined = dict(hops)
    joined.update(report)
    print(json.dumps(joined, indent=1, ensure_ascii=False))
    return code


if __name__ == '__main__':
    sys.exit(main())
