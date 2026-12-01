"""Tests for worktree_check.py: before a writer's dispatch, each write-set file's state in the main checkout is
compared with its state at the commit the worktree will branch from, and the dispatch is refused with the reason where
they differ or where the write set spans two repositories.

Each test builds its own repositories in a temporary folder: a seed, a bare remote cloned from it, and the main
checkout cloned from the remote, so the remote's default branch is known. Nothing outside the temporary folder is
written; that is proved before anything runs.

Run from the skill's folder:  python3 -m unittest discover -s tests
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / 'skill' / 'scripts' / 'worktree_check.py'
GIT_ENV = {'GIT_AUTHOR_NAME': 'Test', 'GIT_AUTHOR_EMAIL': 'test@example.invalid', 'GIT_COMMITTER_NAME': 'Test',
           'GIT_COMMITTER_EMAIL': 'test@example.invalid', 'GIT_CONFIG_GLOBAL': os.devnull,
           'GIT_CONFIG_NOSYSTEM': '1'}


def env():
    out = dict(os.environ)
    for name in ('SUBAGENT_LEDGER_DIR', 'SUBAGENT_LEDGER_SCRIPTS'):
        out.pop(name, None)
    out.update(GIT_ENV)
    return out


def git(folder, *arguments):
    done = subprocess.run(['git', '-C', str(folder)] + list(arguments), capture_output=True, text=True, env=env())
    if done.returncode != 0:
        raise AssertionError('git %s: %s' % (' '.join(arguments), done.stderr))
    return done.stdout


class WorktreeCheckTests(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        # Where every write lands, proved before anything runs: inside this test's own temporary folder.
        self.assertTrue(str(self.tmp.resolve()).startswith(str(Path(tempfile.gettempdir()).resolve())))
        seed = self.tmp / 'seed'
        seed.mkdir()
        git(seed, 'init', '-q', '-b', 'main')
        (seed / 'src').mkdir()
        (seed / 'src' / 'a.py').write_text('a = 1\n', encoding='utf-8')
        (seed / 'docs').mkdir()
        (seed / 'docs' / 'x.md').write_text('# x\n', encoding='utf-8')
        (seed / '.gitignore').write_text('*.log\n', encoding='utf-8')
        git(seed, 'add', '.')
        git(seed, 'commit', '-q', '-m', 'seed')
        subprocess.run(['git', 'clone', '-q', '--bare', str(seed), str(self.tmp / 'remote.git')], check=True,
                       env=env())
        self.main = self.tmp / 'main'
        subprocess.run(['git', 'clone', '-q', str(self.tmp / 'remote.git'), str(self.main)], check=True, env=env())
        self.briefs = self.tmp / 'briefs'
        self.briefs.mkdir()

    def tearDown(self):
        shutil.rmtree(str(self.tmp), ignore_errors=True)

    def brief(self, *write_set):
        path = self.briefs / ('brief-%d.md' % len(list(self.briefs.iterdir())))
        path.write_text('---\nmember: m1\nattempt: 1\n---\n\nThe task.\n\n## Write set\n\n%s\n\n## What your work is '
                        'checked for\n\nThe instruction.\n' % '\n'.join(write_set), encoding='utf-8')
        return path

    def check(self, brief, base=None, repository=None, ledger=None, worktree=None):
        arguments = ['--brief', str(brief), '--repository', str(repository or self.main)]
        if base:
            arguments += ['--base', base]
        if worktree:
            arguments += ['--worktree', str(worktree)]
        if ledger:
            arguments += ['--ledger', str(ledger)]
        done = subprocess.run([sys.executable, str(SCRIPT)] + arguments, capture_output=True, text=True, env=env(),
                              timeout=60)
        try:
            out = json.loads(done.stdout)
        except ValueError:
            self.fail('no JSON on stdout (exit %s): %s %s' % (done.returncode, done.stdout, done.stderr))
        return done.returncode, out

    def test_an_unchanged_write_set_passes_on_the_default_base_local_head(self):
        code, out = self.check(self.brief('src/a.py', 'docs/'))
        self.assertEqual(code, 0, out)
        self.assertFalse(out['refuse'])
        self.assertEqual(out['base']['setting'], 'head')
        self.assertEqual(out['base']['ref'], 'HEAD')
        self.assertEqual(out['differences'], [])

    def test_an_unchanged_write_set_passes_on_the_remote_default_branch(self):
        code, out = self.check(self.brief('src/a.py', 'docs/'), base='remote')
        self.assertEqual(code, 0, out)
        self.assertFalse(out['refuse'])
        self.assertEqual(out['base']['setting'], 'remote')
        self.assertEqual(out['base']['ref'], 'origin/HEAD')
        self.assertEqual(out['differences'], [])

    def test_empty_a_writer_whose_write_set_names_no_existing_file_is_passed(self):
        code, out = self.check(self.brief('src/new_module.py', 'reports/'))
        self.assertEqual(code, 0, out)
        self.assertFalse(out['refuse'])

    def test_likeness_a_file_committed_locally_and_not_pushed_is_refused_on_the_remote_default_branch(self):
        (self.main / 'src' / 'a.py').write_text('a = 2\n', encoding='utf-8')
        git(self.main, 'commit', '-q', '-am', 'local only')
        code, out = self.check(self.brief('src/a.py'), base='remote')
        self.assertEqual(code, 1, out)
        self.assertTrue(out['refuse'])
        self.assertIn('src/a.py', out['reason'])
        self.assertIn('origin/HEAD', out['reason'])
        # Control: on the default base, local HEAD, the same file passes.
        code, out = self.check(self.brief('src/a.py'))
        self.assertEqual(code, 0, out)
        self.assertEqual(out['base']['ref'], 'HEAD')

    def test_likeness_a_file_changed_and_not_committed_is_refused_with_the_reason(self):
        (self.main / 'src' / 'a.py').write_text('a = 3\n', encoding='utf-8')
        code, out = self.check(self.brief('src/a.py'), base='head')
        self.assertEqual(code, 1, out)
        self.assertIn('src/a.py', out['reason'])
        self.assertIn('commit', out['reason'])
        self.assertEqual([d['path'] for d in out['differences']], ['src/a.py'])

    def test_an_untracked_file_under_a_write_set_folder_is_refused(self):
        (self.main / 'src' / 'b.py').write_text('b = 1\n', encoding='utf-8')
        code, out = self.check(self.brief('src/'), base='head')
        self.assertEqual(code, 1, out)
        self.assertEqual([d['path'] for d in out['differences']], ['src/b.py'])

    def test_an_ignored_file_under_a_write_set_folder_is_not_compared(self):
        (self.main / 'src' / 'debug.log').write_text('noise\n', encoding='utf-8')
        code, out = self.check(self.brief('src/'), base='head')
        self.assertEqual(code, 0, out)

    def test_a_file_deleted_and_not_committed_is_refused(self):
        (self.main / 'docs' / 'x.md').unlink()
        code, out = self.check(self.brief('docs/x.md'), base='head')
        self.assertEqual(code, 1, out)
        self.assertEqual(out['differences'][0]['main'], 'absent')

    def test_a_write_set_spanning_two_repositories_is_refused(self):
        nested = self.main / 'vendor' / 'lib'
        nested.mkdir(parents=True)
        git(nested, 'init', '-q')
        code, out = self.check(self.brief('src/a.py', 'vendor/lib/x.py'), base='head')
        self.assertEqual(code, 1, out)
        self.assertIn('two repositories', out['reason'])
        self.assertIn('vendor/lib/x.py', out['reason'])

    def test_a_write_set_path_given_absolute_or_leaving_the_repository_is_refused(self):
        code, out = self.check(self.brief(str(self.main / 'src' / 'a.py')), base='head')
        self.assertEqual(code, 1, out)
        code, out = self.check(self.brief('../seed/src/a.py'), base='head')
        self.assertEqual(code, 1, out)
        self.assertIn('leaves the repository', out['reason'])

    def test_a_read_only_member_is_not_checked(self):
        code, out = self.check(self.brief('none'))
        self.assertEqual(code, 0, out)
        self.assertIn('not a writer', out['reason'])

    def test_a_base_that_cannot_be_read_is_refused(self):
        lone = self.tmp / 'lone'
        lone.mkdir()
        git(lone, 'init', '-q', '-b', 'main')
        (lone / 'a.py').write_text('a = 1\n', encoding='utf-8')
        git(lone, 'add', '.')
        git(lone, 'commit', '-q', '-m', 'lone')
        code, out = self.check(self.brief('a.py'), repository=lone, base='remote')
        self.assertEqual(code, 1, out)
        self.assertIn('cannot be read', out['reason'])
        self.assertIn('origin/HEAD', out['reason'])
        self.assertIn('pass --base head', out['reason'])
        # Control: the default base, local HEAD, reads in a repository with no remote.
        code, out = self.check(self.brief('a.py'), repository=lone)
        self.assertEqual(code, 0, out)

    def test_the_old_name_default_is_refused_as_an_argument(self):
        # --base default named the remote's branch, not the default, so it is renamed remote and the old name goes.
        code, out = self.check(self.brief('src/a.py'), base='default')
        self.assertEqual(code, 1, out)
        self.assertEqual(out, {'error': 'the arguments could not be read'})
        # Control: the new name reads the same base the old one did.
        code, out = self.check(self.brief('src/a.py'), base='remote')
        self.assertEqual(code, 0, out)
        self.assertEqual(out['base']['ref'], 'origin/HEAD')

    def test_an_unreadable_local_head_is_refused_without_the_hint_to_pass_it(self):
        empty = self.tmp / 'empty'
        empty.mkdir()
        git(empty, 'init', '-q', '-b', 'main')
        code, out = self.check(self.brief('a.py'), repository=empty)
        self.assertEqual(code, 1, out)
        self.assertIn('branch from, HEAD, cannot be read', out['reason'])
        self.assertNotIn('pass --base head', out['reason'])

    # -- A worktree the parent made, compared at the commit it branches from (dry run 21, H4) ---------------------

    def parent_worktree(self, change=None):
        """A worktree the parent made on a branch of its own, with a commit changing src/a.py where `change` is set."""
        folder = self.tmp / 'wt-ahead'
        git(self.main, 'worktree', 'add', '-q', '-b', 'ahead', str(folder), 'HEAD')
        if change:
            (folder / 'src' / 'a.py').write_text(change, encoding='utf-8')
            git(folder, 'commit', '-q', '-am', 'ahead of the main checkout')
        return folder

    def test_a_worktree_the_parent_made_ahead_of_the_main_checkout_is_compared_at_its_own_commit(self):
        folder = self.parent_worktree(change='a = 9\n')
        code, out = self.check(self.brief('src/a.py'), worktree=folder)
        self.assertEqual(code, 1, out)
        self.assertTrue(out['refuse'])
        self.assertEqual(out['base']['setting'], 'worktree')
        self.assertEqual(out['base']['commit'], git(folder, 'rev-parse', 'HEAD').strip())
        self.assertEqual([d['path'] for d in out['differences']], ['src/a.py'])

    def test_likeness_the_same_worktree_on_local_head_passes_and_the_main_checkout_alone_cannot_see_it(self):
        folder = self.parent_worktree(change='a = 9\n')
        code, out = self.check(self.brief('src/a.py'))
        self.assertEqual(code, 0, out)
        clean = self.tmp / 'wt-level'
        git(self.main, 'worktree', 'add', '-q', '-b', 'level', str(clean), 'HEAD')
        code, out = self.check(self.brief('src/a.py'), worktree=clean)
        self.assertEqual(code, 0, out)
        self.assertEqual(out['base']['setting'], 'worktree')

    # -- The setting commit_without_asking (amendment 3): off unless it holds true ---------------------------------

    def ledger(self, **settings):
        """A ledger folder whose config.json holds `settings`, or none where none is given."""
        folder = self.tmp / ('ledger-%d' % len(list(self.tmp.glob('ledger-*'))))
        folder.mkdir()
        if settings:
            (folder / 'config.json').write_text(json.dumps(settings), encoding='utf-8')
        return folder

    def refusal(self, ledger):
        (self.main / 'src' / 'a.py').write_text('a = 4\n', encoding='utf-8')
        code, out = self.check(self.brief('src/a.py'), ledger=ledger)
        self.assertEqual(code, 1, out)
        self.assertTrue(out['refuse'])
        return out['reason']

    def test_commit_without_asking_off_by_default_the_refusal_tells_the_parent_to_ask_before_it_commits(self):
        reason = self.refusal(self.ledger())
        self.assertIn('ask the user before you commit', reason)
        self.assertNotIn('Commit each write-set file you have changed, by path, before the dispatch', reason)

    def test_commit_without_asking_on_the_refusal_tells_the_parent_to_commit_by_path(self):
        reason = self.refusal(self.ledger(commit_without_asking=True))
        self.assertIn('Commit each write-set file you have changed, by path, before the dispatch', reason)
        self.assertNotIn('ask the user before you commit', reason)

    def test_commit_without_asking_any_value_but_true_reads_as_off(self):
        for value in ('true', 1, 'yes', None, False):
            with self.subTest(value=value):
                reason = self.refusal(self.ledger(commit_without_asking=value))
                self.assertIn('ask the user before you commit', reason)


if __name__ == '__main__':
    unittest.main()
