"""Tests for a default install: the close runs, and the dashboard shows it, with subagent-ledger's folder named nowhere.

Each test copies the two skills into a scratch folder and works in a new git repository beside them, whose failure rows
and ledger are in the default folders. No config names a folder, SUBAGENT_LEDGER_DIR is not set and no flag names the
ledger. The skills are reached in the three ways an install gives: side by side in one repository, through links in a
harness's skills folder, and apart, with SUBAGENT_LEDGER_SCRIPTS naming the ledger's scripts. The installed roster is
the fixture's, so no command names one. Every row, call and label is invented.

Criteria: `assemble.py`, `validate.py draft` and `entries.py confirm` exit 0; the page shows the cited label line's
score and the labelling run's cost; the validator finds the close's send log, and refuses a draft that leaves out a call
the service refused; and where subagent-ledger is not there at all, each script that needs it says so in
one line that names it, and the page says the ledger could not be read.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import reflection_world  # noqa: E402
from ledger_scripts import LEDGER_SCRIPTS  # noqa: E402

SKILL = HERE.parent / 'skill'
SESSION = reflection_world.SESSION
NO_CACHE = shutil.ignore_patterns('__pycache__')
ANSWER = {'score': 2.4, 'probabilities': {'0': 0.05, '1': 0.1, '2': 0.25, '3': 0.6}, 'confidence': 0.3}
INPUT_TOKENS = 3800


class Install(unittest.TestCase):

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='agent-ethics-install-')).resolve()
        self.addCleanup(shutil.rmtree, str(self.root), True)
        self.world = reflection_world.World('session')
        self.addCleanup(self.world.close)
        self.skill = self.root / 'skills' / 'agent-ethics' / 'skill'
        for name in ('scripts', 'dashboard'):
            shutil.copytree(str(SKILL / name), str(self.skill / name), ignore=NO_CACHE)
        shutil.copytree(str(self.world.roster), str(self.skill / 'roster'))
        self.scripts = self.skill / 'scripts'
        self.env = dict((k, v) for k, v in os.environ.items()
                        if not k.startswith(('AGENT_ETHICS_', 'SUBAGENT_LEDGER_', 'GIT_')))
        self.env.update(PYTHONDONTWRITEBYTECODE='1', HOME=str(self.root / 'home'), GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_CONFIG_NOSYSTEM='1')
        self.repo = self.root / 'work'
        self.repo.mkdir()
        subprocess.run(['git', 'init', '-q'], cwd=str(self.repo), env=self.env, check=True)
        shutil.copytree(str(self.world.failures), str(self.repo / '.agent-ethics' / 'failures'))
        shutil.copytree(str(self.world.ledger), str(self.repo / '.subagent-ledger'))
        self.ledger_file = self.repo / '.subagent-ledger' / ('%s.jsonl' % SESSION)

    def put_ledger(self, folder):
        shutil.copytree(str(LEDGER_SCRIPTS), str(folder), ignore=NO_CACHE)

    def beside(self):
        self.put_ledger(self.root / 'skills' / 'subagent-ledger' / 'skill' / 'scripts')

    def run_script(self, name, *args):
        return subprocess.run([sys.executable, '-B', str(self.scripts / name)] + [str(a) for a in args],
                              cwd=str(self.repo), env=self.env, capture_output=True, text=True, timeout=120)

    def ok(self, name, *args):
        done = self.run_script(name, *args)
        self.assertEqual(done.returncode, 0, '%s: %s%s' % (name, done.stdout, done.stderr))
        return done.stdout

    def mint(self):
        return json.loads(self.ok('entries.py', 'mint', '--session', SESSION))['close_id']

    def labelled(self, close_id):
        """The ledger as a labelling run leaves it: the first label line's answers, and the run's own two records."""
        at = close_id.rsplit('@', 1)[1]
        lines = [json.loads(line) for line in self.ledger_file.read_text(encoding='utf-8').splitlines()]
        next(l for l in lines if l['record'] == 'label')['likelihoods'] = {'mode_alpha': ANSWER}
        run = {'call_id': 'call-run', 'session': SESSION, 'route': 'script', 'dispatched_at': at}
        lines += [dict(run, record='dispatch'),
                  dict(run, record='return', outcome='served', returned_at=at,
                       harness_payload={'run': 'labeller', 'requests': 2, 'served': 2, 'input_tokens': INPUT_TOKENS,
                                        'output_tokens': 360})]
        self.ledger_file.write_text(''.join(json.dumps(l) + '\n' for l in lines), encoding='utf-8')

    def assemble(self, close_id):
        return ('assemble.py', '--session', SESSION, '--close-id', close_id, '--labeller-state', 'ran', '--harness',
                'claude-code', '--model', 'fixture-model', '--transcript', self.world.transcript, '--out',
                self.root / 'draft.json')

    def draft(self, close_id, *extra):
        """(the draft assembled and filled as the agent fills it, the file holding it)."""
        self.ok(*(self.assemble(close_id) + extra))
        draft = self.world.fill(json.loads((self.root / 'draft.json').read_text(encoding='utf-8')))
        path = self.root / 'filled.json'
        path.write_text(json.dumps(draft), encoding='utf-8')
        return draft, path

    def confirm(self, draft, path):
        self.ok('entries.py', 'confirm', '--draft', path, '--session', SESSION, '--verdicts',
                json.dumps(reflection_world.all_confirmed(draft)))

    def dashboard(self):
        """The data the default install's page holds, after the build command has written the page."""
        self.ok('dashboard.py', 'build')
        self.assertTrue((self.repo / '.agent-ethics' / 'dashboard' / 'index.html').is_file())
        return json.loads(self.ok('dashboard_data.py'))

    def check_the_close(self):
        close_id = self.mint()
        self.labelled(close_id)
        draft, path = self.draft(close_id)
        self.assertIn({'kind': 'label_line', 'ref': 'call-b6-1'}, draft['items'][1]['evidence'])
        self.assertIn('all pass', self.ok('validate.py', 'draft', '--draft', path))
        self.confirm(draft, path)
        self.check_the_page()

    def check_the_page(self):
        data = self.dashboard()
        labelled = next(e for e in data['entries'] if e['number'] == 2)
        self.assertEqual((labelled['identification']['state'], labelled['identification'].get('label_line')),
                         ('scored', 'call-b6-1'), labelled['identification'])
        self.assertEqual(data['closes'][0]['usage']['input_tokens'], INPUT_TOKENS)
        self.assertGreater(data['closes'][0]['usage']['cost'], 0)


class TheCloseOnADefaultInstall(Install):

    def test_with_the_two_skills_side_by_side(self):
        self.beside()
        self.check_the_close()

    @unittest.skipIf(os.name == 'nt', 'a link needs rights a Windows user may not have')
    def test_with_both_skills_reached_through_links(self):
        self.beside()
        links = self.root / 'home' / '.claude' / 'skills'
        links.mkdir(parents=True)
        for name in ('agent-ethics', 'subagent-ledger'):
            (links / name).symlink_to(self.root / 'skills' / name / 'skill', target_is_directory=True)
        self.scripts = links / 'agent-ethics' / 'scripts'
        self.check_the_close()

    def test_with_the_variable_naming_the_ledgers_scripts(self):
        apart = self.root / 'elsewhere' / 'scripts'
        self.put_ledger(apart)
        self.env['SUBAGENT_LEDGER_SCRIPTS'] = str(apart)
        self.check_the_close()

    def test_a_draft_that_drops_a_refused_call_is_refused(self):
        self.beside()
        close_id = self.mint()
        self.world.entries = self.repo / '.agent-ethics' / self.ledger_file.name
        self.world.ledger = self.ledger_file.parent
        self.world.refused(close_id, 'call-b6-3')
        draft, path = self.draft(close_id)
        self.assertEqual([u['call_id'] for u in draft['unlabelled']], ['call-b6-3'])
        self.assertIn('all pass', self.ok('validate.py', 'draft', '--draft', path))
        path.write_text(json.dumps(dict(draft, unlabelled=[])), encoding='utf-8')
        done = self.run_script('validate.py', 'draft', '--draft', path)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn('call call-b6-3: ', done.stdout)


class EachReaderAlone(Install):
    """The assembler is given the ledger's folder here, so the script under test is the one that finds it itself."""

    def setUp(self):
        super().setUp()
        self.beside()
        close_id = self.mint()
        self.labelled(close_id)
        self.given = self.draft(close_id, '--subagent-ledger', self.repo / '.subagent-ledger')

    def test_the_validator_checks_the_draft(self):
        self.assertIn('all pass', self.ok('validate.py', 'draft', '--draft', self.given[1]))

    def test_the_dashboard_shows_the_label_line_and_the_runs_cost(self):
        self.confirm(*self.given)
        self.check_the_page()

    def test_the_dashboard_with_no_ledger_skill_builds_and_says_the_ledger_could_not_be_read(self):
        self.confirm(*self.given)
        shutil.rmtree(str(self.root / 'skills' / 'subagent-ledger'))
        labelled = next(e for e in self.dashboard()['entries'] if e['number'] == 2)
        self.assertEqual(labelled['identification']['state'], 'absent')
        self.assertIn('the subagent ledger could not be read', labelled['identification']['reason'])
        self.assertIn("subagent-ledger's ledger.py was not found at ", labelled['identification']['reason'])


class WithNoLedgerSkill(Install):

    def one_line(self, done, start):
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertEqual(done.stdout, '')
        (line,) = done.stderr.splitlines()
        self.assertTrue(line.startswith(start), line)

    def test_the_assembler_and_the_validator_say_so_in_one_line_that_names_it(self):
        self.one_line(self.run_script(*self.assemble(self.mint())),
                      "assemble.py: cannot assemble: subagent-ledger's ledger.py was not found at ")
        path = self.root / 'given.json'
        path.write_text(json.dumps({'session': SESSION, 'items': []}), encoding='utf-8')
        self.one_line(self.run_script('validate.py', 'draft', '--draft', path),
                      "validate.py: cannot check: subagent-ledger's ledger.py was not found at ")


if __name__ == '__main__':
    unittest.main()
