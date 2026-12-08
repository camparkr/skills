"""The run's flow from the planner to its dispatched members, end to end, with the plan folder inside the repository.

The planner is a writer: its brief, committed in its plan folder, names that folder as its write set, and it runs in
a worktree of its own. There it writes its part files, the members' briefs (brief.py) and the plan file (plan.py
--main) by shell, and its proposal by Write. Its check 4 reads its worktree's changes and passes; its merge plan
brings the folder home, where it is committed by path. The plan names each brief where it now stands in the main
checkout, and the members are dispatched from those briefs and their checks pass. close.py closes the plan in the
repository, and once that change is committed the next plan.py finds it as the last closed plan of its pattern.

The parent's and members' hooks run as the return skill's own tests run them, through the ledger's wrapper, in the
return skill's test world (its tests/world.py, beside this skill's tests). decide.py is not run: it asks a live
model, and writes nothing in the plan folder; no pending triage file stands for the members.

Run from the skill's folder:  python3 -m unittest discover -s tests
"""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / 'skill' / 'scripts'
# The return skill's tests sit beside this skill's in camparkr/skills, and in each layout the move test arranges.
RETURN_TESTS = HERE.parent.parent / 'subagent-return' / 'tests'
sys.path.insert(0, str(RETURN_TESTS))
import world  # noqa: E402  The return skill's test world: a repository, a ledger, transcripts and the wrapper.
from world import GOOD_FRONT, report  # noqa: E402


def git(root, *args):
    return world.git(root, *args)


class PlannerFlow(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='triage-planner-flow-'))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.w = world.World(self.tmp, top={'commit_without_asking': True,
                                            'brief_frontmatter': {'type': 'commission'}})
        self.w.start()
        self.persona = self.tmp / 'personas' / 'builder.md'
        self.persona.parent.mkdir()
        self.persona.write_text(GOOD_FRONT, encoding='utf-8')

    def script(self, name, *arguments, cwd=None):
        done = subprocess.run([sys.executable, str(SCRIPTS / name)] + [str(a) for a in arguments],
                              capture_output=True, text=True, env=self.w.env(), cwd=str(cwd or self.w.repo),
                              timeout=120)
        return done.returncode, done.stdout, done.stderr

    def commit(self, root, *paths):
        git(root, 'add', '--', *paths)
        git(root, 'commit', '-q', '-m', 'commit by path', '--', *paths)

    def results(self, member):
        return self.w.results(self.w.witnesses(member, 'PreToolUse')[-1])

    def dispatched_from(self, name, write_set, brief):
        """A member whose prompt names `brief`, the plan's brief for it."""
        m = self.w.member(name, write_set, brief=False)
        m.brief_path = Path(brief)
        m.prompt = 'Read your brief at %s and do it.' % brief
        m.rows[0]['message']['content'] = m.prompt
        m.flush()
        return m

    def test_the_planner_writes_its_plan_folder_in_its_worktree_and_the_members_run_from_it(self):
        w, repo = self.w, self.w.repo
        # -- The parent: the plan request, and the planner's brief committed in its plan folder ----------------------
        code, out, err = self.script('planner.py', '--ledger', w.ledger, '--session', world.SESSION,
                                     '--effort', 'notes=low', '--effort', 'review=low', '--kind', 'notes=build',
                                     '--kind', 'review=build', '--history', repo / 'plans')
        self.assertEqual(code, 0, err)
        request = json.loads(out)['plan_request']
        folder = 'plans/%s' % request
        brief = repo / folder / 'planner-brief.md'
        brief.parent.mkdir(parents=True)
        brief.write_text('---\ntype: commission\ntitle: The planner\'s brief\n---\n\nPlan request %s: divide the '
                         'work.\n\n## Write set\n\n%s/\n' % (request, folder), encoding='utf-8')
        code, out, err = self.script('worktree_check.py', '--brief', brief, '--repository', repo,
                                     '--ledger', w.ledger)
        self.assertEqual(code, 1, 'an uncommitted brief in the plan folder is not in the worktree: %s' % out)
        self.commit(repo, '%s/planner-brief.md' % folder)
        code, out, err = self.script('worktree_check.py', '--brief', brief, '--repository', repo,
                                     '--ledger', w.ledger)
        self.assertEqual(code, 0, out + err)

        # -- The planner, dispatched as a writer in a worktree of its own --------------------------------------------
        planner = self.dispatched_from('planner', ['%s/' % folder], brief)
        w.dispatch(planner)
        sent = [r for r in w.records() if r.get('record') == 'dispatch' and r.get('call_id') == planner.call_id][-1]
        self.assertIn("planner's own dispatch", sent['member'])
        self.assertEqual(sent['baseline']['commit'], git(repo, 'rev-parse', 'HEAD').strip())
        tree = planner.root
        self.assertNotEqual(tree, repo)
        python = '"%s"' % sys.executable
        reads = repo / 'docs' / 'existing.md'
        planner.shell("printf 'Write docs/m1.md. Read %s.\\n' > %s/body-m1.txt && "
                      "printf 'Review %s and report.\\n' > %s/body-m2.txt" % (reads, folder, reads, folder))
        common_arguments = '--persona builder --persona-file "%s" --kind build --task t-1 --ledger "%s" ' \
                           '--session %s' % (self.persona, w.ledger, world.SESSION)
        planner.shell('%s "%s" --out %s/brief-m1-1.md --member m1 --attempt 1 --body %s/body-m1.txt %s '
                      '--write-set docs/ --repository "%s"' % (python, SCRIPTS / 'brief.py', folder, folder,
                                                               common_arguments, repo))
        planner.shell('%s "%s" --out %s/brief-m2-1.md --member m2 --attempt 1 --body %s/body-m2.txt %s '
                      '--write-set none' % (python, SCRIPTS / 'brief.py', folder, folder, common_arguments))
        proposal = {'task': 't-1', 'members': [
            {'member': 'm1', 'part': 'Write the note.', 'act_kind': 'build', 'persona': 'builder',
             'brief': str(tree / folder / 'brief-m1-1.md'), 'repository': str(repo), 'write_set': ['docs/']},
            {'member': 'm2', 'part': 'Review the page.', 'act_kind': 'build', 'persona': 'builder',
             'brief': str(tree / folder / 'brief-m2-1.md'), 'repository': 'none', 'write_set': 'none'}],
            'parallel': [['m1', 'm2']], 'synthesiser': 'parent'}
        (tree / folder / 'proposal.json').write_text(json.dumps(proposal), encoding='utf-8')
        planner.tool('Write', {'file_path': str(tree / folder / 'proposal.json'), 'content': json.dumps(proposal)})
        planner.shell('%s "%s" --proposal %s/proposal.json --out %s/plan-%s.json --plan-request %s --main "%s" '
                      '--history plans --ledger "%s"' % (python, SCRIPTS / 'plan.py', folder, folder, request,
                                                         request, repo, w.ledger))
        written = sorted('%s/%s' % (folder, p.name) for p in (tree / folder).iterdir() if p.name != 'planner-brief.md')
        found = w.handback(planner, report(*written))
        self.assertIsNone(w.denied(found))
        checks = self.results(planner)
        self.assertEqual([checks[n]['result'] for n in (1, 2, 3, 4)], ['not_applicable', 'pass', 'pass', 'pass'],
                         checks)
        w.stop(planner)

        # -- The parent brings the plan folder home and commits it by path ------------------------------------------
        done = subprocess.run([sys.executable, str(world.MERGE_PLAN), '--call', planner.call_id,
                               '--worktree', str(tree), '--main', str(repo), '--session', world.SESSION,
                               '--ledger', str(w.ledger)],
                              capture_output=True, text=True, env=w.env(), timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        merge = json.loads(done.stdout)
        self.assertEqual((merge['merge'], merge['ask']), (written, []))
        for path in merge['merge']:
            shutil.copyfile(str(tree / path), str(repo / path))
        self.commit(repo, *merge['merge'])
        plan_file = repo / folder / ('plan-%s.json' % request)
        plan = json.loads(plan_file.read_text(encoding='utf-8'))
        briefs = dict((m['member'], m['brief']) for m in plan['members'])
        self.assertEqual(briefs, {'m1': str(repo / folder / 'brief-m1-1.md'),
                                  'm2': str(repo / folder / 'brief-m2-1.md')})
        self.assertTrue(all(Path(p).is_file() for p in briefs.values()))

        # -- The members, dispatched from the plan's briefs ---------------------------------------------------------
        code, out, err = self.script('worktree_check.py', '--brief', briefs['m1'], '--repository', repo,
                                     '--ledger', w.ledger)
        self.assertEqual(code, 0, out + err)
        m1 = self.dispatched_from('m1', ['docs/'], briefs['m1'])
        m2 = self.dispatched_from('m2', None, briefs['m2'])
        for m in (m1, m2):
            w.dispatch(m)
        sent = dict((r['call_id'], r) for r in w.records() if r.get('record') == 'dispatch')
        self.assertEqual((sent[m1.call_id]['member'], sent[m1.call_id]['attempt']), ('m1', 1))
        self.assertEqual((sent[m2.call_id]['member'], sent[m2.call_id]['attempt']), ('m2', 1))
        self.assertIsInstance(sent[m1.call_id]['baseline'], dict)
        m1.write('docs/m1.md', GOOD_FRONT)
        w.handback(m1, report('docs/m1.md'))
        w.handback(m2, report())
        self.assertEqual([self.results(m1)[n]['result'] for n in (1, 2, 3, 4)], ['pass', 'pass', 'pass', 'pass'])
        self.assertEqual([self.results(m2)[n]['result'] for n in (1, 2, 3, 4)],
                         ['not_applicable', 'not_applicable', 'pass', 'pass'])
        for m in (m1, m2):
            w.stop(m)

        # -- Close: the plan in the repository is closed, and the next plan finds it -------------------------------
        code, out, err = self.script('close.py', '--plan', plan_file, '--session', world.SESSION, '--ledger', w.ledger,
                                     '--transcript', w.parent_transcript, '--parent', 'parent')
        self.assertEqual(code, 0, out + err)
        closed = json.loads(out)
        self.assertEqual(closed['plan_file'], str(plan_file))
        self.assertEqual([d['call_id'] for d in closed['dispatches']['planner']], [planner.call_id])
        self.assertEqual(closed['dispatches']['planned'], 2)
        self.assertEqual(closed['dispatches']['dispatched'], 2)
        # The planner's own hop, listed first and marked. This world's parent rows carry no time, so no output of
        # the parent's can be read after a return, and no hop here is cited.
        self.assertEqual(plan['hops'][0], {'from': request, 'to': 'parent', 'kind': 'plan', 'cited': None})
        his = closed['hops'][0]
        self.assertEqual((his['from'], his['kind'], his['cited']), (request, 'plan', False))
        self.assertIn(' M %s/plan-%s.json' % (folder, request), git(repo, 'status', '--porcelain'))
        self.commit(repo, '%s/plan-%s.json' % (folder, request))
        again = dict(proposal, members=[dict(m, brief=briefs[m['member']]) for m in proposal['members']])
        (self.tmp / 'proposal-2.json').write_text(json.dumps(again), encoding='utf-8')
        code, out, err = self.script('plan.py', '--proposal', self.tmp / 'proposal-2.json', '--out',
                                     self.tmp / 'plan-next.json', '--history', repo / 'plans')
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)['history_plan'], str(plan_file))


if __name__ == '__main__':
    unittest.main()
