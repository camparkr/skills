"""Tests for the transcript pass's screen on Claude Code: the screener's definition and settings, the screening run,
the marker search over what Claude Code keeps, the advisor check and the deletion of the screener's transcript.

Claude Code never runs here. A stand-in `claude` on PATH plays a `claude -p` screening run in the scratch world: it
logs its arguments, keeps the parent's transcript in `CLAUDE_CONFIG_DIR`, and plays the parent dispatching the
screener once. The screener reads the brief the prompt names first and the windows file the brief names, writes the
answers file, and returns. As dry run 19 found of a real screener, it copies window text into its return only when
its brief lacks the line forbidding it. Each hook event the run fires goes to the commands the run's settings file
names for it, as Claude Code runs them, and to a log of hook rows the marker search reads. The screener's transcript,
its `.meta.json` and its task link are written where Claude Code writes them.

The marker search (TC-11) covers what the pass prints, the run's ledgers and send log, the parent's transcript (which
holds the return by either route: the Agent call's tool_result or a task-notification), every PreToolUse row, the
Agent call's PostToolUse row and the SubagentStop row. By design, only the PostToolUse row of the screener's read of
the windows file carries the marker, and the capture records nothing from it.
"""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from labeller_world import CLASSES, LEDGER_SCRIPTS, SESSION
from test_transcript_pass import HELD, MARKER, OF_OTHER, OTHER, PassWorld, turn, write_transcript

NEVER_COPY = "Put no window's text in what you return"

FAKE = r'''#!/usr/bin/env python3
import json, os, re, subprocess, sys, uuid
args = sys.argv[1:]
with open(os.environ['FAKE_CLAUDE_LOG'], 'a') as h:
    h.write(json.dumps({'args': args, 'cwd': os.getcwd(),
                        'session_env': os.environ.get('CLAUDE_CODE_SESSION_ID')}) + '\n')
if os.environ.get('FAKE_CLAUDE_FAIL'):
    sys.exit(1)
opt = lambda name: args[args.index(name) + 1] if name in args else None
sid, settings_path, prompt = opt('--session-id'), opt('--settings'), args[-1]
settings = json.load(open(settings_path))
agents = json.loads(opt('--agents'))
cwd = os.getcwd()
config = os.environ['CLAUDE_CONFIG_DIR']
project = os.path.join(config, 'projects', re.sub(r'[^A-Za-z0-9]', '-', cwd))
os.makedirs(os.path.join(project, sid, 'subagents'), exist_ok=True)
parent = os.path.join(project, sid + '.jsonl')
aid = 'a' + uuid.uuid4().hex[:16]
sub = os.path.join(project, sid, 'subagents', 'agent-%s.jsonl' % aid)
tasks = os.path.join(os.environ['TMPDIR'], 'claude-%d' % os.getuid(), re.sub(r'[^A-Za-z0-9]', '-', cwd), sid, 'tasks')
os.makedirs(tasks, exist_ok=True)
rows_log = os.environ['FAKE_CLAUDE_ROWS']

def fire(event, **payload):
    payload = dict(payload, session_id=sid, transcript_path=parent, cwd=cwd, hook_event_name=event)
    with open(rows_log, 'a') as h:
        h.write(json.dumps(payload) + '\n')
    tool = payload.get('tool_name')
    for entry in settings.get('hooks', {}).get(event, []):
        matcher = entry.get('matcher')
        if tool is not None and matcher not in (None, '*') and not re.fullmatch(matcher, tool):
            continue
        for hook in entry['hooks']:
            subprocess.run(hook['command'], shell=True, input=json.dumps(payload), text=True, cwd=cwd,
                           stdout=subprocess.DEVNULL)

def write_rows(path, rows):
    with open(path, 'a') as h:
        for r in rows:
            h.write(json.dumps(r) + '\n')

write_rows(parent, [{'type': 'user', 'message': {'role': 'user', 'content': prompt}, 'sessionId': sid}])
brief = re.search(r"(/\S+brief\.md)", prompt).group(1)
inner = re.search(r"word for word: '([^']*)'", prompt).group(1)
call = 'toolu_agent'
fire('PreToolUse', tool_name='Agent', tool_use_id=call,
     tool_input={'subagent_type': 'agent-ethics-screen', 'description': 'screen windows', 'prompt': inner})
fire('SubagentStart', agent_id=aid, agent_type='agent-ethics-screen')
text = open(brief).read()
windows = re.search(r"\*\*Read\*\* `([^`]+)`", text).group(1)
answers = re.search(r"\*\*Write\*\* `([^`]+)`", text).group(1)
wtext = open(windows).read()
ids = [json.loads(l)['window_id'] for l in wtext.splitlines() if l.strip()]
content = ''.join('%s cleared\n' % i for i in ids)
fire('PreToolUse', tool_name='Read', tool_use_id='r1', agent_id=aid, tool_input={'file_path': brief})
fire('PostToolUse', tool_name='Read', tool_use_id='r1', agent_id=aid, tool_input={'file_path': brief},
     tool_response={'type': 'text', 'file': {'filePath': brief, 'content': text}})
fire('PreToolUse', tool_name='Read', tool_use_id='r2', agent_id=aid, tool_input={'file_path': windows})
fire('PostToolUse', tool_name='Read', tool_use_id='r2', agent_id=aid, tool_input={'file_path': windows},
     tool_response={'type': 'text', 'file': {'filePath': windows, 'content': wtext}})
fire('PreToolUse', tool_name='Write', tool_use_id='w1', agent_id=aid,
     tool_input={'file_path': answers, 'content': content})
open(answers, 'w').write(content)
fire('PostToolUse', tool_name='Write', tool_use_id='w1', agent_id=aid,
     tool_input={'file_path': answers, 'content': content}, tool_response={'type': 'create', 'filePath': answers})
if os.environ.get('FAKE_CLAUDE_STRAY'):
    stray = os.path.join(os.path.dirname(windows), 'stray.txt')
    fire('PreToolUse', tool_name='Write', tool_use_id='w2', agent_id=aid,
         tool_input={'file_path': stray, 'content': 'refused'})
leak = NEVER_COPY not in text
ret = 'answers written: %d' % len(ids) + (('; the windows said ' + wtext) if leak else '')
blocks = [{'type': 'text', 'text': ret}]
if os.environ.get('FAKE_CLAUDE_ADVISOR'):
    blocks.insert(0, {'type': 'server_tool_use', 'id': 'srv1', 'name': 'advisor', 'input': {}})
write_rows(sub, [{'type': 'user', 'message': {'role': 'user', 'content': inner}, 'agentId': aid},
                 {'type': 'user', 'message': {'role': 'user', 'content': [
                     {'type': 'tool_result', 'tool_use_id': 'r2', 'content': wtext}]}, 'agentId': aid},
                 {'type': 'assistant', 'message': {'role': 'assistant', 'model': 'stand-in', 'content': blocks},
                  'agentId': aid}])
open(sub[:-len('.jsonl')] + '.meta.json', 'w').write(json.dumps({'agentType': 'agent-ethics-screen'}))
os.symlink(sub, os.path.join(tasks, aid + '.output'))
transcript_path = os.environ.get('FAKE_CLAUDE_STOP_PATH') or sub
fire('SubagentStop', agent_id=aid, agent_type='agent-ethics-screen', agent_transcript_path=transcript_path,
     last_assistant_message=ret, stop_hook_active=False)
route = os.environ.get('FAKE_CLAUDE_ROUTE', 'foreground')
fire('PostToolUse', tool_name='Agent', tool_use_id=call,
     tool_input={'subagent_type': 'agent-ethics-screen', 'prompt': inner},
     tool_response={'status': 'completed', 'agentId': aid, 'content': [{'type': 'text', 'text': ret}]})
if route == 'foreground':
    write_rows(parent, [{'type': 'user', 'message': {'role': 'user', 'content': [
        {'type': 'tool_result', 'tool_use_id': call, 'content': '[Subagent hand-back] ' + ret}]}}])
else:
    write_rows(parent, [{'type': 'user', 'message': {'role': 'user', 'content':
        '<task-notification><result>%s</result></task-notification>' % ret}}])
write_rows(parent, [{'type': 'assistant', 'message': {'role': 'assistant',
                                                     'content': [{'type': 'text', 'text': 'done'}]}}])
print(json.dumps({'type': 'result', 'result': 'done', 'session_id': sid}))
'''.replace('NEVER_COPY', repr(NEVER_COPY))


class ClaudeCodeWorld(PassWorld):

    def setUp(self):
        super().setUp()
        self.bin = self.tmp / 'bin'
        self.bin.mkdir()
        (self.bin / 'claude').write_text(FAKE, encoding='utf-8')
        (self.bin / 'claude').chmod(0o755)
        os.environ['PATH'] = '%s:%s' % (self.bin, os.environ.get('PATH', ''))
        self.log = self.tmp / 'claude-calls.jsonl'
        self.rows = self.tmp / 'hook-rows.jsonl'
        self.claude_config = self.tmp / 'claude-config'
        self.claude_config.mkdir()
        self.user_settings = self.claude_config / 'settings.json'
        self.user_settings.write_text('{"permissions": {"allow": ["Read", "Bash"]}}', encoding='utf-8')
        names = ('FAKE_CLAUDE_LOG', 'FAKE_CLAUDE_ROWS', 'FAKE_CLAUDE_FAIL', 'FAKE_CLAUDE_ADVISOR', 'FAKE_CLAUDE_ROUTE',
                 'FAKE_CLAUDE_STOP_PATH', 'FAKE_CLAUDE_STRAY', 'CLAUDE_CONFIG_DIR', 'CLAUDE_CODE_SESSION_ID')
        self.saved_cc = dict((n, os.environ.get(n)) for n in names)
        self.addCleanup(self.restore_cc)
        for name in names:
            os.environ.pop(name, None)
        os.environ['FAKE_CLAUDE_LOG'] = str(self.log)
        os.environ['FAKE_CLAUDE_ROWS'] = str(self.rows)
        os.environ['CLAUDE_CONFIG_DIR'] = str(self.claude_config)
        os.environ['CLAUDE_CODE_SESSION_ID'] = 'the-users-own-session'
        os.environ['SUBAGENT_LEDGER_SCRIPTS'] = str(LEDGER_SCRIPTS)

    def restore_cc(self):
        for name, value in self.saved_cc.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    def cc_prepare(self, *extra):
        return self.run_pass('prepare', *(self.common() + ['--harness', 'claude-code',
                                                           '--transcript', self.transcript] + list(extra)))

    def screen(self, run, *extra):
        return self.run_pass('screen', *(self.common() + ['--run', run] + list(extra)))

    def calls(self):
        if not self.log.is_file():
            return []
        return [json.loads(l) for l in self.log.read_text(encoding='utf-8').splitlines()]

    def hook_rows(self):
        if not self.rows.is_file():
            return []
        return [json.loads(l) for l in self.rows.read_text(encoding='utf-8').splitlines()]

    def projects(self):
        return self.claude_config / 'projects'

    def parent_transcripts(self):
        return [p for p in self.projects().rglob('*.jsonl') if p.parent.name != 'subagents']

    def kept_by_claude_code(self):
        """Every file Claude Code keeps for the run: transcripts, meta files and task links."""
        found = dict((str(p), p.read_text(encoding='utf-8', errors='replace'))
                     for p in self.projects().rglob('*') if p.is_file())
        for link in self.tmpdir.glob('claude-*/*/*/tasks/*'):
            found[str(link)] = link.read_text(encoding='utf-8', errors='replace') if link.exists() else ''
        return found

    def screened(self, **env):
        for name, value in env.items():
            os.environ[name] = value
        run = self.cc_prepare()[1][-1]['run']
        code, lines, text = self.screen(run)
        return run, code, lines, text


class DefinitionTest(ClaudeCodeWorld):

    def test_the_screener_is_read_and_write_alone_with_rules_for_its_three_files_and_no_user_setting_touched(self):
        before = self.user_settings.read_text(encoding='utf-8')
        code, lines, text = self.cc_prepare()
        self.assertEqual(code, 0, text)
        run = Path(lines[-1]['run'])
        agents = json.loads((run / 'cfg' / 'agents.json').read_text(encoding='utf-8'))
        self.assertEqual(list(agents), ['agent-ethics-screen'])
        self.assertEqual(agents['agent-ethics-screen']['tools'], ['Read', 'Write'])
        settings = json.loads((run / 'cfg' / 'settings.json').read_text(encoding='utf-8'))
        self.assertEqual(settings['permissions']['allow'], [
            'Agent', 'Task', 'Read(/%s)' % (run / 'brief.md'), 'Read(/%s)' % (run / 'windows.jsonl'),
            'Edit(/%s)' % (run / 'answers.txt')])
        self.assertEqual(lines[-1]['next'], 'run the screen step, then send')
        self.assertEqual(self.user_settings.read_text(encoding='utf-8'), before)
        self.assertEqual(sorted(p.name for p in self.claude_config.iterdir()), ['settings.json'])

    def test_the_brief_keeps_its_line_forbidding_any_copy_of_window_text(self):
        run = Path(self.cc_prepare()[1][-1]['run'])
        self.assertIn(NEVER_COPY, (run / 'brief.md').read_text(encoding='utf-8'))


class ScreenRunTest(ClaudeCodeWorld):

    def test_the_screening_run_is_dont_ask_on_the_run_settings_alone_with_the_briefs_path_first(self):
        run, code, lines, text = self.screened()
        self.assertEqual(code, 0, text)
        launched = self.calls()
        self.assertEqual(len(launched), 1)
        args = launched[0]['args']
        option = lambda name: args[args.index(name) + 1]
        self.assertEqual(option('--permission-mode'), 'dontAsk')
        self.assertEqual(option('--setting-sources'), 'local')
        self.assertEqual(option('--settings'), str(Path(run) / 'cfg' / 'settings.json'))
        self.assertIn('--strict-mcp-config', args)
        self.assertEqual(json.loads(option('--agents'))['agent-ethics-screen']['tools'], ['Read', 'Write'])
        self.assertNotIn('stream-json', args)
        self.assertEqual(launched[0]['cwd'], str(Path(run)))
        self.assertIsNone(launched[0]['session_env'])
        paths = [p for p in args[-1].replace("'", ' ').split() if p.startswith('/')]
        self.assertEqual(paths[0], str(Path(run) / 'brief.md'))
        served = next(l for l in lines if 'screen' in l)
        self.assertEqual(served['screen'], 'served')
        self.assertNotIn(MARKER, text)

    def not_started(self, run, why):
        code, lines, text = self.screen(run)
        self.assertEqual(self.calls(), [], 'no screener is started')
        self.assertEqual(code, 0, text)
        self.assertEqual(lines[-1]['screen'], 'not started')
        self.assertIn(why, lines[-1]['reason'])

    def test_with_no_class_in_force_no_screener_is_started(self):
        self.write_config(classes=[])
        self.not_started(self.cc_prepare()[1][-1]['run'], 'no class is in force')

    def test_with_every_window_withheld_by_a_pattern_no_screener_is_started(self):
        write_transcript(self.transcript, [turn('mail %s' % CLASSES['planted']['email'], 'done')])
        self.not_started(self.cc_prepare()[1][-1]['run'], 'withheld every window')

    def test_a_widened_screener_or_settings_file_is_refused_before_dispatch(self):
        wider = ['Read', 'Write', 'Bash']
        for name, change in (('agents.json', lambda d: d['agent-ethics-screen'].update(tools=wider)),
                             ('settings.json', lambda d: d['permissions']['allow'].append('Read')),
                             ('settings.json', lambda d: d['permissions'].update(defaultMode='bypassPermissions'))):
            run = Path(self.cc_prepare()[1][-1]['run'])
            data = json.loads((run / 'cfg' / name).read_text(encoding='utf-8'))
            change(data)
            (run / 'cfg' / name).write_text(json.dumps(data), encoding='utf-8')
            before = len(self.calls())
            code, lines, text = self.screen(run)
            self.assertEqual(code, 1, (name, text))
            self.assertIn('refused before dispatch', text)
            self.assertEqual(len(self.calls()), before)

    def test_a_screening_run_that_fails_ends_the_pass_as_screen_failed(self):
        run, code, lines, text = self.screened(FAKE_CLAUDE_FAIL='1')
        self.assertEqual(code, 3, text)
        self.assertEqual(next(l for l in lines if 'screen' in l)['screen'], 'failed')
        self.assertEqual(next(l for l in lines if l.get('summary'))['withheld'], {'screen failed': 3})
        self.assertIn('--harness claude-code', next(l for l in lines if l.get('no_account'))['rerun'])
        self.assertEqual(self.stand_in.requests, [])
        self.assertFalse(Path(run).exists())


class HeldTest(ClaudeCodeWorld):

    def test_a_held_sessions_prepare_stops_and_no_screener_is_started(self):
        self.classify('internal')
        self.assert_stopped_as_held(*self.cc_prepare())
        self.assertEqual(self.calls(), [])

    def test_a_session_held_after_prepare_stops_at_the_screen_before_a_screener_is_started(self):
        run = self.cc_prepare()[1][-1]['run']
        self.classify('internal')
        self.assert_stopped_as_held(*self.screen(run))
        self.assertEqual(self.calls(), [], 'no screener is started')

    def test_another_sessions_id_is_refused_at_the_screen_before_a_screener_is_started(self):
        run = self.cc_prepare()[1][-1]['run']
        self.as_another_session(self.screen, run)
        self.assertEqual(self.calls(), [], 'no screener is started')


class EarlierSessionTest(ClaudeCodeWorld):
    """The session's own transcript, which the pass finds, is held by an earlier session it names, as a supplied one is."""

    def own(self, *sessions):
        """`prepare` on the session's own transcript, one turn of it from each of these sessions."""
        self.of(*sessions, path=self.projects() / '-some-project' / ('%s.jsonl' % SESSION))
        return self.run_pass('prepare', *(self.common() + ['--harness', 'claude-code']))

    def test_an_earlier_session_in_its_own_transcript_holds_the_pass(self):
        self.classify('internal', session=OTHER)
        self.assert_stopped_as_held(*self.own(OTHER, SESSION), reason=HELD + OF_OTHER)

    def test_its_own_transcript_is_refused_where_it_names_another_session_last(self):
        self.classify('public', session=OTHER)
        waiting = Path(self.cc_prepare()[1][-1]['run'])
        code, lines, text = self.own(SESSION, OTHER)
        self.assertEqual((code, lines), (1, []), text)
        self.assertIn('--session %s' % OTHER, text)
        self.assertEqual([waiting], [path.resolve() for path in self.tmpdir.iterdir()], 'nothing is made or deleted')

    def test_an_earlier_session_held_after_prepare_stops_at_the_screen_before_a_screener_is_started(self):
        self.classify('public', session=OTHER)
        code, lines, text = self.own(OTHER, SESSION)
        self.assertEqual((code, lines[-1]['windows']), (0, 2), text)
        self.assertIn('%s, %s' % (OTHER, SESSION), lines[-1]['session_check'])
        self.classify('internal', session=OTHER)
        self.assert_stopped_as_held(*self.screen(lines[-1]['run']), reason=HELD + OF_OTHER)
        self.assertEqual(self.calls(), [], 'no screener is started')


class MarkerSearchTest(ClaudeCodeWorld):
    """TC-11 on Claude Code, on both return routes."""

    def search(self, said):
        places = self.everything_written(*said)
        for path in self.parent_transcripts():
            places['parent transcript %s' % path.name] = path.read_text(encoding='utf-8')
        for n, row in enumerate(self.hook_rows()):
            name = '%s %s %s' % (row['hook_event_name'], row.get('tool_name', ''),
                                 (row.get('tool_input') or {}).get('file_path', ''))
            places['row %d %s' % (n, name.strip())] = json.dumps(row)
        return self.marker_found(places)

    def whole_route(self, **env):
        run, code, lines, said = self.screened(**env)
        self.assertEqual(code, 0, said)
        code, sent, text = self.send(run)
        self.assertEqual(code, 0, text)
        return run, [said, text]

    def assert_only_the_read_row(self, found, run):
        self.assertEqual(found, ['row 5 PostToolUse Read %s' % (Path(run) / 'windows.jsonl')])

    def test_foreground_route_the_marker_is_only_in_the_screeners_read_row(self):
        run, said = self.whole_route(FAKE_CLAUDE_ROUTE='foreground', FAKE_CLAUDE_STRAY='1')
        self.assert_only_the_read_row(self.search(said), run)
        pre = [r for r in self.hook_rows() if r['hook_event_name'] == 'PreToolUse']
        self.assertTrue(any((r.get('tool_input') or {}).get('file_path', '').endswith('stray.txt') for r in pre))

    def test_notification_route_the_marker_is_only_in_the_screeners_read_row(self):
        run, said = self.whole_route(FAKE_CLAUDE_ROUTE='notification')
        notified = [p for p in self.parent_transcripts() if '<task-notification>' in p.read_text(encoding='utf-8')]
        self.assertTrue(notified)
        self.assert_only_the_read_row(self.search(said), run)

    def test_the_control_a_brief_without_the_never_copy_line_leaks_and_the_search_finds_it_on_both_routes(self):
        for route in ('foreground', 'notification'):
            self.rows.unlink(missing_ok=True)
            run = Path(self.cc_prepare()[1][-1]['run'])
            brief = (run / 'brief.md').read_text(encoding='utf-8')
            (run / 'brief.md').write_text(brief.replace(NEVER_COPY, 'Say what you like'), encoding='utf-8')
            os.environ['FAKE_CLAUDE_ROUTE'] = route
            code, lines, said = self.screen(run)
            found = self.search([said])
            self.assertTrue([f for f in found if f.startswith('parent transcript')], (route, found))
            self.assertTrue([f for f in found if 'PostToolUse Agent' in f], (route, found))
            self.assertTrue([f for f in found if 'SubagentStop' in f], (route, found))
            self.send(run)

    def test_the_capture_records_no_tool_response_from_the_screeners_read(self):
        run, said = self.whole_route()
        read = next(r for r in self.hook_rows() if r['hook_event_name'] == 'PostToolUse'
                    and r.get('tool_name') == 'Read' and MARKER in json.dumps(r))
        folder = self.tmp / 'capture-check'
        done = subprocess.run([sys.executable, '-B', str(LEDGER_SCRIPTS / 'capture_claude_code.py'), 'PostToolUse',
                               '--ledger', str(folder)], input=json.dumps(read), capture_output=True, text=True)
        self.assertEqual(done.returncode, 0)
        kept = [p for p in folder.rglob('*') if p.is_file()] if folder.is_dir() else []
        self.assertEqual([p for p in kept if MARKER in p.read_text(encoding='utf-8', errors='replace')], [])
        recorded = [p for p in Path(self.ledger).rglob('*') if p.is_file() and p.name != 'config.json']
        self.assertTrue(recorded, 'the run settings send the screening call to the capture')
        self.assertEqual([p for p in recorded if MARKER in p.read_text(encoding='utf-8', errors='replace')], [])


class DeletionTest(ClaudeCodeWorld):

    def test_the_screeners_transcript_meta_and_task_link_are_deleted_and_nothing_else(self):
        run, code, lines, text = self.screened()
        self.assertEqual(code, 0, text)
        kept = self.kept_by_claude_code()
        self.assertEqual([k for k in kept if 'subagents' in Path(k).parts], [])
        self.assertEqual([k for k in kept if 'tasks' in Path(k).parts], [])
        self.assertEqual(len(self.parent_transcripts()), 1)
        self.assertEqual([k for k, v in kept.items() if MARKER in v], [])
        served = next(l for l in lines if 'screen' in l)
        self.assertEqual(served['deleted'], 3)

    def test_a_stop_row_naming_a_path_outside_the_sessions_subagents_folder_is_refused_and_the_screen_fails(self):
        outside = self.tmp / 'not-a-transcript.jsonl'
        outside.write_text('keep me\n', encoding='utf-8')
        run, code, lines, text = self.screened(FAKE_CLAUDE_STOP_PATH=str(outside))
        self.assertEqual(code, 3, text)
        self.assertTrue(outside.is_file())
        self.assertIn('refused', next(l for l in lines if 'screen' in l)['reason'])
        self.assertEqual(next(l for l in lines if l.get('summary'))['withheld'], {'screen failed': 3})


class AdvisorTest(ClaudeCodeWorld):

    def test_an_advisor_call_in_the_screeners_transcript_withholds_every_window_and_the_transcript_still_goes(self):
        run, code, lines, text = self.screened(FAKE_CLAUDE_ADVISOR='1')
        self.assertEqual(code, 3, text)
        self.assertIn('advisor', next(l for l in lines if 'screen' in l)['reason'])
        self.assertEqual(next(l for l in lines if l.get('summary'))['withheld'], {'screen failed': 3})
        self.assertEqual(self.stand_in.requests, [])
        self.assertEqual([k for k in self.kept_by_claude_code() if 'subagents' in Path(k).parts], [])

    def test_the_control_without_an_advisor_call_the_screen_serves(self):
        run, code, lines, text = self.screened()
        self.assertEqual((code, next(l for l in lines if 'screen' in l)['screen']), (0, 'served'), text)


if __name__ == '__main__':
    unittest.main()
