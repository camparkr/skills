#!/usr/bin/env python3
"""Hand the parent the results the ledger holds for the calls a hook payload names: the return check's context step.

    python3 return_context.py                  (the wrapper's context step, payload on standard input)

It prints {"refuse": false, "reason": "", "context": "<text>"}: the results the ledger holds for the
calls the payload names, for the wrapper to hand the parent as additionalContext. At an Agent or Task call's
PostToolUse (a foreground call, `completed`) that is the call's own results; at the parent's UserPromptSubmit, the
results of each agent the prompt names, such as a background member's hand-back notification. Each failing result is
given with its id and its recommended repair, and the command that records a disposition, naming with --ledger the
ledger folder this step read. Where the payload names no call with results, `context` is absent.

Exit codes: 0 the object printed; 3 an error, its traceback on standard error, which the wrapper records as
`not_checkable (check error: ...)`. --help prints this text and exits 0; an argument it cannot read exits 1.
"""

import json
import os
import re
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import arguments  # noqa: E402
import call_context as cc  # noqa: E402
import disposition  # noqa: E402
import results  # noqa: E402


def disposition_command(call_id, ids, folder, session=None):
    """The disposition command for `call_id`'s standing fails, naming the ledger folder this step read and the
    session from the hook payload."""
    return disposition.command_for(call_id, ids, folder, session)


def summary(records, call_id, folder, session=None):
    """Lines describing one call's results: the latest run's four results, then every fail with its repair."""
    found = [run for run in results.runs(records) if run.call_id == call_id]
    if not found:
        return []
    latest = found[-1]
    lines = ['Return check, member %s attempt %s (agent %s, call %s), %s:' % (
        latest.member, latest.attempt, latest.agent_id, call_id, latest.data.get('report') or 'no report named')]
    if latest.checks:
        lines.append('  ' + '; '.join('check %s %s' % (c.get('check'), results.shown(c)) for c in latest.checks))
    else:
        lines.append('  the check could not run: %s' % latest.data.get('result'))
    done = results.settled(records)
    open_ids = []
    for item in results.fails(records):
        if item.call_id != call_id:
            continue
        state = 'settled' if (item.call_id, item.id) in done else 'stands'
        lines.append('  FAIL %s (check %s, %s): %s. Recommended repair: %s' % (
            item.id, item.result.get('check'), state, results.shown(item.result), item.result.get('repair')))
        if state == 'stands':
            open_ids.append(item.id)
    if open_ids:
        lines.append('  A fail stops your tool calls, save reads and questions, until you record a decision: %s'
                     % disposition_command(call_id, open_ids, folder, session))
    return lines


def context(payload, folder):
    out = {'refuse': False, 'reason': ''}
    if payload.get('agent_id'):
        return out
    session = payload.get('session_id')
    records, problem = results.rows(folder, session) if session else (None, 'no session')
    if problem or not records:
        return out
    known = results.call_ids(records)
    calls = []
    event = payload.get('hook_event_name')
    if event == 'PostToolUse':
        response = payload.get('tool_response') if isinstance(payload.get('tool_response'), dict) else {}
        if response.get('status') == 'completed' and payload.get('tool_use_id') in known:
            calls.append(payload['tool_use_id'])
        agent = response.get('agentId')
        if not calls and isinstance(agent, str) and agent:
            calls += [c for c in known if c == 'agent:%s' % agent]
    elif event == 'UserPromptSubmit':
        prompt = payload.get('prompt') if isinstance(payload.get('prompt'), str) else ''
        for run in results.runs(records):
            if run.agent_id and re.search(r'(?<![A-Za-z0-9])%s(?![A-Za-z0-9])' % re.escape(run.agent_id), prompt) \
                    and run.call_id not in calls:
                calls.append(run.call_id)
    lines = []
    for call_id in calls:
        lines += summary(records, call_id, folder, session)
    if lines:
        out['context'] = '\n'.join(lines)
    return out


def main(argv=None):
    args, code = arguments.read(arguments.parser(__doc__), sys.argv[1:] if argv is None else argv)
    if args is None:
        return code
    try:
        payload = json.loads(sys.stdin.read())
        payload = payload if isinstance(payload, dict) else {}
    except ValueError:
        payload = {}
    folder = os.environ.get('SUBAGENT_LEDGER_DIR') or cc.ledger.ledger_folder()
    try:
        out = context(payload, folder)
    except Exception:
        print(traceback.format_exc(), file=sys.stderr)
        return 3
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
