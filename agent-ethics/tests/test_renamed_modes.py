"""Records written under a renamed mode's old id count under its new one (rulings 15 and 17, 25 October 2026).

confident-silence became elephas and padding became makrologia. A label line or entry carrying an old id, with its
underscore or hyphen form, is read as the new id. The control shows the same records count as unknown without the
mapping.
"""

import importlib.util
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / 'skill' / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def load():
    spec = importlib.util.spec_from_file_location('labeller_under_test', SCRIPTS / 'labeller.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def label_line(mode):
    return {'item': 'label_line', 'call_id': 'c-' + mode, 'failure_modes': [{'mode': mode, 'level': 3, 'p': 0.6}]}


OLD = ['confident-silence', 'confident_silence', 'padding']


class RenamedModes(unittest.TestCase):
    def counts(self, module):
        lines = [label_line(m) for m in OLD]
        return module.summary('s', lines, 'r', 'q', 0, [])['modes']

    def test_old_ids_count_under_the_new_ones(self):
        module = load()
        self.assertEqual(self.counts(module), {'elephas': 2, 'makrologia': 1})
        self.assertEqual(module.old_id('elephas'), 'elephas')
        self.assertEqual(module.old_id('lotus_eaters'), 'lotus-eaters')

    def test_without_the_mapping_they_count_as_unknown(self):
        module = load()
        module.old_id = lambda mode: mode.replace('_', '-')
        counts = self.counts(module)
        self.assertEqual(counts, {'confident-silence': 2, 'padding': 1})
        self.assertNotIn('elephas', counts)
        self.assertNotIn('makrologia', counts)

    def test_a_label_line_answer_under_the_old_id_is_found_for_the_new(self):
        import dashboard_data
        likelihoods = {'confident_silence': {'score': 2.0}, 'padding': {'score': 1.0}}
        self.assertEqual(dashboard_data.answer_for(likelihoods, 'elephas'), {'score': 2.0})
        self.assertEqual(dashboard_data.answer_for(likelihoods, 'makrologia'), {'score': 1.0})
        self.assertIsNone(dashboard_data.answer_for(likelihoods, 'echo'))


if __name__ == '__main__':
    unittest.main()
