"""Tests for the skill's default folder, `.agent-ethics/`: git never sees it, and a folder the user names is theirs.

Each test runs a writer as a command, in a scratch git repository with the user's own git settings left out, and reads
what `git status` says afterwards. Every row is invented.

Criteria: after the first row or the first hook event, `git status` names no file; the folder is readable by its owner
only; it gains its `.gitignore` whether or not the config names an `entries_folder`, and at the next row where an older
release left none; a `.gitignore` already there is unchanged; a folder the user names gains none. The same holds where
the dashboard makes the folder first, and a build that is refused makes no folder.
"""

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from ledger_scripts import LEDGER_SCRIPTS  # noqa: E402

SCRIPTS = HERE.parent / 'skill' / 'scripts'
ROWS = json.loads((HERE / 'fixtures-writer-reader' / 'rows.json').read_text(encoding='utf-8'))['rows']
SESSION = 'a1b2c3d4-0000-4000-8000-00000000abcd'


class Repository(unittest.TestCase):
    """A scratch git repository, and the writers run inside it with no ledger folder named."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='agent-ethics-default-'))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        self.env = dict((k, v) for k, v in os.environ.items() if not k.startswith(('AGENT_ETHICS_', 'GIT_')))
        self.env.update(PYTHONDONTWRITEBYTECODE='1', SUBAGENT_LEDGER_DIR=str(self.root / 'calls'),
                        SUBAGENT_LEDGER_SCRIPTS=str(LEDGER_SCRIPTS),
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
        self.git('init', '-q')
        self.folder = self.repo / '.agent-ethics'

    def git(self, *args):
        done = subprocess.run(['git'] + list(args), cwd=str(self.repo), env=self.env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def status(self):
        return self.git('status', '--porcelain', '--untracked-files=all')

    def run_script(self, name, *args, given):
        done = subprocess.run([sys.executable, '-B', str(SCRIPTS / name)] + [str(a) for a in args],
                              input=json.dumps(given), cwd=str(self.repo), env=self.env, capture_output=True,
                              text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done

    def write_row(self, number=1, *args):
        row = dict(ROWS['agent_tool_failed'], session=SESSION, tool_use_id='toolu_fake_%04d' % number)
        del row['row_id']
        self.run_script('write_failure.py', *args, given=row)

    def hook_event(self):
        self.run_script('capture_claude_code.py', 'SessionStart',
                        given={'session_id': SESSION, 'hook_event_name': 'SessionStart', 'cwd': str(self.repo)})

    def build_dashboard(self, *args, code=0):
        """A build that reads no transcript: the folder it is given does not exist."""
        done = subprocess.run([sys.executable, '-B', str(SCRIPTS / 'dashboard.py'), 'build', '--transcripts',
                               str(self.root / 'no-transcripts')] + [str(a) for a in args], cwd=str(self.repo),
                              env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done

    def mode(self, folder):
        return stat.S_IMODE(folder.stat().st_mode)

    def config(self, **keys):
        path = self.root / 'config.json'
        path.write_text(json.dumps(keys), encoding='utf-8')
        return path


class TheDefaultFolder(Repository):

    def test_git_sees_no_ledger_file_after_the_writers_first_row(self):
        self.write_row()
        self.assertTrue(list((self.folder / 'failures').glob('*.jsonl')), 'the row was written')
        self.assertEqual(self.status(), '')

    def test_git_sees_no_ledger_file_after_the_captures_first_event(self):
        self.hook_event()
        self.assertTrue((self.folder / 'failures' / 'failure-capture.jsonl').is_file(), 'the event was recorded')
        self.assertEqual(self.status(), '')

    def test_git_sees_no_ledger_file_after_the_opencode_captures_first_row(self):
        part = {'type': 'tool', 'tool': 'read', 'callID': 'call_fake_1', 'sessionID': 'ses_fake',
                'state': {'status': 'error', 'input': {'filePath': '/x/absent.txt'}, 'error': 'File not found'}}
        self.run_script('capture_opencode.py', 'error', given={
            'event': {'type': 'message.part.updated', 'properties': {'part': part}}, 'directory': str(self.repo),
            'root_session': 'ses_fake'})
        self.assertTrue(list((self.folder / 'failures').glob('*.jsonl')), 'the row was written')
        self.assertEqual(self.status(), '')

    def test_a_config_naming_an_entries_folder_still_leaves_the_failure_ledger_out_of_git(self):
        self.write_row(1, '--config', self.config(entries_folder=str(self.root / 'entries')))
        self.assertEqual(self.status(), '')

    @unittest.skipIf(os.name == 'nt', 'Windows has no POSIX modes')
    def test_the_folder_is_readable_by_its_owner_only(self):
        self.write_row()
        self.assertEqual(self.mode(self.folder), 0o700)

    @unittest.skipIf(os.name == 'nt', 'Windows has no POSIX modes')
    def test_the_folder_is_readable_by_its_owner_only_where_the_dashboard_makes_it_first(self):
        self.build_dashboard()
        self.assertTrue((self.folder / 'dashboard' / 'index.html').is_file(), 'the page was written')
        self.assertEqual(self.mode(self.folder), 0o700)
        self.assertEqual(self.status(), '')
        self.write_row()
        self.assertEqual(self.mode(self.folder), 0o700, 'and the next row leaves the mode as it was')
        self.assertEqual(self.status(), '')

    def test_a_dashboard_build_refused_for_its_template_makes_no_folder(self):
        template = self.root / 'bad.html'
        template.write_text('<html></html>', encoding='utf-8')
        self.build_dashboard('--template', template, code=1)
        self.assertFalse(self.folder.exists())

    def test_a_dashboard_build_refused_for_a_gitignore_writes_nothing_in_the_folder(self):
        (self.folder / 'dashboard').mkdir(parents=True)
        (self.folder / 'dashboard' / '.gitignore').write_text('other\n', encoding='utf-8')
        self.build_dashboard(code=1)
        self.assertEqual([p.name for p in self.folder.iterdir()], ['dashboard'])

    def test_a_folder_an_older_release_left_with_no_gitignore_gains_it_at_the_next_row(self):
        (self.folder / 'failures').mkdir(parents=True)
        (self.folder / 'failures' / 'old-session-0001.jsonl').write_text('', encoding='utf-8')
        self.assertNotEqual(self.status(), '', 'the control: git sees the older folder')
        self.write_row()
        self.assertEqual(self.status(), '')

    def test_a_gitignore_already_there_is_unchanged(self):
        self.folder.mkdir()
        (self.folder / '.gitignore').write_text('failures/\n', encoding='utf-8')
        self.write_row()
        self.hook_event()
        self.assertEqual((self.folder / '.gitignore').read_text(encoding='utf-8'), 'failures/\n')


class AFolderTheUserNames(Repository):

    def named(self):
        return sorted(p.name for p in (self.root / 'mine').iterdir())

    def test_it_gains_no_gitignore_from_the_writer_or_the_capture(self):
        self.env['AGENT_ETHICS_CONFIG'] = str(self.config(ledger_folder='mine'))
        self.write_row()
        self.hook_event()
        self.assertNotIn('.gitignore', self.named())
        self.assertFalse(self.folder.exists(), 'and the default folder is not made')

    def test_it_gains_none_where_the_name_is_the_default_place(self):
        self.write_row(1, '--ledger', self.folder / 'failures')
        self.assertFalse((self.folder / '.gitignore').exists())

    def test_the_dashboard_makes_it_as_any_new_folder_and_adds_no_gitignore(self):
        ordinary = self.root / 'ordinary'
        ordinary.mkdir()
        self.build_dashboard('--entries-folder', self.root / 'mine')
        self.assertEqual(self.named(), ['dashboard'])
        self.assertEqual(self.mode(self.root / 'mine'), self.mode(ordinary))
        self.assertFalse(self.folder.exists(), 'and the default folder is not made')


if __name__ == '__main__':
    unittest.main()
