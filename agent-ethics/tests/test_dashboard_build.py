"""Tests for the build command, `skill/scripts/dashboard.py build`: the page written where git keeps none of it.

The page, with the data inlined, goes to `<entries folder>/dashboard/index.html`, in a folder holding a `.gitignore`
of `*` (DESIGN.md D11).

The page's look is its template's. These tests use a minimal template holding only the data marker, so they check
what the build command does to any template: the data inlined whole and readable, the folder and its exclusion.
"""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from dashboard_world import CLOCK, EXPECTED, World, close_id, full, run

MARKER = '/*__DATA__*/{}'
TEMPLATE = ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><title>Fixture page</title></head>\n'
            '<body><script type="application/json" id="data">%s</script></body></html>\n' % MARKER)


def git(folder, *args):
    return subprocess.run(['git'] + list(args), cwd=str(folder), capture_output=True, text=True)


def inlined(page):
    """The data the page holds, read back as the page's own script would read it."""
    found = re.search(r'<script type="application/json" id="data">(.*?)</script>', page, re.S)
    return json.loads(found.group(1))


class BuildTest(unittest.TestCase):

    def setUp(self):
        self.world = World('build')
        self.template = self.world.root / 'page.html'
        self.template.write_text(TEMPLATE, encoding='utf-8')

    def tearDown(self):
        self.world.close()

    def build(self, entries=None, template=None, clock=CLOCK):
        args = ['build'] + self.world.common(clock=clock, entries=entries) + ['--template', template or self.template]
        return run('dashboard.py', *args)

    def page(self, entries=None):
        return Path(entries or self.world.entries) / 'dashboard' / 'index.html'

    def test_the_page_holds_the_readers_data_whole(self):
        code, out, err = self.build()
        self.assertEqual(code, 0, out + err)
        page = self.page().read_text(encoding='utf-8')
        self.assertEqual(inlined(page), self.world.data())
        self.assertNotIn(MARKER, page)
        self.assertIn(str(self.page()), out)

    def test_b14_the_page_states_its_build_time_and_newest_close_as_the_data_gives_them(self):
        self.build()
        data = inlined(self.page().read_text(encoding='utf-8'))
        self.assertEqual(data['build']['built_at'], '2026-10-19T22:00:00Z')
        complete = [c for c in data['closes'] if c['status'] == 'complete']
        newest = max(complete, key=lambda c: c['confirmed_at'])
        self.assertEqual(data['build']['newest_close'], newest['close_id'])
        self.assertEqual(newest['close_id'], close_id(EXPECTED['newest_close']))

    def test_b5_no_rejected_incomplete_or_amended_away_value_is_on_the_page(self):
        self.build()
        page = self.page().read_text(encoding='utf-8')
        for name in EXPECTED['never_shown']['entries']:
            self.assertNotIn(full(name), page, name)
        for value in EXPECTED['never_shown']['texts']:
            self.assertNotIn(value, page)
            self.assertNotIn(json.dumps(value)[1:-1], page)

    def test_text_that_would_close_the_script_is_escaped(self):
        entries = self.world.entries / 'a1a1a1a1-0000-4000-8000-000000000001.jsonl'
        text = entries.read_text(encoding='utf-8').replace('lessons file.', 'lessons file.</script><!--')
        entries.write_text(text, encoding='utf-8')
        self.build()
        page = self.page().read_text(encoding='utf-8')
        self.assertEqual(page.count('</script>'), 1)
        self.assertNotIn('<!--', page)
        destination = [e for e in inlined(page)['entries'] if e['entry_id'] == full('A2#1')][0]['destination']
        self.assertEqual(destination, "The project's lessons file.</script><!--")

    def test_a_template_without_one_data_marker_is_refused_and_nothing_written(self):
        bad = self.world.root / 'bad.html'
        bad.write_text('<html><body>no marker</body></html>', encoding='utf-8')
        code, out, err = self.build(template=bad)
        self.assertEqual(code, 1, out + err)
        self.assertIn('marker', out + err)
        self.assertFalse(self.page().exists())

    def test_the_same_inputs_and_clock_write_the_same_page(self):
        self.build()
        first = self.page().read_bytes()
        self.build()
        self.assertEqual(self.page().read_bytes(), first)

    def test_the_default_template_is_the_skills_page(self):
        code, out, err = run('dashboard.py', 'build', *self.world.common())
        default = Path(__file__).resolve().parents[1] / 'skill' / 'dashboard' / 'page.html'
        if default.is_file():
            self.assertEqual(code, 0, out + err)
        else:
            self.assertEqual(code, 1, out + err)
            self.assertIn(str(default), out + err)


class IgnoredTest(unittest.TestCase):
    """B13: the page sits in a `dashboard/` folder holding a `.gitignore` of `*`, so git tracks none of it, in a fresh
    repository and in a repository whose entries folder is tracked."""

    def setUp(self):
        self.world = World('ignored')
        self.template = self.world.root / 'page.html'
        self.template.write_text(TEMPLATE, encoding='utf-8')

    def tearDown(self):
        self.world.close()

    def repository(self, tracked):
        repo = self.world.root / ('repo-tracked' if tracked else 'repo-fresh')
        entries = repo / 'records' / 'agent-ethics'
        shutil.copytree(str(self.world.entries), str(entries))
        git(repo, 'init', '-q')
        git(repo, 'config', 'user.email', 'fixture@example.invalid')
        git(repo, 'config', 'user.name', 'fixture')
        if tracked:
            git(repo, 'add', 'records')
            done = git(repo, 'commit', '-q', '-m', 'Track the entries folder')
            self.assertEqual(done.returncode, 0, done.stderr)
        return repo, entries

    def check(self, tracked):
        repo, entries = self.repository(tracked)
        code, out, err = run('dashboard.py', 'build', *(self.world.common(entries=entries) +
                                                         ['--template', self.template]))
        self.assertEqual(code, 0, out + err)
        page = entries / 'dashboard' / 'index.html'
        self.assertTrue(page.is_file())
        self.assertEqual((entries / 'dashboard' / '.gitignore').read_text(encoding='utf-8'), '*\n')
        done = git(repo, 'check-ignore', str(page.relative_to(repo)))
        self.assertEqual(done.returncode, 0, 'git check-ignore does not report the page ignored')
        status = git(repo, 'status', '--porcelain', '--untracked-files=all')
        self.assertNotIn('dashboard', status.stdout)
        if tracked:
            self.assertEqual(status.stdout, '')

    def test_b13_in_a_fresh_repository(self):
        self.check(tracked=False)

    def test_b13_in_a_repository_whose_entries_folder_is_tracked(self):
        self.check(tracked=True)

    def test_a_dashboard_gitignore_holding_anything_else_is_refused(self):
        folder = self.world.entries / 'dashboard'
        folder.mkdir()
        (folder / '.gitignore').write_text('index.html.bak\n', encoding='utf-8')
        code, out, err = run('dashboard.py', 'build', *(self.world.common() + ['--template', self.template]))
        self.assertEqual(code, 1, out + err)
        self.assertIn('.gitignore', out + err)
        self.assertFalse((folder / 'index.html').exists())


if __name__ == '__main__':
    unittest.main()
