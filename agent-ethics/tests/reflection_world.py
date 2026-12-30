"""The scratch world the assembler's, the validator's and the entries writer's tests run in.

Each world copies one fixture session from `fixtures-reflection/` (its failure rows, its subagent ledger and its
transcript) and the fixture roster into a temporary folder, and gives every command `--ledger`,
`--subagent-ledger`, `--roster` and `--entries` there, so nothing reads or writes outside it. `answers.json` holds the
agent's part of a reflection, the prose and the places the skeleton leaves, which `fill()` applies to a draft.
"""

import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PUBLIC = HERE.parent
SCRIPTS = PUBLIC / 'skill' / 'scripts'
FIXTURES = HERE / 'fixtures-reflection'
SESSION = 'b6a5e551-0000-4000-8000-000000000001'
OTHER_SESSION = 'b6a5e551-0000-4000-8000-000000000099'
CLEARED_VARIABLES = ('AGENT_ETHICS_LEDGER_DIR', 'AGENT_ETHICS_CONFIG', 'SUBAGENT_LEDGER_DIR', 'CLAUDE_CODE_SESSION_ID',
                     'CODEX_THREAD_ID')

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import screen  # noqa: E402


def row_id(n):
    """The fixture row numbered n (1, 3, 5, 7, 9 in the session; 11 and 13 in the mechanical-only one)."""
    return 'b6000000-0000-4000-8000-0000000000%02d' % n


def environment():
    env = dict(os.environ)
    for name in CLEARED_VARIABLES:
        env.pop(name, None)
    return env


def run(script, *args, cwd=None):
    """(exit code, stdout, stderr) of one script run with `python3 -B`."""
    done = subprocess.run([sys.executable, '-B', str(SCRIPTS / script)] + [str(a) for a in args],
                          capture_output=True, text=True, cwd=str(cwd) if cwd else None, env=environment(),
                          timeout=120)
    return done.returncode, done.stdout, done.stderr


def word_text(n):
    return ' '.join(['word'] * n)


class World:
    """One scratch folder holding a fixture session, the roster and an entries file."""

    def __init__(self, fixture='session'):
        self.tmp = Path(tempfile.mkdtemp(prefix='agent-ethics-b6-'))
        shutil.copytree(str(FIXTURES / fixture), str(self.tmp / 'session'))
        shutil.copytree(str(FIXTURES / 'roster'), str(self.tmp / 'roster'))
        self.failures = self.tmp / 'session' / 'failures'
        self.ledger = self.tmp / 'session' / 'subagent-ledger'
        self.transcript = self.tmp / 'session' / 'transcript.jsonl'
        self.roster = self.tmp / 'roster'
        self.entries = self.tmp / 'entries' / ('%s.jsonl' % SESSION)
        answers = self.tmp / 'session' / 'answers.json'
        self.answers = json.loads(answers.read_text(encoding='utf-8')) if answers.is_file() else None

    def close(self):
        shutil.rmtree(str(self.tmp), ignore_errors=True)

    def approved(self, close_id, call_id):
        """The send log where the user approved one call and no request went, as with no key."""
        log = screen.SendLog(self.entries, close_id)
        log.screened('ledger_return', call_id, screen.CLEARED, screen.BY_AGENT)
        log.approved('0' * 16, [('ledger_return', call_id, {})], {'url': 'https://labels.example/v1'})
        return log

    def refused(self, close_id, call_id):
        """What the labeller leaves where the user approved one call and the service refused it on every try: the
        send log's lines and the run's own two ledger records, and no label line."""
        log, tries = self.approved(close_id, call_id), 4
        for _try in range(tries):
            log.outcome(log.sending('ledger_return', call_id), 'ledger_return', call_id, answered=False)
        at = close_id.rsplit('@', 1)[1]
        call = {'call_id': 'call-run', 'session': SESSION, 'route': 'script', 'dispatched_at': at}
        records = [dict(call, record='dispatch', outcome='unrecorded (not yet returned)'),
                   dict(call, record='return', returned_at=at, outcome='failed',
                        outcome_reason={'class': 'other',
                                        'text': '1 of %d requests failed; the first: HTTP 503' % tries},
                        harness_payload={'run': 'labeller', 'requests': tries, 'served': 0, 'failed_tries': tries,
                                         'requests_failed': 1})]
        with (self.ledger / ('%s.jsonl' % SESSION)).open('a', encoding='utf-8') as handle:
            handle.write(''.join(json.dumps(record) + '\n' for record in records))

    # The commands, each given the world's folders

    def reads(self):
        return ['--ledger', self.failures, '--subagent-ledger', self.ledger, '--roster', self.roster]

    def mint(self, session=SESSION):
        code, out, err = run('entries.py', 'mint', '--session', session, '--entries', self.entries)
        if code != 0:
            raise AssertionError('mint exited %d: %s%s' % (code, out, err))
        return json.loads(out.strip().splitlines()[-1])['close_id']

    def assemble(self, close_id, *extra, transcript=True, script='assemble.py'):
        out_path = self.tmp / 'draft.json'
        args = ['--session', SESSION, '--close-id', close_id, '--labeller-state', 'ran', '--model', 'fixture-model',
                '--entries', self.entries, '--out', out_path] + self.reads()
        if transcript:
            args += ['--transcript', self.transcript]
        code, out, err = run(script, *(args + list(extra)))
        return code, out, err, (json.loads(out_path.read_text(encoding='utf-8')) if out_path.is_file() else None)

    def write_draft(self, draft, name='filled.json'):
        path = self.tmp / name
        path.write_text(json.dumps(draft, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
        return path

    def validate(self, draft):
        return run('validate.py', 'draft', '--draft', self.write_draft(draft, 'to-validate.json'), '--entries',
                   self.entries, *self.reads())

    def confirm(self, draft, verdicts, session=SESSION, entries=None, cwd=None, config=None):
        args = ['confirm', '--draft', self.write_draft(draft, 'to-confirm.json'), '--session', session,
                '--verdicts', json.dumps(verdicts), '--roster', self.roster]
        if config is not None:
            args += ['--config', config]
        elif entries is not False:
            args += ['--entries', entries or self.entries]
        return run('entries.py', *args, cwd=cwd)

    def state(self, close_id):
        code, out, err = run('entries.py', 'status', '--close-id', close_id, '--entries', self.entries)
        if code != 0:
            raise AssertionError('status exited %d: %s%s' % (code, out, err))
        return json.loads(out.strip().splitlines()[-1])['state']

    def records(self, path=None):
        path = Path(path or self.entries)
        data = path.read_bytes() if path.is_file() else b''
        return [json.loads(line) for line in data.decode('utf-8').split('\n') if line.strip()]

    # The agent's part

    def fill(self, draft):
        """The draft with answers.json applied: the prose, the modes the skeleton leaves, the added items and
        statements."""
        filled = copy.deepcopy(draft)
        by_number = dict((item['number'], item) for item in filled['items'])
        for number, fields in self.answers['items'].items():
            item = by_number[int(number)]
            for key, value in fields.items():
                if key == 'add_evidence':
                    item['evidence'] = item['evidence'] + copy.deepcopy(value)
                else:
                    item[key] = copy.deepcopy(value)
        for added in self.answers['add_items']:
            item = copy.deepcopy(added)
            item['number'] = len(filled['items']) + 1
            filled['items'].append(item)
        filled['shows_none'] = filled['shows_none'] + copy.deepcopy(self.answers['add_shows_none'])
        return filled

    def filled_draft(self):
        close_id = self.mint()
        code, out, err, draft = self.assemble(close_id)
        if code != 0:
            raise AssertionError('assemble exited %d: %s%s' % (code, out, err))
        return close_id, self.fill(draft)


def item(draft, number):
    return [i for i in draft['items'] if i['number'] == number][0]


def all_confirmed(draft):
    return [{'number': i['number'], 'verdict': 'confirmed'} for i in draft['items']]
