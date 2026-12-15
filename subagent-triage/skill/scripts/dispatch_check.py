#!/usr/bin/env python3
"""The dispatch check: refuse an Agent or Task call that no triage reached, or that is not at its recorded effort.

    python3 dispatch_check.py              (the payload on standard input)

Run by the ledger skill's wrapper at PreToolUse on Agent and Task, as config.json's `checks.dispatch`, before the
capture in the same process, so it reads the pending files before the capture removes them. It is placed in settings
other sessions load only by the user.

It finds the brief as the capture does (the first readable file the prompt names) and reads its member and attempt at
the keys config.json's `frontmatter` map names, with the capture's own functions, so the rule has one home. Then:

  * a member's own dispatch (a payload carrying `agent_id`) is never refused: the check runs at the parent only;
  * a brief carrying a member needs the pending triage file for that member and attempt, in the session's pending
    folder. Where that file records an effort level, the call is held to it before anything else the file holds is
    read: a call whose effort is absent or different is refused. The level is the last effort override's, else the
    effort decision's (common.recorded_level(), which the close reads too), and the effort passed is the value the
    capture puts on the record, so the check, the record and the close agree;
  * a call at that level is let through, and so is one whose file records no level, since a failed decision stops no
    dispatch: the reason then names the parent's unaided level, where the file holds one, as the one to pass. A tool
    that takes no effort is let through, and the reason says so; so is a call whose pending file cannot be read. Once
    the effort is settled, a file recording that the triage was attempted and failed lets the dispatch through, and
    the capture copies the failure onto the record; so does a file recording the parent's dispatch with no persona as
    an override, which `override.py --decision no-persona` writes, and the reason names the override's own reason;
  * a dispatch with no member brief is let through where the planner's own pending file, planner-<plan-request-id>.json,
    exists for a plan request the brief (or the prompt, where it names no file) names, standing alone;
  * anything else is refused, with the reason: no pending triage file for the member and attempt, or no member brief
    and no planner's file. A dispatch whose first file is not a brief is read as one no triage reached. Where the
    brief names its member, the refusal prints the no-persona override's command for that member and attempt, so the
    parent can send the part with no persona and its reason on the record.

A refusal for the effort gives the effort passed and the level recorded, says to send the call again with that level,
and prints the effort override's command, so the parent can record another level and its reason first. The wrapper keeps
a refused call's pending file, so the call sent again needs no new triage.

It reads the ledger folder from SUBAGENT_LEDGER_DIR (which the wrapper sets) and the session from the payload, or
SUBAGENT_LEDGER_SESSION. It prints one JSON object, {"refuse": true or false, "reason": "<text>"}. It writes and removes
nothing.

Exit codes: 0 checked, refusing or not; 2 a payload it cannot read, with nothing on standard output, so the wrapper
records `not_checkable (check error: ...)` and refuses nothing. --help prints this text and exits 0; an argument it
cannot read exits 1. It takes no other argument.
"""

import json
import os
import shlex
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import common  # noqa: E402

DISPATCH_TOOLS = ('Agent', 'Task')
TRIAGE_HINT = 'Run the triage skill for this part before dispatching it.'
NO_PERSONA_HINT = 'To send it with no persona, record that and its reason first: %s'


def no_persona_command(folder, session, member, attempt):
    """The no-persona override's command for this member and attempt, every value filled but the reason."""
    return 'python3 %s --decision %s --ledger %s --session %s --member %s --attempt %s --reason "<why>"' % (
        shlex.quote(str(HERE / 'override.py')), common.NO_PERSONA, shlex.quote(str(folder)), shlex.quote(str(session)),
        shlex.quote(str(member)), shlex.quote(str(attempt)))


def no_persona_reason(data):
    """The reason of the last no-persona override the pending file records, or None."""
    held = data.get('overrides') if isinstance(data, dict) else None
    entries = held.get('value') if isinstance(held, dict) else None
    found = [e for e in entries or [] if isinstance(e, dict) and e.get('decision') == common.NO_PERSONA]
    return (found[-1].get('reason') or 'no reason recorded') if found else None


def effort_command(path, passed):
    """The effort override's command for this pending file, the level filled where the call passed a true one."""
    return 'python3 %s --pending %s --decision %s --level %s --reason "<why>"' % (
        shlex.quote(str(HERE / 'override.py')), shlex.quote(str(path)), common.EFFORT_DECISION,
        passed if passed in common.LEVELS else '"<level>"')


def read_effort(capture, payload, data, path):
    """(refuse, text): whether the call is refused for its effort, and the refusal, or what the reason for letting it
    through adds. Only a level the file records and an effort the capture could read refuse a call."""
    level = common.recorded_level(data)[0]
    if level is None:
        unaided = common.value_of(data, 'effort_unaided') if isinstance(data, dict) else None
        return False, '; it records no effort level, so the parent\'s unaided level, %s, is the one to pass' \
                      % unaided if unaided in common.LEVELS else ''
    passed = capture.effort_assigned_of(capture.HARNESS, payload.get('tool_name'), payload)
    if passed == level:
        return False, ''
    if passed.startswith('unrecorded (') and passed != capture.NO_EFFORT_SET:
        return False, '; the call\'s effort is not held to the level it records, %s: %s' % (level, passed)
    return True, 'the call passes %s, but the pending triage file %s records the effort %s: send the call again with ' \
                 'effort %s. To pass another level, record it and its reason first: %s' % (
                     'no effort' if passed == capture.NO_EFFORT_SET else 'the effort %s' % passed, path.name, level,
                     level, effort_command(path, passed))


def decide_dispatch(payload, folder, session):
    """(refuse, reason)."""
    import capture_claude_code as capture
    import pending
    if payload.get('tool_name') not in DISPATCH_TOOLS:
        return False, 'not an Agent or Task call: nothing to check'
    if payload.get('agent_id'):
        return False, 'a member\'s own dispatch: the check runs at the parent only'
    given = payload.get('tool_input') if isinstance(payload.get('tool_input'), dict) else {}
    prompt = given.get('prompt') if isinstance(given.get('prompt'), str) else ''
    brief, source = capture.brief_of(prompt, payload.get('cwd'))
    read, not_a_brief = capture.brief_read(folder, brief, source)
    directory = capture.pending_dir(folder, session)
    member, attempt = read['member'], read['attempt']
    if not str(member).startswith('unrecorded ('):
        name = pending.triage_file_name(member, attempt, capture._safe)
        path = Path(directory) / name
        if path.exists() or path.is_symlink():
            try:
                data = json.loads(path.read_text(encoding='utf-8'))
            except (OSError, ValueError) as exc:
                return False, 'the pending triage file %s exists, but could not be read (%s): the capture records ' \
                              'that' % (name, type(exc).__name__)
            refused, effort = read_effort(capture, payload, data, path)
            if refused:
                return True, effort
            overridden = no_persona_reason(data)
            if overridden is not None:
                return False, 'the parent dispatches with no persona, as an override (%s): the dispatch goes out, ' \
                              'its override on the record%s' % (overridden, effort)
            failure = data.get('triage_failure') if isinstance(data, dict) else None
            if isinstance(failure, dict) and failure.get('value'):
                return False, 'the triage was attempted and failed (%s): the dispatch goes out, and the parent ' \
                              'chooses%s' % (failure['value'], effort)
            return False, 'the pending triage file %s exists%s' % (name, effort)
        return True, 'no pending triage file %s for member %s, attempt %s: no triage reached this dispatch. %s %s' % (
            name, member, attempt, TRIAGE_HINT, NO_PERSONA_HINT % no_persona_command(folder, session, member, attempt))
    taken = pending.take_planner(directory, brief if source else prompt)
    if taken is not None:
        return False, 'the planner\'s own dispatch, plan request %s' % taken.request_id
    why = not_a_brief or (str(member)[len('unrecorded ('):-1] if str(member).startswith('unrecorded (') else member)
    return True, 'no triage reached this dispatch: %s, and the prompt names no planner\'s plan request. %s' % (
        why, TRIAGE_HINT)


def main(argv=None):
    args, code = common.read_arguments(common.parser(__doc__), sys.argv[1:] if argv is None else argv)
    if args is None:
        return code
    try:
        payload = json.loads(sys.stdin.read())
        if not isinstance(payload, dict):
            raise ValueError('the payload is not a JSON object')
    except ValueError as exc:
        print('dispatch_check: the payload could not be read: %s' % exc, file=sys.stderr)
        return 2
    try:
        common.ledger_scripts()
        import ledger
        folder = ledger.ledger_folder(None)
        session = payload.get('session_id') or os.environ.get('SUBAGENT_LEDGER_SESSION') or ''
        refuse, reason = decide_dispatch(payload, folder, session)
    except Exception as exc:  # an error is the wrapper's to record: it refuses nothing
        print('dispatch_check: %s: %s' % (type(exc).__name__, exc), file=sys.stderr)
        return 2
    print(json.dumps({'refuse': refuse, 'reason': reason}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
