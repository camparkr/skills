"""Tests that a credential subagent-ledger's scrub knows reaches no window, no screen question, no row and no request.

Each credential is invented and takes one of four forms: a private key, a password in an address, a password after
`password=` and one in quotes after `--password`. They are planted in a transcript, in a call's brief and answer, and
in a failure row, and then searched for in every file the pass, the labeller and the failure writer write, and in every
request the stand-in for the labelling service receives.

Criteria: none is found in any of those places; one that lies across the labeller's text limit is withheld whole, since
the scrub runs before the cut; one that lies across a cut the captures or the failure writer make is withheld at every
position; and where the scrub cannot be loaded, no command writes or sends.
"""

import contextlib
import importlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import labeller_world as lw  # noqa: E402
from ledger_scripts import LEDGER_SCRIPTS  # noqa: E402
from test_transcript_pass import PassWorld, turn, write_transcript  # noqa: E402

KEY_LINE = '-----%s RSA PRIVATE KEY-----'
# name: (the text as planted, the part that must be found nowhere)
SECRETS = {
    'a private key': ('%s\nINVENTEDkeybodyA1\nINVENTEDkeybodyA2\n%s' % (KEY_LINE % 'BEGIN', KEY_LINE % 'END'),
                      'INVENTEDkeybody'),
    'a password in an address': ('https://reader:INVENTEDaddressB@db.example/x', 'INVENTEDaddressB'),
    'password=': ('password=INVENTEDnamedC', 'INVENTEDnamedC'),
    '--password': ('db --password "INVENTED quotedD" -h x', 'quotedD'),
}
# Credentials whose secret part is made of Q and Z alone, which no other text planted beside them holds, so a single
# character of one left in a file is found. name: the text as planted.
SECRET_PART = 'QZ' * 20
ACROSS = {
    'a password in an address': 'https://reader:%s@db.example/x' % SECRET_PART,
    'a prefixed token': 'gh' + 'p_' + SECRET_PART,
    'a bearer token': 'Bearer ' + SECRET_PART,
    'a private key': '%s\n%s\n%s' % (KEY_LINE % 'BEGIN', SECRET_PART, KEY_LINE % 'END'),
    '--password': 'db --password "%s" -h x' % SECRET_PART,
}


class Secrets(PassWorld):

    def assert_none_in(self, places):
        """`places` maps a name to its text; no invented credential may be in any."""
        self.assertTrue(places, 'the search had somewhere to look')
        found = [(name, place) for name, (_text, part) in SECRETS.items() for place, text in places.items()
                 if part in text]
        self.assertEqual(found, [])

    def files_under(self, *folders):
        return dict((str(p), p.read_text(encoding='utf-8', errors='replace')) for folder in folders
                    for p in Path(folder).rglob('*') if p.is_file())

    def requested(self):
        self.assertTrue(self.stand_in.requests, 'the stand-in received a request')
        return dict(('request %d' % n, json.dumps(r)) for n, r in enumerate(self.stand_in.requests))

    def planted_transcript(self):
        return write_transcript(self.tmp / 'planted.jsonl', [
            turn('use %s here' % text, 'read %s' % text, tool='run %s' % text, result='got %s' % text)
            for text, _part in SECRETS.values()])


class InTheTranscriptPass(Secrets):

    def test_no_window_and_no_request_holds_one(self):
        code, lines, said = self.prepare(transcript=self.planted_transcript())
        self.assertEqual(code, 0, said)
        run = lines[-1]['run']
        self.assert_none_in(self.files_under(run))
        windows = self.windows(run)
        self.assertEqual(len(windows), len(SECRETS))
        self.assertTrue(all('[withheld]' in w['text'] for w in windows))
        self.answer(run, dict((w['window_id'], 'cleared') for w in windows))
        code, lines, text = self.send(run)
        self.assertEqual(code, 0, text)
        self.assert_none_in(dict(self.requested(), **{'printed': said + text}))

    def test_a_pattern_is_tried_on_the_scrubbed_text(self):
        self.write_config(classes=[{'label': 'scrubbed', 'description': 'text the scrub has changed',
                                    'patterns': [{'regex': r'\[withheld\]'}]}])
        code, lines, text = self.prepare(transcript=self.planted_transcript())
        self.assertEqual(code, 0, text)
        self.assertEqual(self.windows(lines[-1]['run']), [])


class InTheLabeller(Secrets):

    def test_no_question_and_no_request_holds_one_from_a_brief_or_an_answer(self):
        self.calls([('call-%d' % n, 'use %s here' % text, 'got %s' % text, 'failed', 'build')
                    for n, (text, _part) in enumerate(SECRETS.values())])
        (code, lines, text), asked = self.two_step()
        self.assertEqual(code, 0, text)
        self.assertIn('[withheld]', asked)
        self.assert_none_in(dict(self.requested(), question=asked, printed=text))

    def test_one_lying_across_the_text_limit_is_withheld_whole(self):
        text, part = SECRETS['a password in an address']
        # The cut falls inside the password, so the `@` the scrub needs to know it lies beyond the cut.
        filler = 'x' * (lw.labeller().TEXT_LIMIT - text.index(part) - 8)
        self.calls([('call-long', filler + text, filler + text, 'failed', 'build')])
        (code, lines, said), asked = self.two_step()
        self.assertEqual(code, 0, said)
        for state in self.stand_in.states():
            self.assertNotIn(part[:8], json.dumps(state))
        self.assertNotIn(part[:8], asked)


class InTheFailureLedger(Secrets):

    def test_no_row_holds_one(self):
        for text, _part in SECRETS.values():
            row = {'session': lw.SESSION, 'harness': 'claude-code', 'actor': 'main agent', 'kind': 'judgement',
                   'class': 'judgement', 'source': 'agent', 'attempted': 'ran %s' % text, 'claim': 'it said %s' % text,
                   'recovery': 'none', 'caught_by': 'self'}
            done = subprocess.run([sys.executable, '-B', str(lw.SCRIPTS / 'write_failure.py'), '--config',
                                   str(self.config)], input=json.dumps(row), capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
        self.assert_none_in(self.files_under(self.failures))


class AcrossACut(unittest.TestCase):
    """The captures cut a call's input and the writer cuts a reason. Each credential is planted at every position, from
    wholly before the cut to wholly after it, and no character of its secret part may reach a file."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='agent-ethics-cut-'))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.failures, self.calls = self.root / 'failures', self.root / 'calls'
        self.failures.mkdir()
        self.calls.mkdir()
        named = mock.patch.dict(os.environ, SUBAGENT_LEDGER_SCRIPTS=str(LEDGER_SCRIPTS))
        named.start()
        self.addCleanup(named.stop)
        for name in lw.CLEARED_VARIABLES:
            os.environ.pop(name, None)
        if str(lw.SCRIPTS) not in sys.path:
            sys.path.insert(0, str(lw.SCRIPTS))
        self.claude_code = importlib.import_module('capture_claude_code')
        self.opencode = importlib.import_module('capture_opencode')
        self.writer = importlib.import_module('write_failure')
        self.options = self.claude_code.Options(ledger=str(self.failures), subagent_ledger=str(self.calls))

    @staticmethod
    def positions(text, limit, before=0, shown=len):
        """Each text holding `text` once, its first character at every place from wholly before `limit` to wholly
        after it, where `before` characters come first and `shown` gives the length the text is cut at."""
        return ['x' * (start - before) + text + 'y' * 40 for start in range(limit - shown(text) - 2, limit + 3)]

    def lines(self, name):
        path = self.failures / name
        return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()] if path.is_file() else []

    def none_left(self, name, texts, count):
        self.assertEqual(len(texts), count, name)
        left = [text[-90:] for text in texts if 'Q' in text or 'Z' in text]
        self.assertEqual((len(left), left[:1]), (0, []), '%s: left at %d of %d positions' % (name, len(left), count))

    def swept(self, send):
        """`send(session, call id, tool input)` for each position of each credential; then for text with none."""
        limit = self.claude_code.INPUT_LIMIT
        before = len('{"filePath": "')
        for number, (name, text) in enumerate(ACROSS.items()):
            session = 'invented-session-%d' % number
            planted = self.positions(text, limit, before, lambda t: len(json.dumps(t)) - 2)
            for n, value in enumerate(planted):
                send(session, 'call-%d' % n, {'filePath': value})
            self.none_left(name, [r['attempted'] for r in self.lines(session + '.jsonl')], len(planted))
        plain = 'a "plain" value, ' * 100
        send('invented-session-plain', 'call-long', {'filePath': plain})
        send('invented-session-plain', 'call-short', {'filePath': plain[:50]})
        self.assertEqual([r['attempted'] for r in self.lines('invented-session-plain.jsonl')],
                         ['read ' + json.dumps({'filePath': plain})[:limit] + ' (cut at %d characters)' % limit,
                          'read ' + json.dumps({'filePath': plain[:50]})])

    def test_no_row_from_claude_code_holds_one_from_a_calls_input(self):
        self.swept(lambda session, call_id, given: self.claude_code.handle('PostToolUseFailure', json.dumps({
            'hook_event_name': 'PostToolUseFailure', 'session_id': session, 'tool_name': 'read',
            'tool_use_id': call_id, 'tool_input': given, 'error': 'it failed',
            'transcript_path': str(self.root / 'none.jsonl')}), self.options))

    def test_no_row_from_opencode_holds_one_from_a_calls_input(self):
        self.swept(lambda session, call_id, given: self.opencode.handle('error', json.dumps({
            'root_session': session, 'directory': str(self.root), 'event': {
                'type': 'message.part.updated', 'properties': {'part': {
                    'type': 'tool', 'sessionID': session, 'callID': call_id, 'tool': 'read',
                    'state': {'status': 'error', 'error': 'it failed', 'input': given}}}}}), self.options))

    def test_no_row_from_the_call_ledger_holds_one_from_a_calls_description(self):
        limit = self.claude_code.INPUT_LIMIT
        plain = 'a plain description, ' * 60
        planted = dict((name, self.positions(text, limit)) for name, text in ACROSS.items())
        planted['no credential'] = [plain, plain[:50]]
        for number, (name, texts) in enumerate(planted.items()):
            session = 'invented-session-%d' % number
            with open(self.calls / (session + '.jsonl'), 'w', encoding='utf-8') as handle:
                for n, text in enumerate(texts):
                    same = {'session': session, 'call_id': 'call-%d' % n, 'route': 'subagent'}
                    for record in (dict(same, record='dispatch', harness_payload={
                            'tool_name': 'Agent', 'tool_input': {'description': text}}),
                                   dict(same, record='return', outcome='failed', outcome_reason='it failed')):
                        handle.write(json.dumps(record) + '\n')
            self.claude_code.handle('PostToolUse', json.dumps({
                'hook_event_name': 'PostToolUse', 'session_id': session, 'tool_name': 'read', 'tool_use_id': 'served',
                'transcript_path': str(self.root / 'none.jsonl')}), self.options)
            attempted = [r['attempted'] for r in self.lines(session + '.jsonl')]
            if name == 'no credential':
                self.assertEqual(attempted, ['a subagent call (Agent): %s (cut at %d characters)' % (plain[:limit], limit),
                                             'a subagent call (Agent): ' + plain[:50]])
            else:
                self.none_left(name, attempted, len(texts))

    def error_line(self, reason, ledger, keys=('claim',), folder=None):
        held = {'session': 'invented-session', 'harness': 'claude-code', 'id': 'none'}
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            self.writer.error_line(folder or self.failures, 'write', reason, held, list(keys), ledger)
        return said.getvalue()

    def test_no_error_line_holds_one_from_its_reason(self):
        limit, ledger = self.writer.REASON_LIMIT, self.writer.load_subagent_ledger()
        written = 0
        for name, text in ACROSS.items():
            planted = self.positions(text, limit)
            for reason in planted:
                self.assertEqual(self.error_line(reason, ledger), '')
            self.none_left(name, [r['reason'] for r in self.lines('failure-capture.jsonl')[written:]], len(planted))
            written += len(planted)
        plain = 'a plain reason, ' * 40
        self.error_line(plain, ledger)
        self.error_line(plain[:50], ledger)
        self.assertEqual([r['reason'] for r in self.lines('failure-capture.jsonl')[written:]],
                         [plain[:limit], plain[:50]])

    def test_an_error_line_whose_scrub_fails_holds_no_text_of_the_rows(self):
        ledger = self.writer.load_subagent_ledger()
        secret = ACROSS['a password in an address']
        with mock.patch.object(ledger, '_scrub', side_effect=ValueError('no scrub')):
            self.assertEqual(self.error_line(secret, ledger, keys=(secret,)), '')
        found = self.lines('failure-capture.jsonl')
        self.assertEqual([(r['reason'], r['field_names']) for r in found], [('the scrub failed', [])])

    def test_with_no_ledger_to_scrub_with_an_error_line_reaches_no_file(self):
        said = self.error_line('a plain reason', None)
        self.assertIn('a plain reason', said)
        self.assertEqual(list(self.failures.iterdir()), [])


class WithNoScrub(Secrets):
    """The skill alone in a folder, with subagent-ledger nowhere it looks."""

    def setUp(self):
        super().setUp()
        self.alone = self.tmp / 'alone' / 'public' / 'skill'
        shutil.copytree(str(lw.SCRIPTS.parent), str(self.alone), ignore=shutil.ignore_patterns('__pycache__'))

    def run_alone(self, script, *argv):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
        env.pop('SUBAGENT_LEDGER_SCRIPTS', None)
        done = subprocess.run([sys.executable, '-B', str(self.alone / 'scripts' / script)] + [str(a) for a in argv],
                              capture_output=True, text=True, env=env, timeout=60)
        return done.returncode, done.stdout + done.stderr

    def test_prepare_writes_no_window(self):
        code, text = self.run_alone('transcript_pass.py', 'prepare', *(self.common() + [
            '--harness', 'claude-code', '--transcript', self.planted_transcript()]))
        self.assertEqual(code, 2, text)
        self.assertIn('scrub', text)
        self.assertEqual(list(self.tmpdir.glob('agent-ethics-pass-*')), [])

    def test_send_sends_nothing_and_logs_nothing(self):
        run = self.prepare()[1][-1]['run']
        self.answer(run, dict((w['window_id'], 'cleared') for w in self.windows(run)))
        code, text = self.run_alone('transcript_pass.py', 'send', *(self.common() + ['--run', run]))
        self.assertEqual(code, 2, text)
        self.assertEqual((self.stand_in.requests, self.send_lines()), ([], []))

    def test_the_labeller_writes_no_question_and_sends_nothing(self):
        self.calls([('call-1', 'a brief', 'an answer', 'failed', 'build')])
        question = self.tmp / 'question.md'
        code, text = self.run_alone('labeller.py', *self.argv('--question', str(question)))
        self.assertEqual(code, 2, text)
        self.assertFalse(question.exists())
        self.write_config(classes=[])
        code, text = self.run_alone('labeller.py', *self.argv())
        self.assertEqual(code, 2, text)
        self.assertEqual((self.stand_in.requests, self.send_lines()), ([], []))


if __name__ == '__main__':
    unittest.main()
