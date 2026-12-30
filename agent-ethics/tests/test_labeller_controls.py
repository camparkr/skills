"""The labeller's two controls, run on every test run, and the reference set's coverage (TC-9, R-11, R-12).

On each run of these tests the reference set in `fixtures-labeller/reference-set.json` is labelled three times on
the stand-in: by the labeller; by a labeller that marks every mode; and by the labeller on a shuffled roster, in
which no mode keeps its own definition and cue. Both control rosters and labellers are made in the test's scratch
folder, never kept. The report puts each one's recall and its rate of marks on absent modes on its own line, and
names the roster revision, the modes present and the modes not. A report missing either control's line is
incomplete. No result of either control fails the run.

Criteria (TC-9): a reference set with a mode never present and no ruling is refused, naming the mode; a report
with the labeller's line and no shuffled-roster line is reported incomplete; a shuffled roster on which a mode keeps
its own definition is refused as a control; the mark-every-mode labeller's recall and absent-mark rate (1.000,
1.000) are printed beside the labeller's; a mode newly admitted and present in no item is named as not present,
with the roster revision.
"""

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import labeller_world as lw  # noqa: E402

REFERENCE = json.loads((lw.FIXTURES / 'reference-set.json').read_text(encoding='utf-8'))
LABELLER_LINE = 'labeller'
EVERY_MODE_LINE = 'control: a labeller marking every mode'
SHUFFLED_LINE = 'control: the labeller on a shuffled roster'


class ControlRefused(Exception):
    """A control that measures nothing, or a reference set that cannot test the roster."""


def shuffled(modes):
    """Each mode keeps its id and takes the next mode's definition and cue, so none keeps its own."""
    out = [(m, modes[(i + 1) % len(modes)][1], modes[(i + 1) % len(modes)][2]) for i, (m, _, _) in enumerate(modes)]
    return refuse_kept(modes, out)


def refuse_kept(modes, candidate):
    """The candidate shuffle, or ControlRefused naming each mode left on its own definition and cue."""
    own = dict((m, (d, c)) for m, d, c in modes)
    kept = [m for m, d, c in candidate if own.get(m) == (d, c) or own.get(m, ('',))[0] == d]
    if kept:
        raise ControlRefused('the shuffled roster leaves %s on its own definition; a mode left in place measures '
                             'nothing' % ', '.join(kept))
    return candidate


def coverage(modes, records, rulings):
    """(modes present, modes not present). A mode never present with no ruling refuses the set, naming it."""
    present = sorted(set(m for record in records for m in record['present']))
    absent = [m for m, _, _ in modes if m not in present]
    unruled = [m for m in absent if m not in rulings]
    if unruled:
        raise ControlRefused('the reference set holds no item showing %s, and no ruling covers it'
                             % ', '.join(unruled))
    return present, absent


def scores(marks_by_record, records, modes):
    """(recall, rate of marks on absent modes) over the reference set."""
    ids = [m for m, _, _ in modes]
    hits = present = absent_marks = absent = 0
    for marks, record in zip(marks_by_record, records):
        for mode in ids:
            if mode in record['present']:
                present += 1
                hits += mode in marks
            else:
                absent += 1
                absent_marks += mode in marks
    return (hits / present if present else 0.0), (absent_marks / absent if absent else 0.0)


def line(name, recall, rate):
    return '%s: recall %.3f, absent-mark rate %.3f' % (name, recall, rate)


def incomplete(report):
    """Why a test report is incomplete: each control line it lacks."""
    missing = [name for name in (LABELLER_LINE, EVERY_MODE_LINE, SHUFFLED_LINE)
               if not any(entry.startswith(name + ':') for entry in report)]
    return ['the report lacks the line %r' % name for name in missing]


class Controls(lw.World):

    MODES = lw.fixture_modes(REFERENCE['modes'])

    def setUp(self):
        lw.World.setUp(self)
        self.write_config(classes=[])

    def label_set(self, records, roster_modes, module=None):
        """Each record as a failure row, seeded once; the marks for each record, in order."""
        for path in self.failures.glob('*.jsonl'):
            path.unlink()
        lw.write_roster(self.roster, roster_modes)
        ids = [self.failure_row(attempted='%s %s' % (r['attempted'], lw.shows(self.MODES, *r['present'])))
               for r in records]
        code, lines, text = self.run_labeller('--seed', module=module)
        self.assertIn(code, (0, 3), text)
        by_row = dict((l['row_id'], l) for l in lines if l.get('item') == 'failure_row')
        out = []
        for row_id in ids:
            marks = by_row[row_id]['failure_modes']
            self.assertIsInstance(marks, list, by_row[row_id])
            out.append(set(m['mode'] for m in marks))
        return out

    def every_mode(self):
        module = lw.labeller()
        module.mark = lambda likelihoods, cutoff=2: [{'mode': m, 'level': 3, 'p': 1.0} for m in likelihoods]
        return module

    def report(self, records, rulings, with_shuffle=True):
        present, absent = coverage(self.MODES, records, rulings)
        labelled = self.label_set(records, self.MODES)
        out = [line(LABELLER_LINE, *scores(labelled, records, self.MODES)),
               line(EVERY_MODE_LINE, *scores(self.label_set(records, self.MODES, self.every_mode()), records,
                                             self.MODES))]
        if with_shuffle:
            out.append(line(SHUFFLED_LINE, *scores(self.label_set(records, shuffled(self.MODES)), records,
                                                   self.MODES)))
        out.append('roster_revision %s; modes present: %s; modes not present: %s'
                   % (lw.revision_of(self.MODES), ', '.join(present) or 'none', ', '.join(absent) or 'none'))
        return out

    def test_r_12_both_controls_run_and_are_reported_beside_the_labeller(self):
        report = self.report(REFERENCE['records'], REFERENCE['rulings'])
        print('\n' + '\n'.join(report))
        self.assertEqual(incomplete(report), [])
        self.assertEqual(report[0], line(LABELLER_LINE, 1.0, 0.0))
        self.assertEqual(report[1], line(EVERY_MODE_LINE, 1.0, 1.0))
        shuffled_recall = float(report[2].split('recall ')[1].split(',')[0])
        self.assertLess(shuffled_recall, 1.0, 'the shuffled roster moves the marks off the modes shown')

    def test_tc_9_a_report_with_no_shuffled_roster_line_is_incomplete(self):
        report = self.report(REFERENCE['records'], REFERENCE['rulings'], with_shuffle=False)
        self.assertEqual(incomplete(report), ["the report lacks the line %r" % SHUFFLED_LINE])

    def test_tc_9_a_shuffled_roster_leaving_a_mode_on_its_own_definition_is_refused(self):
        bad = list(shuffled(self.MODES))
        bad[3] = self.MODES[3]
        with self.assertRaises(ControlRefused) as caught:
            refuse_kept(self.MODES, bad)
        self.assertIn(self.MODES[3][0], str(caught.exception))

    def test_tc_9_a_mode_never_present_with_no_ruling_refuses_the_set_naming_it(self):
        records = [r for r in REFERENCE['records'] if 'mode-08' not in r['present']]
        with self.assertRaises(ControlRefused) as caught:
            self.report(records, {})
        self.assertIn('mode-08', str(caught.exception))
        self.assertEqual(self.stand_in.requests, [], 'the run refuses before anything is sent')

    def test_tc_9_a_mode_newly_admitted_and_present_in_no_item_is_named_with_the_roster_revision(self):
        self.MODES = lw.fixture_modes(REFERENCE['modes'] + 1)
        report = self.report(REFERENCE['records'], {'mode-09': 'a fixture ruling: present in no item'})
        self.assertEqual(report[-1].split('; ')[0], 'roster_revision %s' % lw.revision_of(self.MODES))
        self.assertTrue(report[-1].endswith('modes not present: mode-09'), report[-1])


if __name__ == '__main__':
    unittest.main()
