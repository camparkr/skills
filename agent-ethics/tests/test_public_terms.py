"""The public skill names no person, figure, session or workspace of the place it was built in.

The skill is public and generic. This test reads every file and file name under the skill's folder and fails naming
each file, line and term it finds. The terms are the ones the building workspace's own term check holds; they are
spelt here in pieces, so this file does not hold them whole and find itself.

Run: python3 -m unittest tests.test_public_terms -v   (from the agent-ethics folder)
"""

import re
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def whole(*pieces):
    return ''.join(pieces)


# Matched in any case.
ANY_CASE = [whole('my', 'thos'), whole('so', 'phos'), whole('syn', 'odos'), whole('syn', 'odoi'), whole('thia', 'sos'),
            whole('pan', 'theon'), whole('cam', 'parkr'), whole('/Us', 'ers/'), whole('age', 'nts/'), whole('sess', 'ions/'),
            whole('~/', 'src'), whole('pan', 'theon-appl', 'ication'), whole('MY-', 'GOT-'), whole('MY-', 'LES-')]
WORDS = [whole('euth', 'ynai'), whole('boul', 'eusis'), whole('demi', 'ourgia'), whole('hist', 'oria'), whole('kath', 'odos'),
         whole('meta', 'basis'), whole('meta', 'morphosis'), whole('prom', 'etheia')]
TERMS = re.compile('|'.join(re.escape(t) for t in ANY_CASE) + r'|\b(?:' + '|'.join(WORDS) + r')\b|' + whole('MT', '-') +
                   r'[A-Za-z]+-[0-9]', re.IGNORECASE)
# The figure names, on every line but a roster's greek_name line, which holds the myth's names as its content.
FIGURES = re.compile('|'.join([whole('heph', 'aestus'), whole('daed', 'alus'), whole('aristo', 'phanes')]), re.IGNORECASE)
GREEK_LINE = re.compile(r'^\s*"greek_name": ')
# The names of the workspace's places, a term only capitalised or in capitals.
PLACES = ['aeaea', 'agora', 'areopagus', 'choregeion', 'forge', 'hades', 'mouseion', 'threshold']
PLACE_TERMS = re.compile(r'\b(?:%s)\b' % '|'.join([n.capitalize() for n in PLACES] + [n.upper() for n in PLACES]))


# The workspace's own artefacts, which a public reader cannot inspect or act on, in what the roster publishes (a
# review of 1 November 2026). 'figure' and 'commission' are defined in the README's Terms, so they are not here.
WORKSPACE = re.compile(r'\b(?:%s)\b' % '|'.join([whole('envel', 'opes?'), whole('track_', 'rationale'),
                                                  whole('pickup ', 'step'), whole('post', 'box'), whole('kick', 'offs?'),
                                                  whole('close ', 'brief'), whole('QA ', 'request'),
                                                  whole('admin-or-', 'governance'), whole('Axi', r'om \d+'),
                                                  whole('CORO', 'NER'), whole('Than', 'atos'),
                                                  whole('confident ', 'silence')]), re.IGNORECASE)


def line_terms(line, roster=False):
    patterns = [TERMS, PLACE_TERMS] + ([WORKSPACE] if roster else []) + ([] if roster and GREEK_LINE.match(line) else [FIGURES])
    found = [m for p in patterns for m in p.finditer(line)]
    return [m.group(0) for m in sorted(found, key=lambda m: m.start())]


def hits(folder):
    out, count = [], 0
    for path in sorted(Path(folder).rglob('*')):
        if not path.is_file() or '__pycache__' in path.parts:
            continue
        count += 1
        rel = path.relative_to(folder).as_posix()
        roster = rel.endswith('skill/roster/roster.json') or rel.endswith('skill/scripts/roster-question.json')
        out += ['%s: %s (in the file name)' % (rel, t) for t in line_terms(rel)]
        text = path.read_text(encoding='utf-8', errors='replace')
        out += ['%s:%d: %s' % (rel, n, t) for n, line in enumerate(text.splitlines(), 1) for t in line_terms(line, roster)]
    return out, count


class NoWorkspaceTerm(unittest.TestCase):

    def test_no_file_or_file_name_holds_a_workspace_term(self):
        found, count = hits(ROOT)
        self.assertGreater(count, 0, 'no file was read')
        self.assertEqual(found, [])

    def test_a_planted_term_is_found(self):
        # The control: each kind of term, planted in a copy, is found by file, line and term.
        folder = Path(tempfile.mkdtemp(prefix='public-terms-'))
        self.addCleanup(shutil.rmtree, folder, True)
        planted = folder / 'planted.txt'
        planted.write_text('clean line\nasked by %s\nthe %s\nthe forge, lower case\nbuilt by %s\n' % (
            whole('So', 'phos'), whole('For', 'ge'), whole('Daed', 'alus')), encoding='utf-8')
        found, _ = hits(folder)
        self.assertEqual(found, ['planted.txt:2: ' + whole('So', 'phos'), 'planted.txt:3: ' + whole('For', 'ge'),
                                 'planted.txt:5: ' + whole('Daed', 'alus')])


if __name__ == '__main__':
    unittest.main()
