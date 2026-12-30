"""Controls for text the ledger shortens: each text is searched whole for credentials, and only then cut.

A credential that lies across a cut loses its shape, so a search made after the cut misses what is left of it. Each
place that shortens a text a record can hold is listed in PLACES, with how much of the text it keeps, and each test
runs at every place, through the function a harness or a call script reaches it by:

  * a credential that ends at the cut, or lies across it, leaves none of its characters in any file of the ledger
    folder, for each kind of credential in KINDS;
  * `withheld` counts a credential removed before a cut once in each field that holds the text;
  * a long text with no credential is recorded as the plain cut gives it, character for character;
  * a failure's class is read from the whole text, before anything is removed; and
  * no text from outside, whatever characters it holds, passes for the mark the ledger leaves for a credential.

Every credential here is invented and made of one repeated letter, Q, which nothing else in these records holds, so a
single letter left behind is found. No test calls a live service or writes to a real ledger.

Run from the skill's folder:  python3 -m unittest discover -s tests
"""

import contextlib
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
SCRIPTS = HERE.parent / 'skill' / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import call  # noqa: E402
import capture_claude_code as capture  # noqa: E402
import commands  # noqa: E402
import ledger  # noqa: E402
import transcripts  # noqa: E402
import wrapper  # noqa: E402

SESSION = '0c0c0c0c-1111-4222-8333-777777777777'
AGENT = 'a0c0c0c0c0c0c0c01'
SECRET = 'Q' * 40
VARIABLE = 'INVENTED_SERVICE_KEY'
# Each kind of credential: what stands before the secret, and what stands after it.
KINDS = {
    'a password in an address': ('https://reader:', '@db.example/x'),
    'an sk- key': ('sk-', ''),
    'a bearer token': ('Bearer ', ''),
    'a value held in the environment': ('', ''),
}
MARK = '[withheld]'


class World(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(os.path.realpath(tempfile.mkdtemp(prefix='search-before-cut-')))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.work = self.tmp / 'work'
        self.work.mkdir()
        self.count = 0
        kept = dict((name, value) for name, value in os.environ.items()
                    if name not in ('SUBAGENT_LEDGER_DIR', 'CLAUDE_CODE_SESSION_ID', 'CODEX_THREAD_ID'))
        kept.update(HOME=str(self.tmp / 'home'), CLAUDE_CONFIG_DIR=str(self.tmp / 'config'), TMPDIR=str(self.tmp))
        for patch in (mock.patch.dict(os.environ, kept, clear=True),
                      mock.patch.object(ledger.socket, 'gethostname', lambda: 'test-host')):
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(capture.WRAPPER_NOTE.clear)
        self.fresh()

    def fresh(self, **config):
        """A new, empty ledger folder for the next write."""
        self.count += 1
        self.ledger = self.tmp / ('ledger-%03d' % self.count)
        self.ledger.mkdir()
        (self.ledger / 'config.json').write_text(json.dumps(dict({'fields': 'all'}, **config)), encoding='utf-8')
        capture.WRAPPER_NOTE.clear()

    def configure(self, **config):
        (self.ledger / 'config.json').write_text(json.dumps(dict({'fields': 'all'}, **config)), encoding='utf-8')

    def files(self):
        """Every file the ledger folder holds, as one text: its lines, its copies and its pending files."""
        return '\n'.join(path.read_text(encoding='utf-8') for path in sorted(self.ledger.rglob('*'))
                         if path.is_file() and path.name != 'config.json')

    def lines(self, name=SESSION):
        path = self.ledger / ('%s.jsonl' % name)
        return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()] if path.is_file() else []

    def errors(self):
        return self.lines('capture-errors')

    def program(self, code, text):
        """A command line that runs `code`, which finds `text` in TEXT."""
        held = self.ledger.parent / ('%s-text.json' % self.ledger.name)
        held.write_text(json.dumps(text), encoding='utf-8')
        script = self.ledger.parent / ('%s-program.py' % self.ledger.name)
        script.write_text('import json, sys\nsys.stdin.read()\nTEXT = json.load(open(%r, encoding="utf-8"))\n%s\n'
                          % (str(held), code), encoding='utf-8')
        return '"%s" "%s"' % (sys.executable, script)

    def pending(self, name, data):
        folder = self.ledger / '.pending' / SESSION
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(json.dumps(data), encoding='utf-8')
        return folder

    # Each way a text reaches a cut. Each writes through the shipped code and returns the line that holds the text.

    def a_return(self, **fields):
        given = dict({'session': SESSION, 'harness': 'claude-code', 'route': 'subagent', 'outcome': 'failed'}, **fields)
        ledger.ret(call_id='c-0001', ledger=str(self.ledger), **given)
        return self.lines()[-1]

    def fixed_class(self, text):
        return self.a_return(outcome_reason=ledger.reason_for('claude-code', text, fixed='rate_limited'))

    def matched_class(self, text):
        return self.a_return(outcome_reason=ledger.reason_for('claude-code', text + ' usage limit'))

    def no_class(self, text):
        return self.a_return(outcome_reason=ledger.reason_for('claude-code', text))

    def error_line(self, text):
        ledger.error(ledger=str(self.ledger), stage='payload', reason=text, session=SESSION)
        return self.errors()[-1]

    def run_call(self, answer):
        brief = self.work / 'brief.md'
        brief.write_text('Say hello.\n', encoding='utf-8')
        with mock.patch.object(call, 'launch', answer), mock.patch.object(call.shutil, 'which', lambda *a, **k: '/x'), \
                contextlib.redirect_stdout(io.StringIO()):
            call.main(['--harness', 'gemini-cli', '--brief', str(brief), '--ledger', str(self.ledger),
                       '--session', SESSION])
        return self.lines()[-1]

    def call_cannot_start(self, text):
        def answer(argv, folder, env):
            raise OSError(text)
        return self.run_call(answer)

    def call_stderr(self, text):
        return self.run_call(lambda argv, folder, env: subprocess.CompletedProcess(argv, 1, '', text))

    def call_stdout(self, text):
        return self.run_call(lambda argv, folder, env: subprocess.CompletedProcess(argv, 0, text, ''))

    def agent_payload(self, event, **more):
        return dict({'session_id': SESSION, 'transcript_path': str(self.tmp / 'none.jsonl'), 'cwd': str(self.work),
                     'hook_event_name': event, 'tool_name': 'Agent', 'tool_use_id': 'toolu_cut_0001',
                     'tool_input': {'prompt': 'Do the thing.'}}, **more)

    def handled(self, event, payload):
        capture.handle(event, json.dumps(payload), str(self.ledger))
        return self.lines()[-1]

    def refused_dispatch(self, text):
        payload = self.agent_payload('PreToolUse')
        self.handled('PreToolUse', payload)
        capture.refused_dispatch(payload, str(self.ledger), text)
        return self.lines()[-1]

    def agent_status(self, text):
        self.handled('PreToolUse', self.agent_payload('PreToolUse'))
        return self.handled('PostToolUse', self.agent_payload('PostToolUse', tool_response={
            'status': text, 'agentId': AGENT, 'content': []}))

    def failing_triage(self, text):
        self.configure(triage_command=self.program(
            "print(json.dumps({'kind': None, 'reason': TEXT}))\nsys.exit(1)", text))
        return self.handled('PreToolUse', self.agent_payload('PreToolUse'))

    def malformed_triage_file(self, text):
        self.pending('triage-m-1.json', {text: 1})
        payload = self.agent_payload('PreToolUse')
        brief = self.work / 'member.md'
        brief.write_text('---\nmember: m\nattempt: 1\n---\nDo the thing.\n', encoding='utf-8')
        payload['tool_input']['prompt'] = 'Read %s and do what it says.' % brief
        return self.handled('PreToolUse', payload)

    def malformed_disposition(self, text):
        self.pending('disposition-c-0001.json', {
            'call_id': 'c-0001', 'agent_id': AGENT, 'member': 'm', 'attempt': 1, 'result_ids': ['r-1'],
            'kind': 'accepted', 'reason': 'seen', 'decided_by': 'parent', 'decided_at': '2026-10-29T01:00:00Z',
            text: 1})
        capture.handle('PostToolUse', json.dumps(self.agent_payload('PostToolUse', tool_name='Bash', tool_input={
            'command': 'true'}, tool_response={'stdout': ''})), str(self.ledger))
        return self.errors()[-1]

    def outside_command(self, text):
        return self.a_return(isolation=transcripts.isolation({'cwd': '/work/run', 'path': 'x.jsonl', 'tool_uses': [
            {'name': 'Bash', 'input': {'command': OUTSIDE + text}}]}))

    def matched_command(self, text):
        payload = self.agent_payload('PreToolUse', tool_name='Bash', tool_input={
            'command': 'claude --append-system-prompt "%s" -p hi' % text})
        return self.handled('PreToolUse', payload)

    def failing_dispatch_check(self, text):
        self.configure(checks={'dispatch': self.program('sys.stderr.write(TEXT)\nsys.exit(3)', text)})
        wrapper.handle('PreToolUse', json.dumps(self.agent_payload('PreToolUse')), str(self.ledger))
        return self.lines()[-1]

    def failing_handback_check(self, text):
        self.configure(checks={'handback': self.program('sys.stderr.write(TEXT)\nsys.exit(3)', text)})
        wrapper.handle('PreToolUse', json.dumps(self.agent_payload(
            'PreToolUse', tool_name='SubagentHandback', agent_id=AGENT, tool_input={'message': 'The report.'})),
            str(self.ledger))
        return self.lines()[-1]


OUTSIDE = 'cat /elsewhere/notes.md '
MARKED = 'claude --append-system-prompt '
EXITED = 'it exited 1: '
AT = 'at $: '


class Place:
    """One cut: how the text gets there, how many of its characters are kept and from which end, where the line holds
    it, what stands round it there, and how many fields of the line hold the whole text or the part kept."""

    def __init__(self, write, kept, read, before='', after='', last=False, fields=1):
        self.write, self.kept, self.read = write, kept, read
        self.before, self.after, self.last, self.fields = before, after, last, fields

    def expected(self, text):
        return self.before + (text[-self.kept:] if self.last else text[:self.kept]) + self.after

    def around(self, at_cut, before, after):
        """A long text whose secret ends at the cut (`at_cut`) or has ten characters inside it; for a place that keeps
        the last part, whose secret starts at the cut, or has its last ten characters inside it."""
        inside = len(SECRET) if at_cut else 10
        if self.last:
            return 'x' * 999 + ' ' + before + SECRET + after + ' ' + 'x' * (self.kept - inside - len(after) - 1)
        lead = self.kept - inside - len(before)
        return 'x' * (lead - 1) + ' ' + before + SECRET + after + ' x' * 2000

    def well_inside(self, before, after):
        """A long text whose credential stands whole in the part kept, away from the cut."""
        if self.last:
            return 'x' * 999 + ' ' + before + SECRET + after + ' ' + 'x' * (self.kept - 200)
        return 'x ' + before + SECRET + after + ' x' * 2000


def reason(line):
    return line['outcome_reason']['text']


PLACES = {
    'ledger.py: a reason whose class is given': Place('fixed_class', 400, reason),
    'ledger.py: a reason a pattern matched': Place('matched_class', 400, reason),
    'ledger.py: a reason no pattern matched': Place('no_class', 400, reason),
    'ledger.py: an error line': Place('error_line', 400, lambda line: line['reason']),
    'call.py: a harness that cannot start': Place('call_cannot_start', 400, reason),
    'call.py: output with no envelope, in the reason': Place(
        'call_stdout', 300, reason, before='the harness printed no JSON envelope: '),
    'call.py: the end of standard error': Place(
        'call_stderr', 2000, lambda line: line['harness_payload']['stderr'], last=True),
    'call.py: the end of standard output': Place(
        'call_stdout', 2000, lambda line: line['harness_payload']['stdout'], last=True),
    'capture_claude_code.py: a refused dispatch': Place('refused_dispatch', 400, reason),
    # The payload the return keeps holds the status too.
    "capture_claude_code.py: a subagent's status": Place('agent_status', 400, reason, fields=2),
    'capture_claude_code.py: a failing triage': Place(
        'failing_triage', 300 - 3 - len(EXITED), lambda line: line['triage_kind'],
        before='unrecorded (the triage failed: ' + EXITED, after='...)'),
    # Each value the file would have given holds the reason it has none.
    'pending.py: a malformed triage file': Place(
        'malformed_triage_file', 200 - 3 - len(AT), lambda line: line['chosen_by'],
        before='unrecorded (the pending triage file triage-m-1.json could not be read: ' + AT, after='...)',
        fields=len(capture.pending.COPIED)),
    'pending.py: a malformed disposition file': Place(
        'malformed_disposition', 200 - 3 - len(AT), lambda line: line['reason'],
        before='the pending disposition file disposition-c-0001.json is malformed: ' + AT, after='...'),
    'transcripts.py: a command outside the folder': Place(
        'outside_command', 200 - len(OUTSIDE), lambda line: line['isolation']['outside'][0]['command'],
        before=OUTSIDE),
    # The payload and the copy of the brief each hold the command too.
    'commands.py: where a command calls a model': Place(
        'matched_command', 200 - len(MARKED), lambda line: line['harness_payload']['matched'][0]['where'],
        before=MARKED, fields=3),
    'wrapper.py: a failing check at a dispatch': Place(
        'failing_dispatch_check', 197, lambda line: line['harness_payload']['wrapper']['result'],
        before='not_checkable (check error: ', after='...)'),
    'wrapper.py: a failing check at a hand-back': Place(
        'failing_handback_check', 197, lambda line: line['check_results'][0]['result'],
        before='not_checkable (check error: ', after='...)'),
}


class AtPlaces(World):

    def each(self, places=None):
        for name, place in PLACES.items():
            if places is None or place.last == places:
                yield name, place

    def written(self, place, text, kind=None):
        self.fresh()
        held = {VARIABLE: SECRET} if kind == 'a value held in the environment' else {}
        with mock.patch.dict(os.environ, held):
            return getattr(self, place.write)(text)


class EachPlace(AtPlaces):

    def none_left(self, at_cut, places=None):
        for name, place in self.each(places):
            for kind, (before, after) in KINDS.items():
                with self.subTest(place=name, kind=kind):
                    line = self.written(place, place.around(at_cut, before, after), kind)
                    self.assertTrue(place.read(line))
                    self.assertNotIn('Q', self.files())

    def test_a_credential_that_ends_at_the_cut_leaves_nothing(self):
        self.none_left(at_cut=True, places=False)

    def test_a_credential_across_the_cut_leaves_nothing(self):
        self.none_left(at_cut=False, places=False)

    def test_a_credential_that_starts_where_the_last_part_does_leaves_nothing(self):
        self.none_left(at_cut=True, places=True)

    def test_a_credential_that_starts_before_the_last_part_and_ends_in_it_leaves_nothing(self):
        self.none_left(at_cut=False, places=True)

    def test_a_credential_removed_before_a_cut_is_counted_once(self):
        for name, place in self.each():
            for kind, (before, after) in KINDS.items():
                fields = place.fields
                if place.write == 'outside_command' and kind == 'a password in an address':
                    fields += 1  # the address is listed among the command's paths too
                for text in (place.around(True, before, after), place.around(False, before, after),
                             place.well_inside(before, after)):
                    with self.subTest(place=name, kind=kind, at=text.index('Q')):
                        line = self.written(place, text, kind)
                        if line.get('schema') == ledger.ERROR_SCHEMA:
                            self.assertNotIn('withheld', line)  # an error line carries no count
                        else:
                            self.assertEqual(line['withheld'], fields)

    def test_a_long_text_with_no_credential_is_cut_as_before(self):
        for name, place in self.each():
            for text in ('An ordinary line of text, naïve — and 40% long. ' * 100,
                         ('a record that says %s already, and its password is wrong; ' % MARK) * 100,
                         'x' * 5000):
                with self.subTest(place=name, text=text[:12]):
                    line = self.written(place, text)
                    self.assertEqual(place.read(line), place.expected(text))
                    self.assertEqual(line.get('withheld', 0), 0)

    def test_the_mark_stands_where_the_credential_was(self):
        for name, place in self.each():
            with self.subTest(place=name):
                line = self.written(place, place.well_inside('Bearer ', ''))
                self.assertIn(' %s ' % MARK, place.read(line))

    def test_a_mark_the_cut_divides_is_counted(self):
        for name, place in self.each():
            with self.subTest(place=name):
                lead, rest = 'x' * (place.kept - 6) + ' Bearer ', ' ' + 'x' * (place.kept - 6)
                text = 'x' * 999 + ' Bearer ' + SECRET + rest if place.last else lead + SECRET + ' x' * 2000
                line = self.written(place, text)
                self.assertIn('held] x' if place.last else 'x [with', place.read(line))
                self.assertEqual(line.get('withheld', place.fields), place.fields)

    def test_a_text_is_no_longer_than_its_limit_once_a_credential_is_removed(self):
        for name, place in self.each(False):
            with self.subTest(place=name):
                text = 'x' * (place.kept - 12) + ' password=ab ' + ' x' * 2000
                line = self.written(place, text)
                self.assertEqual(len(place.read(line)), len(place.expected(text)))
                self.assertEqual(line.get('withheld', place.fields), place.fields)


class EachOffset(AtPlaces):
    """A password given with `=`, at each offset round the cut: the words added after the cut are never read as its
    value, so the record is written and still validates."""

    def test_the_record_is_written_wherever_the_cut_falls(self):
        for name, place in self.each(False):
            for inside in range(-2, len('password=') + len(MARK) + 2):
                with self.subTest(place=name, inside=inside):
                    line = self.written(place, 'x' * (place.kept - inside - 1) + ' password=' + SECRET + ' x' * 2000)
                    self.assertLessEqual(len(place.read(line)), len(place.expected('x' * 5000)))
                    self.assertNotIn('Q', self.files())


class TheClass(World):
    """The class is read from the whole text, before anything is removed."""

    def outcome(self, text):
        return self.a_return(outcome_reason=ledger.reason_for('claude-code', text))['outcome_reason']['class']

    def test_a_class_named_only_past_the_cut(self):
        self.assertEqual(self.outcome('x ' * 1000 + 'too many requests'), 'rate_limited')

    def test_a_class_named_beside_a_credential(self):
        self.assertEqual(self.outcome('usage limit for Bearer %s' % SECRET), 'usage_limit')
        self.assertNotIn('Q', self.files())

    def test_a_class_named_inside_a_credential(self):
        self.assertEqual(self.outcome('https://reader:quota%s@db.example/x' % SECRET), 'usage_limit')
        self.assertNotIn('Q', self.files())


class PartsOfAText(World):
    """A part taken out of a longer text is searched for in the whole of it, since a credential's shape can lie in the
    words round the part."""

    def test_a_password_in_an_address_is_not_left_in_a_commands_paths(self):
        for command in ('curl https://reader:%s@db.example/x' % SECRET,
                        'curl -H "Authorization: Bearer /%s" /elsewhere/x' % SECRET):
            with self.subTest(command[:12]):
                self.fresh()
                line = self.a_return(isolation=transcripts.isolation({
                    'cwd': '/work/run', 'path': 'x', 'tool_uses': [{'name': 'Bash', 'input': {'command': command}}]}))
                self.assertEqual(len(line['isolation']['outside']), 1)
                self.assertNotIn('Q', self.files())

    def test_a_path_that_holds_a_credential_keeps_the_rest(self):
        with mock.patch.dict(os.environ, {VARIABLE: SECRET}):
            line = self.a_return(isolation=transcripts.isolation({'cwd': '/work/run', 'path': 'x', 'tool_uses': [
                {'name': 'Bash', 'input': {'command': 'cat /elsewhere/%s/x /elsewhere/y' % SECRET}}]}))
        self.assertEqual(line['isolation']['outside'][0]['paths'], ['/elsewhere/%s/x' % MARK, '/elsewhere/y'])

    def test_the_last_line_of_a_failing_triage_can_end_a_private_key(self):
        begin = '-----BEGIN RSA ' + 'PRIVATE KEY-----'
        self.configure(triage_command=self.program('sys.stderr.write(TEXT)\nsys.exit(1)',
                                                   'could not read:\n%s\n%s\n%s' % (begin, SECRET, SECRET)))
        line = self.handled('PreToolUse', self.agent_payload('PreToolUse'))
        self.assertTrue(line['triage_kind'].startswith('unrecorded (the triage failed: it exited 1: '))
        self.assertNotIn('Q', self.files())

    def test_a_quoted_password_of_two_words_is_not_left_in_where(self):
        line = self.handled('PreToolUse', self.agent_payload('PreToolUse', tool_name='Bash', tool_input={
            'command': 'claude --password "Q1 Q2" -p hi'}))
        self.assertEqual(line['harness_payload']['matched'][0]['where'], 'claude --password %s -p' % MARK)
        self.assertNotIn('Q', self.files())

    def test_two_calls_that_differ_only_in_a_credential_stay_two(self):
        line = self.handled('PreToolUse', self.agent_payload('PreToolUse', tool_name='Bash', tool_input={
            'command': 'claude --x "Bearer %s" -p hi; claude --x "Bearer %s1" -p hi' % (SECRET, SECRET)}))
        self.assertEqual(len(line['harness_payload']['matched']), 2)

    def test_a_words_quotes_change_nothing_where_there_is_no_credential(self):
        line = self.handled('PreToolUse', self.agent_payload('PreToolUse', tool_name='Bash', tool_input={
            'command': 'claude --x "it\'s"\' a\'b\\ c -p hi'}))
        self.assertEqual(line['harness_payload']['matched'][0]['where'], "claude --x it's ab c -p")


    def test_a_token_that_takes_its_shape_as_the_lines_join_is_withheld(self):
        place = PLACES['wrapper.py: a failing check at a dispatch']
        self.failing_dispatch_check('x' * (place.kept - 18) + ' Bearer\n' + SECRET + ' x' * 200)
        self.assertNotIn('Q', self.files())

    def test_a_command_a_mark_makes_longer_than_the_cut_carries_its_length(self):
        command = 'cat /elsewhere/x password=ab '
        command += 'y' * (198 - len(command))
        line = self.a_return(isolation=transcripts.isolation({'cwd': '/work/run', 'path': 'x', 'tool_uses': [
            {'name': 'Bash', 'input': {'command': command}}]}))
        entry = line['isolation']['outside'][0]
        self.assertEqual((len(entry['command']), entry['command_chars']), (200, 198))

    def test_the_transcript_command_prints_the_mark_in_words(self):
        path = self.tmp / 'transcript.jsonl'
        path.write_text(json.dumps({'type': 'assistant', 'cwd': '/work/run', 'message': {
            'id': 'm1', 'model': 'test-model', 'role': 'assistant', 'stop_reason': 'end_turn', 'usage': {
                'input_tokens': 1, 'cache_creation_input_tokens': 0, 'cache_read_input_tokens': 0, 'output_tokens': 1},
            'content': [{'type': 'tool_use', 'id': 't1', 'name': 'Bash', 'input': {
                'command': 'cat /elsewhere/x --password ' + SECRET}}]}}) + '\n', encoding='utf-8')
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            transcripts.main([str(path)])
        self.assertEqual(json.loads(said.getvalue())['isolation']['outside'][0]['command'],
                         'cat /elsewhere/x --password ' + MARK)


class OutsideText(AtPlaces):
    """No text from outside can pass for the mark the ledger leaves for a credential, whatever characters it holds: it
    is recorded as it came, adds nothing to `withheld`, and shields no credential beside it."""

    # Ten characters an earlier form of the mark was made of, and the ten the search takes first now.
    TENS = (''.join(chr(0xFDD0 + n) for n in range(10)), ''.join(chr(0x10FFFF - n) for n in range(10)))

    # The places tried with every form. The rest share their code, and are tried with four of each ten.
    IN_FULL = ('no_class', 'failing_triage', 'outside_command', 'matched_command')

    def forms(self, place=None):
        """Each of the characters alone, a run of some, a run out of order, and all ten in order, once and twice."""
        for ten in self.TENS:
            runs = [ten[3:6], ten[::-1], ten, ten * 2]
            for text in list(ten) + runs if place is None or place.write in self.IN_FULL else [ten[0]] + runs[:3]:
                yield text

    def beside(self, form):
        """(a text with a credential beside the characters, the text the record must hold)."""
        yield 'password=%s%s next' % (form, SECRET), 'password=%s next' % MARK
        yield 'password=%s%s next' % (SECRET, form), 'password=%s next' % MARK
        yield '%s Bearer %s %s' % (form, SECRET, form), '%s %s %s' % (form, MARK, form)

    def stopped(self, text, **more):
        """A check's result, kept in a pending file and read back from it at the stop."""
        self.pending('check-%s-0001.json' % AGENT, dict({'event': 'SubagentStop', 'refused': False, 'reason': text,
                                                         'result': text, 'note': text}, **more))
        return self.handled('SubagentStop', {'session_id': SESSION, 'hook_event_name': 'SubagentStop',
                                             'agent_id': AGENT, 'cwd': str(self.work),
                                             'transcript_path': str(self.tmp / 'none.jsonl')})

    def test_a_cut_text_that_holds_them_is_recorded_as_the_plain_cut_gives_it(self):
        for name, place in self.each():
            for form in self.forms(place):
                with self.subTest(place=name, form=ascii(form)):
                    text = '%s a%sb %s %s' % (form, form, 'x ' * 3000, form)
                    line = self.written(place, text)
                    self.assertEqual(ascii(place.read(line)), ascii(place.expected(text)))
                    self.assertEqual(line.get('withheld', 0), 0)

    def test_a_credential_beside_them_is_withheld_at_every_place(self):
        for name, place in self.each():
            for form in self.forms(place):
                for text, _kept in self.beside(form):
                    with self.subTest(place=name, form=ascii(form), text=ascii(text[:12])):
                        text = 'x ' * 3000 + text if place.last else text + ' x' * 3000
                        line = self.written(place, text)
                        self.assertNotIn('Q', self.files())
                        self.assertEqual(line.get('withheld', place.fields), place.fields)

    def test_an_answer_that_holds_them_keeps_its_bytes_and_its_fingerprint(self):
        for form in self.forms():
            with self.subTest(form=ascii(form)):
                self.fresh()
                text = 'An answer with %s in it.' % form
                line = self.a_return(outcome='served', answer=text)
                self.assertEqual(line['answer_fingerprint'], ledger.fingerprint(text.encode('utf-8')))
                self.assertEqual(ascii(self.copied()), ascii(text))
                self.assertEqual(line['withheld'], 0)

    def copied(self):
        return next(self.ledger.rglob('*.md')).read_text(encoding='utf-8')

    def test_an_answer_with_a_credential_beside_them(self):
        for form in self.forms():
            for text, kept in self.beside(form):
                with self.subTest(form=ascii(form), text=ascii(text[:12])):
                    self.fresh()
                    line = self.a_return(outcome='served', answer=text)
                    self.assertEqual(ascii(self.copied()), ascii(kept))
                    self.assertEqual(line['withheld'], 1)

    def test_a_text_read_back_from_a_pending_file(self):
        for form in self.forms():
            for text, kept, count in [('a %s b' % form, 'a %s b' % form, 0)] + [
                    (text, kept, 3) for text, kept in self.beside(form)]:
                with self.subTest(form=ascii(form), text=ascii(text[:12])):
                    self.fresh()
                    line = self.stopped(text)
                    found = line['check_results'][0]
                    self.assertEqual([ascii(found[key]) for key in ('reason', 'result', 'note')], [ascii(kept)] * 3)
                    self.assertEqual(line['withheld'], count)

    def test_a_failing_checks_reason_is_the_same_once_read_back_from_its_pending_file(self):
        """The words after the cut stay, and the count too: a password's name before [withheld] would take both if the
        text read back were searched again."""
        lead = 'x' * (197 - len(' password=' + MARK))
        for before, after, kept in ((lead + ' password=', ' x' * 200, lead + ' password=' + MARK + '...'),
                                    ('password=', ' next', 'password=' + MARK + ' next'),
                                    ('password=', '', 'password=' + MARK),
                                    ('x \ufdd0 Bearer ', ' \ufdd1', 'x \ufdd0 ' + MARK + ' \ufdd1')):
            with self.subTest(before[-12:]):
                self.fresh()
                self.configure(checks={'stop': self.program('sys.stderr.write(TEXT)\nsys.exit(3)',
                                                            before + SECRET + after)})
                self.handled('PreToolUse', self.agent_payload('PreToolUse'))
                wrapper.handle('SubagentStop', json.dumps({
                    'session_id': SESSION, 'hook_event_name': 'SubagentStop', 'agent_id': AGENT, 'cwd': str(self.work),
                    'transcript_path': str(self.tmp / 'none.jsonl')}), str(self.ledger))
                self.assertNotIn('Q', self.files())
                at_stop = self.lines()[-1]
                back = self.handled('PostToolUse', self.agent_payload('PostToolUse', tool_response={
                    'status': 'completed', 'agentId': AGENT, 'content': [{'type': 'text', 'text': 'Done.'}]}))
                self.assertEqual((at_stop['record'], back['record']), ('witness', 'return'))
                for line in (at_stop, back):
                    self.assertEqual(ascii(line['check_results'][0]['result']),
                                     ascii('not_checkable (check error: %s)' % kept))
                    self.assertNotIn('result_withheld', line['check_results'][0])
                    self.assertEqual(line['withheld'], 1)

    def test_a_checks_own_answer_cannot_say_its_result_was_searched(self):
        said = {'refuse': False, 'reason': '', 'result': 'password=' + SECRET, 'result_withheld': 0}
        for event, tool in (('SubagentStop', None), ('PreToolUse', 'SubagentHandback')):
            with self.subTest(event):
                self.fresh()
                check = self.program('print(json.dumps(TEXT))', said)
                self.configure(checks={'stop': check, 'handback': check})
                wrapper.handle(event, json.dumps(self.agent_payload(
                    event, tool_name=tool, agent_id=AGENT, tool_input={'message': 'The report.'})), str(self.ledger))
                line = self.lines()[-1]
                self.assertEqual(line['check_results'][0]['result'], 'password=' + MARK)
                self.assertEqual(line['withheld'], 1)

    def test_a_text_joined_to_a_searched_one_is_searched(self):
        joined = ledger.within('%s, then %s', ledger.shorten('Bearer ' + SECRET, 400), 'password=' + SECRET)
        line = self.a_return(outcome_reason={'class': 'other', 'text': joined})
        self.assertEqual(line['outcome_reason']['text'], '%s, then password=%s' % (MARK, MARK))

    def test_a_name_beside_a_shortened_text_is_searched_too(self):
        """The reason a malformed pending file gives holds the file's name as well as the shortened problem."""
        key = 'sk-' + SECRET
        self.pending('triage-%s-1.json' % key, {'x': 1})
        brief = self.work / 'member.md'
        brief.write_text('---\nmember: %s\nattempt: 1\n---\nDo the thing.\n' % key, encoding='utf-8')
        payload = self.agent_payload('PreToolUse')
        payload['tool_input']['prompt'] = 'Read %s and do what it says.' % brief
        line = self.handled('PreToolUse', payload)
        self.assertIn('triage file triage-%s.json could not be read: ' % MARK, line['chosen_by'])


class SearchedAgain(World):
    """What the search of the whole text cannot see, since a cut or a join makes it, is searched for as well."""

    def test_a_key_whose_shape_starts_at_the_cut(self):
        """Inside a longer word `sk-` begins no key. Where the last part starts at it, it does."""
        line = self.call_stderr('x' * 500 + 'task-' + 'q' * 1997)
        self.assertEqual(line['harness_payload']['stderr'], MARK)
        self.assertEqual(line['withheld'], 1)

    def test_a_password_whose_name_is_whole_only_once_the_quotes_are_gone(self):
        line = self.handled('PreToolUse', self.agent_payload('PreToolUse', tool_name='Bash', tool_input={
            'command': 'claude --x "Bearer %s" --y pass""word=%s -p hi' % (SECRET, SECRET)}))
        self.assertEqual(line['harness_payload']['matched'][0]['where'],
                         'claude --x %s --y password=%s -p' % (MARK, MARK))


class HowMuchIsSearched(World):
    """The search grows with a text's length, not with the calls or the paths a command names times its length."""

    def searched(self, work):
        """How many characters `work` searches, and how many times it reads the credential shapes."""
        lengths, reads = [], []
        search, read = ledger._withhold, json.loads

        def count_search(text, *rest):
            lengths.append(len(text))
            return search(text, *rest)

        def count_read(text, *rest, **more):
            if 'credential_shapes' in text:
                reads.append(1)
            return read(text, *rest, **more)
        counting = (mock.patch.object(ledger, '_SHAPES', {}, create=True),
                    mock.patch.object(ledger, '_withhold', count_search),
                    mock.patch.object(ledger.json, 'loads', count_read))
        with counting[0], counting[1], counting[2]:
            work()
        return sum(lengths), len(reads)

    def test_a_command_that_makes_many_calls(self):
        patterns = capture.load_patterns()
        for lead in ('', 'export X_PASSWORD=%s; ' % SECRET):
            command = lead + '\n'.join('claude --x%d -p "%s"' % (n, 'a word ' * 20) for n in range(200))
            with self.subTest(lead[:6]):
                characters, reads = self.searched(lambda: commands.reading(command, patterns))
                self.assertLess(characters, 3 * len(command))
                self.assertEqual(reads, 1)

    def test_a_command_that_names_many_paths(self):
        for lead in ('', '--password %s ' % SECRET):
            command = 'cat ' + lead + ' '.join('/elsewhere/%d' % n for n in range(500))
            with self.subTest(lead[:6]):
                uses = [{'name': 'Bash', 'input': {'command': command}}] * 5
                characters, reads = self.searched(lambda: transcripts.isolation(
                    {'cwd': '/work/run', 'path': 'x', 'tool_uses': uses}))
                self.assertLess(characters, 5 * 3 * len(command))
                self.assertEqual(reads, 1)


class ShapesUnread(World):
    """Where the credential shapes cannot be read, no record is written, and an error line says why."""

    def test_a_text_shortened_while_they_cannot_be_read_is_searched_by_the_writer(self):
        with mock.patch.object(ledger, 'REASONS_FILE', self.tmp / 'missing.json'):
            reason = ledger.reason_for('claude-code', 'password=%s next' % SECRET)
        line = self.a_return(outcome_reason=reason)
        self.assertEqual(line['outcome_reason']['text'], 'password=%s next' % MARK)

    def test_a_changed_file_of_shapes_is_read_again(self):
        path = self.tmp / 'reasons.json'
        with mock.patch.object(ledger, 'REASONS_FILE', path):
            for when, shape in ((1, 'one[0-9]+'), (2, 'two[0-9]+')):
                path.write_text(json.dumps({'patterns': {}, 'credential_shapes': [shape]}), encoding='utf-8')
                os.utime(str(path), (when, when))
                self.assertEqual(ledger.shorten('one1 two2', 400), 'one1 two2'.replace(shape[:3] + str(when), MARK))

    def test_no_record_is_written(self):
        with mock.patch.object(ledger, 'REASONS_FILE', self.tmp / 'missing.json'):
            ledger.ret(call_id='c-0001', ledger=str(self.ledger), session=SESSION, outcome='failed',
                       outcome_reason=ledger.reason_for('claude-code', 'x' * 500))
        self.assertEqual(self.lines(), [])
        self.assertEqual([line['stage'] for line in self.errors()], ['scrub'])


if __name__ == '__main__':
    unittest.main()
