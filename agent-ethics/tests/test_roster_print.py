"""roster.py prints the roster a part at a time: the cues, chosen definitions, the virtues and one mode's names."""

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / 'skill' / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import roster  # noqa: E402

ROSTER = json.loads((SCRIPTS.parent / 'roster' / 'roster.json').read_text(encoding='utf-8'))


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = roster.main(list(argv))
    return code, out.getvalue().splitlines(), err.getvalue()


class PrintsAPartAtATime(unittest.TestCase):
    def test_cues_give_one_line_per_failure_mode(self):
        code, lines, _ = run('cues')
        self.assertEqual(code, 0)
        self.assertEqual([l.split(':', 1)[0] for l in lines], [m['id'] for m in ROSTER['failure_modes']])

    def test_definitions_can_be_limited_to_the_modes_named(self):
        first, second = ROSTER['failure_modes'][0]['id'], ROSTER['failure_modes'][1]['id']
        code, lines, _ = run('definitions', second, first)
        self.assertEqual((code, [l.split(':', 1)[0] for l in lines]), (0, [first, second]))
        self.assertEqual(len(run('definitions')[1]), len(ROSTER['failure_modes']))

    def test_an_unknown_id_is_refused(self):
        self.assertEqual(run('definitions', 'no-such-mode')[0], 1)
        self.assertEqual(run('mode', 'no-such-mode')[0], 1)

    def test_virtues_carry_their_inspection_surface(self):
        code, lines, _ = run('virtues')
        self.assertEqual((code, len(lines)), (0, len(ROSTER['virtues'])))
        self.assertTrue(all('Inspection surface:' in l for l in lines))

    def test_mode_prints_the_names_to_copy_as_written(self):
        mode = ROSTER['failure_modes'][0]
        code, lines, _ = run('mode', mode['id'])
        names = json.loads('\n'.join(lines))
        self.assertEqual((code, names['greek_name'], names['countered_by']), (0, mode['greek_name'], mode['countered_by']))


if __name__ == '__main__':
    unittest.main()
