"""Tests that `skill/scripts/schemas.py` refuses a schema using a keyword it does not implement, never passing it."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / 'skill' / 'scripts'
SCRIPT = SCRIPTS / 'schemas.py'
VALID = {'failure-row': HERE / 'fixtures' / 'failure-row' / 'valid-mechanical.jsonl',
         'owners': HERE / 'fixtures' / 'owners' / 'valid.json',
         'entries': HERE / 'fixtures' / 'entries' / 'valid-entry.jsonl'}


def check(schema, path, *extra):
    return subprocess.run([sys.executable, str(SCRIPT), str(schema), str(path)] + list(extra), capture_output=True,
                          text=True, timeout=60)


class UnimplementedKeyword(unittest.TestCase):

    def planted(self, name, where):
        schema = json.loads((SCRIPTS / ('%s.schema.json' % name)).read_text(encoding='utf-8'))
        where(schema)
        folder = Path(tempfile.mkdtemp(prefix='agent-ethics-keyword-'))
        self.addCleanup(shutil.rmtree, folder, True)
        path = folder / ('%s.schema.json' % name)
        path.write_text(json.dumps(schema), encoding='utf-8')
        return path

    def test_each_schema_with_one_unimplemented_keyword_added_is_refused(self):
        for name in VALID:
            path = self.planted(name, lambda s: s.update({'format': 'date-time'}))
            done = check(path, VALID[name], *(['--document'] if name == 'owners' else []))
            output = done.stdout + done.stderr
            self.assertEqual(done.returncode, 2, '%s: %s' % (name, output))
            self.assertIn('format', output, name)
            self.assertIn('does not implement', output, name)

    def test_a_keyword_planted_deep_inside_a_definition_is_refused(self):
        def deep(schema):
            schema.setdefault('$defs', {})['planted'] = {'type': 'string', 'uniqueItems': True}
        path = self.planted('entries', deep)
        done = check(path, VALID['entries'])
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn('uniqueItems', done.stdout + done.stderr)

    def test_a_schema_declaring_another_draft_is_refused(self):
        path = self.planted('failure-row', lambda s: s.update({'$schema': 'http://json-schema.org/draft-07/schema#'}))
        done = check(path, VALID['failure-row'])
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn('draft-07', done.stdout + done.stderr)


if __name__ == '__main__':
    unittest.main()
