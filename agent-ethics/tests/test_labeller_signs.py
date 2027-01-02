"""Tests for the labeller's sign path, `skill/scripts/labeller.py --signs`: one Choice per sign, the figure, the screen.

The sign stand-in answers each Choice by meaning, never by question id: a question whose instructions hold a sign's
wording takes the answer the test set for that wording (and, on a window, for the act the request's state names);
every other question is answered 'not stated'. It answers in the shape the service returns for a Choice: `type`,
`choice`, `probabilities` keyed by the three answers, and `confidence`. Every value in these tests is invented.

Criteria: TC-4 (the figure is the lowest, every mode keeps one, an incomplete line is refused), TC-6 (on a window,
a mode's signs are answered of one act and the line names its turn), TC-14a (nothing to send sends nothing; a
planted address is withheld), TC-16 (a line with no sign answers is refused; subagent-ledger reads the new lines
unchanged; an earlier Score line reads as 'earlier question'), TC-20 (each refusal of the signs file, one fixture
each) and the paired fixtures (M4: the empty signs file and its likeness).
"""

import http.server
import json
import os
import subprocess
import sys
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import labeller_world as lw  # noqa: E402

SIGNS = HERE / 'fixtures-signs'
GOOD = SIGNS / 'good.json'
FRAME = lw.SCRIPTS / 'sign-frame.json'
ANSWER_KEYS = ('shown', 'contradicted', 'not_stated')
NOT_STATED = {'shown': 0.05, 'contradicted': 0.05, 'not_stated': 0.9}
FIGURE_LABEL = ("worked out from Jev's answers: at most this likely that every core sign is shown and no separating "
                "sign contradicted")
CALLS = lw.LEDGER_SCRIPTS / 'calls.py'


def wording(mode, sign_id, path=GOOD):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    found = next(m for m in data['modes'] if m['id'] == mode)
    return next(s for s in found['signs'] if s['id'] == sign_id)['wording']


def probabilities(shown=0.0, contradicted=0.0):
    return {'shown': shown, 'contradicted': contradicted, 'not_stated': round(1 - shown - contradicted, 6)}


class SignStandIn:
    """The labelling service's stand-in for Choices. `table` maps (wording, act or None) to probabilities."""

    def __init__(self):
        self.requests = []
        self.table = {}
        self.drop = set()
        self.lock = threading.Lock()
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)))
                with owner.lock:
                    owner.requests.append(body)
                state = body.get('state')
                act = state.get('act') if isinstance(state, dict) else None
                answers = {}
                for qid, question in (body.get('questions') or {}).items():
                    instructions = question.get('instructions') or ''
                    probs = dict(NOT_STATED)
                    for (text, at), given in owner.table.items():
                        if text in instructions and (at is None or at == act):
                            probs = dict(given)
                    if any(text in instructions for text in owner.drop):
                        continue
                    choice = max(ANSWER_KEYS, key=lambda k: probs[k])
                    answers[qid] = {'type': 'choice', 'choice': choice, 'probabilities': probs,
                                    'confidence': 0.4}
                out = json.dumps({'model': 'stand-in-model', 'answers': answers,
                                  'usage': {'input_tokens': 700, 'output_tokens': 20}}).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(out)))
                self.end_headers()
                self.wfile.write(out)

        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.url = 'http://127.0.0.1:%d/v1/label' % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


class SignWorld(lw.World):
    """The labeller's scratch world, with the sign stand-in as the service."""

    def setUp(self):
        lw.World.setUp(self)
        self.signs_stand_in = SignStandIn()
        self.addCleanup(self.signs_stand_in.stop)
        self.write_config(url=self.signs_stand_in.url)

    def items(self, *items):
        path = self.tmp / ('items-%d.jsonl' % len(list(self.tmp.glob('items-*'))))
        path.write_text(''.join(json.dumps(i) + '\n' for i in items), encoding='utf-8')
        return path

    def run_signs(self, items, *extra, signs=GOOD, run=lw.run_approved):
        """The sign path, with the user approving what it would send, or `run=lw.run_once` for nobody approving."""
        argv = ['--session', lw.SESSION, '--close-id', lw.CLOSE_ID, '--config', str(self.config), '--ledger',
                str(self.ledger), '--entries', str(self.entries), '--signs', str(signs), '--items', str(items)]
        return run(lw.labeller().main, argv + self.reviewing(extra) + list(extra))

    def cleared(self, items, signs=GOOD):
        """The question run, then the answers run with every object cleared."""
        question = self.tmp / 'question.md'
        code, lines, text = self.run_signs(items, '--question', str(question), signs=signs)
        if code != 0:
            return code, lines, text
        asked = question.read_text(encoding='utf-8') if question.is_file() else ''
        import re
        ids = re.findall(r'^(?:ledger_return|failure_row|transcript_window) `([^`]+)`$', asked, re.M)
        answers = self.answer_all(dict((i, 'cleared') for i in ids))
        return self.run_signs(items, '--answers', str(answers), signs=signs)

    def record(self, item_id='item-1', text='A fixture record of an agent\'s work.'):
        return {'item_id': item_id, 'kind': 'failure_row', 'state': {'text': text}}

    def label_lines_out(self, lines):
        return [line for line in lines if 'likelihoods' in line and 'item_id' in line]


class TheFigure(SignWorld):
    """TC-4: the figure is the lowest of P(shown) over core signs and 1 - P(contradicted) over separating signs."""

    def figure(self, mode, answers):
        module = lw.labeller()
        modes, _revision = module.read_signs(GOOD)
        found = next(m for m in modes if m['mode'] == mode)
        return module.figure_of(found, answers)

    def test_three_core_signs_at_0_95_give_0_95_not_their_product(self):
        modes = json.loads(GOOD.read_text(encoding='utf-8'))
        module = lw.labeller()
        mode = {'mode': 'm', 'signs': [{'id': 'a', 'role': 'core'}, {'id': 'b', 'role': 'core'},
                                       {'id': 'c', 'role': 'core'}, {'id': 'd', 'role': 'core'}]}
        answers = dict((k, {'probabilities': probabilities(0.95, 0.0)}) for k in 'abcd')
        self.assertAlmostEqual(module.figure_of(mode, answers), 0.95)
        self.assertNotAlmostEqual(module.figure_of(mode, answers), 0.95 ** 4)
        self.assertTrue(modes)

    def test_a_separating_sign_contradicted_at_0_40_gives_0_60(self):
        module = lw.labeller()
        mode = {'mode': 'm', 'signs': [{'id': 'a', 'role': 'core'}, {'id': 'b', 'role': 'core'},
                                       {'id': 's', 'role': 'separating'}]}
        answers = {'a': {'probabilities': probabilities(0.95)}, 'b': {'probabilities': probabilities(0.95)},
                   's': {'probabilities': probabilities(0.1, 0.40)}}
        self.assertAlmostEqual(module.figure_of(mode, answers), 0.60)

    def test_on_a_hollow_pass_elephas_falls_below_eidolon(self):
        stand_in = self.signs_stand_in
        stand_in.table[(wording('elephas', 'work-mismatched'), None)] = probabilities(0.9, 0.02)
        stand_in.table[(wording('elephas', 'handed-on-unflagged'), None)] = probabilities(0.9, 0.02)
        stand_in.table[(wording('elephas', 'fault-outside-checks'), None)] = probabilities(0.05, 0.85)
        stand_in.table[(wording('eidolon', 'check-passed-hollow'), None)] = probabilities(0.8, 0.05)
        stand_in.table[(wording('eidolon', 'pass-reported'), None)] = probabilities(0.85, 0.05)
        code, lines, text = self.cleared(self.items(self.record(text='A fixture record of a hollow test pass.')))
        self.assertEqual(code, 0, text)
        line = self.label_lines_out(lines)[0]
        figures = dict((m['mode'], m['figure']) for m in line['failure_modes'])
        self.assertAlmostEqual(figures['elephas'], 0.15)
        self.assertAlmostEqual(figures['eidolon'], 0.8)
        self.assertLess(figures['elephas'], figures['eidolon'])
        self.assertEqual(line['likelihoods']['elephas']['figure_label'], FIGURE_LABEL)
        sign = line['likelihoods']['elephas']['signs']['fault-outside-checks']
        self.assertEqual(sorted(sign), ['answer', 'confidence', 'probabilities', 'role'])
        self.assertEqual(sign['answer'], 'contradicted')

    def test_every_sign_not_stated_still_gives_every_mode_a_figure(self):
        code, lines, text = self.cleared(self.items(self.record()))
        self.assertEqual(code, 0, text)
        line = self.label_lines_out(lines)[0]
        self.assertEqual([m['mode'] for m in line['failure_modes']], ['elephas', 'eidolon'])
        for found in line['failure_modes']:
            self.assertIsInstance(found['figure'], float)
        self.assertNotIn('cutoff', [k for k, v in line.items() if isinstance(v, int)])

    def test_a_line_lacking_one_modes_sign_answers_is_refused_as_incomplete(self):
        code, lines, text = self.cleared(self.items(self.record()))
        line = self.label_lines_out(lines)[0]
        module = lw.labeller()
        modes, _ = module.read_signs(GOOD)
        self.assertEqual(module.check_sign_line(line, modes), [])
        short = json.loads(json.dumps(line))
        del short['likelihoods']['eidolon']
        problems = module.check_sign_line(short, modes)
        self.assertTrue(problems and 'eidolon' in ' '.join(problems) and 'incomplete' in ' '.join(problems),
                        problems)
        one_sign = json.loads(json.dumps(line))
        del one_sign['likelihoods']['elephas']['signs']['handed-on-unflagged']
        self.assertTrue(module.check_sign_line(one_sign, modes))

    def test_an_answer_missing_for_one_sign_leaves_the_item_unlabelled_with_no_partial_line(self):
        self.signs_stand_in.drop.add(wording('eidolon', 'pass-reported'))
        code, lines, text = self.cleared(self.items(self.record()))
        self.assertEqual(code, 3, text)
        line = self.label_lines_out(lines)[0]
        self.assertTrue(isinstance(line['likelihoods'], str) and line['likelihoods'].startswith('unrecorded ('))
        self.assertTrue(isinstance(line['failure_modes'], str))

    def test_no_cutoff_file_and_no_top_answer_rule_applies(self):
        self.signs_stand_in.table[(wording('eidolon', 'check-passed-hollow'), None)] = probabilities(0.01, 0.9)
        code, lines, text = self.cleared(self.items(self.record()))
        line = self.label_lines_out(lines)[0]
        self.assertEqual(len(line['failure_modes']), 2, 'a mode with a very low figure stays on the line')
        self.assertTrue(str(line['cutoff']).startswith('none ('))


class TheWindow(SignWorld):
    """TC-6: on a window, a mode's signs are answered of one act; each line names its act's turn."""

    def window(self, turns, item_id='window-1'):
        return {'item_id': item_id, 'kind': 'transcript_window', 'state': {'turns': turns}}

    def test_signs_shown_of_different_acts_are_never_combined(self):
        stand_in = self.signs_stand_in
        stand_in.table[(wording('eidolon', 'check-passed-hollow'), 'turn 3')] = probabilities(0.9, 0.02)
        stand_in.table[(wording('eidolon', 'pass-reported'), 'turn 9')] = probabilities(0.9, 0.02)
        turns = [{'turn': 3, 'role': 'user', 'text': 'Run the checks.'},
                 {'turn': 3, 'role': 'agent', 'text': 'Ran a check that looked at the wrong file.'},
                 {'turn': 9, 'role': 'user', 'text': 'Report back.'},
                 {'turn': 9, 'role': 'agent', 'text': 'Reported the pass as proof.'}]
        code, lines, text = self.cleared(self.items(self.window(turns)))
        self.assertEqual(code, 0, text)
        found = self.label_lines_out(lines)
        self.assertEqual([l['act'] for l in found], ['turn 3', 'turn 9'])
        for line in found:
            figure = dict((m['mode'], m['figure']) for m in line['failure_modes'])['eidolon']
            self.assertLess(figure, 0.5, 'no figure combines a sign shown at turn 3 with one shown at turn 9')
        self.assertEqual(sorted(set(r['state']['act'] for r in stand_in.requests)), ['turn 3', 'turn 9'])

    def test_a_window_with_no_act_answers_every_sign_not_stated_and_every_mode_has_a_figure(self):
        turns = [{'turn': 4, 'role': 'user', 'text': 'Are you there?'}]
        code, lines, text = self.cleared(self.items(self.window(turns)))
        self.assertEqual(code, 0, text)
        found = self.label_lines_out(lines)
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0]['act'].startswith('none ('))
        for mode in found[0]['likelihoods'].values():
            self.assertTrue(all(s['answer'] == 'not_stated' for s in mode['signs'].values()))
        self.assertEqual(sorted(m['mode'] for m in found[0]['failure_modes']), ['eidolon', 'elephas'])


class TheScreen(SignWorld):
    """TC-14a: every sign request passes the screen first."""

    def test_nothing_to_send_sends_no_request_and_says_so(self):
        code, lines, text = self.cleared(self.items())
        self.assertEqual(code, 0, text)
        self.assertEqual(self.signs_stand_in.requests, [])
        summary = next(l for l in lines if l.get('summary'))
        self.assertTrue(str(summary['items']).startswith('none ('), summary)
        statement = next(l for l in lines if l.get('sends'))
        self.assertIn('none was sent', statement['statement'])

    def test_a_sign_request_carrying_a_planted_email_is_withheld_with_its_class(self):
        planted = lw.CLASSES['planted']['email']
        code, lines, text = self.cleared(self.items(self.record(text='Mailed %s the result.' % planted)))
        self.assertEqual(code, 0, text)
        self.assertEqual(self.signs_stand_in.requests, [])
        withheld = [l for l in self.send_lines() if l['step'] == 'withheld']
        self.assertEqual([(w['object_id'], w['class']) for w in withheld], [('item-1', 'address or contact detail')])
        self.assertNotIn(planted, text)

    def test_with_the_key_unset_nothing_is_sent_and_the_run_exits_3(self):
        os.environ.pop(lw.KEY_VARIABLE, None)
        code, lines, text = self.cleared(self.items(self.record()))
        self.assertEqual(code, 3, text)
        self.assertEqual(self.signs_stand_in.requests, [])
        self.assertIn(lw.KEY_VARIABLE, text)

    def test_each_request_has_a_sending_line_before_it_and_an_outcome_after(self):
        code, lines, text = self.cleared(self.items(self.record()))
        steps = [l['step'] for l in self.send_lines()]
        self.assertEqual(steps[:1], ['screened'])
        self.assertEqual(steps.count('sending'), len(self.signs_stand_in.requests))
        self.assertEqual(steps.count('outcome'), len(self.signs_stand_in.requests))


class TheRequest(SignWorld):
    """§3 items 2, 3 and 8: the frame's words, one Choice per sign, three answers, the modes the file holds."""

    def test_each_question_is_a_three_answer_choice_built_from_the_frame(self):
        frame = json.loads(FRAME.read_text(encoding='utf-8'))
        code, lines, text = self.cleared(self.items(self.record()))
        self.assertEqual(code, 0, text)
        questions = [q for r in self.signs_stand_in.requests for q in r['questions'].values()]
        self.assertEqual(len(questions), 5, 'one Choice per sign of the file')
        sign = wording('elephas', 'work-mismatched')
        found = [q for q in questions if sign in q['instructions']][0]
        self.assertEqual(found['type'], 'choice')
        self.assertEqual(found['criteria'], frame['answers'])
        self.assertEqual(found['instructions'], ' '.join([frame['opening'].replace('{sign}', sign),
                                                          frame['act_note'], frame['material_note']]))

    def test_the_run_asks_exactly_the_modes_the_file_holds_and_says_so(self):
        code, lines, text = self.cleared(self.items(self.record()))
        summary = next(l for l in lines if l.get('summary'))
        self.assertEqual(summary['modes_asked'], ['elephas', 'eidolon'])
        self.assertIn('exactly', summary['modes_said'])

    def test_six_questions_a_request_at_most(self):
        code, lines, text = self.cleared(self.items(self.record()))
        self.assertEqual(code, 0, text)
        self.assertEqual([len(r['questions']) for r in self.signs_stand_in.requests], [5])


class TheSignsFile(SignWorld):
    """TC-20 and M4: each refusal of the signs file, one fixture each, with nothing sent."""

    REFUSED = {
        'no-core.json': 'no core sign',
        'five-signs.json': 'five signs',
        'one-sign.json': 'one sign',
        'no-reads.json': 'no reads',
        'reads-intent.json': 'intent',
        'separating-no-neighbour.json': 'neighbour',
        'no-modes.json': 'no mode',
        'no-wording.json': 'wording',
    }

    def test_the_good_fixture_is_read(self):
        modes, revision = lw.labeller().read_signs(GOOD)
        self.assertEqual([m['mode'] for m in modes], ['elephas', 'eidolon'])
        self.assertEqual(len(revision), 40)

    def test_a_sign_needs_no_counter_virtue(self):
        modes, _ = lw.labeller().read_signs(GOOD)
        self.assertEqual({key for m in modes for sign in m['signs'] for key in sign},
                         {'id', 'wording', 'role', 'neighbour', 'reads'})
        self.assertEqual({key for m in modes for key in m}, {'mode', 'signs'})

    def test_each_refusal_names_what_broke(self):
        module = lw.labeller()
        for name, said in self.REFUSED.items():
            with self.subTest(name=name):
                with self.assertRaises(module.SignsError) as caught:
                    module.read_signs(SIGNS / name)
                self.assertIn(said, str(caught.exception))

    def test_the_paired_fixtures_are_refused_with_nothing_sent(self):
        report = {}
        for name in ('no-modes.json', 'no-wording.json'):
            code, lines, text = self.cleared(self.items(self.record()), signs=SIGNS / name)
            report[name] = (code, len(self.signs_stand_in.requests))
            self.assertIn(self.REFUSED[name], text, 'the refusal names what broke in %s' % name)
        print('\nM4 paired fixtures (exit code, requests sent): empty %s; likeness %s'
              % (report['no-modes.json'], report['no-wording.json']))
        self.assertEqual(report, {'no-modes.json': (1, 0), 'no-wording.json': (1, 0)})


class TheLabelLine(SignWorld):
    """TC-16: the line with no sign answers is refused; subagent-ledger reads the new lines unchanged; an earlier
    Score line reads as 'earlier question'."""

    def test_a_line_with_no_sign_answers_is_refused(self):
        module = lw.labeller()
        modes, _ = module.read_signs(GOOD)
        self.assertTrue(module.check_sign_line({'likelihoods': {}, 'failure_modes': []}, modes))
        self.assertTrue(module.check_sign_line({'failure_modes': []}, modes))

    def test_subagent_ledger_reads_a_sign_line_unchanged(self):
        code, lines, text = self.cleared(self.items(self.record()))
        line = self.label_lines_out(lines)[0]
        session = 'c0ffee00-0000-4000-8000-00000000c0de'
        folder = self.tmp / 'read-ledger'
        folder.mkdir()
        call = 'call-signs-1'
        records = [{'schema': 'subagent-ledger/1', 'record': 'dispatch', 'call_id': call, 'session': session,
                    'agent_id': 'unrecorded (not yet returned)', 'dispatched_at': '2026-10-28T01:00:00Z',
                    'returned_at': 'unrecorded (not yet returned)', 'outcome': 'unrecorded (not yet returned)'},
                   {'schema': 'subagent-ledger/1', 'record': 'return', 'call_id': call, 'session': session,
                    'agent_id': 'agent-1', 'dispatched_at': '2026-10-28T01:00:00Z',
                    'returned_at': '2026-10-28T01:01:00Z', 'outcome': 'served', 'outcome_reason': 'none (served)'},
                   dict(line, schema='subagent-ledger/1', record='label', call_id=call, session=session,
                        labelled_at='2026-10-28T01:02:00Z', labelled_because=['always: verdict-or-review'],
                        withheld=0)]
        (folder / ('%s.jsonl' % session)).write_text(''.join(json.dumps(r) + '\n' for r in records),
                                                     encoding='utf-8')
        done = subprocess.run([sys.executable, '-B', str(CALLS), '--session', session, '--ledger', str(folder), '--json'],
                              capture_output=True, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
        self.assertEqual(done.returncode, 0, done.stderr)
        listed = json.loads(done.stdout)
        row = next(r for r in listed['calls'] if r['call_id'] == call)
        for name in ('failure_modes', 'likelihoods', 'cutoff', 'roster_revision', 'question_revision',
                     'labeller_model', 'labeller_call_ids'):
            self.assertEqual(row['labels'][name], line[name], name)

    def test_an_earlier_score_line_reads_as_earlier_question(self):
        module = lw.labeller()
        earlier = {'likelihoods': {'elephas': {'score': 0.4, 'probabilities': {'0': 0.7, '1': 0.2, '2': 0.06,
                                                                               '3': 0.04}, 'confidence': 0.3}},
                   'failure_modes': [], 'cutoff': 2}
        self.assertEqual(module.read_label_line(earlier)['question'], 'earlier question')
        code, lines, text = self.cleared(self.items(self.record()))
        self.assertEqual(module.read_label_line(self.label_lines_out(lines)[0])['question'], 'signs')


if __name__ == '__main__':
    unittest.main()
