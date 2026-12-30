"""Tests for the row reader, `skill/scripts/rows.py`.

They cover what it prints for no rows, which files it reads for a session, the stop on a damaged line, and a reader
named in the config.

Every test reads a ledger folder made in a temporary folder, with the folder variables cleared.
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
SCRIPTS = HERE.parent / 'skill' / 'scripts'
READER = SCRIPTS / 'rows.py'
FIXTURES = HERE / 'fixtures-writer-reader'
CLEARED = ('AGENT_ETHICS_LEDGER_DIR', 'AGENT_ETHICS_CONFIG', 'SUBAGENT_LEDGER_DIR')
ROWS = json.loads((FIXTURES / 'rows.json').read_text(encoding='utf-8'))['rows']
FULL = 'a1b2c3d4-0000-4000-8000-00000000abcd'


def environment(**extra):
    env = dict((k, v) for k, v in os.environ.items() if k not in CLEARED)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    env.update(extra)
    return env


def shown(done):
    return 'exit %d; stdout %r; stderr %r' % (done.returncode, done.stdout[-600:], done.stderr[-600:])


def row(session, number):
    """A valid row of the session, told apart by its number."""
    made = dict(ROWS['agent_tool_failed'], session=session, tool_use_id='toolu_fake_%04d' % number)
    made['row_id'] = '00000000-0000-4000-8000-%012d' % number
    made['at'] = '2026-10-18T01:00:00Z'
    return made


class Scratch(unittest.TestCase):

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='agent-ethics-rows-'))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.ledger = self.root / 'failures'
        self.ledger.mkdir()

    def put(self, name, *rows, raw=None):
        text = raw if raw is not None else ''.join(json.dumps(r) + '\n' for r in rows)
        (self.ledger / name).write_bytes(text.encode('utf-8'))

    def read(self, *args, env=None, ledger=True):
        command = [sys.executable, str(READER)] + list(args)
        if ledger:
            command += ['--ledger', str(self.ledger)]
        return subprocess.run(command, capture_output=True, text=True, env=env or environment(), cwd=str(self.root),
                              timeout=60)

    def printed(self, done):
        self.assertEqual(done.returncode, 0, shown(done))
        out = [json.loads(line) for line in done.stdout.splitlines() if line.strip()]
        self.assertTrue(out, 'the reader printed nothing: ' + shown(done))
        return out[:-1], out[-1]


class NoRows(Scratch):
    """TC-6's empty fixture, for the public ledger: zero rows are printed as zero, never as no output."""

    def test_a_folder_with_no_row_for_the_session_prints_rows_0(self):
        self.put('%s.jsonl' % 'b9b9b9b9-0000-4000-8000-000000000000', row('b9b9b9b9-0000-4000-8000-000000000000', 1))
        rows, summary = self.printed(self.read('--session', FULL))
        self.assertEqual(rows, [])
        self.assertEqual(summary, {'rows': 0, 'skipped': [], 'after_cutover': []})
        self.assertIn('"rows": 0', self.read('--session', FULL).stdout)

    def test_a_folder_that_does_not_exist_prints_rows_0(self):
        shutil.rmtree(self.ledger)
        rows, summary = self.printed(self.read('--session', FULL))
        self.assertEqual((rows, summary['rows']), ([], 0))


class WhichFiles(Scratch):

    def test_every_file_whose_name_matches_is_read_in_name_order_rows_in_file_order(self):
        self.put('%s.jsonl' % FULL, row(FULL, 3), row(FULL, 4))
        self.put('a1b2c3d4.jsonl', row('a1b2c3d4', 1), row('a1b2c3d4', 2))
        self.put('a1b2c3d.jsonl', row('a1b2c3d', 9))
        self.put('failure-capture.jsonl', {'line': 'seen', 'at': '2026-10-18T01:00:00Z', 'session': FULL,
                                           'harness': 'claude-code'})
        for asked in (FULL, 'a1b2c3d4'):
            rows, summary = self.printed(self.read('--session', asked))
            # Name order is byte order: '-' sorts before '.', so the full id's file comes first.
            self.assertEqual([r['tool_use_id'][-4:] for r in rows], ['0003', '0004', '0001', '0002'], asked)
            self.assertEqual(summary['rows'], 4)

    def test_a_shorter_id_than_eight_characters_matches_only_itself(self):
        self.put('a1b2c3d.jsonl', row('a1b2c3d', 9))
        self.put('%s.jsonl' % FULL, row(FULL, 3))
        rows, _ = self.printed(self.read('--session', 'a1b2c3d'))
        self.assertEqual([r['tool_use_id'][-4:] for r in rows], ['0009'])

    def test_a_line_ending_in_one_carriage_return_is_read(self):
        self.put('%s.jsonl' % FULL, raw=json.dumps(row(FULL, 5)) + '\r\n')
        rows, summary = self.printed(self.read('--session', FULL))
        self.assertEqual(summary['rows'], 1)


class DamagedLine(Scratch):
    """A line that is not RFC 8259 JSON, or fails the schema, stops the session's read naming its file and line."""

    def test_a_line_that_is_not_json_stops_the_read_naming_file_and_line(self):
        self.put('%s.jsonl' % FULL, raw=json.dumps(row(FULL, 1)) + '\n{"row_id": \n')
        done = self.read('--session', FULL)
        self.assertEqual(done.returncode, 1, shown(done))
        self.assertIn('%s.jsonl' % FULL, done.stderr)
        self.assertIn('line 2', done.stderr)

    def test_a_line_that_fails_the_schema_stops_the_read_naming_file_and_line(self):
        bad = dict(row(FULL, 2), source='hok')
        self.put('%s.jsonl' % FULL, row(FULL, 1), bad)
        done = self.read('--session', FULL)
        self.assertEqual(done.returncode, 1, shown(done))
        self.assertIn('line 2', done.stderr)
        self.assertIn('source', done.stderr)

    def test_a_damaged_line_of_another_session_does_not_stop_this_one(self):
        self.put('b9b9b9b9-0000-4000-8000-000000000000.jsonl', raw='not json\n')
        self.put('%s.jsonl' % FULL, row(FULL, 1))
        rows, summary = self.printed(self.read('--session', FULL))
        self.assertEqual(summary['rows'], 1)


class Command(Scratch):

    def test_a_command_with_no_session_exits_2(self):
        done = self.read()
        self.assertEqual(done.returncode, 2, shown(done))

    def test_with_no_folder_to_name_the_reader_exits_2(self):
        done = self.read('--session', FULL, ledger=False)
        self.assertEqual(done.returncode, 2, shown(done))
        self.assertIn('folder', done.stderr)


class ConfiguredReader(Scratch):
    """A reader named in the config is loaded by path and called in the public reader's place."""

    def config(self):
        folder = self.root / 'config'
        folder.mkdir()
        (folder / 'other_reader.py').write_text(
            '"""A stand-in reader for the test."""\n'
            'def read(session, ledger=None, config=None):\n'
            '    return {"rows": [{"session": session, "from": "other_reader"}],\n'
            '            "skipped": [{"file": "old.jsonl", "line": 1, "reason": "header"}], "after_cutover": []}\n',
            encoding='utf-8')
        path = folder / 'config.json'
        path.write_text(json.dumps({'ledger_folder': 'failures',
                                    'reader': {'module': 'other_reader.py', 'function': 'read'}}), encoding='utf-8')
        return path

    def test_the_command_calls_the_configured_reader(self):
        config = self.config()
        for args, env in ((['--config', str(config)], None),
                          ([], environment(AGENT_ETHICS_CONFIG=str(config)))):
            rows, summary = self.printed(self.read('--session', FULL, *args, env=env, ledger=False))
            self.assertEqual(rows, [{'session': FULL, 'from': 'other_reader'}])
            self.assertEqual(summary['rows'], 1)
            self.assertEqual(summary['skipped'], [{'file': 'old.jsonl', 'line': 1, 'reason': 'header'}])

    def test_read_rows_calls_the_configured_reader(self):
        config = self.config()
        saved = dict((k, os.environ.pop(k)) for k in CLEARED if k in os.environ)
        self.addCleanup(os.environ.update, saved)
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.remove, str(SCRIPTS))
        sys.modules.pop('rows', None)
        import rows as reader
        got = reader.read_rows(FULL, config=str(config))
        self.assertEqual(got['rows'], [{'session': FULL, 'from': 'other_reader'}])
        self.assertEqual(reader.read_rows(FULL, ledger=str(self.ledger))['rows'], [])


if __name__ == '__main__':
    unittest.main()
