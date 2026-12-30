"""Tests for the owner table's rows for Codex and OpenCode, `skill/scripts/owners.json`.

Codex is unprobed, so each of its classes is the agent's in both install states, and its scope states partial
support. OpenCode's rows follow its probe: the hook owns a failed tool call, a shell exit, an outside call and a
refusal before the call ran; the ledger read owns failed subagent and model calls where subagent-ledger's hooks are
installed; the agent owns the rest. The writer checks the whole table before any row, so the shipped table must pass
that check.
"""

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / 'skill' / 'scripts'
PRESENT, ABSENT = 'ledger_hooks_present', 'ledger_hooks_absent'
CLASSES = ('tool_failed', 'shell_exit_nonzero', 'subagent_failed', 'model_call_failed', 'outside_call_failed',
           'refused_before_run', 'excluded_tool_failed', 'judgement')
OPENCODE = {
    'tool_failed': ('hook', 'hook'),
    'shell_exit_nonzero': ('hook', 'hook'),
    'subagent_failed': ('ledger', 'agent'),
    'model_call_failed': ('ledger', 'agent'),
    'outside_call_failed': ('hook', 'hook'),
    'refused_before_run': ('hook', 'hook'),
    'excluded_tool_failed': ('agent', 'agent'),
    'judgement': ('agent', 'agent'),
}


def shipped():
    return json.loads((SCRIPTS / 'owners.json').read_text(encoding='utf-8'))['rows']


def writers(harness):
    return dict(((r['class'], r['install_state']), r['writer']) for r in shipped() if r['harness'] == harness)


class OwnerRows(unittest.TestCase):

    def test_codex_gives_every_class_to_the_agent_in_both_install_states(self):
        rows = [r for r in shipped() if r['harness'] == 'codex']
        self.assertEqual(len(rows), 16)
        self.assertEqual(writers('codex'), dict(((c, s), 'agent') for c in CLASSES for s in (PRESENT, ABSENT)))

    def test_opencode_gives_each_class_the_writer_its_probe_found(self):
        rows = [r for r in shipped() if r['harness'] == 'opencode']
        self.assertEqual(len(rows), 16)
        expected = {}
        for name, (present, absent) in OPENCODE.items():
            expected[(name, PRESENT)], expected[(name, ABSENT)] = present, absent
        self.assertEqual(writers('opencode'), expected)

    def test_every_row_states_a_signal(self):
        for row in shipped():
            self.assertTrue(row['signal'].strip(), row)

    def test_the_writer_accepts_the_shipped_table(self):
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.remove, str(SCRIPTS))
        import write_failure
        table, problem, code = write_failure.owner_table(None)
        self.assertIsNone(problem)
        self.assertEqual(code, 0)
        self.assertEqual(sorted(set(h for h, _, _ in table)), ['claude-code', 'codex', 'opencode'])


if __name__ == '__main__':
    unittest.main()
