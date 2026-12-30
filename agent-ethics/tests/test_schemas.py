"""Tests for the three record schemas, `skill/scripts/*.schema.json`, run through `skill/scripts/schemas.py`.

Each fixture in `fixtures/fixtures.json` names its schema, what it expects (`pass`, `refuse` or `zero`) and, for a
refusal, the text the refusal must hold: the failing key and, for a line, its number and record kind.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / 'fixtures'
SCRIPT = HERE.parent / 'skill' / 'scripts' / 'schemas.py'
EXIT = {'pass': 0, 'zero': 0, 'refuse': 1}


def listed():
    return json.loads((FIXTURES / 'fixtures.json').read_text(encoding='utf-8'))['fixtures']


def check(schema, path):
    return subprocess.run([sys.executable, str(SCRIPT), schema, str(path)], capture_output=True, text=True,
                          timeout=60)


class FixtureList(unittest.TestCase):

    def test_the_list_names_every_fixture_and_only_those_on_disk(self):
        named = sorted(item['file'] for item in listed())
        on_disk = sorted(p.relative_to(FIXTURES).as_posix() for p in FIXTURES.rglob('*')
                         if p.is_file() and p.name != 'fixtures.json')
        self.assertTrue(named, 'the fixture list is empty')
        self.assertEqual(named, on_disk)

    def test_each_schema_has_a_valid_an_empty_and_a_fake_fixture(self):
        for schema in ('failure-row', 'owners', 'entries'):
            files = [item['file'].split('/')[-1] for item in listed() if item['schema'] == schema]
            self.assertTrue([f for f in files if f.startswith('valid')], schema)
            self.assertTrue([f for f in files if f.startswith('empty')], schema)
            self.assertTrue([f for f in files if f.startswith('fake')], schema)

    def test_the_entries_file_has_a_valid_fixture_for_every_record_kind(self):
        kinds = set()
        for item in listed():
            if item['schema'] == 'entries' and item['expect'] == 'pass':
                for line in (FIXTURES / item['file']).read_text(encoding='utf-8').splitlines():
                    kinds.add(json.loads(line)['record'])
        self.assertEqual(kinds, {'draft', 'header', 'send', 'confirmation', 'entry', 'close_entry', 'closing',
                                 'amendment'})


class Fixtures(unittest.TestCase):

    def test_each_fixture_gives_its_expected_result(self):
        failures = []
        for item in listed():
            done = check(item['schema'], FIXTURES / item['file'])
            output = done.stdout + done.stderr
            if done.returncode != EXIT[item['expect']]:
                failures.append('%s: exit %d, expected %d: %s' % (item['file'], done.returncode,
                                                                  EXIT[item['expect']], output.strip()))
                continue
            for text in item['names']:
                if text not in output:
                    failures.append('%s: output does not hold %r: %s' % (item['file'], text, output.strip()))
        self.assertEqual(failures, [])

    def test_the_owner_table_with_no_rows_is_refused_naming_rows(self):
        done = check('owners', FIXTURES / 'owners' / 'empty.json')
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn('$.rows', done.stdout + done.stderr)

    def test_a_refusal_never_prints_the_refused_value(self):
        done = check('failure-row', FIXTURES / 'failure-row' / 'fake-source-misspelt.jsonl')
        self.assertEqual(done.returncode, 1)
        self.assertNotIn('hok', done.stdout + done.stderr)


if __name__ == '__main__':
    unittest.main()
