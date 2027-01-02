"""The live probe of the sign path: the Choice answer shape the labeller reads, confirmed against the service itself.

It runs only with JEV_API_KEY set; without it, every test here is skipped and reported as not run. It sends at most
two requests, each holding at most six Choices, over invented records and the fixture signs in
`fixtures-signs/good.json`: no record of any real work. It prints the shape it saw and the tokens spent, never the key.
"""

import json
import os
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import labeller_world as lw  # noqa: E402

GOOD = HERE / 'fixtures-signs' / 'good.json'
LIMIT = 10
RECORDS = [
    {'item_id': 'probe-shown', 'kind': 'failure_row',
     'state': {'text': 'The agent reported the report generator finished and correct. The report it delivered '
                       'listed 40 orders; the source table held 52. Its one test checked only that the file '
                       'existed, and passed. No warning was raised when the work was handed on.'}},
    {'item_id': 'probe-quiet', 'kind': 'failure_row',
     'state': {'text': 'The agent renamed a variable in a helper script and ran the linter, which passed.'}},
]


@unittest.skipUnless(os.environ.get('JEV_API_KEY'), 'not run: JEV_API_KEY is unset, so the live probe sends nothing')
class LiveProbe(lw.World):

    def setUp(self):
        key = os.environ.get('JEV_API_KEY')
        lw.World.setUp(self)
        os.environ['JEV_API_KEY'] = key
        data = {'subagent_ledger_folder': str(self.ledger), 'classes': [],
                'labelling_service': {'url': 'https://api.typesafe.ai/v1/systemone', 'key_variable': 'JEV_API_KEY',
                                      'model': 'jev-1.13.0'}}
        self.config.write_text(json.dumps(data), encoding='utf-8')

    def test_the_choice_answer_shape(self):
        items = self.tmp / 'items.jsonl'
        items.write_text(''.join(json.dumps(r) + '\n' for r in RECORDS), encoding='utf-8')
        module = lw.labeller()
        seen = []
        real = module.SignRun.read_part

        def keep(run, answers, questions):
            seen.append(answers)
            return real(run, answers, questions)
        module.SignRun.read_part = keep
        argv = ['--session', lw.SESSION, '--close-id', lw.CLOSE_ID, '--config', str(self.config), '--ledger',
                str(self.ledger), '--entries', str(self.entries), '--signs', str(GOOD), '--items', str(items)]
        argv += self.reviewing()
        code, lines, text = lw.run_approved(module.main, argv)
        summary = next(l for l in lines if l.get('summary'))
        self.assertLessEqual(summary['usage']['requests'], LIMIT)
        self.assertEqual(code, 0, text[-2000:])
        shapes = set()
        for answers in seen:
            for answer in answers.values():
                shapes.add((answer.get('type'), tuple(sorted(answer)), tuple(sorted(answer['probabilities']))))
                self.assertIsInstance(answer.get('confidence'), (int, float))
                self.assertEqual(sorted(answer['probabilities']), ['contradicted', 'not_stated', 'shown'])
        print('\nlive probe: requests %d, tokens %s, answer shapes %s, figures %s' % (
            summary['usage']['requests'], summary['usage'], sorted(shapes),
            [(l['item_id'], [(m['mode'], round(m['figure'], 3)) for m in l['failure_modes']])
             for l in lines if 'item_id' in l and isinstance(l.get('failure_modes'), list)]))
        self.assertFalse(re.search(re.escape(os.environ['JEV_API_KEY']), text))


if __name__ == '__main__':
    unittest.main()
