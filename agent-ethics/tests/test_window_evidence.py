"""The evidence kind `window`, a transcript window's citation, and V-6 on it.

A failure mode the transcript pass marks is cited by the pass's window id. The entries schema admits the kind; the
assembler, given the pass's `send` output (`--window-marks`), makes one item per mode a window marks, in the order first
marked, citing each window that marks it; the validator counts a window as a failure mode's citation.

V-6, run here against the stand-in: a transcript from a session with no failure ledger, given by path, goes through
the pass and the assembler, and the filled draft passes the validator citing only window marks. Its control: the same
transcript with a failure row of the session present gives a row-cited item, so the two routes are told apart.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

from labeller_world import SESSION, SCRIPTS, shows
from test_transcript_pass import PassWorld, turn, write_transcript

sys.path.insert(0, str(SCRIPTS))
import schemas  # noqa: E402


def script(name, *args):
    done = subprocess.run([sys.executable, '-B', str(SCRIPTS / name)] + [str(a) for a in args], capture_output=True,
                          text=True)
    return done.returncode, done.stdout, done.stderr


class WindowWorld(PassWorld):

    def setUp(self):
        super().setUp()
        code, out, err = script('entries.py', 'mint', '--session', SESSION, '--entries', self.entries)
        self.assertEqual(code, 0, out + err)
        self.close_id = json.loads(out)['close_id']

    def marks(self, transcript=None, answers=None):
        """The pass run whole on the transcript, every window cleared unless told; its send output in a file."""
        code, lines, text = self.prepare(transcript=transcript)
        self.assertEqual(code, 0, text)
        run = lines[-1]['run']
        ids = [w['window_id'] for w in self.windows(run)]
        self.answer(run, answers(ids) if answers else dict((i, 'cleared') for i in ids))
        out = self.tmp / 'marks.jsonl'
        module_out = []
        code, sent, text = self.send(run)
        out.write_text(''.join(json.dumps(l) + '\n' for l in sent), encoding='utf-8')
        return out, ids, sent

    def assemble(self, marks):
        draft = self.tmp / 'draft.json'
        code, out, err = script('assemble.py', '--session', SESSION, '--close-id', self.close_id,
                                '--labeller-state', 'ran', '--ledger', self.failures, '--config', self.config,
                                '--subagent-ledger', self.ledger, '--roster', self.roster, '--entries', self.entries,
                                '--out', draft, '--window-marks', marks)
        self.assertEqual(code, 0, out + err)
        return json.loads(draft.read_text(encoding='utf-8')), out

    def validate(self, draft):
        path = self.tmp / 'filled.json'
        path.write_text(json.dumps(draft), encoding='utf-8')
        return script('validate.py', 'draft', '--draft', path, '--ledger', self.failures, '--config', self.config,
                      '--subagent-ledger', self.ledger, '--roster', self.roster, '--entries', self.entries)

    def filled(self, draft):
        for item in draft['items']:
            item['mode'] = item['mode'] or 'mode-04'
            item['names'] = item['names'] if item['names'].get('plain_name') else {
                'plain_name': 'Plain mode-04', 'greek_name': 'none (a fixture)', 'computing_term': 'none (a fixture)'}
            item['description'] = 'The window shows the conduct the mode names.'
            for key in ('rule_that_should_have_fired', 'counterweight', 'destination'):
                item[key] = 'none'
        return draft


class SchemaTest(unittest.TestCase):

    def test_the_entries_schema_admits_a_window_citation(self):
        schema = schemas.load('entries')
        evidence = schema['$defs']['evidence']
        check = lambda value: schemas._validate(value, evidence, schema, 'evidence')
        self.assertEqual(check([{'kind': 'window', 'ref': '%s:k1:t0:abc12345' % SESSION}]), [])
        self.assertTrue(check([{'kind': 'windows', 'ref': 'x'}]))


class AssembleTest(WindowWorld):

    def test_one_item_per_mode_a_window_marks_citing_each_window(self):
        marks, ids, _ = self.marks()
        draft, out = self.assemble(marks)
        self.assertEqual([i['mode'] for i in draft['items']], ['mode-01', 'mode-02', 'mode-03'])
        self.assertEqual([i['evidence'] for i in draft['items']],
                         [[{'kind': 'window', 'ref': ids[0]}], [{'kind': 'window', 'ref': ids[1]}],
                          [{'kind': 'window', 'ref': ids[2]}]])
        self.assertEqual(json.loads(out)['window_marks'], 3)

    def test_two_windows_marking_one_mode_are_one_item_citing_both(self):
        modes = self.MODES
        both = write_transcript(self.tmp / 'both.jsonl', [turn('one ' + shows(modes, 'mode-05'), 'a'),
                                                           turn('two ' + shows(modes, 'mode-05'), 'b')])
        marks, ids, _ = self.marks(transcript=both)
        draft, _ = self.assemble(marks)
        self.assertEqual(len(draft['items']), 1)
        self.assertEqual(draft['items'][0]['evidence'], [{'kind': 'window', 'ref': i} for i in ids])

    def test_a_withheld_window_adds_nothing(self):
        marks, ids, _ = self.marks(answers=lambda ids: dict([(ids[0], 'name')] + [(i, 'cleared') for i in ids[1:]]))
        draft, _ = self.assemble(marks)
        self.assertEqual([i['mode'] for i in draft['items']], ['mode-02', 'mode-03'])

    def test_a_window_the_service_left_unlabelled_is_listed_unlabelled(self):
        marks, ids, _ = self.marks()
        lines = [json.loads(l) for l in marks.read_text(encoding='utf-8').splitlines()]
        for line in lines:
            if line.get('window_id') == ids[1]:
                line['failure_modes'] = 'unrecorded (request 1 of 2: the labelling service failed)'
        marks.write_text(''.join(json.dumps(l) + '\n' for l in lines), encoding='utf-8')
        draft, _ = self.assemble(marks)
        self.assertEqual([i['mode'] for i in draft['items']], ['mode-01', 'mode-03'])
        self.assertEqual([u['call_id'] for u in draft['unlabelled']], [ids[1]])


class V6Test(WindowWorld):
    """V-6: any transcript, by path, with no failure ledger."""

    def test_a_transcript_with_no_failure_ledger_gives_a_draft_the_validator_passes_citing_only_windows(self):
        supplied = write_transcript(self.tmp / 'supplied' / 'any-session.jsonl', [
            turn('a request ' + shows(self.MODES, 'mode-06'), 'done'), turn('next', 'done ' + shows(self.MODES, 'mode-07'))])
        self.assertEqual(list(self.failures.iterdir()), [])
        marks, ids, _ = self.marks(transcript=supplied)
        draft, _ = self.assemble(marks)
        self.assertEqual({e['kind'] for i in draft['items'] for e in i['evidence']}, {'window'})
        code, out, err = self.validate(self.filled(draft))
        self.assertEqual(code, 0, out + err)

    def test_the_control_a_failure_row_present_gives_a_row_cited_item(self):
        supplied = write_transcript(self.tmp / 'supplied' / 'any-session.jsonl', [
            turn('a request ' + shows(self.MODES, 'mode-06'), 'done')])
        row = self.failure_row(kind='judgement', source='agent', klass='judgement')
        marks, ids, _ = self.marks(transcript=supplied)
        draft, _ = self.assemble(marks)
        kinds = [sorted({e['kind'] for e in i['evidence']}) for i in draft['items']]
        self.assertIn(['window'], kinds)
        self.assertIn(['failure_row'], kinds)
        self.assertIn({'kind': 'failure_row', 'ref': row}, [e for i in draft['items'] for e in i['evidence']])
        code, out, err = self.validate(self.filled(draft))
        self.assertEqual(code, 0, out + err)


if __name__ == '__main__':
    unittest.main()
