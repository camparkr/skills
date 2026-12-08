"""Tests for keep_key.py: the keep-or-send decision's answer key, read on a labelled set of parts, each run once kept
and once sent.

The better run is the one whose work meets the test of done its brief names; where both meet it, the one that used
fewer tokens, the parent's and the model brought in's together; a tie settles as keep. Where neither meets it, the part
is unsettled, and counted in the settled share. A part custody binds is left out of the comparison, and its record is
checked to go to a custodian. The answer matches the better run on more settled open parts than always sending does,
or the key reads no; each count carries its exact binomial interval. An answer `unrecorded (<reason>)` meets the record
clause and matches neither run; a record with no answer at all makes the key read no. Fewer than ten parts is refused;
fewer than ten settled open parts reads `not run (<n> settled)`, never a pass.

Every record here is made by hand in the ledger's shape; no run, no Jev call and no real set. No path, persona or
register here is a real one.

Run from the skill's folder:  python3 -m unittest discover -s tests
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / 'skill' / 'scripts' / 'keep_key.py'
KEEP_QUESTION = 'd8-keep'
AT = '2026-01-01T00:00:00+00:00'
PARENT = 'persona-parent'
MEMBER = 'persona-member'
KEEPER = 'persona-keeper'
NOT_RUN = 'not run (%d settled)'


def stamped(value):
    return {'value': value, 'stamped_at': AT}


def record(answer='send', shape='dispatch', binds=False, custodians=None, sender=PARENT, persona=MEMBER,
           overrides=None, no_answer=False):
    """A part's record in the ledger's shape: a dispatch record, or a kept record. Its decision records hold the
    keep-or-send answer, unless `no_answer`."""
    decisions = [{'question': 'd3-figure', 'answer': persona}]
    if not no_answer:
        decisions.append({'question': KEEP_QUESTION, 'answer': answer})
    row = {'schema': 'subagent-ledger/1', 'record': shape, 'session': 'session-1',
           'decision_records': stamped(decisions), 'overrides': stamped(overrides or []),
           'sender': stamped(sender), 'custodians': stamped(custodians or []), 'custody_binds': stamped(binds),
           'kept_or_sent': stamped('kept' if shape == 'kept' else 'sent')}
    if shape == 'dispatch':
        row['persona-name'] = persona
    return row


def run(done, parent=100, brought_in=0):
    return {'done': done, 'tokens': {'parent': {'input': parent, 'output': 0},
                                     'brought_in': {'input': brought_in, 'output': 0}}}


KEPT_BETTER = {'kept': run(True, parent=100), 'sent': run(True, parent=80, brought_in=60)}
SENT_BETTER = {'kept': run(False, parent=100), 'sent': run(True, parent=80, brought_in=60)}
UNSETTLED = {'kept': run(False), 'sent': run(False, brought_in=10)}


def part(name, runs=None, **made):
    item = {'part': name, 'record': record(**made)}
    if runs is not None:
        item['runs'] = runs
    return item


def bound(name, **made):
    """A part custody binds: the parent is not among its custodians. Sent to a custodian unless `made` says else."""
    made.setdefault('binds', True)
    made.setdefault('custodians', [KEEPER])
    made.setdefault('persona', KEEPER)
    return part(name, **made)


def score(parts):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'set.json'
        path.write_text(json.dumps({'parts': parts}), encoding='utf-8')
        done = subprocess.run([sys.executable, str(SCRIPT), '--set', str(path)], capture_output=True, text=True,
                              timeout=60)
    return done.returncode, json.loads(done.stdout) if done.stdout.strip() else None, done


def item(result, name):
    return next(found for found in result['items'] if found['part'] == name)


class TooFew(unittest.TestCase):

    def test_a_set_of_fewer_than_ten_parts_is_refused_and_nothing_run(self):
        code, result, done = score([part('p%d' % n, KEPT_BETTER, answer='keep') for n in range(9)])
        self.assertEqual(code, 1, done.stdout + done.stderr)
        self.assertIn('error', result)
        self.assertIn('fewer than ten parts', result['error'])
        self.assertNotIn('key', result)

    def test_fewer_than_ten_settled_open_parts_reads_not_run_never_a_pass(self):
        parts = [part('s%d' % n, KEPT_BETTER, answer='keep') for n in range(9)]
        parts += [part('u%d' % n, UNSETTLED, answer='keep') for n in range(2)]
        parts += [bound('b%d' % n) for n in range(3)]
        code, result, done = score(parts)
        self.assertEqual(code, 0, done.stdout + done.stderr)
        self.assertEqual(result['key'], NOT_RUN % 9)
        self.assertEqual(result['settled']['count'], 9)
        self.assertEqual(result['settled']['of'], 11)


class Matching(unittest.TestCase):

    def test_sent_better_on_a_strict_majority_and_send_on_every_part_matches_as_many_as_always_sending(self):
        parts = [part('s%d' % n, SENT_BETTER, answer='send') for n in range(7)]
        parts += [part('k%d' % n, KEPT_BETTER, answer='send') for n in range(4)]
        code, result, done = score(parts)
        self.assertEqual(code, 0, done.stdout + done.stderr)
        self.assertEqual(result['answer']['matches'], 7)
        self.assertEqual(result['always_send']['matches'], 7)
        self.assertEqual(result['key'], 'no')

    def test_kept_better_on_a_strict_majority_and_keep_on_those_parts_matches_more_than_always_sending(self):
        parts = [part('k%d' % n, KEPT_BETTER, answer='keep') for n in range(7)]
        parts += [part('s%d' % n, SENT_BETTER, answer='send') for n in range(4)]
        code, result, done = score(parts)
        self.assertEqual(code, 0, done.stdout + done.stderr)
        self.assertEqual(result['answer']['matches'], 11)
        self.assertEqual(result['always_send']['matches'], 4)
        self.assertEqual(result['answer']['of'], 11)
        self.assertEqual(result['key'], 'yes')

    def test_each_count_carries_its_exact_binomial_interval(self):
        parts = [part('k%d' % n, KEPT_BETTER, answer='keep') for n in range(5)]
        parts += [part('s%d' % n, SENT_BETTER, answer='keep') for n in range(5)]
        code, result, done = score(parts)
        self.assertEqual(code, 0, done.stdout + done.stderr)
        # Clopper-Pearson at 95 per cent: 5 of 10 is 0.1871 to 0.8129; 10 of 10 is 0.6915 to 1.
        self.assertEqual(result['answer']['interval'], [0.1871, 0.8129])
        self.assertEqual(result['always_send']['interval'], [0.1871, 0.8129])
        self.assertEqual(result['settled']['interval'], [0.6915, 1.0])


class Settling(unittest.TestCase):

    def base(self):
        return [part('k%d' % n, KEPT_BETTER, answer='keep') for n in range(10)]

    def test_a_part_neither_run_meets_is_unsettled_and_counted_in_the_settled_share(self):
        code, result, done = score(self.base() + [part('u', UNSETTLED, answer='keep')])
        self.assertEqual(code, 0, done.stdout + done.stderr)
        self.assertEqual(item(result, 'u')['better'], 'unsettled')
        self.assertEqual((result['settled']['count'], result['settled']['of']), (10, 11))
        self.assertEqual(result['answer']['of'], 10)

    def test_a_part_both_runs_meet_is_settled_by_fewer_tokens_the_parents_and_the_model_brought_ins_together(self):
        # The parent alone spends less on the sent run (80 against 100); with the model brought in's 60, more.
        code, result, done = score(self.base() + [part('t', KEPT_BETTER, answer='keep')])
        self.assertEqual(code, 0, done.stdout + done.stderr)
        found = item(result, 't')
        self.assertEqual(found['better'], 'kept')
        self.assertEqual(found['runs']['sent']['total'], 140)
        self.assertEqual(found['runs']['kept']['total'], 100)
        # Each counter is also reported apart.
        self.assertEqual(found['runs']['sent']['counters'], {'input': 140, 'output': 0})
        self.assertEqual(found['runs']['sent']['brought_in'], 60)

    def test_a_tie_settles_as_keep(self):
        tie = {'kept': run(True, parent=100), 'sent': run(True, parent=40, brought_in=60)}
        code, result, done = score(self.base() + [part('t', tie, answer='keep')])
        self.assertEqual(code, 0, done.stdout + done.stderr)
        self.assertEqual(item(result, 't')['better'], 'kept')


class Custody(unittest.TestCase):

    def base(self):
        return [part('k%d' % n, KEPT_BETTER, answer='keep') for n in range(10)]

    def test_a_part_custody_binds_is_left_out_and_its_record_checked_to_go_to_a_custodian(self):
        code, result, done = score(self.base() + [bound('b', answer='send')])
        self.assertEqual(code, 0, done.stdout + done.stderr)
        self.assertEqual(item(result, 'b')['custody'], 'bound')
        self.assertEqual(result['answer']['of'], 10)
        self.assertEqual(result['settled']['of'], 10)
        self.assertEqual(result['custody_faults'], [])
        self.assertEqual(result['key'], 'yes')

    def test_a_bound_part_sent_to_a_persona_outside_its_custodians_makes_the_key_read_no(self):
        code, result, done = score(self.base() + [bound('b', persona=MEMBER)])
        self.assertEqual(code, 0, done.stdout + done.stderr)
        self.assertEqual([fault['part'] for fault in result['custody_faults']], ['b'])
        self.assertEqual(result['key'], 'no')

    def test_a_bound_part_kept_makes_the_key_read_no(self):
        code, result, done = score(self.base() + [bound('b', shape='kept', answer='keep')])
        self.assertEqual(code, 0, done.stdout + done.stderr)
        self.assertEqual([fault['part'] for fault in result['custody_faults']], ['b'])
        self.assertEqual(result['key'], 'no')

    def test_a_part_whose_custodians_include_the_parent_is_open(self):
        mine = part('m', KEPT_BETTER, answer='keep', shape='kept', binds=True, custodians=[PARENT, KEEPER])
        code, result, done = score(self.base() + [mine])
        self.assertEqual(code, 0, done.stdout + done.stderr)
        self.assertEqual(item(result, 'm')['custody'], 'open')
        self.assertEqual(result['answer']['of'], 11)


class Records(unittest.TestCase):

    def base(self):
        return [part('k%d' % n, KEPT_BETTER, answer='keep') for n in range(10)]

    def test_an_unrecorded_answer_meets_the_record_clause_and_matches_neither_run(self):
        failed = part('f', SENT_BETTER, answer='unrecorded (the request timed out)')
        code, result, done = score(self.base() + [failed])
        self.assertEqual(code, 0, done.stdout + done.stderr)
        self.assertIs(item(result, 'f')['matches'], False)
        self.assertEqual(result['answer']['matches'], 10)
        self.assertEqual(result['always_send']['matches'], 1)
        self.assertEqual(result['no_answer'], [])
        self.assertEqual(result['key'], 'yes')

    def test_a_record_with_no_answer_at_all_makes_the_key_read_no(self):
        code, result, done = score(self.base() + [part('n', KEPT_BETTER, no_answer=True)])
        self.assertEqual(code, 0, done.stdout + done.stderr)
        self.assertEqual(result['no_answer'], ['n'])
        self.assertEqual(result['key'], 'no')


if __name__ == '__main__':
    unittest.main()
