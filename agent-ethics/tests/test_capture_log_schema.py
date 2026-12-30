"""Tests for the capture log's schema, `skill/scripts/capture-log.schema.json`, run through `skill/scripts/schemas.py`.

The capture log holds two line kinds, keyed by `line`: `seen` and `error`. An error line names the row's keys and
never a value, so a line carrying any other key is refused.
"""

import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / 'skill' / 'scripts'
FIXTURES = HERE / 'fixtures-writer-reader' / 'capture-log'

# fixture: (expected exit, texts the output must hold)
EXPECTED = {
    'valid-seen.jsonl': (0, ['1 records checked, all pass']),
    'valid-error.jsonl': (0, ['4 records checked, all pass']),
    'no-records.jsonl': (0, ['0 records checked']),
    'empty.jsonl': (1, ['line 1', 'no line (required)']),
    'fake-error-holding-a-value.jsonl': (1, ['line 1', 'claim is not a field of this record']),
    'fake-stage-unknown.jsonl': (1, ['line 1', '$.stage']),
    'fake-seen-with-stage.jsonl': (1, ['line 1', 'stage is not a field of this record']),
    'fake-line-unknown.jsonl': (1, ['line 1', '$.line']),
    'fake-field-names-not-strings.jsonl': (1, ['line 1', '$.field_names[1]']),
    'fake-error-no-field-names.jsonl': (1, ['line 1', 'no field_names (required)']),
}


def check(path):
    return subprocess.run([sys.executable, str(SCRIPTS / 'schemas.py'), str(SCRIPTS / 'capture-log.schema.json'),
                           str(path)], capture_output=True, text=True, timeout=60)


class CaptureLogSchema(unittest.TestCase):

    def test_every_fixture_on_disk_is_listed(self):
        self.assertEqual(sorted(p.name for p in FIXTURES.iterdir()), sorted(EXPECTED))

    def test_each_fixture_gives_its_expected_result(self):
        failures = []
        for name, (code, texts) in sorted(EXPECTED.items()):
            done = check(FIXTURES / name)
            output = done.stdout + done.stderr
            if done.returncode != code:
                failures.append('%s: exit %d, expected %d: %s' % (name, done.returncode, code, output.strip()))
                continue
            failures += ['%s: output does not hold %r: %s' % (name, t, output.strip()) for t in texts
                         if t not in output]
        self.assertEqual(failures, [])

    def test_the_schema_uses_only_keywords_the_validator_implements(self):
        done = check(FIXTURES / 'valid-seen.jsonl')
        self.assertNotEqual(done.returncode, 2, done.stdout + done.stderr)


if __name__ == '__main__':
    unittest.main()
