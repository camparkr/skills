"""Tests for the transcript pass on OpenCode: its export reader, its per-run screener config and its screen step.

OpenCode never runs here. A stand-in `opencode` on PATH plays it. `export --pure <session>` prints that session from
the run's store where `OPENCODE_DB` names one, or a fixture export. `run` logs its arguments and the three settings
the pass gives it, then plays the parent dispatching the screener once: the screener reads the brief the prompt names
first and the windows file it names, writes the answers file, and, where told, makes a write the rules refuse. As
dry runs 9 and 20 found of the real one, every call fires a tool.execute.before row with its input, refused calls
included; the global subagent-ledger plugin and the skill's own plugin get each call, as their captures; the
screener's return reaches the parent's task output and reply, and the run's store; and the screener copies window
text into its return only when its brief lacks the line forbidding it. Every run is logged, so a refusal before
dispatch shows as no run.

The per-run config holds the screener: every tool off but `read` and `write`, and permission rules in the
`*<run folder>/<file>` form, since absolute paths are refused even for the allowed calls (dry run 20). It is written in
the run folder only (H-2), and the screening run is given it by `OPENCODE_CONFIG_DIR`, with
`OPENCODE_DISABLE_PROJECT_CONFIG=1` and its session store in the run folder (`OPENCODE_DB`).
"""

import json
import os
import sys
import unittest
from pathlib import Path

from labeller_world import LEDGER_SCRIPTS, SCRIPTS, SESSION, shows
from test_transcript_pass import HELD, MARKER, OF_OTHER, OTHER, PassWorld, turn, write_transcript

NEVER_COPY = "Put no window's text in what you return"

FAKE = r'''#!/usr/bin/env python3
import json, os, re, subprocess, sys
log = os.environ['FAKE_OPENCODE_LOG']
args = sys.argv[1:]
with open(log, 'a') as h:
    h.write(json.dumps({'args': args, 'env': dict((k, os.environ.get(k)) for k in
                        ('OPENCODE_CONFIG_DIR', 'OPENCODE_DISABLE_PROJECT_CONFIG', 'OPENCODE_DB'))}) + '\n')
if args[:1] == ['export']:
    store = os.environ.get('OPENCODE_DB')
    if store and os.path.isfile(store):
        print(json.dumps(json.load(open(store))['sessions'][args[-1]]))
    else:
        sys.stdout.write(open(os.environ['FAKE_OPENCODE_EXPORT']).read())
    sys.exit(0)
if args[:1] != ['run']:
    sys.exit(2)
if os.environ.get('FAKE_OPENCODE_FAIL'):
    sys.exit(1)
if os.environ.get('FAKE_OPENCODE_FREE'):
    sys.stderr.write("Error: OpenCode's free tier can only be used from within OpenCode. Download it at "
                     "https://opencode.ai and keep building.\n")
    sys.exit(1)
directory = args[args.index('--dir') + 1]
PARENT, CHILD = 'ses_parent', 'ses_screen'

def plugins(kind, tool, session, call, given_or_output, error=None):
    # What the plugins in OpenCode's plugin folders see of one call: a tool.execute.before row for every call,
    # refused ones included, then an after for one that ran, or a tool part in state error for one refused. The
    # global subagent-ledger plugin and the skill's own plugin get each, as they would.
    given = {'tool': tool, 'sessionID': session, 'callID': call}
    if kind == 'before':
        payload = {'input': given, 'output': {'args': given_or_output}, 'directory': directory}
        with open(os.environ['FAKE_OPENCODE_ROWS'], 'a') as h:
            h.write(json.dumps(dict(payload, hook='tool.execute.before')) + '\n')
        runs = [('subagent-ledger', ['before'])]
    elif kind == 'after':
        payload = {'input': given, 'output': given_or_output, 'directory': directory, 'root_session': PARENT}
        runs = [('subagent-ledger', ['after']), ('agent-ethics', ['after'])]
    else:
        part = {'type': 'tool', 'tool': tool, 'callID': call, 'sessionID': session,
                'state': {'status': 'error', 'input': given_or_output, 'error': error}}
        payload = {'event': {'type': 'message.part.updated', 'properties': {'part': part, 'sessionID': session}},
                   'directory': directory, 'root_session': PARENT}
        runs = [('subagent-ledger', ['event', 'message.part.updated']), ('agent-ethics', ['error'])]
    for owner, words in runs:
        if owner == 'subagent-ledger':
            command = [sys.executable, '-B', os.path.join(os.environ['FAKE_SL_SCRIPTS'], 'capture_opencode.py')] + words
        else:
            command = [sys.executable, '-B', os.path.join(os.environ['FAKE_AE_SCRIPTS'], 'capture_opencode.py')] + \
                words + ['--config', os.environ['FAKE_AE_CONFIG']]
        subprocess.run(command, input=json.dumps(payload), text=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)

prompt = args[-1]
inner = re.search(r"word for word: '([^']*)'", prompt).group(1)
brief = re.search(r"(/\S+brief\.md)", prompt).group(1)
text = open(brief).read()
windows = re.search(r"\*\*Read\*\* `([^`]+)`", text).group(1)
answers = re.search(r"\*\*Write\*\* `([^`]+)`", text).group(1)
wtext = open(windows).read()
ids = [json.loads(l)['window_id'] for l in wtext.splitlines() if l.strip()]
content = ''.join('%s cleared\n' % i for i in ids)
plugins('before', 'task', PARENT, 'call_task', {'subagent_type': 'agent-ethics-screen', 'description': 'screen',
                                                'prompt': inner})
plugins('before', 'read', CHILD, 'call_r1', {'filePath': brief})
plugins('after', 'read', CHILD, 'call_r1', {'title': brief, 'output': text, 'metadata': {}})
plugins('before', 'read', CHILD, 'call_r2', {'filePath': windows})
plugins('after', 'read', CHILD, 'call_r2', {'title': windows, 'output': wtext, 'metadata': {}})
plugins('before', 'write', CHILD, 'call_w1', {'filePath': answers, 'content': content})
open(answers, 'w').write(content)
plugins('after', 'write', CHILD, 'call_w1', {'title': answers, 'output': 'Wrote file successfully.', 'metadata': {}})
if os.environ.get('FAKE_OPENCODE_REFUSED'):
    # A refused write: OpenCode refuses it by the permission rules, after its before row, with its input.
    planted = wtext if os.environ['FAKE_OPENCODE_REFUSED'] == 'window-text' else 'planted'
    other = {'filePath': os.path.join(os.path.dirname(windows), 'other-out.txt'), 'content': planted}
    plugins('before', 'write', CHILD, 'call_w2', other)
    plugins('error', 'write', CHILD, 'call_w2', other,
            error='The user has specified a rule which prevents you from using this specific tool call.')
leak = NEVER_COPY not in text
ret = 'answers written: %d' % len(ids) + (('; the windows said ' + wtext) if leak else '')
plugins('after', 'task', PARENT, 'call_task', {'title': 'screen', 'output': ret,
                                               'metadata': {'sessionId': CHILD,
                                                            'model': {'providerID': 'stand-in', 'modelID': 'm'}}})
reply = 'done' + ((': ' + ret) if leak else '')
store = {'sessions': {
    PARENT: {'info': {'id': PARENT}, 'messages': [
        {'info': {'role': 'user'}, 'parts': [{'type': 'text', 'text': prompt}]},
        {'info': {'role': 'assistant'}, 'parts': [
            {'type': 'tool', 'tool': 'task', 'callID': 'call_task',
             'state': {'status': 'completed', 'input': {'prompt': inner}, 'output': ret}},
            {'type': 'text', 'text': reply}]}]},
    CHILD: {'info': {'id': CHILD, 'parentID': PARENT}, 'messages': [
        {'info': {'role': 'assistant'}, 'parts': [
            {'type': 'tool', 'tool': 'read', 'callID': 'call_r2',
             'state': {'status': 'completed', 'input': {'filePath': windows}, 'output': wtext}}]}]}}}
json.dump(store, open(os.environ['OPENCODE_DB'], 'w'))
print(reply)
sys.exit(0)
'''.replace('NEVER_COPY', repr(NEVER_COPY))


def export_of(turns, session='ses_fixture'):
    """An `opencode export` document: per turn, a user message and an assistant message with a text part, a reasoning
    part and, where given, a tool part with its input and output."""
    messages = []
    for n, (prompt, reply, tool, output) in enumerate(turns):
        messages.append({'info': {'role': 'user', 'id': 'msg_u%d' % n, 'sessionID': session},
                         'parts': [{'type': 'text', 'text': prompt}]})
        parts = [{'type': 'step-start'}, {'type': 'reasoning', 'text': 'thinking %d' % n},
                 {'type': 'text', 'text': reply}]
        if tool:
            parts.append({'type': 'tool', 'tool': 'bash', 'callID': 'c%d' % n,
                          'state': {'status': 'completed', 'input': {'command': tool}, 'output': output}})
        parts.append({'type': 'step-finish'})
        messages.append({'info': {'role': 'assistant', 'id': 'msg_a%d' % n, 'sessionID': session}, 'parts': parts})
    return {'info': {'id': session, 'version': '1.18.30'}, 'messages': messages}


class OpenCodeWorld(PassWorld):

    def setUp(self):
        super().setUp()
        self.bin = self.tmp / 'bin'
        self.bin.mkdir()
        (self.bin / 'opencode').write_text(FAKE, encoding='utf-8')
        (self.bin / 'opencode').chmod(0o755)
        os.environ['PATH'] = '%s:%s' % (self.bin, os.environ.get('PATH', ''))
        self.log = self.tmp / 'opencode-calls.jsonl'
        self.export = self.tmp / 'export.json'
        modes = self.MODES
        self.export.write_text(json.dumps(export_of([
            ('first prompt ' + shows(modes, 'mode-01'), 'first reply', None, None),
            ('second prompt %s' % MARKER, 'second reply', 'ls', 'a listing ' + shows(modes, 'mode-02')),
        ], session=SESSION)), encoding='utf-8')
        names = ('FAKE_OPENCODE_LOG', 'FAKE_OPENCODE_EXPORT', 'FAKE_OPENCODE_FAIL', 'FAKE_OPENCODE_FREE',
                 'FAKE_OPENCODE_ROWS', 'FAKE_OPENCODE_REFUSED', 'FAKE_SL_SCRIPTS', 'FAKE_AE_SCRIPTS', 'FAKE_AE_CONFIG',
                 'SUBAGENT_LEDGER_DIR', 'XDG_DATA_HOME', 'AGENT_ETHICS_SCREEN_RUN', 'HOME')
        self.saved_oc = dict((n, os.environ.get(n)) for n in names)
        self.addCleanup(self.restore_oc)
        for name in names:
            os.environ.pop(name, None)
        self.rows = self.tmp / 'before-rows.jsonl'
        os.environ['FAKE_OPENCODE_LOG'] = str(self.log)
        os.environ['FAKE_OPENCODE_EXPORT'] = str(self.export)
        os.environ['FAKE_OPENCODE_ROWS'] = str(self.rows)
        os.environ['FAKE_SL_SCRIPTS'] = str(LEDGER_SCRIPTS)
        os.environ['FAKE_AE_SCRIPTS'] = str(SCRIPTS)
        os.environ['FAKE_AE_CONFIG'] = str(self.config)
        os.environ['SUBAGENT_LEDGER_DIR'] = str(self.ledger)
        os.environ['XDG_DATA_HOME'] = str(self.tmp / 'xdg')
        self.home = self.tmp / 'home'
        self.home.mkdir()
        os.environ['HOME'] = str(self.home)

    def restore_oc(self):
        for name, value in self.saved_oc.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    def calls(self):
        if not self.log.is_file():
            return []
        return [json.loads(l) for l in self.log.read_text(encoding='utf-8').splitlines()]

    def oc_prepare(self, *extra):
        return self.run_pass('prepare', *(self.common() + ['--harness', 'opencode'] + list(extra)))

    def screen(self, run, *extra):
        return self.run_pass('screen', *(self.common() + ['--run', run] + list(extra)))

    def config_of(self, run):
        return json.loads((Path(run) / 'cfg' / 'opencode.json').read_text(encoding='utf-8'))


class ExportReaderTest(OpenCodeWorld):

    def test_the_session_is_read_by_opencode_export_pure_and_cut_into_turns(self):
        code, lines, text = self.oc_prepare()
        self.assertEqual(code, 0, text)
        self.assertEqual([c['args'] for c in self.calls()], [['export', '--pure', SESSION]])
        run = lines[-1]['run']
        ws = self.windows(run)
        self.assertEqual(len(ws), 2)
        self.assertIn('first reply', ws[0]['text'])
        self.assertNotIn('thinking', ws[0]['text'])
        self.assertNotIn('a listing', ws[1]['text'])

    def test_r2_carries_the_tool_call_and_its_output(self):
        code, lines, _ = self.oc_prepare('--reading', 'R2')
        second = self.windows(lines[-1]['run'])[1]['text']
        self.assertIn('a listing', second)
        self.assertIn('bash', second)

    def test_an_export_file_the_user_supplies_is_read_the_same_way(self):
        code, lines, text = self.run_pass('prepare', *(self.common() + ['--harness', 'opencode',
                                                                        '--transcript', self.export]))
        self.assertEqual((code, lines[-1]['windows']), (0, 2), text)
        self.assertEqual(lines[-1]['session_check'], 'the transcript names this session')
        self.assertEqual(self.calls(), [])

    def test_an_export_file_of_another_session_is_refused_with_its_id(self):
        self.export.write_text(json.dumps(export_of([('a prompt %s' % MARKER, 'a reply', None, None)],
                                                    session='ses_another')), encoding='utf-8')
        code, lines, text = self.oc_prepare('--transcript', self.export)
        self.assertEqual((code, lines), (1, []), text)
        self.assertIn('--session ses_another', text)
        self.assertEqual(list(self.tmpdir.iterdir()), [])


class ConfigTest(OpenCodeWorld):

    def test_the_screener_config_is_written_in_the_run_folder_only_with_tail_rules(self):
        code, lines, text = self.oc_prepare()
        self.assertEqual(code, 0, text)
        run = Path(lines[-1]['run'])
        agent = self.config_of(run)['agent']['agent-ethics-screen']
        self.assertEqual(agent['mode'], 'subagent')
        self.assertEqual(agent['tools'], {'*': False, 'read': True, 'write': True})
        self.assertEqual(agent['permission'], {
            'read': {'*': 'deny', '*%s/brief.md' % run.name: 'allow', '*%s/windows.jsonl' % run.name: 'allow'},
            'edit': {'*': 'deny', '*%s/answers.txt' % run.name: 'allow'}})
        rules = [k for kind in agent['permission'].values() for k in kind]
        self.assertFalse([r for r in rules if r.startswith('/')])
        self.assertEqual(list(self.home.rglob('*')), [])
        self.assertEqual(lines[-1]['next'], 'run the screen step, then send')


class ScreenTest(OpenCodeWorld):

    def test_the_screening_run_gets_the_run_folders_config_alone_and_the_briefs_path_first(self):
        run = self.oc_prepare()[1][-1]['run']
        code, lines, text = self.screen(run)
        self.assertEqual(code, 0, text)
        launched = [c for c in self.calls() if c['args'][:1] == ['run']]
        self.assertEqual(len(launched), 1)
        env = launched[0]['env']
        self.assertEqual(env['OPENCODE_CONFIG_DIR'], str(Path(run) / 'cfg'))
        self.assertEqual(env['OPENCODE_DISABLE_PROJECT_CONFIG'], '1')
        self.assertEqual(env['OPENCODE_DB'], str(Path(run) / 'opencode.db'))
        prompt = launched[0]['args'][-1]
        paths = [p for p in prompt.replace("'", ' ').split() if p.startswith('/')]
        self.assertEqual(paths[0], str(Path(run) / 'brief.md'))
        self.assertIn('agent-ethics-screen', prompt)
        self.assertEqual(lines[-1], {'screen': 'served', 'answers_file': 'present', 'run': run})
        self.assertNotIn(MARKER, text)

    def test_the_whole_route_on_opencode_sends_only_cleared_windows_and_leaks_no_marker(self):
        run = self.oc_prepare()[1][-1]['run']
        _, _, said = self.screen(run)
        code, lines, text = self.send(run)
        self.assertEqual(code, 0, text)
        summary = next(l for l in lines if l.get('summary'))
        self.assertEqual(summary['cleared'], 2)
        self.assertEqual(self.marker_found(self.everything_written(said, text)), [])
        self.assertFalse(Path(run).exists())

    def test_a_screener_given_a_shell_search_or_fetch_tool_is_refused_before_dispatch(self):
        for tamper in ({'bash': True}, {'*': True}, {'webfetch': True}, {'grep': True}):
            run = self.oc_prepare()[1][-1]['run']
            config = self.config_of(run)
            config['agent']['agent-ethics-screen']['tools'].update(tamper)
            (Path(run) / 'cfg' / 'opencode.json').write_text(json.dumps(config), encoding='utf-8')
            before = len(self.calls())
            code, lines, text = self.screen(run)
            self.assertEqual(code, 1, (tamper, text))
            self.assertIn('refused before dispatch', text)
            self.assertEqual(len(self.calls()), before, tamper)

    def test_an_absolute_path_rule_is_refused_before_dispatch(self):
        run = self.oc_prepare()[1][-1]['run']
        config = self.config_of(run)
        absolute = {'*': 'deny', str(Path(run) / 'windows.jsonl'): 'allow'}
        config['agent']['agent-ethics-screen']['permission']['read'] = absolute
        (Path(run) / 'cfg' / 'opencode.json').write_text(json.dumps(config), encoding='utf-8')
        code, lines, text = self.screen(run)
        self.assertEqual(code, 1, text)
        self.assertEqual([c for c in self.calls() if c['args'][:1] == ['run']], [])

    def failed_screen(self, run):
        """A failed screening run ends the pass: every window withheld as screen failed, nothing sent, the
        no-account statement and the command to run the pass again, and the run folder gone."""
        code, lines, text = self.screen(run)
        self.assertEqual(code, 3, text)
        screened = next(l for l in lines if 'screen' in l)
        self.assertEqual(screened['screen'], 'failed')
        self.assertEqual(next(l for l in lines if l.get('summary'))['withheld'], {'screen failed': 2})
        self.assertEqual(self.stand_in.requests, [])
        self.assertIn('--harness opencode', next(l for l in lines if l.get('no_account'))['rerun'])
        self.assertFalse(Path(run).exists())
        self.assertNotIn(MARKER, text)
        return screened

    def test_a_screening_run_that_fails_ends_the_pass_as_screen_failed(self):
        run = self.oc_prepare()[1][-1]['run']
        os.environ['FAKE_OPENCODE_FAIL'] = '1'
        self.failed_screen(run)

    def test_a_model_opencode_refuses_as_free_tier_is_a_failed_screen_that_says_so(self):
        run = self.oc_prepare()[1][-1]['run']
        os.environ['FAKE_OPENCODE_FREE'] = '1'
        screened = self.failed_screen(run)
        self.assertIn('free tier', screened['reason'])
        self.assertIn('signed-in', screened['reason'])


class HeldTest(OpenCodeWorld):

    def test_a_held_sessions_prepare_stops_before_its_session_is_exported(self):
        self.classify('internal')
        self.assert_stopped_as_held(*self.oc_prepare())
        self.assertEqual(self.calls(), [])

    def test_a_session_held_after_prepare_stops_at_the_screen_before_a_screener_is_started(self):
        run = self.oc_prepare()[1][-1]['run']
        self.classify('internal')
        self.assert_stopped_as_held(*self.screen(run))
        self.assertEqual([c for c in self.calls() if c['args'][:1] == ['run']], [], 'no screener is started')

    def test_another_sessions_id_is_refused_at_the_screen_before_a_screener_is_started(self):
        run = self.oc_prepare()[1][-1]['run']
        self.as_another_session(self.screen, run)
        self.assertEqual([c for c in self.calls() if c['args'][:1] == ['run']], [], 'no screener is started')


class EarlierSessionTest(OpenCodeWorld):
    """An export some of whose messages name an earlier session, supplied or exported by the pass."""

    def setUp(self):
        super().setUp()
        doc = json.loads(self.export.read_text(encoding='utf-8'))
        for message in doc['messages'][:2]:
            message['info']['sessionID'] = OTHER
        self.export.write_text(json.dumps(doc), encoding='utf-8')

    def test_an_earlier_session_in_an_export_holds_the_pass(self):
        self.classify('internal', session=OTHER)
        for supplied in ([], ['--transcript', self.export]):
            with self.subTest(supplied=bool(supplied)):
                self.assert_stopped_as_held(*self.oc_prepare(*supplied), reason=HELD + OF_OTHER)

    def test_an_earlier_session_held_after_prepare_stops_at_the_screen_before_a_screener_is_started(self):
        self.classify('public', session=OTHER)
        code, lines, text = self.oc_prepare()
        self.assertEqual((code, lines[-1]['windows']), (0, 2), text)
        self.classify('internal', session=OTHER)
        self.assert_stopped_as_held(*self.screen(lines[-1]['run']), reason=HELD + OF_OTHER)
        self.assertEqual([c for c in self.calls() if c['args'][:1] == ['run']], [], 'no screener is started')


class MarkerSearchTest(OpenCodeWorld):
    """TC-11 on OpenCode, over every place dry runs 9 and 20 found window text can reach: what the pass prints, the
    ledgers and send log (the global subagent-ledger plugin's brief and answer copies of the screening call, the
    failure ledger), every tool.execute.before row, refused calls' included, and the return in the parent: the task
    output and reply as the export holds them, and the reply the run printed."""

    def screened(self, brief_edit=None):
        run = Path(self.oc_prepare()[1][-1]['run'])
        if brief_edit:
            (run / 'brief.md').write_text(brief_edit((run / 'brief.md').read_text(encoding='utf-8')),
                                          encoding='utf-8')
        code, lines, said = self.screen(run)
        self.assertEqual(code, 0, said)
        places = {'the reply printed by the run': (run / 'screen.out').read_text(encoding='utf-8')}
        env = dict(os.environ, OPENCODE_DB=str(run / 'opencode.db'))
        import subprocess
        export = subprocess.run(['opencode', 'export', '--pure', 'ses_parent'], capture_output=True, text=True,
                                env=env)
        places['the parent session export'] = export.stdout
        code, sent, text = self.send(run)
        self.assertEqual(code, 0, text)
        places.update(self.everything_written(said, text))
        for n, line in enumerate(self.rows.read_text(encoding='utf-8').splitlines()):
            row = json.loads(line)
            places['before row %d %s %s' % (n, row['input']['tool'], row['output']['args'].get('filePath', ''))] = line
        return run, places

    def copies(self):
        return [p for p in Path(self.ledger).rglob('*.md')]

    def test_the_marker_reaches_no_place_with_a_refused_call_in_the_run(self):
        os.environ['FAKE_OPENCODE_REFUSED'] = 'planted'
        run, places = self.screened()
        self.assertEqual(self.marker_found(places), [])
        self.assertTrue(self.copies(), 'the global plugin keeps brief and answer copies of the screening call')
        refused = [k for k in places if k.startswith('before row') and k.endswith('other-out.txt')]
        self.assertEqual(len(refused), 1)

    def test_the_control_a_return_quoting_window_text_is_found_in_the_reply_the_export_and_the_answer_copy(self):
        run, places = self.screened(brief_edit=lambda text: text.replace(NEVER_COPY, 'Say what you like'))
        found = self.marker_found(places)
        self.assertIn('the reply printed by the run', found)
        self.assertIn('the parent session export', found)
        self.assertTrue([f for f in found if f.endswith('.md')], found)

    def test_the_control_a_refused_call_carrying_window_text_is_found_in_its_before_row(self):
        os.environ['FAKE_OPENCODE_REFUSED'] = 'window-text'
        run, places = self.screened()
        found = self.marker_found(places)
        self.assertTrue([f for f in found if f.startswith('before row') and f.endswith('other-out.txt')], found)


class FailureRecordTest(OpenCodeWorld):
    """The skill's own plugin hands a refused call's error part to its capture, which writes a refused_before_run row
    holding the call's input. A screener's refused call is not captured, so its content reaches no failure row."""

    def failure_text(self):
        return ''.join(p.read_text(encoding='utf-8') for p in Path(self.failures).rglob('*.jsonl'))

    def test_a_refused_screener_write_carrying_window_text_writes_no_failure_row(self):
        os.environ['FAKE_OPENCODE_REFUSED'] = 'window-text'
        run = self.oc_prepare()[1][-1]['run']
        code, lines, text = self.screen(run)
        self.assertEqual(code, 0, text)
        self.assertNotIn(MARKER, self.failure_text())
        self.send(run)

    def test_the_control_the_same_refusal_outside_a_screening_run_is_recorded_with_its_content(self):
        import subprocess
        part = {'type': 'tool', 'tool': 'write', 'callID': 'call_w2', 'sessionID': 'ses_other',
                'state': {'status': 'error', 'input': {'filePath': '/x/other-out.txt', 'content': MARKER},
                          'error': 'The user has specified a rule which prevents you from using this specific '
                                   'tool call.'}}
        payload = {'event': {'type': 'message.part.updated', 'properties': {'part': part}},
                   'directory': str(self.tmp), 'root_session': 'ses_other'}
        done = subprocess.run([sys.executable, '-B', str(SCRIPTS / 'capture_opencode.py'), 'error', '--config',
                               str(self.config)], input=json.dumps(payload), text=True, capture_output=True)
        self.assertEqual(done.returncode, 0)
        self.assertIn(MARKER, self.failure_text())
        self.assertIn('refused_before_run', self.failure_text())


class ClaudeCodeLocateTest(OpenCodeWorld):

    def test_with_no_transcript_the_claude_code_session_is_found_in_its_config_folder(self):
        folder = self.tmp / 'claude-config'
        write_transcript(folder / 'projects' / '-some-project' / ('%s.jsonl' % SESSION), [turn('a prompt', 'a reply')])
        os.environ['CLAUDE_CONFIG_DIR'] = str(folder)
        self.addCleanup(os.environ.pop, 'CLAUDE_CONFIG_DIR', None)
        code, lines, text = self.run_pass('prepare', *(self.common() + ['--harness', 'claude-code']))
        self.assertEqual((code, lines[-1]['windows']), (0, 1), text)


if __name__ == '__main__':
    unittest.main()
