"""Tests for `delete_records.py`, which deletes whole sessions' records and nothing else.

The records are the dashboard's invented ones, copied into a scratch repository's `.agent-ethics/`: session A has an
entries file and a failure ledger file, B and C an entries file each, and D an entries file damaged on its last line.

Criteria: by default it lists and deletes nothing; with `--delete` it deletes the files it listed and leaves every other
file byte for byte; a session's date is the later of its files' last lines; it deletes no file it cannot read as this
skill's records, and names each one it keeps; it says what remains.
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
SCRIPT = HERE.parent / 'skill' / 'scripts' / 'delete_records.py'
RECORDS = HERE / 'fixtures-dashboard-data' / 'entries'
A, B, C, D = ('%s-0000-4000-8000-00000000000%d' % (c * 4, n) for n, c in enumerate(('a1', 'b2', 'c3', 'd4'), 1))
# Each session's last line: A's is an amendment, later than its last failure row; C's last line names its close alone.
LAST = {A: '2026-10-07T00:00:00Z', B: '2026-10-02T00:00:00Z', C: '2026-10-07T06:00:00Z'}


class DeleteRecords(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='agent-ethics-delete-')).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.repo = self.tmp / 'repo'
        self.repo.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.repo)], check=True)
        self.folder = self.repo / '.agent-ethics'
        shutil.copytree(str(RECORDS), str(self.folder))
        (self.folder / '.gitignore').write_text('*\n', encoding='utf-8')
        (self.folder / 'dashboard').mkdir()
        (self.folder / 'dashboard' / 'index.html').write_text('<html></html>', encoding='utf-8')
        (self.folder / 'failures' / 'failure-capture.jsonl').write_text('{"line": "seen"}\n', encoding='utf-8')

    def run_script(self, *args, cwd=None, **variables):
        environment = dict((k, v) for k, v in os.environ.items()
                           if k not in ('AGENT_ETHICS_LEDGER_DIR', 'AGENT_ETHICS_CONFIG'))
        environment.update({'TZ': 'UTC', 'PYTHONDONTWRITEBYTECODE': '1'}, **variables)
        done = subprocess.run([sys.executable, '-B', str(SCRIPT)] + [str(a) for a in args], capture_output=True,
                              text=True, cwd=str(cwd or self.repo), env=environment)
        lines = [json.loads(l) for l in done.stdout.splitlines() if l.startswith('{')]
        return done.returncode, lines, done.stdout + done.stderr

    def files(self, top=None):
        top = top or self.repo
        return dict((str(p.relative_to(top)), p.read_bytes()) for p in sorted(top.rglob('*'))
                    if p.is_file() and '.git' not in p.relative_to(top).parts[:1])

    def listed(self, lines):
        return sorted(str(Path(l['file']).relative_to(self.folder)) for l in lines if 'last_line' in l)

    def entries(self, session):
        return '%s.jsonl' % session

    def rows(self, session):
        return 'failures/%s.jsonl' % session

    def test_by_default_it_lists_a_sessions_files_and_deletes_nothing(self):
        before = self.files()
        code, lines, text = self.run_script('--session', A)
        self.assertEqual(code, 0, text)
        self.assertEqual(self.listed(lines), [self.entries(A), self.rows(A)])
        self.assertIs(lines[-1]['deleted'], False)
        self.assertIn('--delete', lines[-1]['next'])
        self.assertEqual(self.files(), before)

    def test_with_delete_it_deletes_that_sessions_files_and_no_other(self):
        before = self.files()
        code, lines, text = self.run_script('--session', A, '--delete')
        self.assertEqual(code, 0, text)
        self.assertEqual(self.listed(lines), [self.entries(A), self.rows(A)])
        self.assertIs(lines[-1]['deleted'], True)
        for name in (self.entries(A), self.rows(A)):
            del before['.agent-ethics/' + name]
        self.assertEqual(self.files(), before, 'every other file is as it was')

    def test_before_a_date_takes_each_session_whose_last_line_is_earlier(self):
        code, lines, text = self.run_script('--before', '2026-10-07', '--delete')
        self.assertEqual(self.listed(lines), [self.entries(B)], text)
        self.assertEqual([l['last_line'] for l in lines if 'last_line' in l], [LAST[B]])
        _, lines, _ = self.run_script('--before', '2026-12-01')
        dates = dict((l['session'], l['last_line']) for l in lines if 'last_line' in l and 'failures' not in l['file'])
        self.assertEqual(dates, {A: LAST[A], C: LAST[C]})
        self.assertTrue((self.folder / self.entries(C)).is_file(), 'a session of that day is kept')

    def test_a_sessions_date_is_the_later_of_its_two_files(self):
        _, lines, text = self.run_script('--before', '2026-10-06')
        self.assertEqual(self.listed(lines), [self.entries(B)],
                         "A's last row is of 5 October and its last amendment of 7 October: " + text)
        _, lines, _ = self.run_script('--before', '2026-10-08')
        self.assertEqual(self.listed(lines), [self.entries(A), self.entries(B), self.entries(C), self.rows(A)])

    def test_the_date_is_read_in_the_machines_own_zone(self):
        self.assertEqual(self.listed(self.run_script('--before', '2026-10-02', TZ='UTC')[1]), [])
        self.assertEqual(self.listed(self.run_script('--before', '2026-10-02', TZ='UTC+11')[1]), [self.entries(B)],
                         'at UTC-11 that session ended on 1 October')

    def test_it_reads_the_folders_the_config_names(self):
        kept = self.files()
        named = self.tmp / 'named'
        shutil.copytree(str(RECORDS), str(named / 'entries'))
        shutil.move(str(named / 'entries' / 'failures'), str(named / 'rows'))
        config = named / 'config.json'
        config.write_text(json.dumps({'entries_folder': 'entries', 'ledger_folder': 'rows'}), encoding='utf-8')
        code, lines, text = self.run_script('--session', A, '--delete', '--config', config, cwd=self.tmp)
        self.assertEqual(code, 0, text)
        self.assertEqual(sorted(Path(l['file']).relative_to(named).as_posix() for l in lines if 'last_line' in l),
                         ['entries/' + self.entries(A), 'rows/' + self.entries(A)])
        self.assertFalse((named / 'entries' / self.entries(A)).exists() or (named / 'rows' / self.entries(A)).exists())
        self.assertEqual(self.files(), kept, "the repository's own folder is not read")

    def test_an_id_that_names_two_sessions_is_refused(self):
        other = 'a1a1a1a1-0000-4000-8000-00000000000f'
        shutil.copy(str(self.folder / self.entries(B)), str(self.folder / self.entries(other)))
        before = self.files()
        code, lines, text = self.run_script('--session', 'a1a1a1a1-0000', '--delete')
        self.assertEqual(code, 1, text)
        self.assertIn(A, text)
        self.assertIn(other, text)
        self.assertEqual(self.files(), before)

    def test_a_damaged_file_is_kept_and_named(self):
        for choice in (('--session', D), ('--before', '2026-12-01')):
            with self.subTest(choice=choice):
                code, lines, text = self.run_script(*choice)
                self.assertEqual(code, 3, text)
                kept = [l for l in lines if 'kept' in l]
                self.assertEqual([Path(l['file']).name for l in kept], [self.entries(D)])
                self.assertIn('line 2', kept[0]['kept'])
                self.assertNotIn(self.entries(D), self.listed(lines))

    def test_another_skills_file_in_the_same_folder_is_kept(self):
        others = self.folder / 'failures' / self.entries(B)
        others.write_text('{"schema": "subagent-ledger/1", "record": "dispatch", "session": "%s"}\n' % B,
                          encoding='utf-8')
        code, lines, text = self.run_script('--session', B, '--delete')
        self.assertEqual(code, 3, text)
        self.assertEqual(self.listed(lines), [self.entries(B)])
        self.assertTrue(others.is_file())
        self.assertFalse((self.folder / self.entries(B)).exists())

    def test_a_session_one_of_whose_files_cannot_be_dated_is_kept_whole_by_a_date(self):
        (self.folder / 'failures' / self.entries(B)).write_text('', encoding='utf-8')
        code, lines, text = self.run_script('--before', '2026-12-01', '--delete')
        self.assertEqual(code, 3, text)
        self.assertNotIn(self.entries(B), self.listed(lines))
        self.assertTrue((self.folder / self.entries(B)).is_file())

    def test_a_link_is_kept_since_deleting_it_would_leave_the_records(self):
        real = self.tmp / 'real.jsonl'
        shutil.move(str(self.folder / self.entries(C)), str(real))
        (self.folder / self.entries(C)).symlink_to(real)
        code, lines, text = self.run_script('--session', C, '--delete')
        self.assertEqual(code, 3, text)
        self.assertIn('link', [l for l in lines if 'kept' in l][0]['kept'])
        self.assertTrue(real.is_file() and (self.folder / self.entries(C)).is_symlink())

    def test_it_says_what_remains_and_ends_with_the_dashboard(self):
        _, lines, text = self.run_script('--session', A, '--delete')
        self.assertTrue(lines, text)
        self.assertIn('subagent-ledger', lines[-1]['remains'])
        self.assertIn('failure-capture.jsonl', lines[-1]['remains'])
        self.assertIn('rebuild the dashboard', lines[-1]['next'])
        self.assertEqual(list(lines[-1])[-1], 'next')

    def test_where_nothing_matches_it_says_so_and_makes_no_folder(self):
        shutil.rmtree(str(self.folder))
        code, lines, text = self.run_script('--session', A, '--delete')
        self.assertEqual(code, 0, text)
        self.assertEqual((len(lines), lines[0]['files'], lines[0]['deleted']), (1, 0, False))
        self.assertFalse(self.folder.exists())

    def test_a_command_that_chooses_nothing_both_or_no_real_date_is_refused(self):
        before = self.files()
        for args in ((), ('--delete',), ('--session', A, '--before', '2026-12-01', '--delete'),
                     ('--before', '2026-02-30', '--delete'), ('--before', 'yesterday', '--delete'),
                     ('--session', '', '--delete')):
            with self.subTest(args=args):
                code, lines, text = self.run_script(*args)
                self.assertEqual((code, lines), (2, []), text)
                self.assertNotIn('Traceback', text)
        self.assertEqual(self.files(), before)


if __name__ == '__main__':
    unittest.main()
