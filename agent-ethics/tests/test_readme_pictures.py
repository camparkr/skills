"""Tests for `readme_pictures.py`: the README's three dashboard pictures can be made again, from invented records.

The page is built by the skill's own build command from `fixtures-readme-pictures/records.json`. Each view is checked
for what the README's alt text says it shows, in headless Chromium where Playwright is installed.
"""

import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from dashboard_world import HERE, PUBLIC, environment

RECORDS = json.loads((HERE / 'fixtures-readme-pictures' / 'records.json').read_text(encoding='utf-8'))
ENTRIES = [e for s in RECORDS['sessions'] for c in s['closes'] for e in c['entries']]
PICTURES = ('dashboard-entries.png', 'dashboard-modes.png', 'dashboard-time.png')

try:
    import playwright.sync_api  # noqa: F401
    BROWSER = True
except ImportError:  # the page is still built and read
    BROWSER = False


def size(path):
    head = Path(path).read_bytes()[:24]
    return struct.unpack('>II', head[16:24])


def make(folder, *more):
    done = subprocess.run([sys.executable, '-B', str(HERE / 'readme_pictures.py'), str(folder)] + list(more),
                          capture_output=True, text=True, env=environment(), timeout=300)
    return done.returncode, done.stdout, done.stderr


class ReadmePictures(unittest.TestCase):

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='agent-ethics-pictures-'))
        self.addCleanup(shutil.rmtree, str(self.root), True)

    def data(self):
        code, out, err = make(self.root / 'work')
        self.assertEqual(code, 0, out + err)
        page = (self.root / 'work' / 'entries' / 'dashboard' / 'index.html').read_text(encoding='utf-8')
        found = re.search(r'<script[^>]*type="application/json"[^>]*>(.*?)</script>', page, re.S)
        return json.loads(found.group(1))

    def test_the_page_holds_every_invented_entry_and_nothing_else(self):
        data = self.data()
        self.assertEqual(data['build']['files_refused'], [])
        self.assertEqual({c['status'] for c in data['closes']}, {'complete'})
        self.assertEqual(sorted(e['description'] for e in data['entries']), sorted(e[1] for e in ENTRIES))
        self.assertEqual({e['session_label'] for e in data['entries']}, {s['title'] for s in RECORDS['sessions']})

    def test_a_score_is_shown_only_where_a_labelled_call_supports_the_entry(self):
        # A close labels some calls only: a mistake the agent recorded itself cites its failure row and has no score.
        data = self.data()
        failures = [e for e in data['entries'] if e['kind'] == 'failure_mode']
        self.assertEqual({e['kind'] for e in data['entries']}, {'failure_mode', 'virtue'})
        scored = [e for e in failures if e['identification']['state'] == 'scored']
        self.assertEqual({e['description'] for e in scored}, {e[1] for e in ENTRIES if len(e) == 3})
        self.assertLess(len(scored), len(failures) / 3)
        for e in failures:
            cites = 'label_line' if e in scored else 'failure_row'
            self.assertEqual([c['kind'] for c in e['evidence']], [cites], e['description'])
        newest = {e['identification']['state'] for e in failures if e['date'] >= '2026-05-19'}
        self.assertEqual(newest, {'scored', 'absent'}, 'the first page of the Entries view shows both')

    def test_a_close_with_nothing_to_label_costs_nothing(self):
        data = self.data()
        labelled = {e['close_id'] for e in data['entries'] if e['identification']['state'] == 'scored'}
        for c in data['closes']:
            ran = c['close_id'] in labelled
            self.assertEqual(c['labeller_state'], 'ran' if ran else 'not_needed')
            self.assertEqual(c['usage']['cost'] > 0, ran, c['close_id'])
        self.assertTrue(0 < len(labelled) < len(data['closes']))

    def test_each_picture_the_readme_shows_is_2560_by_1800(self):
        readme = (PUBLIC / 'README.md').read_text(encoding='utf-8')
        for name in PICTURES:
            self.assertIn('images/' + name, readme)
            self.assertEqual(size(PUBLIC / 'images' / name), (2560, 1800), name)

    @unittest.skipUnless(BROWSER, 'Playwright is not installed')
    def test_the_three_pictures_are_made_again(self):
        code, out, err = make(self.root / 'work', '--images', str(self.root / 'images'))
        self.assertEqual(code, 0, out + err)
        self.assertEqual(sorted(p.name for p in (self.root / 'images').iterdir()), sorted(PICTURES))
        for name in PICTURES:
            self.assertEqual(size(self.root / 'images' / name), (2560, 1800), name)

    def test_a_folder_that_holds_something_is_refused(self):
        (self.root / 'work').mkdir()
        (self.root / 'work' / 'kept.txt').write_text('kept', encoding='utf-8')
        code, out, err = make(self.root / 'work')
        self.assertEqual(code, 2, out + err)
        self.assertIn('is not empty', err)
        self.assertEqual([p.name for p in (self.root / 'work').iterdir()], ['kept.txt'])


if __name__ == '__main__':
    unittest.main()
