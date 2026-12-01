"""The return check by hand: return_check.py given a call id and the member's report as a file, where no hook runs,
gives the four results the hook run gives on the same report, and writes nothing.

Each test builds its own world (world.py), dispatches a member and hands back a report through the ledger's wrapper,
as the harness runs it. It then keeps the same report as a file and runs return_check.py by hand on the member's call,
and compares the two runs' four results, each less its id, which every run draws afresh. The ledger folder is read
before and after the run by hand: it must hold the same files with the same bytes.

Run from the skill's folder:  python3 -m unittest discover -s tests
"""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import world
from world import BAD_FRONT, GOOD_FRONT, report


def without_ids(checks):
    return [dict((k, v) for k, v in item.items() if k != 'id') for item in checks]


def folder_state(folder):
    """{relative path: SHA-256} of every file under `folder`."""
    return dict((str(path.relative_to(folder)), hashlib.sha256(path.read_bytes()).hexdigest())
                for path in sorted(Path(folder).rglob('*')) if path.is_file())


class ByHand(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='return-check-by-hand-'))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.w = world.World(self.tmp)
        self.w.start()

    def hook_run(self, member, message):
        """The witness line's run of the hand-back of `message`, through the ledger's wrapper."""
        self.w.handback(member, message)
        return self.w.runs(self.w.witnesses(member, 'PreToolUse')[-1])[-1]

    def by_hand(self, call_id, message, *extra):
        """(exit code, the printed object) of return_check.py run by hand on the call `call_id`, its report
        `message`."""
        kept = self.tmp / ('report-%s.md' % call_id)
        kept.write_text(message, encoding='utf-8')
        before = folder_state(self.w.ledger)
        done = subprocess.run([sys.executable, str(world.RETURN_CHECK), '--call', call_id, '--report',
                               str(kept), '--ledger', str(self.w.ledger), '--session', world.SESSION] + list(extra),
                              capture_output=True, text=True, env=self.w.env(), cwd=str(self.w.repo), timeout=120)
        self.assertEqual(folder_state(self.w.ledger), before, 'the check by hand wrote to the ledger folder')
        return done.returncode, (json.loads(done.stdout) if done.stdout.strip() else done.stderr)

    def assertSame(self, hooked, code, printed):
        self.assertEqual(code, 0, printed)
        self.assertEqual(len(printed['checks']), 4, printed)
        self.assertEqual(without_ids(printed['checks']), without_ids(hooked['checks']))
        self.assertEqual(printed['key'], hooked['key'])
        self.assertEqual(printed['sha256'], hooked['sha256'])
        self.assertEqual(printed['report'], 'report file')
        self.assertIs(printed['refuse'], False)

    def test_a_writers_report_gives_the_hook_runs_four_results(self):
        m = self.w.member('writer', ['docs/'])
        self.w.dispatch(m)
        m.write('docs/good.md', GOOD_FRONT)
        m.write('docs/bad.md', BAD_FRONT)
        message = report('docs/good.md', 'docs/bad.md', 'docs/missing.md')
        hooked = self.hook_run(m, message)
        self.assertEqual([c['result'] for c in hooked['checks']], ['fail', 'fail', 'pass', 'pass'], hooked)
        code, printed = self.by_hand(m.call_id, message, '--cwd', str(m.root), '--scratchpad', str(self.w.scratchpad))
        self.assertSame(hooked, code, printed)

    def test_a_read_only_members_report_gives_the_hook_runs_four_results_from_its_transcripts_folder(self):
        m = self.w.member('reader', None)
        m.rows[0]['cwd'] = str(m.root)  # the working folder the harness records on each transcript row
        m.flush()
        self.w.dispatch(m)
        m.write('docs/meddled.md', GOOD_FRONT)
        m.write('notes.txt', 'scratch\n', path=self.w.scratchpad / 'notes.txt')
        message = report('docs/meddled.md')
        hooked = self.hook_run(m, message)
        self.assertEqual([c['result'] for c in hooked['checks']], ['fail', 'pass', 'pass', 'fail'], hooked)
        code, printed = self.by_hand(m.call_id, message, '--scratchpad', str(self.w.scratchpad))
        self.assertSame(hooked, code, printed)

    def test_empty_a_call_nothing_names_gives_four_results_each_saying_why_and_no_member(self):
        code, printed = self.by_hand('toolu_nobody', report())
        self.assertEqual(code, 0, printed)
        self.assertEqual([c['check'] for c in printed['checks']], [1, 2, 3, 4], printed)
        self.assertEqual(printed['key']['member'], 'unrecorded (no member brief)')
        self.assertIn("neither the session's records nor a meta file give the call toolu_nobody an agent id",
                      printed['checks'][3]['reason'])

    def test_a_report_file_that_cannot_be_read_exits_1(self):
        m = self.w.member('lost', None)
        done = subprocess.run([sys.executable, str(world.RETURN_CHECK), '--call', m.call_id, '--report',
                               str(self.tmp / 'no-such-report.md'), '--ledger', str(self.w.ledger), '--session',
                               world.SESSION], capture_output=True, text=True, env=self.w.env(), timeout=60)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn('could not be read', done.stderr)


if __name__ == '__main__':
    unittest.main()
