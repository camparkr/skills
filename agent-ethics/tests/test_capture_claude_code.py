"""Tests for Claude Code's capture, `skill/scripts/capture_claude_code.py`: hook rows, refusals and the ledger read.

They cover its hook rows, its refusals read from the transcript, its ledger read and its first-run mark.

Every test works in a temporary folder: a scratch failure ledger, a scratch subagent ledger (with that skill's field
setting `all`, so its records carry `route` and `harness`), scratch transcripts and a scratch working folder. The
capture is always given `--ledger` and `--subagent-ledger` there. Where a test needs subagent-ledger's records, it
runs subagent-ledger's own capture on the same payloads, or its `call.py` with no harness on PATH, so the records are
that skill's own, never written by hand; only the records no planted payload can produce (a stopped background call,
the labeller's requests, another script's request) are planted from `fixtures-captures/ledger-records.json`.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import datetime
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from ledger_scripts import LEDGER_SCRIPTS  # noqa: E402

SCRIPTS = HERE.parent / 'skill' / 'scripts'
CAPTURE = SCRIPTS / 'capture_claude_code.py'
WRITER = SCRIPTS / 'write_failure.py'
FIXTURES = HERE / 'fixtures-captures'
OWNER_FIXTURES = HERE / 'fixtures-writer-reader' / 'owners'
SESSION = 'fx-session-cc-0001-4000-8000-000000000001'
AGENT = 'a0fx00000000lane'
CLEARED = ('AGENT_ETHICS_LEDGER_DIR', 'AGENT_ETHICS_CONFIG', 'SUBAGENT_LEDGER_DIR', 'SUBAGENT_LEDGER_SCRIPTS',
           'CLAUDE_CODE_SESSION_ID', 'CODEX_THREAD_ID')
# The transcript fixtures' results run from 09:00:01.5Z (the denial) to 09:01:02.1Z; the sandbox refusal is at 09:00:02.1Z.
BEFORE_TRANSCRIPT, BETWEEN, AFTER_TRANSCRIPT = '2026-10-18T08:00:00.000Z', '2026-10-18T09:00:02.000Z', \
    '2026-10-18T09:30:00.000Z'
EVENTS = json.loads((FIXTURES / 'claude-code-events.json').read_text(encoding='utf-8'))
TOKEN = EVENTS['token']
PLANTED = json.loads((FIXTURES / 'ledger-records.json').read_text(encoding='utf-8'))['records']

sys.path.insert(0, str(SCRIPTS))
import schemas  # noqa: E402

ROW_SCHEMA = schemas.load('failure-row')
CAPTURE_SCHEMA = schemas.load(str(SCRIPTS / 'capture-log.schema.json'))


def environment(**extra):
    env = dict((k, v) for k, v in os.environ.items() if k not in CLEARED)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    env['SUBAGENT_LEDGER_SCRIPTS'] = str(LEDGER_SCRIPTS)
    env.update(extra)
    return env


def lines(path):
    path = Path(path)
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def shown(done):
    return 'exit %d; stdout %r; stderr %r' % (done.returncode, done.stdout[-800:], done.stderr[-800:])


class Scratch(unittest.TestCase):
    """A scratch failure ledger, subagent ledger, working folder and transcripts."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='agent-ethics-capture-cc-'))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.ledger = self.root / 'failures'
        self.calls = self.root / 'calls'
        self.work = self.root / 'work'
        for folder in (self.ledger, self.calls, self.work):
            folder.mkdir()
        (self.calls / 'config.json').write_text('{"fields": "all"}\n', encoding='utf-8')
        projects = self.root / 'projects'
        (projects / SESSION / 'subagents').mkdir(parents=True)
        self.transcript = projects / ('%s.jsonl' % SESSION)
        self.agent_transcript = projects / SESSION / 'subagents' / ('agent-%s.jsonl' % AGENT)
        self.values = {'${SESSION}': SESSION, '${WORK}': str(self.work), '${TRANSCRIPT}': str(self.transcript),
                       '${AGENT_TRANSCRIPT}': str(self.agent_transcript), '${CALLS}': str(self.calls),
                       '${SCRIPTS}': str(SCRIPTS), '${LEDGER_SCRIPTS}': str(LEDGER_SCRIPTS),
                       '${HARNESS}': 'claude-code'}
        self.transcript.write_text('', encoding='utf-8')
        self.agent_transcript.write_text('', encoding='utf-8')

    def fill(self, value):
        if isinstance(value, str):
            for key, text in self.values.items():
                value = value.replace(key, text)
            return value
        if isinstance(value, dict):
            return dict((self.fill(k), self.fill(v)) for k, v in value.items())
        if isinstance(value, list):
            return [self.fill(v) for v in value]
        return value

    def payload(self, name, **changes):
        payload = self.fill(EVENTS['events'][name])
        payload.update(changes)
        return payload

    def use_transcripts(self):
        """The recorded-shape transcripts: two refusals in the parent's, a sleep guard in the subagent's."""
        for source, target in (('claude-code-transcript.jsonl', self.transcript),
                               ('claude-code-agent-transcript.jsonl', self.agent_transcript)):
            target.write_text(self.fill((FIXTURES / source).read_text(encoding='utf-8')), encoding='utf-8')

    def capture(self, name_or_payload, *extra, script=CAPTURE, ledger=None, event=None, env=None, text=None):
        payload = self.payload(name_or_payload) if isinstance(name_or_payload, str) else name_or_payload
        event = event or payload.get('hook_event_name')
        args = [sys.executable, '-B', str(script), event]
        if script == CAPTURE:
            args += ['--ledger', str(ledger or self.ledger), '--subagent-ledger', str(self.calls)]
        else:
            args += ['--ledger', str(self.calls)]
        args += list(extra)
        return subprocess.run(args, input=json.dumps(payload) if text is None else text, capture_output=True,
                              text=True, env=env or environment(TMPDIR=str(self.root)), cwd=str(self.work),
                              timeout=120)

    def ledger_capture(self, *names):
        """subagent-ledger's own capture on each named payload, writing its records to the scratch ledger."""
        for name in names:
            done = self.capture(name, script=LEDGER_SCRIPTS / 'capture_claude_code.py')
            self.assertEqual(done.returncode, 0, shown(done))

    def plant_seen(self, at):
        """A seen line for the session at the given time, as the capture's first event would have written it."""
        with open(self.ledger / 'failure-capture.jsonl', 'a', encoding='utf-8') as handle:
            handle.write(json.dumps({'line': 'seen', 'at': at, 'session': SESSION, 'harness': 'claude-code'}) + '\n')

    def plant(self, *names):
        with open(self.calls / ('%s.jsonl' % SESSION), 'a', encoding='utf-8') as handle:
            for name in names:
                handle.write(json.dumps(self.fill(PLANTED[name])) + '\n')

    def ledger_present(self):
        """A served foreground subagent call, through subagent-ledger's capture: its hooks are installed."""
        self.ledger_capture('agent_served_pre', 'agent_served_post')

    def captured(self, *names):
        for name in names:
            done = self.capture(name)
            self.assertEqual(done.returncode, 0, shown(done))
            self.assertEqual(done.stdout, '', shown(done))
        return self.rows()

    def rows(self):
        return lines(self.ledger / ('%s.jsonl' % SESSION))

    def log(self):
        return lines(self.ledger / 'failure-capture.jsonl')

    def seen(self):
        return [line for line in self.log() if line.get('line') == 'seen']

    def errors(self, *stages):
        return [line for line in self.log() if line.get('line') == 'error' and (not stages or line['stage'] in stages)]

    def valid(self, row):
        self.assertEqual(schemas.validate(row, ROW_SCHEMA), [], row)

    def one(self, rows, **expected):
        self.assertEqual(len(rows), 1, rows)
        row = rows[0]
        self.valid(row)
        for key, value in expected.items():
            self.assertEqual(row.get(key), value, '%s: %r' % (key, row))
        return row

    def agent_row(self, cls, **ids):
        row = {'session': SESSION, 'harness': 'claude-code', 'actor': 'parent', 'kind': 'mechanical', 'class': cls,
               'attempted': 'what the agent tried', 'claim': 'what came back', 'recovery': 'tried again',
               'caught_by': 'self', 'source': 'agent'}
        row.update(ids)
        return subprocess.run([sys.executable, '-B', str(WRITER), '--ledger', str(self.ledger),
                               '--subagent-ledger', str(self.calls)], input=json.dumps(row), capture_output=True,
                              text=True, env=environment(), cwd=str(self.work), timeout=60)

    def call_ids(self, record='dispatch'):
        return [r['call_id'] for r in lines(self.calls / ('%s.jsonl' % SESSION)) if r.get('record') == record]


class FirstRunAndCaptureParts(Scratch):
    """TC-2's capture parts: the first-run mark, a shell exit, a failed Read and the scrub."""

    def test_a_session_with_no_failure_gives_zero_rows_and_one_seen_line(self):
        self.ledger_present()
        rows = self.captured('read_served', 'git_status_served', 'agent_served_post', 'subagent_stop', 'read_served')
        self.assertEqual(rows, [])
        seen = self.seen()
        self.assertEqual(len(seen), 1, self.log())
        self.assertEqual((seen[0]['session'], seen[0]['harness']), (SESSION, 'claude-code'))
        self.assertEqual(schemas.validate(seen[0], CAPTURE_SCHEMA), [])
        self.assertEqual(self.errors(), [])

    def test_a_shell_command_exiting_1_gives_one_hook_row_of_class_shell_exit_nonzero(self):
        row = self.one(self.captured('bash_exit_1'), source='hook', kind='mechanical', harness='claude-code',
                       session=SESSION, actor='parent', tool_use_id='toolu_fx_bash_exit_0001')
        self.assertEqual(row['class'], 'shell_exit_nonzero')
        self.assertIn('Exit code 1', row['claim'])
        self.assertIn('exit 1', row['attempted'])
        self.assertEqual(len(self.seen()), 1)

    def test_a_failed_read_gives_one_hook_row_of_class_tool_failed(self):
        row = self.one(self.captured('read_absent'), source='hook', kind='mechanical', tool_use_id='toolu_fx_read_0002')
        self.assertEqual(row['class'], 'tool_failed')
        self.assertIn('File does not exist.', row['claim'])

    def test_once_the_capture_has_run_the_agents_row_for_that_exit_or_read_is_refused_naming_the_hook(self):
        self.captured('bash_exit_1', 'read_absent')
        for cls in ('shell_exit_nonzero', 'tool_failed'):
            done = self.agent_row(cls)
            self.assertEqual(done.returncode, 4, shown(done))
            self.assertIn('hook', done.stderr)
        self.assertEqual(len(self.rows()), 2)

    def test_with_no_capture_run_the_agents_row_for_a_failed_read_is_accepted(self):
        done = self.agent_row('tool_failed', tool_use_id='toolu_fx_read_0002')
        self.assertEqual(done.returncode, 0, shown(done))
        self.assertEqual(self.seen(), [])

    def test_a_failing_curl_carrying_a_bearer_token_gives_one_row_with_the_token_scrubbed(self):
        row = self.one(self.captured('curl_token'), source='hook', tool_use_id='toolu_fx_curl_0003')
        self.assertEqual(row['class'], 'shell_exit_nonzero')
        text = json.dumps(self.rows()) + json.dumps(self.log())
        self.assertNotIn('FAKEtoken0000notareal0000value', text)
        self.assertIn('[withheld]', row['attempted'])
        self.assertIn('[withheld]', row['claim'])

    def test_a_subagents_failed_call_names_its_agent_id(self):
        self.one(self.captured('subagent_bash_failed'), source='hook', actor=AGENT, tool_use_id='toolu_fx_lane_bash_0018')

    def test_a_failure_payload_with_no_tool_use_id_gives_a_row_without_one(self):
        row = self.one(self.captured('no_tool_use_id'), source='hook')
        self.assertNotIn('tool_use_id', row)
        self.assertEqual(row['class'], 'tool_failed')

    def test_a_failed_fetch_or_mcp_call_the_harness_reported_failed_gives_one_row_of_class_outside_call_failed(self):
        rows = self.captured('webfetch_failed', 'mcp_failed')
        self.assertEqual(sorted((r['tool_use_id'], r['class']) for r in rows),
                         [('toolu_fx_fetch_failed_0012', 'outside_call_failed'),
                          ('toolu_fx_mcp_0014', 'outside_call_failed')])
        for row in rows:
            self.valid(row)


class GrepAndPush(Scratch):
    """TC-17's hook-row cases, and condition 6: the hook records a failed call and judges nothing."""

    def test_a_grep_with_no_match_writes_one_hook_row(self):
        row = self.one(self.captured('grep_no_match'), source='hook', tool_use_id='toolu_fx_grep_0004')
        self.assertEqual(row['class'], 'shell_exit_nonzero')

    def test_a_failed_git_push_writes_one_hook_row_and_a_served_git_status_writes_none(self):
        rows = self.captured('git_push_failed', 'git_status_served')
        self.one(rows, source='hook', tool_use_id='toolu_fx_push_0005')


class LedgerRead(Scratch):
    """TC-3: one call, one row, across the hook and the ledger read."""

    def test_with_the_ledger_hooks_absent_no_ledger_row_is_written_and_the_agents_row_is_accepted(self):
        self.assertEqual(self.captured('agent_failed'), [])
        done = self.agent_row('subagent_failed', call_id='toolu_fx_agent_failed_0009')
        self.assertEqual(done.returncode, 0, shown(done))
        self.assertEqual(len(self.rows()), 1)

    def test_a_failed_foreground_subagent_gives_one_ledger_row_with_its_dispatchs_call_id(self):
        self.ledger_present()
        self.ledger_capture('agent_failed_pre', 'agent_failed')
        self.assertIn('toolu_fx_agent_failed_0009', self.call_ids())
        row = self.one(self.captured('agent_failed'), source='ledger', kind='mechanical', call_id='toolu_fx_agent_failed_0009')
        self.assertEqual(row['class'], 'subagent_failed')
        self.assertIn("no-such-agent", row['claim'])

    def test_a_mechanical_row_offering_that_call_id_as_tool_use_id_is_refused_as_a_duplicate(self):
        self.ledger_present()
        self.ledger_capture('agent_failed_pre', 'agent_failed')
        self.captured('agent_failed')
        done = self.agent_row('tool_failed', tool_use_id='toolu_fx_agent_failed_0009')
        self.assertEqual(done.returncode, 3, shown(done))
        self.assertIn('tool_use_id', done.stderr)

    def test_the_ledger_read_carries_a_return_once_across_later_events(self):
        self.ledger_present()
        self.ledger_capture('agent_failed_pre', 'agent_failed')
        rows = self.captured('agent_failed', 'read_served', 'git_status_served', 'subagent_stop')
        self.one(rows, source='ledger', call_id='toolu_fx_agent_failed_0009')
        self.assertEqual(self.errors(), [])

    def test_two_ledger_reads_at_once_on_one_return_give_one_row_and_no_write_error_line(self):
        self.ledger_present()
        self.ledger_capture('agent_failed_pre', 'agent_failed')
        for run in range(10):
            ledger = self.root / ('race-%02d' % run)
            ledger.mkdir()
            payload = self.payload('read_served')
            outcomes = []

            def go():
                outcomes.append(self.capture(payload, ledger=ledger))
            threads = [threading.Thread(target=go) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            for done in outcomes:
                self.assertEqual(done.returncode, 0, shown(done))
            rows = lines(ledger / ('%s.jsonl' % SESSION))
            self.assertEqual([(r['source'], r['call_id']) for r in rows],
                             [('ledger', 'toolu_fx_agent_failed_0009')], 'run %d' % run)
            log = lines(ledger / 'failure-capture.jsonl')
            self.assertEqual([l for l in log if l.get('line') == 'error' and l['stage'] in ('malformed', 'write')], [],
                             'run %d' % run)
            self.assertEqual(len([l for l in log if l.get('line') == 'seen']), 1, 'run %d: %r' % (run, log))

    def failed_script_call(self, *session, file=SESSION):
        """A call.py call that fails, as no program is on PATH; its call id, read from the file its return went to."""
        (self.work / 'brief.md').write_text('Reply with the word ok.\n', encoding='utf-8')
        empty_path = self.root / 'no-programs'
        empty_path.mkdir()
        done = subprocess.run([sys.executable, '-B', str(LEDGER_SCRIPTS / 'call.py'), '--harness', 'cursor', '--brief',
                               'brief.md', '--ledger', str(self.calls)] + list(session), capture_output=True,
                              text=True, env=environment(PATH=str(empty_path), TMPDIR=str(self.root)),
                              cwd=str(self.work), timeout=120)
        self.assertEqual(done.returncode, 1, shown(done))
        script_calls = [r['call_id'] for r in lines(self.calls / ('%s.jsonl' % file))
                        if r.get('record') == 'return' and r.get('route') == 'script']
        self.assertEqual(len(script_calls), 1)
        return script_calls[0]

    def test_a_failed_call_py_call_run_through_the_shell_gives_exactly_one_ledger_row_and_no_hook_row(self):
        self.ledger_present()
        script_call = self.failed_script_call('--session', SESSION)
        self.ledger_capture('callpy_failed')
        rows = self.captured('callpy_failed')
        row = self.one(rows, source='ledger', call_id=script_call)
        self.assertEqual(row['class'], 'model_call_failed')
        self.assertEqual([r for r in rows if r.get('tool_use_id') == 'toolu_fx_callpy_0016'], [])

    def test_a_failed_call_py_call_that_is_the_sessions_first_call_gives_one_ledger_row(self):
        script_call = self.failed_script_call('--session', SESSION)
        self.ledger_capture('callpy_failed')
        row = self.one(self.captured('callpy_failed', 'read_served'), source='ledger', call_id=script_call)
        self.assertEqual(row['class'], 'model_call_failed')

    def test_the_agents_row_naming_a_failed_call_the_sessions_file_does_not_hold_is_written(self):
        self.ledger_present()
        script_call = self.failed_script_call(file='unattributed')
        self.assertNotIn(script_call, self.call_ids('return'))
        self.assertEqual(self.captured('callpy_failed'), [])
        done = self.agent_row('model_call_failed', call_id=script_call)
        self.assertEqual(done.returncode, 0, shown(done))
        self.one(self.rows(), source='agent', call_id=script_call)

    def test_on_default_fields_the_agents_row_is_written_once_and_only_when_it_names_its_call(self):
        (self.calls / 'config.json').write_text('{"fields": "default"}\n', encoding='utf-8')
        self.ledger_capture('cli_pre', 'cli_failed')
        self.assertIn('toolu_fx_cli_0015', self.call_ids('return'))
        self.assertEqual(self.captured('cli_failed'), [])
        done = self.agent_row('model_call_failed')
        self.assertEqual(done.returncode, 4, shown(done))
        self.assertIn('toolu_fx_cli_0015', done.stderr)
        self.assertEqual(self.rows(), [])
        done = self.agent_row('model_call_failed', call_id='toolu_fx_cli_0015')
        self.assertEqual(done.returncode, 0, shown(done))
        self.one(self.captured('read_served'), source='agent', call_id='toolu_fx_cli_0015')
        done = self.agent_row('model_call_failed', call_id='toolu_fx_cli_0015')
        self.assertEqual(done.returncode, 3, shown(done))

    def test_the_agents_row_giving_only_the_shell_calls_id_is_refused_and_the_call_keeps_one_row(self):
        """call.py makes its own call id, so the shell call's tool_use_id matches nothing the ledger holds."""
        script_call = self.failed_script_call('--session', SESSION)
        self.ledger_capture('callpy_failed')
        for when in ('before the hook', 'after the hook'):
            done = self.agent_row('model_call_failed', tool_use_id='toolu_fx_callpy_0016')
            self.assertEqual(done.returncode, 4, '%s: %s' % (when, shown(done)))
            self.assertIn(script_call, done.stderr, when)
            self.one(self.captured('callpy_failed'), source='ledger', call_id=script_call)

    def test_a_failed_call_the_ledger_does_not_list_is_written_with_the_id_the_refusal_offers(self):
        """The ledger holds a failed call.py call and no subagent call, so the agent has no id to give for its own."""
        script_call = self.failed_script_call('--session', SESSION)
        done = self.agent_row('subagent_failed')
        self.assertEqual(done.returncode, 4, shown(done))
        self.assertIn(script_call, done.stderr)
        self.assertIn('"unrecorded (not listed)" if yours is not one of them', done.stderr)
        self.assertEqual(self.rows(), [])
        for attempted in ('the first subagent call', 'the second subagent call'):
            done = self.agent_row('subagent_failed', call_id='unrecorded (not listed)', attempted=attempted)
            self.assertEqual(done.returncode, 0, '%s: %s' % (attempted, shown(done)))
        self.assertEqual([(r['call_id'], r['attempted']) for r in self.rows()],
                         [('unrecorded (not listed)', 'the first subagent call'),
                          ('unrecorded (not listed)', 'the second subagent call')])

    def test_a_shell_model_call_the_ledger_does_not_recognise_keeps_one_row_as_shell_exit_nonzero(self):
        payload = self.payload('bash_exit_1')
        payload['tool_input'] = dict(payload['tool_input'], command='ollama run a-model "Reply with the word ok."')
        done = self.capture(payload, script=LEDGER_SCRIPTS / 'capture_claude_code.py')
        self.assertEqual(done.returncode, 0, shown(done))
        self.assertEqual(self.call_ids('return'), [], 'subagent-ledger recognised the command')
        self.captured(payload)
        done = self.agent_row('shell_exit_nonzero')
        self.assertEqual(done.returncode, 4, shown(done))
        self.assertIn('hook', done.stderr)
        self.one(self.rows(), source='hook', **{'class': 'shell_exit_nonzero'})

        self.ledger = self.root / 'failures-with-no-hook'
        self.ledger.mkdir()
        done = self.agent_row('shell_exit_nonzero')
        self.assertEqual(done.returncode, 0, shown(done))
        self.one(self.rows(), source='agent', **{'class': 'shell_exit_nonzero'})

    def test_the_refusal_lists_the_failed_calls_and_no_served_one(self):
        self.ledger_present()
        self.ledger_capture('agent_failed_pre', 'agent_failed')
        returns = [(r['outcome'], r['call_id']) for r in lines(self.calls / ('%s.jsonl' % SESSION))
                   if r.get('record') == 'return']
        self.assertEqual([outcome for outcome, _ in returns], ['served', 'failed'])
        done = self.agent_row('subagent_failed')
        self.assertEqual(done.returncode, 4, shown(done))
        self.assertIn(returns[1][1], done.stderr)
        self.assertNotIn(returns[0][1], done.stderr)

    def test_a_failed_shell_model_call_gives_one_ledger_row_and_no_hook_row(self):
        self.ledger_capture('cli_pre', 'cli_failed')
        self.assertIn('toolu_fx_cli_0015', self.call_ids())
        row = self.one(self.captured('cli_failed'), source='ledger', call_id='toolu_fx_cli_0015')
        self.assertEqual(row['class'], 'model_call_failed')
        self.assertNotIn('tool_use_id', row)


class LedgerReadCarriesNamedClassesOnly(Scratch):
    """TC-4: the ledger read carries only the classes the owner table gives it.

    Each case runs beside another script's failed request, which the read does carry, so a capture that writes nothing
    fails it; and the control below runs each case again with the exclusions switched off in a planted scope, so a
    capture that carries everything fails it too.
    """

    BESIDE = 'fx-script-0303'

    def beside(self):
        self.plant('other_script_dispatch', 'other_script_return')

    def only_beside(self, rows):
        self.assertEqual([(r['source'], r.get('call_id')) for r in rows], [('ledger', self.BESIDE)], rows)

    def switched_off(self):
        """The shipped scope with every exclusion of the ledger read and the hook removed, the fetch route carried."""
        scope = json.loads((SCRIPTS / 'hook-scope.json').read_text(encoding='utf-8'))
        read = scope['ledger_read']
        read['never_reason_classes'], read['screen_persona'], read['own_calls'] = [], None, []
        read['routes']['fetch'] = 'model_call_failed'
        scope['own_commands'] = []
        scope['harnesses']['claude-code']['excluded_tools'] = []
        path = self.root / 'scope-exclusions-off.json'
        path.write_text(json.dumps(scope), encoding='utf-8')
        return path

    def setups(self):
        return [
            ('caller-stopped', lambda: self.plant('stopped_dispatch', 'stopped_return'), ['read_served'],
             'toolu_fx_stopped_0301'),
            ('labeller request', lambda: self.plant('labeller_dispatch', 'labeller_return'), ['read_served'],
             'fx-labeller-0302'),
            ('labeller command', lambda: None, ['labeller_failed'], 'toolu_fx_labeller_0017'),
            ('screening subagent', lambda: self.ledger_capture('screen_failed_pre', 'screen_failed'),
             ['screen_failed'], 'toolu_fx_screen_0010'),
            ('fetch 404 served', lambda: self.ledger_capture('webfetch_404_pre', 'webfetch_404'), ['webfetch_404'],
             'toolu_fx_fetch_404_0013'),
            ('excluded tool', lambda: None, ['taskstop_failed'], 'toolu_fx_taskstop_0011'),
        ]

    def test_a_session_ledger_with_no_failed_return_gives_zero_ledger_rows(self):
        self.ledger_present()
        self.assertEqual(self.captured('read_served', 'agent_served_post'), [])
        self.assertEqual(len(self.seen()), 1)

    def test_a_caller_stopped_subagent_gives_no_row(self):
        self.ledger_present()
        self.beside()
        self.plant('stopped_dispatch', 'stopped_return')
        self.only_beside(self.captured('read_served'))

    def test_a_failed_request_of_the_skills_labeller_gives_no_row(self):
        self.ledger_present()
        self.beside()
        self.plant('labeller_dispatch', 'labeller_return')
        self.only_beside(self.captured('read_served', 'labeller_failed'))

    def test_a_failed_labelling_run_of_the_moved_labeller_gives_no_row(self):
        self.ledger_present()
        self.beside()
        self.plant('labeller_run_dispatch', 'labeller_run_return')
        self.only_beside(self.captured('read_served'))

    def test_a_failed_screening_subagent_gives_no_row(self):
        self.ledger_present()
        self.beside()
        self.ledger_capture('screen_failed_pre', 'screen_failed')
        dispatch = [r for r in lines(self.calls / ('%s.jsonl' % SESSION)) if r.get('call_id') == 'toolu_fx_screen_0010'
                    and r.get('record') == 'dispatch']
        self.assertEqual([d.get('persona-name') for d in dispatch], ['agent-ethics-screen'])
        self.only_beside(self.captured('screen_failed'))

    def test_a_fetch_returning_404_that_the_harness_reported_served_gives_no_row(self):
        self.ledger_capture('webfetch_404_pre', 'webfetch_404')
        returns = [r for r in lines(self.calls / ('%s.jsonl' % SESSION)) if r.get('record') == 'return']
        self.assertEqual([(r.get('route'), r.get('outcome')) for r in returns], [('fetch', 'failed')])
        self.ledger_present()
        self.beside()
        self.only_beside(self.captured('webfetch_404'))

    def test_control_another_scripts_failed_model_request_is_carried(self):
        self.ledger_present()
        self.beside()
        row = self.one(self.captured('read_served'), source='ledger', call_id=self.BESIDE)
        self.assertEqual(row['class'], 'model_call_failed')

    def test_a_failed_call_of_an_excluded_tool_writes_no_hook_row(self):
        rows = self.captured('taskstop_failed', 'agent_failed', 'screen_failed', 'bash_exit_1')
        self.assertEqual([r.get('tool_use_id') for r in rows], ['toolu_fx_bash_exit_0001'])

    def test_control_with_the_exclusions_switched_off_each_case_writes_its_row(self):
        scope = self.switched_off()
        for name, setup, events, call_id in self.setups():
            with self.subTest(case=name):
                self.tearDown_scratch()
                self.ledger_present()
                setup()
                for event in events:
                    done = self.capture(event, '--scope', str(scope))
                    self.assertEqual(done.returncode, 0, shown(done))
                ids = [r.get('call_id') or r.get('tool_use_id') for r in self.rows()]
                self.assertIn(call_id, ids, '%s: with its exclusion off the case writes its row' % name)

    def tearDown_scratch(self):
        """Empty the scratch ledgers between the control's cases."""
        for folder in (self.ledger, self.calls):
            shutil.rmtree(folder, True)
            folder.mkdir()
        (self.calls / 'config.json').write_text('{"fields": "all"}\n', encoding='utf-8')


class Refusals(Scratch):
    """TC-5: a refusal before the call ran, read from the transcript at a later event."""

    def test_a_shell_tool_denial_and_a_sandbox_refusal_give_one_refusal_row_each(self):
        self.use_transcripts()
        self.plant_seen(BEFORE_TRANSCRIPT)
        rows = self.captured('exit_post_failure', 'quote_served', 'read_served')
        by_id = dict((r.get('tool_use_id'), r) for r in rows)
        self.assertEqual(len(rows), 3, rows)
        for tool_use_id in ('toolu_fx_tr_deny_0101', 'toolu_fx_tr_sandbox_0102'):
            row = by_id[tool_use_id]
            self.valid(row)
            self.assertEqual((row['class'], row['source'], row['kind'], row['actor']),
                             ('refused_before_run', 'hook', 'mechanical', 'parent'))
        self.assertIn('has been denied', by_id['toolu_fx_tr_deny_0101']['claim'])
        self.assertIn('allowed_domains', by_id['toolu_fx_tr_sandbox_0102']['claim'])
        self.assertEqual(by_id['toolu_fx_tr_exit_0103']['class'], 'shell_exit_nonzero')
        self.assertNotIn('toolu_fx_tr_quote_0104', by_id)
        self.assertNotIn('toolu_fx_tr_orphan_0105', by_id)

    def test_a_sleep_guard_in_a_subagents_transcript_gives_one_row_naming_the_agent(self):
        self.use_transcripts()
        self.plant_seen(BEFORE_TRANSCRIPT)
        self.transcript.write_text('', encoding='utf-8')
        rows = self.captured('subagent_bash_failed', 'subagent_stop')
        by_id = dict((r.get('tool_use_id'), r) for r in rows)
        self.assertEqual(sorted(by_id), ['toolu_fx_lane_bash_0018', 'toolu_fx_tr_sleep_0201'])
        sleep = by_id['toolu_fx_tr_sleep_0201']
        self.valid(sleep)
        self.assertEqual((sleep['class'], sleep['source'], sleep['actor']), ('refused_before_run', 'hook', AGENT))
        self.assertEqual(by_id['toolu_fx_lane_bash_0018']['class'], 'shell_exit_nonzero')

    def test_a_refusal_already_carried_is_not_written_again(self):
        self.use_transcripts()
        self.plant_seen(BEFORE_TRANSCRIPT)
        self.captured('exit_post_failure', 'quote_served')
        before = len(self.rows())
        self.assertEqual(before, 3, self.rows())
        self.captured('read_served', 'git_status_served')
        self.assertEqual(len(self.rows()), before)
        self.assertEqual(self.errors(), [])


class MidSession(Scratch):
    """Rework 1 (revision 1.12, D-8): a refusal is read only from results timestamped at or after the seen line."""

    def test_error_results_from_before_the_first_event_give_no_refusal_row(self):
        self.use_transcripts()
        self.plant_seen(AFTER_TRANSCRIPT)
        rows = self.captured('quote_served', 'read_served')
        self.assertEqual([r for r in rows if r['class'] == 'refused_before_run'], [], rows)
        self.assertEqual(rows, [])

    def test_a_refusal_after_the_seen_line_still_gives_its_row(self):
        self.use_transcripts()
        self.plant_seen(BETWEEN)
        rows = self.captured('exit_post_failure', 'quote_served')
        self.assertEqual(sorted((r['tool_use_id'], r['class']) for r in rows),
                         [('toolu_fx_tr_exit_0103', 'shell_exit_nonzero'),
                          ('toolu_fx_tr_sandbox_0102', 'refused_before_run')], rows)

    def test_the_first_event_itself_reads_no_earlier_result(self):
        self.use_transcripts()
        self.assertEqual(self.captured('quote_served'), [])
        self.assertEqual(len(self.seen()), 1)


class SessionStartEvent(Scratch):
    """Rework 2 (revision 1.14, D-13): SessionStart runs the checks and writes the seen line, and nothing else, so a
    refusal made before the session's first post event is still read at a later event."""

    def denial_now(self):
        """A denied call and its error result, timestamped after the seen line, as the session's first call."""
        stamp = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=1)).strftime(
            '%Y-%m-%dT%H:%M:%S.000Z')
        entries = [line for line in self.fill((FIXTURES / 'claude-code-transcript.jsonl').read_text(
            encoding='utf-8')).splitlines()[:2]]
        out = []
        for line in entries:
            entry = json.loads(line)
            entry['timestamp'] = stamp
            out.append(json.dumps(entry))
        self.transcript.write_text('\n'.join(out) + '\n', encoding='utf-8')

    def test_a_denial_before_the_first_post_event_gives_one_refusal_row_after_session_start(self):
        self.assertEqual(self.captured('session_start'), [])
        self.assertEqual(len(self.seen()), 1)
        self.denial_now()
        rows = self.captured('read_served')
        self.assertEqual([(r['tool_use_id'], r['class'], r['source']) for r in rows],
                         [('toolu_fx_tr_deny_0101', 'refused_before_run', 'hook')], rows)

    def test_without_session_start_the_same_denial_is_not_read(self):
        self.denial_now()
        time.sleep(1.2)
        self.assertEqual(self.captured('read_served'), [])

    def test_session_start_writes_the_seen_line_and_nothing_else(self):
        self.use_transcripts()
        self.ledger_present()
        self.ledger_capture('agent_failed_pre', 'agent_failed')
        self.assertEqual(self.captured('session_start'), [])
        self.assertEqual(len(self.seen()), 1)
        self.assertEqual(self.errors(), [])

    def test_session_start_reads_no_transcript_so_a_missing_path_leaves_no_error_line(self):
        payload = self.payload('session_start')
        del payload['transcript_path']
        done = self.capture(payload)
        self.assertEqual((done.returncode, done.stdout), (0, ''), shown(done))
        self.assertEqual(len(self.seen()), 1)
        self.assertEqual(self.errors(), [])

    def test_a_session_start_with_no_session_id_records_it_unrecorded(self):
        payload = self.payload('session_start')
        del payload['session_id']
        self.capture(payload)
        self.assertEqual([s['session'] for s in self.seen()], ['unrecorded (session_id absent from SessionStart)'])


class OwnerTableAndScope(Scratch):
    """TC-1 for the captures, and TC-5's statement of partial support."""

    def test_an_owner_table_with_no_rows_stops_the_capture_naming_rows(self):
        done = self.capture('bash_exit_1', '--owners', str(OWNER_FIXTURES / 'empty.json'))
        self.assertEqual(done.returncode, 0, shown(done))
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.seen(), [])
        errors = self.errors()
        self.assertEqual(len(errors), 1, self.log())
        self.assertIn('rows', errors[0]['reason'])

    def test_the_shipped_scope_states_codex_as_partial_naming_each_unseen_class(self):
        scope = json.loads((SCRIPTS / 'hook-scope.json').read_text(encoding='utf-8'))
        codex = scope['harnesses']['codex']
        self.assertEqual(codex['support'], 'partial')
        self.assertTrue(codex['unseen_classes'])
        for name, entry in scope['harnesses'].items():
            if entry['support'] == 'partial':
                self.assertTrue(entry['unseen_classes'], name)

    def test_a_partial_harness_naming_no_unseen_class_stops_the_capture_naming_it(self):
        scope = json.loads((SCRIPTS / 'hook-scope.json').read_text(encoding='utf-8'))
        scope['harnesses']['codex']['unseen_classes'] = []
        fake = self.root / 'scope-partial-none-unseen.json'
        fake.write_text(json.dumps(scope), encoding='utf-8')
        done = self.capture('bash_exit_1', '--scope', str(fake))
        self.assertEqual(done.returncode, 0, shown(done))
        self.assertEqual(self.rows(), [])
        reasons = ' '.join(e['reason'] for e in self.errors())
        self.assertIn('codex', reasons)
        self.assertIn('unseen', reasons)

    def test_the_excluded_tools_are_subagent_ledgers_dispatch_and_stop_tools(self):
        scope = json.loads((SCRIPTS / 'hook-scope.json').read_text(encoding='utf-8'))
        tools = json.loads((LEDGER_SCRIPTS / 'subagent-tools.json').read_text(encoding='utf-8'))['harnesses']
        cc = tools['claude-code']
        self.assertEqual(sorted(scope['harnesses']['claude-code']['excluded_tools']),
                         sorted(cc['tools'] + [s['tool'] for s in cc['stop']]))
        self.assertEqual(sorted(scope['harnesses']['opencode']['excluded_tools']), sorted(tools['opencode']['tools']))

    def test_every_harness_the_owner_table_names_has_a_scope_entry_and_no_other(self):
        scope = json.loads((SCRIPTS / 'hook-scope.json').read_text(encoding='utf-8'))
        owners = json.loads((SCRIPTS / 'owners.json').read_text(encoding='utf-8'))
        self.assertEqual(sorted(set(r['harness'] for r in owners['rows'])), sorted(scope['harnesses']))


class EveryPath(Scratch):
    """The capture exits 0 and prints nothing on every path, and a refused or failed write leaves an error line."""

    def test_a_payload_that_is_not_json_leaves_one_error_line_and_exits_0(self):
        done = self.capture('read_served', text='this is not json')
        self.assertEqual((done.returncode, done.stdout), (0, ''), shown(done))
        errors = self.errors('malformed')
        self.assertEqual(len(errors), 1, self.log())
        self.assertEqual(schemas.validate(errors[0], CAPTURE_SCHEMA), [])

    def test_a_write_that_fails_puts_its_error_line_on_standard_error_and_exits_0(self):
        blocked = self.root / 'a-file'
        blocked.write_text('not a folder\n', encoding='utf-8')
        done = self.capture('bash_exit_1', ledger=blocked / 'failures')
        self.assertEqual((done.returncode, done.stdout), (0, ''), shown(done))
        self.assertIn('"line": "error"', done.stderr)
        self.assertIn('"stage": "write"', done.stderr)

    def test_a_duplicate_offered_by_a_second_event_leaves_a_duplicate_line_not_a_write_line(self):
        self.captured('bash_exit_1')
        done = self.agent_row('shell_exit_nonzero', tool_use_id='toolu_fx_bash_exit_0001')
        self.assertIn(done.returncode, (3, 4), shown(done))
        self.assertEqual(self.errors('malformed', 'write'), [])


if __name__ == '__main__':
    unittest.main()
