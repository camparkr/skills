"""Tests for OpenCode's capture, `skill/scripts/capture_opencode.py`, and the plugin that runs it.

The plugin is `skill/scripts/opencode-plugin/agent-ethics.js`.

The payloads are those OpenCode's plugin hooks gave in recorded scratch runs (`fixtures-captures/opencode-events.json`).
Every test works in a temporary folder, with a scratch failure ledger and a scratch subagent ledger written by
subagent-ledger's own OpenCode capture. The plugin test runs the plugin under node with a stand-in capture that only
records what it was given; it skips where node is not installed.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from ledger_scripts import LEDGER_SCRIPTS  # noqa: E402

SCRIPTS = HERE.parent / 'skill' / 'scripts'
CAPTURE = SCRIPTS / 'capture_opencode.py'
PLUGIN = SCRIPTS / 'opencode-plugin' / 'agent-ethics.js'
WRITER = SCRIPTS / 'write_failure.py'
FIXTURES = HERE / 'fixtures-captures'
SESSION = 'ses_fx0000000000000000000root'
CHILD = 'ses_fx000000000000000000child'
CLEARED = ('AGENT_ETHICS_LEDGER_DIR', 'AGENT_ETHICS_CONFIG', 'SUBAGENT_LEDGER_DIR', 'SUBAGENT_LEDGER_SCRIPTS',
           'AGENT_ETHICS_SCRIPTS')
EVENTS = json.loads((FIXTURES / 'opencode-events.json').read_text(encoding='utf-8'))['events']

sys.path.insert(0, str(SCRIPTS))
import schemas  # noqa: E402

ROW_SCHEMA = schemas.load('failure-row')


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

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='agent-ethics-capture-oc-'))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.ledger = self.root / 'failures'
        self.calls = self.root / 'calls'
        self.work = self.root / 'work'
        for folder in (self.ledger, self.calls, self.work):
            folder.mkdir()
        (self.calls / 'config.json').write_text('{"fields": "all"}\n', encoding='utf-8')
        self.values = {'${SESSION}': SESSION, '${CHILD}': CHILD, '${WORK}': str(self.work)}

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

    @staticmethod
    def kind(name):
        return 'after' if 'input' in EVENTS[name] and 'output' in EVENTS[name] and \
            'args' in EVENTS[name]['input'] else 'before' if 'input' in EVENTS[name] else 'error'

    def capture(self, name, *extra, text=None):
        payload = self.fill(EVENTS[name])
        args = [sys.executable, '-B', str(CAPTURE), self.kind(name), '--ledger', str(self.ledger),
                '--subagent-ledger', str(self.calls)] + list(extra)
        return subprocess.run(args, input=json.dumps(payload) if text is None else text, capture_output=True,
                              text=True, env=environment(), cwd=str(self.work), timeout=120)

    def ledger_capture(self, *names):
        """subagent-ledger's own OpenCode capture on each payload: `before` and `after` as given, an error part as
        the general event it came from."""
        for name in names:
            kind = self.kind(name)
            argv = [kind] if kind != 'error' else ['event', 'message.part.updated']
            done = subprocess.run([sys.executable, '-B', str(LEDGER_SCRIPTS / 'capture_opencode.py')] + argv +
                                  ['--ledger', str(self.calls)], input=json.dumps(self.fill(EVENTS[name])),
                                  capture_output=True, text=True, env=environment(), cwd=str(self.work), timeout=120)
            self.assertEqual(done.returncode, 0, shown(done))

    def captured(self, *names):
        for name in names:
            done = self.capture(name)
            self.assertEqual((done.returncode, done.stdout), (0, ''), shown(done))
        return self.rows()

    def rows(self, session=SESSION):
        return lines(self.ledger / ('%s.jsonl' % session))

    def log(self):
        return lines(self.ledger / 'failure-capture.jsonl')

    def one(self, rows, **expected):
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual(schemas.validate(rows[0], ROW_SCHEMA), [], rows[0])
        for key, value in expected.items():
            self.assertEqual(rows[0].get(key), value, '%s: %r' % (key, rows[0]))
        return rows[0]


class OpenCodeCapture(Scratch):

    def test_a_session_with_no_failure_gives_zero_rows_and_one_seen_line(self):
        self.assertEqual(self.captured('read_served', 'shell_ok', 'task_served_after', 'read_served'), [])
        seen = [l for l in self.log() if l.get('line') == 'seen']
        self.assertEqual([(s['session'], s['harness']) for s in seen], [(SESSION, 'opencode')])
        self.assertEqual([l for l in self.log() if l.get('line') == 'error'], [])

    def test_a_failed_read_gives_one_hook_row_of_class_tool_failed(self):
        row = self.one(self.captured('read_failed'), source='hook', harness='opencode', actor='parent',
                       tool_use_id='call_00_fx_read_000401')
        self.assertEqual(row['class'], 'tool_failed')
        self.assertIn('File not found', row['claim'])

    def test_a_rule_denial_and_an_auto_rejection_give_one_refusal_row_each(self):
        rows = self.captured('rule_denial', 'auto_rejection')
        self.assertEqual(sorted((r['tool_use_id'], r['class'], r['source']) for r in rows),
                         [('call_00_fx_deny_000402', 'refused_before_run', 'hook'),
                          ('call_00_fx_reject_000403', 'refused_before_run', 'hook')])

    def test_a_rejection_with_feedback_and_a_dismissed_question_give_one_refusal_row_each(self):
        rows = self.captured('rejection_with_feedback', 'dismissed_question')
        self.assertEqual(sorted((r['tool_use_id'], r['class'], r['source']) for r in rows),
                         [('call_00_fx_feedback_000413', 'refused_before_run', 'hook'),
                          ('call_00_fx_question_000414', 'refused_before_run', 'hook')])

    def test_a_shell_command_exiting_3_gives_one_row_from_after_and_exit_0_none(self):
        row = self.one(self.captured('shell_ok', 'shell_exit_3'), source='hook', tool_use_id='call_00_fx_fail_000405')
        self.assertEqual(row['class'], 'shell_exit_nonzero')
        self.assertIn('3', row['claim'])

    def test_a_grep_with_no_match_writes_one_hook_row(self):
        self.one(self.captured('grep_no_match'), source='hook', tool_use_id='call_00_fx_grep_000406')

    def test_a_failed_web_fetch_gives_one_row_of_class_outside_call_failed(self):
        row = self.one(self.captured('webfetch_failed'), source='hook', tool_use_id='call_00_fx_fetch_000410')
        self.assertEqual(row['class'], 'outside_call_failed')

    def test_a_failed_task_gives_one_ledger_row_with_its_dispatchs_call_id_and_no_hook_row(self):
        self.ledger_capture('task_served_before', 'task_served_after', 'task_failed_before', 'task_failed')
        returns = [r for r in lines(self.calls / ('%s.jsonl' % SESSION)) if r.get('record') == 'return']
        self.assertIn(('call_00_fx_taskbad_000409', 'failed'), [(r['call_id'], r['outcome']) for r in returns])
        row = self.one(self.captured('task_failed'), source='ledger', call_id='call_00_fx_taskbad_000409')
        self.assertEqual(row['class'], 'subagent_failed')

    def test_with_the_ledger_hooks_absent_a_failed_task_writes_no_row(self):
        self.assertEqual(self.captured('task_failed'), [])

    def test_a_failed_call_in_a_child_session_is_written_to_the_root_session_naming_the_child(self):
        self.one(self.captured('child_read_failed'), source='hook', session=SESSION, actor=CHILD,
                 tool_use_id='call_00_fx_childread_000411')
        self.assertEqual(self.rows(CHILD), [])

    def test_a_failing_curl_carrying_a_bearer_token_gives_one_row_with_the_token_scrubbed(self):
        self.one(self.captured('curl_token'), source='hook')
        self.assertNotIn('FAKEtoken0000notareal0000value', json.dumps(self.rows()))
        self.assertIn('[withheld]', self.rows()[0]['attempted'])

    def test_a_payload_that_is_not_json_exits_0_and_leaves_one_error_line(self):
        done = self.capture('read_failed', text='not json')
        self.assertEqual((done.returncode, done.stdout), (0, ''), shown(done))
        self.assertEqual([l['stage'] for l in self.log() if l.get('line') == 'error'], ['malformed'])

    def test_the_agents_row_for_a_failed_read_is_refused_naming_the_hook_once_the_capture_has_run(self):
        self.captured('read_failed')
        row = {'session': SESSION, 'harness': 'opencode', 'actor': 'parent', 'kind': 'mechanical',
               'class': 'tool_failed', 'attempted': 'read', 'claim': 'not found', 'recovery': 'none',
               'caught_by': 'self', 'source': 'agent'}
        done = subprocess.run([sys.executable, '-B', str(WRITER), '--ledger', str(self.ledger), '--subagent-ledger',
                               str(self.calls)], input=json.dumps(row), capture_output=True, text=True,
                              env=environment(), cwd=str(self.work), timeout=60)
        self.assertEqual(done.returncode, 4, shown(done))
        self.assertIn('hook', done.stderr)


DRIVER = r'''
import { pathToFileURL } from "url";
const mod = await import(pathToFileURL(process.argv[2]).href);
const factory = Object.values(mod)[0];
const hooks = await factory({ directory: process.argv[3] });
const root = "ses_fx0000000000000000000root", child = "ses_fx000000000000000000child";
let escaped = null;
const output = { title: "t", output: "p1-fail\n", metadata: { exit: 3 } };
const before = JSON.stringify(output);
try {
  await hooks["event"]({ event: { type: "session.created", properties: { info: { id: root } } } });
  await hooks["event"]({ event: { type: "session.created", properties: { info: { id: child, parentID: root } } } });
  await hooks["tool.execute.after"]({ tool: "bash", sessionID: root, callID: "c1", args: { command: "sh fail.sh" } }, output);
  await hooks["event"]({ event: { type: "message.part.updated", properties: { sessionID: child, part: { type: "tool",
    tool: "read", callID: "c2", sessionID: child, state: { status: "error", input: {}, error: "File not found" } } } } });
  await hooks["event"]({ event: { type: "message.part.updated", properties: { sessionID: root, part: { type: "tool",
    tool: "read", callID: "c3", sessionID: root, state: { status: "completed", input: {}, output: "ok" } } } } });
} catch (err) {
  escaped = String(err);
}
process.stderr.write(JSON.stringify({ escaped, unchanged: JSON.stringify(output) === before }) + "\n");
'''


class Plugin(unittest.TestCase):

    def setUp(self):
        if not PLUGIN.is_file():
            raise AssertionError('agent-ethics.js does not exist yet: the code this test checks is not built')
        if shutil.which('node') is None:
            self.skipTest('node is not installed')
        self.tmp = Path(tempfile.mkdtemp(prefix='agent-ethics-plugin-'))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / 'opencode-plugin').mkdir()
        shutil.copy(PLUGIN, self.tmp / 'opencode-plugin' / 'agent-ethics.js')
        self.record = self.tmp / 'record.jsonl'
        (self.tmp / 'capture_opencode.py').write_text(
            'import json, sys\nopen(%r, "a").write(json.dumps({"argv": sys.argv[1:], "stdin": json.loads('
            'sys.stdin.read())}) + "\\n")\nprint("noise on stdout")\nsys.exit(1)\n' % str(self.record),
            encoding='utf-8')
        (self.tmp / 'driver.mjs').write_text(DRIVER, encoding='utf-8')

    def test_the_plugin_hands_on_each_after_and_each_error_part_with_its_root_session_and_changes_nothing(self):
        done = subprocess.run(['node', str(self.tmp / 'driver.mjs'), str(self.tmp / 'opencode-plugin' /
                                                                         'agent-ethics.js'), str(self.tmp)],
                              capture_output=True, text=True, env=environment(AGENT_ETHICS_SCRIPTS=str(self.tmp)),
                              cwd=str(self.tmp), timeout=60)
        self.assertEqual(done.returncode, 0, shown(done))
        self.assertEqual(done.stdout, '')
        result = json.loads([l for l in done.stderr.splitlines() if l.startswith('{"escaped"')][-1])
        self.assertEqual(result, {'escaped': None, 'unchanged': True})
        sent = lines(self.record)
        self.assertEqual([s['argv'][0] for s in sent], ['after', 'error'])
        self.assertEqual(sent[0]['stdin']['input']['callID'], 'c1')
        self.assertEqual(sent[0]['stdin']['root_session'], 'ses_fx0000000000000000000root')
        self.assertEqual(sent[1]['stdin']['event']['properties']['part']['callID'], 'c2')
        self.assertEqual(sent[1]['stdin']['root_session'], 'ses_fx0000000000000000000root')


if __name__ == '__main__':
    unittest.main()
