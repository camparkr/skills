#!/usr/bin/env python3
"""The return check: run the four checks on a member's report.

    python3 return_check.py                    (a check the ledger's wrapper runs, payload on standard input)
    python3 return_check.py --call <call id> --report <file> [--ledger <folder>] [--session <id>]
                            [--cwd <folder>] [--scratchpad <folder>]          (by hand, where no hook runs)

The ledger's wrapper runs it at each hand-back's PreToolUse and at each SubagentStop (config.json `checks`,
`handback` and `stop`), with the payload on standard input and SUBAGENT_LEDGER_DIR, SUBAGENT_LEDGER_SESSION and
SUBAGENT_LEDGER_SCRIPTS in its environment. It reads the call once (call_context.py), runs check_authorship.py,
check_frontmatter.py, check_ledger.py and check_write_set.py, and prints one object:

    {"refuse": false, "reason": "", "key": {...}, "report": ..., "sha256": ..., "checks": [four results]}

It refuses nothing, ever: the results are recorded, and each `fail` carries a recommended repair. `key` holds the
agent id, the dispatch's call id, the member and the attempt. `report` names the text check 1 read, `hand-back
message` or `final message`, and `sha256` that text's SHA-256. Each result carries an id unique in its call: this
run's own random part, then the check's number. One fault is one `fail`: at a stop, a `fail` the latest hand-back run
of the same call, member and attempt found on the same check with the same finding keeps that run's id (stable_ids()),
so the gate counts it once and one disposition settles it on both lines. A fault found only at the stop, or one whose
finding changed, takes this run's id. A check that raises reads `not_checkable (check error: <reason>)`, and the
others still run. The wrapper keeps the object for the call's witness line and its return.

By hand. Where the hooks do not run, the same four checks run on one call given by its dispatch's call id, --call,
and the report the parent received, kept as a file, --report (call_context.Call.by_hand()). The ledger folder is
--ledger, or the ledger's own rule; the session is --session, or $CLAUDE_CODE_SESSION_ID. What a hook's payload would
give is read instead: the agent id from the session's records of the call, the member's transcript by that id, and
the parent's transcript three folders above it. The member's working folder is --cwd, or else the last its
transcript records; the scratch folder check 4 allows a read-only member is --scratchpad, where given, beside any
`return_check.scratch` names. It prints the same object, `report` reading `report file`, and writes nothing: the
capture stays the ledger's only writer. A report file that cannot be read, or a by-hand option given without --call
and --report, exits 1.

The context the parent is given is return_context.py's; the merge plan is merge_plan.py's.

Exit codes: 0 the object printed, whatever the results; 3 an error outside the four checks, its traceback on standard
error, which the wrapper records as `not_checkable (check error: ...)`. --help prints this text and exits 0; an argument
it cannot read exits 1.
"""

import json
import os
import secrets
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import arguments  # noqa: E402
import call_context as cc  # noqa: E402
import check_authorship  # noqa: E402
import check_frontmatter  # noqa: E402
import check_ledger  # noqa: E402
import check_write_set  # noqa: E402
import results  # noqa: E402

CHECKS = (check_authorship, check_frontmatter, check_ledger, check_write_set)


def run_id(taken=()):
    """This run's own random part: one no id of the call already starts with."""
    while True:
        found = secrets.token_hex(4)
        if not any(i.startswith(found + '-') for i in taken):
            return found


def finding(item):
    """What a result found: everything it carries but its id."""
    return dict((k, v) for k, v in item.items() if k != 'id')


def handback_run(call, key):
    """The latest hand-back run on the ledger for this stop's call, member and attempt, or None.

    A hand-back's run sits on its witness line (`event` PreToolUse) before the stop's check runs, since the wrapper
    writes that line at the hand-back's PreToolUse. Runs are matched by the key results.Run reads, so a run with no
    call id named is matched by its agent, as the gate matches it. A run that could not finish carries no results and
    is passed over. Where the hand-back's witness line was never written, the stop's results take ids of their own."""
    if call.event != 'SubagentStop' or not call.records:
        return None
    mine = results.Run({'key': key}, {'record': 'witness', 'agent_id': call.agent_id})
    found = None
    for run in results.runs(call.records):
        if run.record.get('record') == 'witness' and run.record.get('event') == 'PreToolUse' and run.checks \
                and (run.call_id, run.member, run.attempt) == (mine.call_id, mine.member, mine.attempt):
            found = run
    return found


def stable_ids(call, key, found, run):
    """Give each of this run's results its id. A `fail` the stop finds that the latest hand-back run of the same call,
    member and attempt found as well, on the same check with the same finding, keeps the hand-back's id: one fault is
    one `fail`, and a disposition naming that id settles it on both lines. Any other result takes this run's id."""
    before = handback_run(call, key)
    earlier = dict((c.get('check'), c) for c in before.checks) if before is not None else {}
    for item in found:
        prior = earlier.get(item['check'])
        if item.get('result') == cc.FAIL and prior is not None and prior.get('result') == cc.FAIL \
                and isinstance(prior.get('id'), str) and finding(prior) == finding(item):
            item['id'] = prior['id']
        else:
            item['id'] = '%s-%d' % (run, item['check'])


def check(payload, folder, read=None):
    """The object the check prints for one hook payload, or, by hand, for the call `read()` returns."""
    run = run_id()
    out = {'refuse': False, 'reason': ''}
    try:
        call = read() if read is not None else cc.Call.read(payload, folder)
    except Exception as exc:  # the reading itself failed: every check says so
        why = 'check error: %s: %s' % (type(exc).__name__, cc.one_line(exc))
        found = [cc.result(module.CHECK, module.NAME, cc.NOT_CHECKABLE, reason=why) for module in CHECKS]
        for item in found:
            item['id'] = '%s-%d' % (run, item['check'])
        out.update(key={'agent_id': payload.get('agent_id')}, checks=found)
        return out
    found = []
    for module in CHECKS:
        try:
            item = module.run(call)
        except Exception as exc:
            item = cc.result(module.CHECK, module.NAME, cc.NOT_CHECKABLE, reason='check error: %s: %s' % (
                type(exc).__name__, cc.one_line(exc)))
        found.append(item)
    key = call.key()
    mine = results.Run({'key': key}, {'record': 'witness', 'agent_id': call.agent_id})
    run = run_id(results.results_of(call.records or [], mine.call_id))
    stable_ids(call, key, found, run)
    out.update(key=key, report=call.report_name, sha256=call.report_digest(), checks=found)
    if not call.report_applies:
        out['report_reached_parent'] = False
    return out


BY_HAND_OPTIONS = ('call', 'report', 'ledger', 'session', 'cwd', 'scratchpad')


def by_hand(args):
    """Run the four checks by hand on the call --call names, with the report --report holds. Writes nothing."""
    if not (args.call and args.report):
        print('return_check: by hand, give both --call and --report', file=sys.stderr)
        return 1
    try:
        text = Path(args.report).read_text(encoding='utf-8')
    except (OSError, ValueError) as exc:
        print('return_check: the report %s could not be read: %s' % (args.report, cc.one_line(exc)), file=sys.stderr)
        return 1
    session = args.session or os.environ.get('CLAUDE_CODE_SESSION_ID')
    folder = cc.ledger.ledger_folder(args.ledger)
    try:
        out = check({}, folder, read=lambda: cc.Call.by_hand(args.call, text, folder, session, cwd=args.cwd,
                                                             scratchpad=args.scratchpad))
    except Exception:
        print(traceback.format_exc(), file=sys.stderr)
        return 3
    print(json.dumps(out, ensure_ascii=False))
    return 0


def main(argv=None):
    made = arguments.parser(__doc__)
    for name in BY_HAND_OPTIONS:
        made.add_argument('--' + name)
    args, code = arguments.read(made, sys.argv[1:] if argv is None else argv)
    if args is None:
        return code
    if any(getattr(args, name) for name in BY_HAND_OPTIONS):
        return by_hand(args)
    try:
        payload = json.loads(sys.stdin.read())
        payload = payload if isinstance(payload, dict) else {}
    except ValueError:
        payload = {}
    folder = os.environ.get('SUBAGENT_LEDGER_DIR') or cc.ledger.ledger_folder()
    try:
        out = check(payload, folder)
    except Exception:
        print(traceback.format_exc(), file=sys.stderr)
        return 3
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
