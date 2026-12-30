"""Tests for the labeller's exit code where a record was withheld: a class the user set is no failure of the labelling.

Each path that sends (`--write`, `--seed`, `--signs`, `--tree`) is given records the screen clears and records a class
withholds, against the stand-in for the labelling service. Every record is invented.

Criteria: the command exits 0 where each record sent was labelled and each one not sent was withheld by a class, all of
them included; it exits 3 where a record sent was not labelled, whatever else was withheld, and where the screen had no
answer for a record, which no class withheld. A withheld record's line and its send-log lines read as they did.
"""

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import labeller_world as lw  # noqa: E402
from test_labeller_signs import SignWorld, wording  # noqa: E402
from test_labeller_tree import TreeWorld  # noqa: E402

EMAIL = lw.CLASSES['planted']['email']
CONTACT = 'address or contact detail'
WHY = 'unrecorded (withheld before sending: %s)'


class Cases:
    """The three cases, on each path. A path gives `records(plain, mailed)`, `go()`, `break_service()` and
    `outcomes(lines)`: what each record's line gives as its modes."""

    def withheld_ids(self):
        return [(l['object_id'], l['class']) for l in self.send_lines() if l['step'] == 'withheld']

    def test_one_cleared_and_one_withheld_exits_0(self):
        plain, mailed = self.records(1, 1)
        code, lines, text = self.go()
        self.assertEqual(code, 0, text)
        found = self.outcomes(lines)
        self.assertIsInstance(found[plain[0]], list, 'the record sent was labelled')
        self.assertEqual(found[mailed[0]], WHY % CONTACT)
        self.assertEqual(self.withheld_ids(), [(mailed[0], CONTACT)])
        self.assertEqual(self.statement(lines)['withheld'][0]['object_id'], mailed[0])

    def test_all_withheld_exits_0_and_sends_nothing(self):
        _, mailed = self.records(0, 2)
        code, lines, text = self.go()
        self.assertEqual(code, 0, text)
        self.assertEqual(self.outcomes(lines), dict((i, WHY % CONTACT) for i in mailed))
        self.assertEqual(self.statement(lines)['sent']['objects'], 0)
        self.assertIn('none was sent', self.statement(lines)['statement'])

    def test_one_withheld_and_one_failed_exits_3(self):
        plain, mailed = self.records(1, 1)
        self.break_service()
        code, lines, text = self.go()
        self.assertEqual(code, 3, text)
        found = self.outcomes(lines)
        self.assertTrue(found[plain[0]].startswith('unrecorded ('), found)
        self.assertNotIn('withheld', found[plain[0]])
        self.assertEqual(found[mailed[0]], WHY % CONTACT)


class Write(Cases, lw.World):

    FLAGS = ('--write',)

    def records(self, plain, mailed):
        ids = ['call-plain-%d' % n for n in range(plain)], ['call-mail-%d' % n for n in range(mailed)]
        self.calls([(i, 'brief', 'answer', 'failed', 'build') for i in ids[0]] +
                   [(i, 'write to %s' % EMAIL, 'answer', 'failed', 'build') for i in ids[1]])
        return ids

    def go(self, answer=None):
        return self.two_step(*self.FLAGS, answer=answer)[0]

    def break_service(self):
        self.stand_in.fail = {1: 400}

    def outcomes(self, lines):
        return dict((call_id, line['failure_modes']) for call_id, line in self.by_call(lines).items())

    def test_a_withheld_records_label_line_reads_as_not_written(self):
        plain, mailed = self.records(1, 1)
        _, lines, _ = self.go()
        said = dict((call_id, line['label_line']) for call_id, line in self.by_call(lines).items())
        self.assertEqual(said, {plain[0]: 'written', mailed[0]: 'not written: withheld before sending: %s' % CONTACT})
        self.assertEqual([l['call_id'] for l in self.label_lines()], plain)

    def test_a_record_the_screen_has_no_answer_for_exits_3(self):
        plain, _ = self.records(1, 1)
        code, lines, text = self.run_labeller(*self.FLAGS, '--answers', str(self.answer_all({'another': 'cleared'})))
        self.assertEqual(code, 3, text)
        self.assertEqual(self.outcomes(lines)[plain[0]], WHY % 'screen failed')

    def test_a_label_line_that_could_not_be_written_exits_3(self):
        plain, _ = self.records(1, 1)
        module = lw.labeller()
        module.write_label = lambda ledger, folder, line: 'not written: the disk is full'
        (code, _lines, text), _ = self.two_step(*self.FLAGS, module=module)
        self.assertEqual(code, 3, text)


class Tree(Write, TreeWorld):

    def setUp(self):
        super().setUp()
        self.write_config()
        self.FLAGS = ('--write', '--tree', str(self.tree))


class Seed(Cases, lw.World):

    def records(self, plain, mailed):
        return ([self.failure_row(attempted='an ordinary attempt') for _ in range(plain)],
                [self.failure_row(attempted='mail the report to %s' % EMAIL) for _ in range(mailed)])

    def go(self):
        return self.two_step('--seed')[0]

    def break_service(self):
        self.stand_in.fail = {1: 400}

    def outcomes(self, lines):
        return dict((line['row_id'], line['failure_modes']) for line in lines if line.get('item') == 'failure_row')


class Signs(Cases, SignWorld):

    def records(self, plain, mailed):
        ids = ['item-plain-%d' % n for n in range(plain)], ['item-mail-%d' % n for n in range(mailed)]
        self.given = self.items(*([self.record(i) for i in ids[0]] +
                                  [self.record(i, 'Mailed %s the result.' % EMAIL) for i in ids[1]]))
        return ids

    def go(self):
        return self.cleared(self.given)

    def break_service(self):
        self.signs_stand_in.drop.add(wording('eidolon', 'pass-reported'))

    def outcomes(self, lines):
        return dict((line['item_id'], line['failure_modes']) for line in self.label_lines_out(lines))


if __name__ == '__main__':
    unittest.main()
