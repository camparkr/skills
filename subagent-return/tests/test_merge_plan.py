"""The merge plan reaches only passed worktrees, and never a path another session changed after the baseline.
Where commit_without_asking is on, as most cases here set it, it lists the paths that may come home without
asking; where it is off, as the public default leaves it, it lists none and names the setting as the reason.

The plan is read-only: it says which paths may come home without asking, which need the parent to ask, and that a
merge is committed by path and never pushed. Merging and committing stay the parent's acts. They were committed before
the plan existed, and each failed then.

Run from the skill's folder:  python3 -m unittest discover -s tests
"""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import world
from world import BAD_FRONT, GOOD_FRONT, report


class MergePlan(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='return-merge-'))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.w = world.World(self.tmp, top={'commit_without_asking': True})
        self.w.start()

    def plan(self, member):
        done = subprocess.run([sys.executable, str(world.MERGE_PLAN), '--call', member.call_id,
                               '--worktree', str(member.root), '--main', str(self.w.repo), '--session', world.SESSION,
                               '--ledger', str(self.w.ledger)], capture_output=True, text=True, env=self.w.env(),
                              timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def finish(self, member, *claims):
        self.w.handback(member, report(*claims))
        self.w.stop(member)

    def test_empty_a_worktree_whose_member_wrote_nothing_merges_nothing(self):
        m = self.w.member('idle', ['docs/'])
        self.w.dispatch(m)
        self.finish(m)
        plan = self.plan(m)
        self.assertEqual((plan['merge'], plan['ask'], plan['ask_all']), ([], [], None))

    def test_a_passed_worktree_on_unchanged_paths_is_merged_by_path_and_not_pushed(self):
        m = self.w.member('ready', ['docs/'])
        self.w.dispatch(m)
        m.write('docs/ready.md', GOOD_FRONT)
        self.finish(m, 'docs/ready.md')
        plan = self.plan(m)
        self.assertEqual((plan['merge'], plan['ask']), (['docs/ready.md'], []))
        self.assertIn('by path', plan['commit'])
        self.assertIn('never', plan['push'])

    def test_the_planner_s_passed_plan_folder_is_merged_by_path(self):
        m = self.w.planner('plan-p1', ['plans/p1/'])
        self.w.dispatch(m)
        m.shell("mkdir -p plans/p1 && printf '{}' > plans/p1/plan-p1.json && printf 'part\\n' > plans/p1/part-m1.txt")
        self.finish(m, 'plans/p1/plan-p1.json', 'plans/p1/part-m1.txt')
        plan = self.plan(m)
        self.assertEqual((plan['merge'], plan['ask'], plan['ask_all']),
                         (['plans/p1/part-m1.txt', 'plans/p1/plan-p1.json'], [], None))

    def test_likeness_a_path_another_session_changed_after_the_baseline_is_not_merged_and_the_parent_asks(self):
        m = self.w.member('raced', ['docs/'])
        self.w.dispatch(m)
        m.write('docs/existing.md', GOOD_FRONT + '\nThe member\'s edit.\n')
        m.write('docs/own.md', GOOD_FRONT)
        self.finish(m, 'docs/existing.md', 'docs/own.md')
        (self.w.repo / 'docs' / 'existing.md').write_text(GOOD_FRONT + '\nA peer\'s edit.\n', encoding='utf-8')
        plan = self.plan(m)
        self.assertEqual(plan['merge'], ['docs/own.md'])
        self.assertEqual([a['path'] for a in plan['ask']], ['docs/existing.md'])
        self.assertIn('changed it after the baseline', plan['ask'][0]['why'])

    def test_likeness_a_worktree_with_a_not_checkable_result_has_its_merge_asked_for(self):
        self.w.configure(settings={'validator': ''})
        m = self.w.member('unchecked', ['docs/'])
        self.w.dispatch(m)
        m.write('docs/unchecked.md', GOOD_FRONT)
        self.finish(m, 'docs/unchecked.md')
        plan = self.plan(m)
        self.assertEqual(plan['merge'], [])
        self.assertIn('not_checkable', plan['ask_all'])

    def test_likeness_a_worktree_with_an_unrecorded_result_has_its_merge_asked_for(self):
        m = self.w.member('gap', ['docs/'])
        self.w.dispatch(m)
        m.write('docs/gap.md', GOOD_FRONT)
        self.w.handback(m, report('docs/gap.md'))
        # The stop's wrapper never ran its check (killed, as in the dry run): the capture alone writes the return,
        # and with the stop check switched on the stop's entry reads unrecorded.
        m.closing()
        payload = m.base('SubagentStop')
        payload.update(stop_hook_active=False, agent_transcript_path=str(m.lane), last_assistant_message=world.CLOSING,
                       background_tasks=[{'id': m.agent, 'type': 'subagent'}])
        subprocess.run([sys.executable, str(world.LEDGER_SCRIPTS / 'capture_claude_code.py'), 'SubagentStop',
                        '--ledger', str(self.w.ledger)], input=json.dumps(payload), capture_output=True, text=True,
                       env=self.w.env(), cwd=str(m.root), timeout=60, check=True)
        found = self.w.returns(m)[0]['check_results']
        self.assertIn('unrecorded (no check result when the return was written)', found)
        plan = self.plan(m)
        self.assertEqual(plan['merge'], [])
        self.assertIn('unrecorded', plan['ask_all'])

    def test_likeness_a_failed_worktree_has_its_merge_asked_for(self):
        m = self.w.member('failed', ['docs/'])
        self.w.dispatch(m)
        m.write('docs/failed.md', BAD_FRONT)
        self.finish(m, 'docs/failed.md')
        plan = self.plan(m)
        self.assertEqual(plan['merge'], [])
        self.assertIn('check 2 fail', plan['ask_all'])

    def test_a_passed_shell_using_writer_is_merged_like_any_passed_writer(self):
        m = self.w.member('shelly', ['src/'])
        self.w.dispatch(m)
        m.shell("printf 'print(5)\\n' > src/shelly.py")
        self.finish(m, 'src/shelly.py')
        plan = self.plan(m)
        self.assertEqual((plan['merge'], plan['ask_all']), (['src/shelly.py'], None))

    def plan_run(self, member, *ledger):
        """(exit code, standard error) of the merge plan run from the main checkout, with `ledger` as --ledger."""
        done = subprocess.run([sys.executable, str(world.MERGE_PLAN), '--call', member.call_id, '--worktree',
                               str(member.root), '--session', world.SESSION] + [a for l in ledger for a in (
                                   '--ledger', str(l))], capture_output=True, text=True, env=self.w.env(),
                              cwd=str(self.w.repo), timeout=60)
        return done.returncode, done.stderr

    def test_with_ledger_left_out_and_no_ledger_file_for_the_session_there_it_cannot_run_and_names_ledger(self):
        m = self.passed('lost')
        code, said = self.plan_run(m)
        self.assertEqual(code, 2, said)
        self.assertIn('--ledger', said)
        self.assertIn('.subagent-ledger', said)
        self.assertNotIn('no dispatch record', said)

    def test_likeness_a_ledger_folder_holding_no_file_for_the_session_cannot_run_and_the_right_one_plans(self):
        m = self.passed('found')
        empty = self.tmp / 'another-ledger'
        empty.mkdir()
        code, said = self.plan_run(m, empty)
        self.assertEqual(code, 2, said)
        self.assertIn(str(empty), said)
        code, said = self.plan_run(m, self.w.ledger)
        self.assertEqual(code, 0, said)

    def passed(self, name):
        m = self.w.member(name, ['docs/'])
        self.w.dispatch(m)
        m.write('docs/%s.md' % name, GOOD_FRONT)
        self.finish(m, 'docs/%s.md' % name)
        return m

    def test_commit_without_asking_on_the_plan_commits_by_path_without_asking(self):
        plan = self.plan(self.passed('on'))
        self.assertEqual(plan['merge'], ['docs/on.md'])
        self.assertEqual(plan['commit'], 'by path, without asking')

    def test_commit_without_asking_off_lists_no_path_to_bring_in_without_asking_and_names_the_setting(self):
        self.w.top.pop('commit_without_asking')
        self.w.configure()
        plan = self.plan(self.passed('off'))
        self.assertEqual(plan['merge'], [])
        self.assertEqual([a['path'] for a in plan['ask']], ['docs/off.md'])
        self.assertIn('commit_without_asking', plan['ask'][0]['why'])
        self.assertIn('commit_without_asking', plan['ask_all'])
        self.assertIn('ask', plan['commit'])
        self.assertIn('never', plan['push'])

    def test_commit_without_asking_off_keeps_the_reasons_given_today_beside_the_setting(self):
        self.w.top['commit_without_asking'] = 'true'
        self.w.configure()
        m = self.w.member('raced', ['docs/'])
        self.w.dispatch(m)
        m.write('docs/existing.md', GOOD_FRONT + '\nThe member\'s edit.\n')
        self.finish(m, 'docs/existing.md')
        (self.w.repo / 'docs' / 'existing.md').write_text(GOOD_FRONT + '\nA peer\'s edit.\n', encoding='utf-8')
        plan = self.plan(m)
        self.assertEqual(plan['merge'], [])
        self.assertIn('changed it after the baseline', plan['ask'][0]['why'])
        self.assertIn('commit_without_asking', plan['ask'][0]['why'])


if __name__ == '__main__':
    unittest.main()
