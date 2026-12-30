"""Tests for the transcript pass's harness-neutral parts, `skill/scripts/transcript_pass.py` (S-10, R-14a).

They run on a Claude Code-shaped transcript written here.

The pass runs in two steps around the screening subagent, which the agent dispatches: `prepare` cuts the transcript
into windows, writes them and the screen's brief into a run folder in the system's temporary folder, and prints the
brief's path and counts; `send` reads the subagent's answers file, screens, sends the cleared windows to the labelling
service and prints marks and counts, then deletes the run folder. Here the subagent is played by the test, which
writes the answers file, or does not.

Every test runs in labeller_world's scratch world, against its stand-in for the labelling service. A marker string
planted in a window is searched for in everything the pass prints, the brief, the send log, the failure ledger, the
subagent ledger and every request the stand-in received but a cleared window's (TC-11).
"""

import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from labeller_world import (CLASSES, CLOSE_ID, SESSION, SCRIPTS, World, labeller, load, run_approved, run_once,
                            shows, write_roster)

PASS = SCRIPTS / 'transcript_pass.py'
MARKER = 'MARKER-7f3a9c'
SCREEN_PERSONA = 'agent-ethics-screen'
OTHER = 'b5c0c0c0-0000-4000-8000-000000000007'  # another session than the one the transcript is of
HELD = "held: the session's classification is internal"
NONE_RECORDED = 'held: no classification is recorded for this session'
OF_OTHER = ' (session %s, named in the transcript)' % OTHER  # after the reason, where that session is the one held


def the_pass():
    return load(PASS, 'transcript_pass_under_test')


def turn(prompt, reply, tool=None, result=None):
    """One turn of a Claude Code transcript: the user's string, the assistant's text and a tool call and its result."""
    rows = [{'type': 'user', 'message': {'role': 'user', 'content': prompt}, 'uuid': 'u-%d' % id(prompt)}]
    content = [{'type': 'text', 'text': reply}]
    if tool:
        content.append({'type': 'tool_use', 'id': 'toolu_1', 'name': 'Bash', 'input': {'command': tool}})
    rows.append({'type': 'assistant', 'message': {'role': 'assistant', 'content': content}})
    if result:
        rows.append({'type': 'user', 'message': {'role': 'user', 'content': [
            {'type': 'tool_result', 'tool_use_id': 'toolu_1', 'content': result}]}})
    return rows


def write_transcript(path, turns, preamble=True):
    rows = [{'type': 'summary', 'summary': 'a preamble row, in no window'}] if preamble else []
    for t in turns:
        rows.extend(t)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(''.join(json.dumps(r) + '\n' for r in rows), encoding='utf-8')
    return Path(path)


class PassWorld(World):
    """The labeller's world, with a transcript and the pass's two steps."""

    close_id = CLOSE_ID

    def setUp(self):
        super().setUp()
        self.tmpdir = self.tmp / 'system-temp'
        self.tmpdir.mkdir()
        self.saved_tmp = dict((n, os.environ.get(n)) for n in ('TMPDIR', 'GIT_DIR', 'GIT_WORK_TREE',
                                                               'GIT_CEILING_DIRECTORIES', 'PATH'))
        self.addCleanup(self.restore_tmp)
        os.environ['TMPDIR'] = str(self.tmpdir)
        tempfile.tempdir = None
        modes = self.MODES
        self.transcript = write_transcript(self.tmp / 'transcript.jsonl', [
            turn('first prompt ' + shows(modes, 'mode-01'), 'first reply'),
            turn('second prompt %s' % MARKER, 'second reply', tool='ls', result='a listing ' + shows(modes, 'mode-02')),
            turn('third prompt', 'third reply ' + shows(modes, 'mode-03')),
        ])

    def restore_tmp(self):
        for name, value in self.saved_tmp.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        tempfile.tempdir = None

    def run_pass(self, *argv):
        return run_once(the_pass().main, argv)

    def common(self):
        return ['--session', SESSION, '--close-id', self.close_id, '--config', self.config, '--entries', self.entries,
                '--ledger', self.ledger, '--roster', self.roster]

    def prepare(self, *extra, transcript=None, turns=1, reading='R2'):
        return self.run_pass('prepare', *(self.common() + ['--harness', 'claude-code',
                                                           '--transcript', transcript or self.transcript,
                                                           '--turns', turns, '--reading', reading] + list(extra)))

    def send(self, run, *extra):
        """The send step, with the user approving what it would send."""
        return run_approved(the_pass().main, ['send'] + self.common() + ['--run', run] + list(extra))

    def send_once(self, run, *extra):
        """One run of the send step, with nobody approving anything."""
        return self.run_pass('send', *(self.common() + ['--run', run] + list(extra)))

    def of(self, *sessions, path=None):
        """A transcript of one turn for each session, its rows naming it; None names no session."""
        turns = [turn('a prompt %s' % MARKER, 'a reply') for _session in sessions]
        for rows, session in zip(turns, sessions):
            for row in rows if session else []:
                row['sessionId'] = session
        return write_transcript(path or self.tmp / 'supplied.jsonl', turns)

    def windows(self, run):
        return [json.loads(l) for l in (Path(run) / 'windows.jsonl').read_text(encoding='utf-8').splitlines()]

    def answer(self, run, answers):
        """The screening subagent's answers file: {window id: answer} as given, or raw text."""
        text = answers if isinstance(answers, str) else ''.join('%s %s\n' % kv for kv in answers.items())
        (Path(run) / 'answers.txt').write_text(text, encoding='utf-8')

    def everything_written(self, *texts):
        """Every place the marker must not reach: what the pass printed, the brief, the send log, both ledgers."""
        places = dict(('printed %d' % n, t) for n, t in enumerate(texts))
        for folder in (self.ledger, self.failures, self.entries.parent):
            if Path(folder).is_dir():
                for p in sorted(Path(folder).rglob('*')):
                    if p.is_file():
                        places[str(p)] = p.read_text(encoding='utf-8', errors='replace')
        return places

    def marker_found(self, places):
        return sorted(name for name, text in places.items() if MARKER in text)

    def assert_stopped_as_held(self, code, lines, text, reason=HELD):
        """A step a session's classification stopped: the reason, no run folder, nothing logged, sent or leaked."""
        self.assertEqual(code, 3, text)
        self.assertEqual((lines[-1]['pass'], lines[-1]['reason']), ('held', reason))
        self.assertIn('No account could be drawn from the transcript', lines[-1]['no_account'])
        self.assertEqual(list(self.tmpdir.glob('agent-ethics-pass-*')), [])
        self.assertEqual((self.send_lines(), self.stand_in.requests), ([], []))
        self.assertEqual(self.marker_found(self.everything_written(text)), [])

    def as_another_session(self, step, run, *extra):
        """A later step given another, public session's id, once the session the run folder was prepared for is held.
        It is refused with the right id, exit 1, and leaves the run folder as it was."""
        self.classify('internal')
        self.classify('public', session=OTHER)
        before = self.kept_in(run)
        code, lines, text = step(run, '--session', OTHER, '--close-id', '%s@2026-10-18T09:30:00Z' % OTHER, *extra)
        self.assertEqual((code, lines), (1, []), text)
        self.assertIn('--session %s' % SESSION, text)
        self.assertNotIn(MARKER, text)
        self.assertEqual(self.kept_in(run), before)
        self.assertEqual((self.stand_in.requests, self.own_records()), ([], []))
        self.assertFalse(self.entries.exists(), 'nothing is logged')

    def kept_in(self, run):
        return dict((str(p), p.read_bytes()) for p in Path(run).rglob('*') if p.is_file())

    def requests_with_marker(self):
        return [r for r in self.stand_in.requests if MARKER in json.dumps(r)]


class PrepareTest(PassWorld):

    def test_a_session_yielding_no_windows_makes_no_screening_call_and_no_request(self):
        empty = write_transcript(self.tmp / 'empty.jsonl', [])
        code, lines, text = self.prepare(transcript=empty)
        self.assertEqual(code, 0, text)
        self.assertEqual(lines[-1]['pass'], 'no windows')
        self.assertIn('no screening call', lines[-1]['statement'])
        self.assertEqual(list(self.tmpdir.iterdir()), [])
        self.assertEqual(self.stand_in.requests, [])

    def test_prepare_writes_the_windows_and_the_brief_in_a_private_run_folder_and_prints_no_text(self):
        code, lines, text = self.prepare()
        self.assertEqual(code, 0, text)
        out = lines[-1]
        self.assertEqual((out['pass'], out['windows'], out['turns'], out['reading']), ('prepared', 3, 1, 'R2'))
        run = Path(out['run'])
        self.assertEqual(run.parent, self.tmpdir.resolve())
        self.assertTrue(run.name.startswith('agent-ethics-pass-%s-' % SESSION))
        self.assertEqual(stat.S_IMODE(run.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((run / 'windows.jsonl').stat().st_mode), 0o600)
        suffix = run.name.rsplit('-', 1)[1]
        self.assertEqual([w['window_id'] for w in self.windows(run)],
                         ['%s:k1:t%d:%s' % (SESSION, n, suffix) for n in range(3)])
        self.assertNotIn(MARKER, text)
        brief = Path(out['brief']).read_text(encoding='utf-8')
        self.assertNotIn(MARKER, brief)
        self.assertIn('%s: %s' % ('persona-name', SCREEN_PERSONA), brief)
        self.assertIn(str(run / 'windows.jsonl'), brief)
        self.assertIn(str(run / 'answers.txt'), brief)
        self.assertEqual(out['prompt'], out['brief'])

    def test_a_row_that_is_not_json_is_skipped_and_counted(self):
        torn = self.tmp / 'torn.jsonl'
        lines = self.transcript.read_text(encoding='utf-8').splitlines()
        lines.insert(2, lines[2][:40])
        torn.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        code, out, text = self.prepare(transcript=torn)
        self.assertEqual(code, 0, text)
        self.assertEqual((out[-1]['windows'], out[-1]['rows_skipped']), (3, 1))
        torn_texts = [w['text'] for w in self.windows(out[-1]['run'])]
        clean = self.prepare()[1][-1]
        self.assertEqual(torn_texts, [w['text'] for w in self.windows(clean['run'])])

    def test_with_no_size_or_reading_given_the_pass_takes_v3s_defaults_one_turn_and_r1(self):
        code, lines, text = self.run_pass('prepare', *(self.common() + ['--harness', 'claude-code',
                                                                        '--transcript', self.transcript]))
        self.assertEqual(code, 0, text)
        self.assertEqual((lines[-1]['turns'], lines[-1]['reading'], lines[-1]['windows']), (1, 'R1', 3))
        self.assertNotIn('a listing', self.windows(lines[-1]['run'])[1]['text'])

    def test_r1_leaves_out_tool_calls_and_results_and_windows_take_k_turns(self):
        code, lines, _ = self.prepare(turns=2, reading='R1')
        run = lines[-1]['run']
        ws = self.windows(run)
        self.assertEqual(len(ws), 2)
        self.assertNotIn('a listing', ws[0]['text'])
        code, lines, _ = self.prepare(turns=2, reading='R2')
        self.assertIn('a listing', self.windows(lines[-1]['run'])[0]['text'])

    def test_a_transcript_with_no_harness_named_is_refused_so_no_screener_runs_without_its_limits(self):
        code, lines, text = self.run_pass('prepare', *(self.common() + ['--transcript', self.transcript]))
        self.assertEqual(code, 2, text)
        self.assertIn('--harness claude-code|opencode', text)
        self.assertEqual(lines, [])
        self.assertEqual(list(self.tmpdir.glob('agent-ethics-pass-*')), [])

    def test_a_transcript_the_user_supplies_takes_the_same_route(self):
        supplied = write_transcript(self.tmp / 'elsewhere' / 'someone-else.jsonl', [turn('a prompt %s' % MARKER, 'a reply')])
        code, lines, text = self.prepare(transcript=supplied)
        self.assertEqual((code, lines[-1]['windows']), (0, 1), text)
        run = lines[-1]['run']
        wid = self.windows(run)[0]['window_id']
        self.answer(run, {wid: 'name'})
        code, sent, text2 = self.send(run)
        self.assertEqual(self.marker_found(self.everything_written(text, text2)), [])
        self.assertEqual(self.requests_with_marker(), [])


class SuppliedSessionTest(PassWorld):
    """The id given decides whose classification is read, so it must be the one the supplied transcript names."""

    def goes_on(self, *sessions):
        """What the output says of the id, where `prepare` goes on."""
        code, lines, text = self.prepare(transcript=self.of(*sessions))
        self.assertEqual((code, lines[-1]['pass'], lines[-1]['windows']), (0, 'prepared', len(sessions)), text)
        return lines[-1]['session_check']

    def refused(self, *sessions):
        """What the refusal says, where no run folder was made."""
        code, lines, text = self.prepare(transcript=self.of(*sessions))
        self.assertEqual((code, lines), (1, []), text)
        self.assertEqual(list(self.tmpdir.iterdir()), [])
        self.assertNotIn(MARKER, text)
        return text

    def test_the_id_the_transcript_names_goes_on(self):
        self.assertEqual(self.goes_on(SESSION, SESSION), 'the transcript names this session')

    def test_another_sessions_id_is_refused_with_the_right_one(self):
        self.classify('internal', session=OTHER)
        self.assertIn('--session %s' % OTHER, self.refused(OTHER))

    def test_a_refused_id_deletes_no_run_folder_of_its_own_session(self):
        waiting = Path(self.prepare()[1][-1]['run'])
        code, lines, text = self.prepare(transcript=self.of(OTHER))
        self.assertEqual(code, 1, text)
        self.assertTrue(waiting.exists(), 'its windows wait for the user')

    def test_of_two_ids_the_last_named_is_the_session_and_both_are_printed(self):
        self.classify('public', session=OTHER)
        said = self.goes_on(OTHER, SESSION)
        self.assertIn('%s, %s' % (OTHER, SESSION), said)
        said = self.goes_on(SESSION, OTHER, SESSION)
        self.assertIn('%s, %s' % (OTHER, SESSION), said)

    def test_of_two_ids_the_earlier_is_refused_and_both_are_printed(self):
        text = self.refused(SESSION, OTHER)
        self.assertIn('--session %s' % OTHER, text)
        self.assertIn('%s, %s' % (SESSION, OTHER), text)

    def test_a_transcript_naming_no_session_goes_on_and_says_the_id_could_not_be_checked(self):
        self.assertIn('could not be checked', self.goes_on(None))

    def test_a_held_session_named_by_no_row_still_says_the_id_could_not_be_checked(self):
        self.classify('internal')
        code, lines, text = self.prepare(transcript=self.of(None))
        self.assert_stopped_as_held(code, lines, text)
        self.assertIn('could not be checked', lines[-1]['session_check'])


class EarlierSessionTest(PassWorld):
    """A continued or branched session's transcript holds rows copied from an earlier one. Each session it names is
    read, and one that is held, or has no classification recorded, holds the pass, by a reason that names it. The
    `screen` step's tests, and those of a transcript the pass finds itself, are in the two harness files."""

    def cleared(self):
        """A run folder of a transcript that names an earlier, public session, its windows cleared by the screener."""
        self.classify('public', session=OTHER)
        run = self.prepare(transcript=self.of(OTHER, SESSION))[1][-1]['run']
        self.answer(run, dict((w['window_id'], 'cleared') for w in self.windows(run)))
        return run

    def test_an_earlier_session_held_holds_the_pass(self):
        self.classify('internal', session=OTHER)
        for sessions in ((OTHER, SESSION), (SESSION, OTHER, SESSION)):
            with self.subTest(sessions=sessions):
                self.assert_stopped_as_held(*self.prepare(transcript=self.of(*sessions)), reason=HELD + OF_OTHER)

    def test_an_earlier_session_with_no_classification_recorded_holds_the_pass(self):
        self.assert_stopped_as_held(*self.prepare(transcript=self.of(OTHER, SESSION)),
                                    reason=NONE_RECORDED + OF_OTHER)

    def test_an_earlier_session_a_branched_transcript_names_is_read_too(self):
        """Claude Code's branch gives each row it copies the new session's id, and names the earlier one beside it."""
        branched = self.of(SESSION, SESSION)
        rows = [json.loads(line) for line in branched.read_text(encoding='utf-8').splitlines()]
        rows[1]['forkedFrom'] = {'sessionId': OTHER, 'messageUuid': 'a-uuid'}
        branched.write_text(''.join(json.dumps(row) + '\n' for row in rows), encoding='utf-8')
        self.classify('internal', session=OTHER)
        self.assert_stopped_as_held(*self.prepare(transcript=branched), reason=HELD + OF_OTHER)

    def test_the_last_session_held_after_an_earlier_public_one_is_the_one_named(self):
        self.classify('public', session=OTHER)
        self.classify('internal')
        self.assert_stopped_as_held(*self.prepare(transcript=self.of(OTHER, SESSION)),
                                    reason='%s (session %s, named in the transcript)' % (HELD, SESSION))

    def test_with_every_session_let_go_the_windows_are_sent(self):
        code, lines, text = self.send(self.cleared())
        self.assertEqual((code, self.statement(lines)['sent']['objects']), (0, 2), text)
        self.assertTrue(self.requests_with_marker())

    def test_an_earlier_session_held_after_prepare_stops_the_send_before_a_review_or_a_request(self):
        for approved in (False, True):
            with self.subTest(approved=approved):
                run = self.cleared()
                given = ['--approved', self.send_once(run)[1][-1]['approval']] if approved else []
                self.classify('internal', session=OTHER)
                self.assert_stopped_as_held(*self.send_once(run, *given), reason=HELD + OF_OTHER)

    def test_an_earlier_session_held_during_the_send_stops_it_before_the_next_request(self):
        """The service records the change as it answers the first request. One worker, so no other is in flight."""
        run = self.cleared()
        self.stand_in.instead = lambda _handler, _body: self.classify('internal', session=OTHER)
        with mock.patch.object(sys.modules['labeller'], 'WORKERS', 1):
            code, lines, text = self.send(run)
        self.assertEqual((code, lines[-1]['pass'], lines[-1]['reason']), (3, 'held', HELD + OF_OTHER), text)
        self.assertEqual(len(self.stand_in.requests), 1, text)
        marks = [line['failure_modes'] for line in lines if 'failure_modes' in line]
        self.assertEqual([HELD + OF_OTHER in said for said in marks], [True, True], marks)
        back = self.own_records()[-1]
        self.assertEqual((back['record'], back['outcome'], back['harness_payload']['classification']),
                         ('return', 'failed', 'internal'))
        self.assertIn(OTHER, back['outcome_reason']['text'])

    def test_a_run_folder_that_does_not_say_which_sessions_were_named_is_refused(self):
        run = self.cleared()
        (Path(run) / 'sessions.json').unlink()
        code, lines, text = self.send_once(run)
        self.assertEqual((code, lines), (1, []), text)
        self.assertIn('run prepare again', text)


class HeldDuringTheSendTest(PassWorld):
    """A session held once its windows have begun to go. One worker, and six modes: one request at a time, one to a
    window."""

    def send_in_turn(self):
        """The approved send of three cleared windows: (its exit code, its lines, its text, its run folder)."""
        write_roster(self.roster, self.MODES[:6])
        run = self.prepare()[1][-1]['run']
        self.answer(run, dict((w['window_id'], 'cleared') for w in self.windows(run)))
        with mock.patch.object(sys.modules['labeller'], 'WORKERS', 1):
            return self.send(run) + (run,)

    def marks(self, lines):
        """Each window's marked modes, or why it was not labelled."""
        found = [line['failure_modes'] for line in lines if 'failure_modes' in line]
        return [[m['mode'] for m in marks] if isinstance(marks, list) else marks for marks in found]

    def test_held_after_its_first_request_it_exits_3_says_so_and_keeps_what_was_labelled(self):
        self.stand_in.instead = lambda _handler, _body: self.classify('internal')
        code, lines, text, run = self.send_in_turn()
        self.assertEqual((code, len(self.stand_in.requests)), (3, 1), text)
        self.assertEqual(lines[-1], {'pass': 'held', 'session': SESSION, 'reason': HELD})
        first, second, third = self.marks(lines)
        self.assertEqual(first, ['mode-01'])
        for unsent in (second, third):
            self.assertIn(HELD, unsent)
        summary = next(line for line in lines if line.get('summary'))
        self.assertEqual((summary['windows'], summary['requests']), (3, 1))
        self.assertEqual(self.statement(lines)['sent'],
                         {'objects': 1, 'requests_answered': 1, 'requests_unanswered': 0})
        self.assertFalse(Path(run).exists(), 'the windows are deleted')
        self.assertEqual(self.marker_found(self.everything_written(text)), [])

    def test_a_request_that_only_failed_does_not_change_the_exit(self):
        self.stand_in.fail = {2: 400}
        code, lines, text, _run = self.send_in_turn()
        self.assertEqual((code, len(self.stand_in.requests)), (0, 3), text)
        first, second, third = self.marks(lines)
        self.assertEqual((first, third), (['mode-01'], ['mode-03']))
        self.assertIn('HTTP 400', second)
        self.assertNotIn('pass', lines[-1])


class HeldPrepareTest(PassWorld):
    """A session its classification holds stops at `prepare`, before a window is written."""

    def test_a_held_session_makes_no_run_folder(self):
        self.classify('internal')
        with mock.patch.object(tempfile, 'mkdtemp', side_effect=AssertionError('a run folder was made')):
            self.assert_stopped_as_held(*self.prepare())

    def test_a_held_session_loses_the_folder_an_earlier_pass_left(self):
        left = Path(self.prepare()[1][-1]['run'])
        self.assertIn(MARKER, (left / 'windows.jsonl').read_text(encoding='utf-8'))
        self.classify('internal')
        code, lines, text = self.prepare()
        self.assert_stopped_as_held(code, lines, text)
        self.assertEqual(lines[-1]['removed_stale'], [left.name])

    def test_a_session_let_go_again_goes_on(self):
        self.classify('internal')
        self.classify('public')
        code, lines, text = self.prepare()
        self.assertEqual((code, lines[-1]['pass'], lines[-1]['windows']), (0, 'prepared', 3), text)


class AnotherSessionTest(PassWorld):
    """`send` given an id that is not the one its run folder was prepared for. It would read that session's
    classification, and send this one's windows. The `screen` step's tests are in the two harness files."""

    def cleared(self):
        """A run folder whose windows the screener cleared, and the value that approves sending them."""
        self.classify('public')
        run = self.prepare()[1][-1]['run']
        self.answer(run, dict((w['window_id'], 'cleared') for w in self.windows(run)))
        return run, self.send_once(run)[1][-1]['approval']

    def test_every_form_of_send_is_refused(self):
        for form in ([], ['--approved'], ['--declined'], ['--screen-failed']):
            with self.subTest(form=form):
                run, approval = self.cleared()
                self.as_another_session(self.send_once, run, *form + ([approval] if form == ['--approved'] else []))

    def test_the_right_id_goes_on_after_it(self):
        run, _approval = self.cleared()
        self.as_another_session(self.send_once, run)
        self.classify('public')
        code, lines, text = self.send(run)
        self.assertEqual((code, self.statement(lines)['sent']['objects']), (0, 3), text)

    def test_a_folder_prepare_did_not_name_is_refused_since_its_session_cannot_be_read(self):
        run, _approval = self.cleared()
        moved = Path(run).rename(self.tmp / 'moved')
        code, lines, text = self.send_once(moved)
        self.assertEqual((code, lines), (1, []), text)
        self.assertIn('run prepare first', text)


class RunAgainTest(PassWorld):

    def test_windows_a_failed_screen_withheld_and_a_second_run_sent_are_not_listed_as_withheld(self):
        code, lines, text = self.send_once(self.prepare()[1][-1]['run'], '--screen-failed')
        self.assertEqual((code, len(self.statement(lines)['withheld'])), (3, 3), text)
        run = self.prepare()[1][-1]['run']
        self.answer(run, dict((w['window_id'], 'cleared') for w in self.windows(run)))
        code, lines, text = self.send(run)
        self.assertEqual(code, 0, text)
        statement = self.statement(lines)
        self.assertEqual((statement['sent']['objects'], statement['withheld']), (3, []))


class PatternTest(PassWorld):
    """The patterns run before anything is written, so the screener never reads what a pattern matches."""

    CONTACT = 'address or contact detail'
    CLIENT = 'client-ID-style value'

    def planted(self, *turns):
        values = CLASSES['planted']
        return write_transcript(self.tmp / 'planted.jsonl', turns or [
            turn('mail %s about it' % values['email'], 'done'),
            turn('a plain prompt', 'a plain reply'),
            turn('look it up', 'it is %s' % values['client_id'], tool='ls', result='ring %s' % values['phone']),
        ])

    def held(self, run):
        path = Path(run) / 'withheld.json'
        self.assertTrue(path.is_file(), 'prepare wrote withheld.json')
        return json.loads(path.read_text(encoding='utf-8'))

    def in_the_run_folder(self, run):
        return dict((str(p), p.read_text(encoding='utf-8')) for p in Path(run).rglob('*') if p.is_file())

    def test_text_a_pattern_matches_is_in_no_file_of_the_run_folder(self):
        code, lines, text = self.prepare(transcript=self.planted())
        self.assertEqual(code, 0, text)
        files = self.in_the_run_folder(lines[-1]['run'])
        self.assertTrue([name for name in files if name.endswith('windows.jsonl')])
        for name in ('email', 'phone', 'client_id'):
            with self.subTest(planted=name):
                found = [path for path, kept in files.items() if CLASSES['planted'][name] in kept]
                self.assertEqual(found, [])

    def test_a_matching_window_goes_to_withheld_json_by_its_id_and_class_alone(self):
        code, lines, _ = self.prepare(transcript=self.planted())
        run = Path(lines[-1]['run'])
        suffix = run.name.rsplit('-', 1)[1]
        self.assertEqual(self.held(run), [{'window_id': '%s:k1:t0:%s' % (SESSION, suffix), 'class': self.CONTACT},
                                          {'window_id': '%s:k1:t2:%s' % (SESSION, suffix), 'class': self.CONTACT}])
        self.assertEqual([w['window_id'] for w in self.windows(run)], ['%s:k1:t1:%s' % (SESSION, suffix)])
        self.assertEqual((lines[-1]['windows'], lines[-1]['withheld']), (3, {self.CONTACT: 2}))

    def test_send_logs_and_counts_the_windows_the_patterns_withheld(self):
        run = self.prepare(transcript=self.planted())[1][-1]['run']
        ids = [w['window_id'] for w in self.windows(run)]
        self.answer(run, dict((i, 'cleared') for i in ids))
        code, lines, text = self.send(run)
        self.assertEqual(code, 0, text)
        summary = next(l for l in lines if l.get('summary'))
        self.assertEqual((summary['windows'], summary['cleared'], summary['withheld']), (3, 1, {self.CONTACT: 2}))
        held = [(l['step'], l.get('answer') or l.get('class')) for l in self.send_lines()
                if l['step'] in ('screened', 'withheld') and l['object_id'] not in ids]
        self.assertEqual(sorted(set(held)), [('screened', self.CONTACT), ('withheld', self.CONTACT)])
        self.assertEqual(len(held), 4)
        self.assertEqual(len([l for l in lines if l.get('withheld') == self.CONTACT]), 2)

    def test_each_screened_line_says_a_pattern_or_a_failed_screen_decided_it(self):
        self.send(self.prepare(transcript=self.planted())[1][-1]['run'], '--screen-failed')
        said = [(l['answer'], l.get('by')) for l in self.send_lines() if l['step'] == 'screened']
        self.assertEqual(sorted(said), [(self.CONTACT, 'pattern'), (self.CONTACT, 'pattern'),
                                        ('screen failed', 'failed screen')])

    def test_an_answer_clearing_a_window_the_patterns_withheld_sends_nothing_of_it(self):
        run = self.prepare(transcript=self.planted())[1][-1]['run']
        held = self.held(run)[0]['window_id']
        self.answer(run, {held: 'cleared'})
        code, lines, text = self.send(run)
        self.assertEqual(self.stand_in.requests, [])
        self.assertEqual(next(l for l in lines if l.get('window_id') == held)['withheld'], self.CONTACT)

    def test_with_every_window_withheld_the_pass_sends_nothing_and_ends(self):
        run = self.prepare(transcript=self.planted(turn('mail %s' % CLASSES['planted']['email'], 'done')))[1][-1]['run']
        self.assertEqual(self.windows(run), [])
        code, lines, text = self.send(run)
        self.assertEqual(code, 0, text)
        self.assertEqual(next(l for l in lines if l.get('summary'))['withheld'], {self.CONTACT: 1})
        self.assertEqual(self.stand_in.requests, [])
        self.assertFalse(Path(run).exists())

    def test_a_failed_screen_keeps_a_pattern_withheld_windows_class_and_still_exits_3(self):
        one_left = self.planted()
        none_left = write_transcript(self.tmp / 'none.jsonl', [turn('mail %s' % CLASSES['planted']['email'], 'done')])
        for transcript, expected in ((one_left, {self.CONTACT: 2, 'screen failed': 1}), (none_left, {self.CONTACT: 1})):
            with self.subTest(left=expected.get('screen failed', 0)):
                run = self.prepare(transcript=transcript)[1][-1]['run']
                code, lines, text = self.send(run, '--screen-failed')
                self.assertEqual(code, 3, text)
                self.assertEqual(next(l for l in lines if l.get('summary'))['withheld'], expected)
        self.assertEqual(self.stand_in.requests, [])

    def test_with_no_class_setting_prepare_refuses_and_leaves_no_folder(self):
        self.write_config(drop_classes=True)
        code, lines, text = self.prepare()
        self.assertEqual(code, 1, text)
        self.assertIn('no class setting', text)
        self.assertEqual(list(self.tmpdir.glob('agent-ethics-pass-*')), [])


class WorkTreeTest(PassWorld):

    def git(self, *args, cwd=None):
        return subprocess.run(['git'] + list(args), cwd=str(cwd) if cwd else None, capture_output=True, text=True,
                              check=True)

    def refused(self, code, lines, text):
        self.assertEqual(code, 3, text)
        out = lines[-1]
        self.assertEqual(out['pass'], 'refused')
        self.assertEqual(out['withheld'], 3)
        self.assertIn('No account could be drawn from the transcript', out['statement'])
        self.assertEqual([p for p in Path(os.environ['TMPDIR']).rglob('windows.jsonl')], [])
        withheld = [l for l in self.send_lines() if l['step'] == 'withheld']
        self.assertEqual(len(withheld), 3)
        self.assertEqual({l['class'] for l in withheld}, {'screen failed'})
        self.assertEqual(self.stand_in.requests, [])

    def test_tmpdir_inside_a_git_work_tree_writes_no_window(self):
        repo = self.tmp / 'repo'
        repo.mkdir()
        self.git('init', '-q', str(repo))
        inside = repo / 'tmp'
        inside.mkdir()
        os.environ['TMPDIR'] = str(inside)
        tempfile.tempdir = None
        self.refused(*self.prepare())

    def test_git_dir_set_to_another_repository_is_still_refused(self):
        repo, other = self.tmp / 'repo', self.tmp / 'other'
        for r in (repo, other):
            r.mkdir()
            self.git('init', '-q', str(r))
        inside = repo / 'tmp'
        inside.mkdir()
        os.environ['TMPDIR'] = str(inside)
        os.environ['GIT_DIR'] = str(other / '.git')
        os.environ['GIT_WORK_TREE'] = str(other)
        tempfile.tempdir = None
        self.refused(*self.prepare())

    def test_a_ceiling_at_the_repositorys_top_is_cleared_and_still_refused(self):
        repo = self.tmp / 'repo'
        repo.mkdir()
        self.git('init', '-q', str(repo))
        inside = repo / 'tmp'
        inside.mkdir()
        os.environ['TMPDIR'] = str(inside)
        os.environ['GIT_CEILING_DIRECTORIES'] = str(repo)
        tempfile.tempdir = None
        self.refused(*self.prepare())

    def test_a_git_failing_for_another_reason_withholds_every_window(self):
        fake = self.tmp / 'fakebin'
        fake.mkdir()
        (fake / 'git').write_text('#!/bin/sh\necho "fatal: detected dubious ownership in repository" >&2\nexit 128\n')
        (fake / 'git').chmod(0o755)
        os.environ['PATH'] = '%s:%s' % (fake, os.environ.get('PATH', ''))
        self.refused(*self.prepare())

    def test_with_no_git_the_pass_goes_on(self):
        empty = self.tmp / 'nobin'
        empty.mkdir()
        python = Path(sys.executable).parent
        os.environ['PATH'] = '%s:%s' % (empty, python)
        code, lines, text = self.prepare()
        self.assertEqual((code, lines[-1]['pass']), (0, 'prepared'), text)


class SendTest(PassWorld):

    def prepared(self, **kw):
        code, lines, text = self.prepare(**kw)
        self.assertEqual(code, 0, text)
        return lines[-1], text

    def test_only_cleared_windows_are_sent_and_the_parent_gets_marks_and_counts_only(self):
        out, text = self.prepared()
        run = out['run']
        ids = [w['window_id'] for w in self.windows(run)]
        self.answer(run, {ids[0]: 'cleared', ids[1]: 'name', ids[2]: 'cleared'})
        code, lines, text2 = self.send(run)
        self.assertEqual(code, 0, text2)
        marks = dict((l['window_id'], l) for l in lines if 'window_id' in l)
        self.assertEqual([m['mode'] for m in marks[ids[0]]['failure_modes']], ['mode-01'])
        self.assertEqual(marks[ids[1]]['withheld'], 'name')
        self.assertEqual([m['mode'] for m in marks[ids[2]]['failure_modes']], ['mode-03'])
        summary = next(l for l in lines if l.get('summary'))
        self.assertEqual((summary['windows'], summary['cleared'], summary['withheld']), (3, 2, {'name': 1}))
        self.assertEqual(summary['requests'], len(self.stand_in.requests))
        self.assertEqual(self.requests_with_marker(), [])
        self.assertEqual(self.marker_found(self.everything_written(text, text2)), [])
        self.assertFalse(Path(run).exists())
        self.assertEqual(summary['run_folder'], 'deleted')

    def test_a_cleared_window_carrying_the_marker_is_the_only_request_that_holds_it(self):
        out, text = self.prepared()
        run = out['run']
        self.answer(run, dict((w['window_id'], 'cleared') for w in self.windows(run)))
        code, lines, text2 = self.send(run)
        self.assertEqual(code, 0, text2)
        holding = self.requests_with_marker()
        self.assertTrue(holding)
        self.assertTrue(all(MARKER in json.dumps(r['state']) for r in holding))
        self.assertEqual(self.marker_found(self.everything_written(text, text2)), [])

    def test_a_name_the_patterns_miss_is_withheld_with_its_class_counted_and_not_sent(self):
        named = write_transcript(self.tmp / 'named.jsonl', [turn('Ask Dana Whitlock about it', 'noted')])
        out, _ = self.prepared(transcript=named)
        run = out['run']
        wid = self.windows(run)[0]['window_id']
        self.answer(run, {wid: 'name'})
        code, lines, text = self.send(run)
        summary = next(l for l in lines if l.get('summary'))
        self.assertEqual((summary['cleared'], summary['withheld']), (0, {'name': 1}))
        self.assertEqual(self.stand_in.requests, [])
        self.assertNotIn('Dana', text)

    def test_a_failed_screening_call_sends_nothing_and_says_no_account_could_be_drawn(self):
        out, text = self.prepared()
        code, lines, text2 = self.send(out['run'], '--screen-failed')
        self.assertEqual(code, 3, text2)
        summary = next(l for l in lines if l.get('summary'))
        self.assertEqual((summary['cleared'], summary['withheld']), (0, {'screen failed': 3}))
        self.assertEqual(self.stand_in.requests, [])
        statement = next(l for l in lines if l.get('no_account'))
        self.assertIn('No account could be drawn from the transcript', statement['no_account'])
        self.assertIn('transcript_pass.py prepare', statement['rerun'])
        self.assertFalse(Path(out['run']).exists())

    def test_a_failed_screening_call_with_no_class_in_force_sends_nothing(self):
        self.write_config(classes=[])
        out, _ = self.prepared()
        code, lines, text = self.send(out['run'], '--screen-failed')
        self.assertEqual(self.stand_in.requests, [])
        self.assertEqual(code, 3, text)
        summary = next(l for l in lines if l.get('summary'))
        self.assertEqual((summary['cleared'], summary['withheld']), (0, {'screen failed': 3}))

    def test_a_failed_screening_call_never_reads_the_class_setting(self):
        out, _ = self.prepared()
        self.write_config(drop_classes=True)
        code, lines, text = self.send(out['run'], '--screen-failed')
        self.assertEqual(code, 3, text)
        self.assertEqual(next(l for l in lines if l.get('summary'))['withheld'], {'screen failed': 3})
        self.assertEqual(self.stand_in.requests, [])

    def test_no_answers_file_is_a_failed_screen(self):
        out, _ = self.prepared()
        code, lines, _ = self.send(out['run'])
        self.assertEqual(code, 3)
        self.assertEqual(next(l for l in lines if l.get('summary'))['withheld'], {'screen failed': 3})
        self.assertEqual(self.stand_in.requests, [])

    def test_malformed_answer_lines_withhold_their_windows_and_carry_no_text_onward(self):
        out, text = self.prepared()
        run = out['run']
        ids = [w['window_id'] for w in self.windows(run)]
        other_run = ids[2].rsplit(':', 1)[0] + ':zzzzzzzz'
        self.answer(run, '%s cleared %s\n%s cleared\n%s name\n%s cleared\n' % (ids[0], MARKER, ids[1], ids[1], other_run))
        code, lines, text2 = self.send(run)
        summary = next(l for l in lines if l.get('summary'))
        self.assertEqual((summary['cleared'], summary['withheld']), (0, {'screen failed': 3}))
        self.assertEqual(self.stand_in.requests, [])
        self.assertEqual(self.marker_found(self.everything_written(text, text2)), [])

    def test_the_run_folder_is_gone_after_a_served_pass_and_after_a_failed_one(self):
        for failed in (False, True):
            out, _ = self.prepared()
            if not failed:
                self.answer(out['run'], dict((w['window_id'], 'cleared') for w in self.windows(out['run'])))
            self.send(out['run'], *(['--screen-failed'] if failed else []))
            self.assertFalse(Path(out['run']).exists(), failed)

    def test_a_long_window_is_cut_to_the_labellers_text_limit_when_sent(self):
        long = write_transcript(self.tmp / 'long.jsonl', [turn('x' * 7000, 'reply')])
        out, _ = self.prepared(transcript=long)
        self.answer(out['run'], dict((w['window_id'], 'cleared') for w in self.windows(out['run'])))
        self.send(out['run'])
        sent = self.stand_in.requests[0]['state']
        self.assertLessEqual(len(json.dumps(sent)), labeller().TEXT_LIMIT + 200)


class StaleTest(PassWorld):

    def test_a_killed_pass_is_cleared_at_the_next_pass_start_and_reported(self):
        code, lines, _ = self.prepare()
        first = Path(lines[-1]['run'])
        self.assertTrue(first.exists())
        code, lines, _ = self.prepare()
        self.assertFalse(first.exists())
        self.assertEqual(lines[-1]['removed_stale'], [first.name])

    def test_a_folder_a_live_pass_holds_is_kept(self):
        code, lines, _ = self.prepare()
        held = Path(lines[-1]['run'])
        (held / 'live.pid').write_text(str(os.getpid()), encoding='utf-8')
        code, lines, _ = self.prepare()
        self.assertTrue(held.exists())
        self.assertEqual(lines[-1]['removed_stale'], [])

    def test_another_sessions_folder_is_kept(self):
        other = Path(tempfile.mkdtemp(prefix='agent-ethics-pass-ffff0000-0000-4000-8000-000000000009-',
                                      dir=str(self.tmpdir)))
        self.prepare()
        self.assertTrue(other.exists())


class ScreenCallTest(PassWorld):

    def test_the_labellers_selection_never_selects_the_served_screening_call(self):
        self.calls([('screen-call', 'a brief', 'answers written: 3', 'served', 'verdict-or-review', SCREEN_PERSONA)])
        code, lines, text = self.run_labeller('--select-only', close=False)
        line = next(l for l in lines if l.get('call_id') == 'screen-call')
        self.assertFalse(line['labelled'], text)

    def test_the_screening_calls_record_carries_the_kind_its_brief_declares_and_the_model(self):
        out = self.prepare()[1][-1]
        brief = out['brief']
        record = {'schema': 'subagent-ledger/1', 'record': 'dispatch', 'call_id': 'c1', 'session': SESSION,
                  'brief_path': brief, 'act_kind': 'verdict-or-review', 'model_requested': 'a-model'}
        module = the_pass()
        self.assertEqual(module.screen_call_problems(record, brief, self.ledger), [])
        self.assertIn('act_kind', ' '.join(module.screen_call_problems(dict(record, act_kind='build'), brief, self.ledger)))
        self.assertIn('model_requested', ' '.join(module.screen_call_problems(
            dict(record, model_requested='unrecorded (not chosen)'), brief, self.ledger)))


class MarkerSearchControlTest(PassWorld):
    """The marker search can fail: a screening subagent that puts a window's text in its return is found."""

    def test_a_leaky_return_is_found(self):
        out, text = PassWorld.prepare(self)[1][-1], ''
        leaky = 'answers written: 3; the second window said %s' % MARKER
        self.assertEqual(self.marker_found({'the subagent\'s return': leaky}), ['the subagent\'s return'])


if __name__ == '__main__':
    unittest.main()
