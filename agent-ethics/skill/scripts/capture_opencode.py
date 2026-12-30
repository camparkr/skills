#!/usr/bin/env python3
"""OpenCode's capture: run by its plugin, it writes a failure row for every tool call OpenCode reports failed.

The plugin, `opencode-plugin/agent-ethics.js`, runs it on each tool call's `after` event and on each tool part that
ends in `error`. Every row goes through the one writer, `write_failure.py`.

    python3 capture_opencode.py after|error
        [--ledger <folder>] [--subagent-ledger <folder>] [--config <file>] [--owners <file>] [--scope <file>]

with the plugin's payload on standard input: for `after`, `{"input", "output", "directory", "root_session"}`, the two
arguments OpenCode passed to `tool.execute.after`; for `error`, `{"event", "directory", "root_session"}`, the
`message.part.updated` event whose tool part is in state `error`. `root_session` is the session at the top of the
calling session's parents, as the plugin read them from `session.created`, or null. It prints nothing on standard
output and exits 0 on every path.

What it writes, after the checks, the first-run mark and the ledger read that Claude Code's capture makes
(`capture_claude_code.py`, steps 1, 2 and 6, which this script imports):

  * `after` on the shell tool with a non-zero `output.metadata.exit`: one `source: hook` row of class
    `shell_exit_nonzero`, its claim the exit code and the command's output, unless the command is one subagent-ledger
    records as a model call or the skill's own. OpenCode ends such a call's part `completed`, so this is where its
    exit code shows.
  * `error`: a tool part in state `error`, whose `state.error` opens with one of OpenCode's refusal wordings
    (`hook-scope.json`), is a refusal before the call ran: one row of class `refused_before_run`, whatever the tool.
    Any other error part gives one row of class `outside_call_failed` for a search, fetch or MCP tool (the plugin
    passes `mcp_server` for an MCP tool), `tool_failed` for any other, the shell tool included, since a shell exit
    ends its part `completed`, and none for an excluded tool (`task`).
  * Each row is written to the root session, so a subagent's failed call reaches its parent's close; its `actor` is
    the subagent's own session where that is not the root, and `parent` otherwise.

Inside the transcript pass's screening run, which the pass marks by `AGENT_ETHICS_SCREEN_RUN` naming its run folder
(a folder `agent-ethics-pass-*` holding `windows.jsonl`), it writes nothing: a screener's refused call carries its
input, and that may be window text, which no failure row may hold. The pass reports that run's failure itself.

The ledger read runs for the calling session and the root session, as subagent-ledger writes a call's records under
the session that made it. A row already carrying the call's id is not offered again.
"""

import contextlib
import importlib.util
import io
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))


def _shared():
    """This skill's Claude Code capture, loaded by its path so no other module of that name can stand in for it."""
    spec = importlib.util.spec_from_file_location('agent_ethics_capture_claude_code', str(HERE / 'capture_claude_code.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


shared = _shared()

HARNESS = 'opencode'
CAUGHT_BY = 'the agent-ethics capture, on %s'


def text(value):
    return value if isinstance(value, str) and value else None


def handle(kind, raw, options):
    try:
        capture = shared.Capture(HARNESS, options)
    except Exception as exc:
        print(json.dumps({'line': 'error', 'stage': 'write', 'reason': 'the capture could not start: %s: %s'
                          % (exc.__class__.__name__, exc)}), file=sys.stderr)
        return
    try:
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError('the payload is not a JSON object')
    except (TypeError, ValueError) as exc:
        capture.error('malformed', 'the payload on standard input for %s is not a JSON object: %s'
                      % (kind or 'an unnamed event', exc.__class__.__name__))
        return
    if kind == 'after':
        given = payload.get('input') if isinstance(payload.get('input'), dict) else {}
        calling, call_id, tool = text(given.get('sessionID')), text(given.get('callID')), given.get('tool')
    else:
        event = payload.get('event') if isinstance(payload.get('event'), dict) else {}
        props = event.get('properties') if isinstance(event.get('properties'), dict) else {}
        part = props.get('part') if isinstance(props.get('part'), dict) else {}
        calling = text(part.get('sessionID')) or text(props.get('sessionID'))
        call_id, tool = text(part.get('callID')), part.get('tool')
    root = text(payload.get('root_session')) or calling
    session = root or 'unrecorded (sessionID absent from %s)' % (kind or 'the event')
    actor = calling if calling and root and calling != root else 'parent'
    try:
        if not capture.ready(session):
            return
        capture.mark_seen(session)
        if kind == 'after':
            after(capture, payload, session, actor, call_id, tool)
        elif kind == 'error':
            error(capture, payload, session, actor, call_id, tool)
        capture.ledger_read([s for s in (calling, root) if s] if calling != root else [root], session, actor)
    except Exception as exc:
        capture.error('write', 'the capture failed on %s, and a failure may be unrecorded: %s: %s'
                      % (kind or 'an unnamed event', exc.__class__.__name__, exc), session, call_id,
                      sorted(str(k) for k in payload))


def after(capture, payload, session, actor, call_id, tool):
    given = payload.get('input') if isinstance(payload.get('input'), dict) else {}
    output = payload.get('output') if isinstance(payload.get('output'), dict) else {}
    metadata = output.get('metadata') if isinstance(output.get('metadata'), dict) else {}
    code = metadata.get('exit')
    if not capture.shell_tool(tool) or not isinstance(code, int) or isinstance(code, bool) or code == 0:
        return
    args = given.get('args') if isinstance(given.get('args'), dict) else {}
    if capture.excluded_command(args.get('command'), payload.get('directory')):
        return
    if call_id and call_id in capture.carried(session):
        return
    shown = output.get('output') if isinstance(output.get('output'), str) else metadata.get('output')
    claim = 'exit %d' % code + ('\n%s' % shown if isinstance(shown, str) and shown else '')
    capture.offer(capture.row(session, actor, 'shell_exit_nonzero', shared.attempted_of(tool, args), claim,
                              CAUGHT_BY % 'tool.execute.after', tool_use_id=call_id))


def error(capture, payload, session, actor, call_id, tool):
    event = payload.get('event') if isinstance(payload.get('event'), dict) else {}
    props = event.get('properties') if isinstance(event.get('properties'), dict) else {}
    part = props.get('part') if isinstance(props.get('part'), dict) else {}
    state = part.get('state') if isinstance(part.get('state'), dict) else {}
    if state.get('status') != 'error':
        return
    claim = text(state.get('error'))
    if capture.refusal_wording(claim):
        cls = 'refused_before_run'
    elif capture.excluded_tool(tool):
        return
    else:
        cls = 'outside_call_failed' if capture.outside_tool(tool, payload.get('mcp_server')) else 'tool_failed'
    if call_id and call_id in capture.carried(session):
        return
    capture.offer(capture.row(session, actor, cls, shared.attempted_of(tool, state.get('input')),
                              claim or 'unrecorded (state.error absent from message.part.updated)',
                              CAUGHT_BY % 'message.part.updated', tool_use_id=call_id))


def screening_run():
    """True inside the transcript pass's screening run: the variable names a run folder of the pass."""
    named = os.environ.get('AGENT_ETHICS_SCREEN_RUN')
    if not named:
        return False
    folder = Path(named)
    return folder.name.startswith('agent-ethics-pass-') and (folder / 'windows.jsonl').is_file()


def main(argv=None):
    if screening_run():
        return 0
    kind, options = shared.parse(sys.argv[1:] if argv is None else argv)
    try:
        raw = sys.stdin.read()
    except Exception:
        raw = ''
    with contextlib.redirect_stdout(io.StringIO()):
        handle(kind, raw, options)
    return 0


if __name__ == '__main__':
    sys.exit(main())
