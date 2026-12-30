"""The scratch world the dashboard reader's and the build command's tests run in.

Each world copies `fixtures-dashboard-data/` (an entries folder, a subagent ledger and a harness transcript) and the
fixture roster into a temporary folder, and gives every command `--entries-folder`, `--roster`,
`--subagent-ledger` and `--transcripts` there, so nothing reads or writes outside it. `expected.json`, beside the
fixture, was written by hand; `short()` turns an entry id into its short name there ('A1#1').
"""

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
FIXTURE = HERE / 'fixtures-dashboard-data'
ROSTER = HERE / 'fixtures-reflection' / 'roster'
EXPECTED = json.loads((FIXTURE / 'expected.json').read_text(encoding='utf-8'))
CLEARED_VARIABLES = ('AGENT_ETHICS_LEDGER_DIR', 'AGENT_ETHICS_CONFIG', 'SUBAGENT_LEDGER_DIR', 'CLAUDE_CODE_SESSION_ID',
                     'CODEX_THREAD_ID')
CLOCK = '2026-10-20T09:00:00+11:00'

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def environment():
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    for name in CLEARED_VARIABLES:
        env.pop(name, None)
    return env


def close_id(name):
    return EXPECTED['closes'][name]['close_id']


def full(name):
    """'A1#1' as the entry id the records give it."""
    close, number = name.split('#')
    return '%s/%s' % (close_id(close), number)


SHORT = dict((full('%s#%d' % (close, n)), '%s#%d' % (close, n))
             for close in EXPECTED['closes'] for n in range(1, 6))
SESSION = EXPECTED['sessions']


def short(entry_id):
    return SHORT.get(entry_id, entry_id)


def run(script, *args, cwd=None):
    done = subprocess.run([sys.executable, '-B', str(SCRIPTS / script)] + [str(a) for a in args],
                          cwd=str(cwd) if cwd else None, capture_output=True, text=True, env=environment(),
                          timeout=120)
    return done.returncode, done.stdout, done.stderr


class World:

    def __init__(self, prefix='dashboard'):
        self.root = Path(tempfile.mkdtemp(prefix='agent-ethics-%s-' % prefix))
        shutil.copytree(str(FIXTURE), str(self.root / 'fixture'))
        self.entries = self.root / 'fixture' / 'entries'
        self.ledger = self.root / 'fixture' / 'subagent-ledger'
        self.transcripts = self.root / 'fixture' / 'transcripts'
        self.roster = ROSTER

    def close(self):
        shutil.rmtree(str(self.root), True)

    def common(self, clock=CLOCK, entries=None):
        return ['--entries-folder', entries or self.entries, '--roster', self.roster,
                '--subagent-ledger', self.ledger, '--transcripts', self.transcripts, '--clock', clock]

    def data(self, *extra, clock=CLOCK):
        """The dashboard data the reader prints, or an AssertionError with what it printed."""
        code, out, err = run('dashboard_data.py', *(self.common(clock) + list(extra)))
        if code != 0:
            raise AssertionError('dashboard_data.py exited %d: %s %s' % (code, out, err))
        return json.loads(out)

    def config(self, values):
        path = self.root / 'config.json'
        path.write_text(json.dumps(values), encoding='utf-8')
        return path


def by_short(data):
    return dict((short(e['entry_id']), e) for e in data['entries'])


def closes_by_short(data):
    names = dict((v['close_id'], k) for k, v in EXPECTED['closes'].items())
    return dict((names.get(c['close_id'], c['close_id']), c) for c in data['closes'])
