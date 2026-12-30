"""The repository's root index.md lists this skill, as it lists every skill, and points at the skill's own index.

A skill the root index does not list is one a reader cannot find from the repository's front page, so the line is
part of what is released. Every skill folder in the repository must have its line, and every line its folder.

Run: python3 -m unittest tests.test_repository_index -v   (from the agent-ethics folder)
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent


class RootIndexTest(unittest.TestCase):

    def text(self):
        return (REPO / 'index.md').read_text(encoding='utf-8')

    def test_the_root_index_lists_this_skill_and_its_own_index(self):
        line = [l for l in self.text().split('\n- ') if l.startswith('`agent-ethics/`')]
        self.assertEqual(len(line), 1, 'the root index.md has no line for agent-ethics/')
        self.assertIn('`agent-ethics/index.md`', line[0])
        self.assertTrue((ROOT / 'index.md').is_file())

    def test_the_lines_match_the_skill_folders(self):
        listed = re.findall(r'^- `([a-z-]+)/`', self.text(), re.MULTILINE)
        folders = [p.parent.parent.name for p in REPO.glob('*/skill/SKILL.md')]
        self.assertEqual(sorted(listed), sorted(folders))


if __name__ == '__main__':
    unittest.main()
