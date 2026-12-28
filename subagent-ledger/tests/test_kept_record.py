"""Controls for a kept part's record, and the count check's fault for a part answered keep and sent anyway.

A planning skill may answer, for a part it triaged, that the parent should keep the part and do it itself rather than
send it. The parent records a keep in a shell call of its own: the planning skill's script marks the part's pending
triage file, triage-<member>-<attempt>.json, as kept (its `kept` value). At the PostToolUse of that shell call the
capture writes the file as a kept record, a record kind of its own that is no call, and removes the file. The count
check counts kept records apart from calls, reports a kept file the capture has not written, and counts as a fault a
dispatch whose record carries a keep answer and no override of it.

A dispatch issued for a kept part before the parent's shell call ends leaves the kept file for its kept record. The
fault is counted only inside --since and --until, and reads unrecorded, never clean, where dispatches in the window do
not carry the fields it reads under the field setting. That note names the fields to turn on and never changes the
exit: the rest of the count check gives it. The fault passes over a dispatch whose own record shows that custody binds
the part and its sender is not among its custodians: the keep was refused, and custody, not the parent, sent the part.

A part kept and then sent anyway is a fault too, 'a kept part was sent': a dispatch whose member and attempt match a
kept record's in the same session, whichever came first, counted inside the window as `kept_sent`, zero included. It
reads a like note, naming member and attempt, where the session holds a kept record and dispatches in the window do
not carry those fields. A keep whose shell call fails gets no record at its PostToolUseFailure, and gets it at the
parent's next shell call that succeeds.

Each criterion has its paired cases: an empty one (zero of the thing, which must give an error or a stated reason,
never a silent pass) and a likeness (the right shape with the wrong substance, which must be told apart). Each test
named `test_tc..` was run on the code before the change and failed there, as was each later test named for neither; a
test named `test_control_..` passes on both and guards against a change that would over-reach.

The kept files are planted in the shape pending.schema.json gives them, so these tests need no other skill. No test
calls a live service. Each test has its own ledger folder; SUBAGENT_LEDGER_DIR is removed from the environment, and
HOME and CLAUDE_CONFIG_DIR name temporary folders.

Run from the skill's folder:  python3 -m unittest discover -s tests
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
SCRIPTS = HERE.parent / 'skill' / 'scripts'
CAPTURE = SCRIPTS / 'capture_claude_code.py'
CALLS = SCRIPTS / 'calls.py'
SESSION = '0d0d0d0d-7777-4888-8999-aaaaaaaaaaaa'
STAMP = '2026-12-07T01:00:00Z'
LATER = '2026-12-07T01:00:05Z'
KEPT_AT = '2026-12-07T01:02:00Z'
KEEP_QUESTION = 'd8-keep'
FAULT_SENT_AGAINST_KEEP = 'a part answered keep was sent with no override of the answer'
# The keep check's note where dispatches in the window do not carry the fields it reads.
KEEP_NOTE = ('unrecorded (%d dispatches do not carry decision_records or overrides under the field setting; '
             'turn on decision_records and overrides in config.json\'s fields to read them)')
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def lines(path):
    path = Path(path)
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def stamped(value, at=STAMP):
    return {'value': value, 'stamped_at': at}


def keep_record(answer='keep', probability=0.31):
    """A keep-or-send decision record, in the shape the planning skill writes every decision record."""
    return {'question': KEEP_QUESTION, 'definition_version': 0, 'answer': answer,
            'uncertainty_basis': {'probability_send': probability, 'line': 0.5, 'line_version': 0},
            'lane': 'delivered', 'final_disposition': 'pending'}


def triage_file(answer='keep', outcome='sent', chooser='the planning skill', plan_request=None, overrides=()):
    """A pending triage file for a part, holding every value a sent part's file holds, each stamped."""
    data = {
        'effort_unaided': stamped('medium', STAMP),
        'kind': stamped('inquiry', LATER),
        'decision_records': stamped([{'question': 'd1-act', 'answer': 'inquiry'},
                                     {'question': 'd4-effort', 'answer': 'high'}, keep_record(answer)], LATER),
        'triage_persona': stamped('reviewer', LATER),
        'persona_facts': stamped({'persona': 'reviewer', 'goal': 'reads and judges'}, LATER),
        'chosen_by': stamped('the planning skill', LATER),
        'overrides': stamped(list(overrides), LATER),
        'harness_assigned': stamped('harness-a', LATER),
        'sender': stamped('lead', LATER),
        'custodians': stamped(['lead', 'reviewer'], LATER),
        'custody_binds': stamped(False, LATER),
        'kept_or_sent': stamped(outcome, LATER),
        'kept_or_sent_by': stamped(chooser, LATER),
        'task': stamped('a-task', LATER),
    }
    if plan_request:
        data['plan_request'] = stamped(plan_request, LATER)
    return data


def kept_file(**kwargs):
    """A part's pending triage file as the keep script leaves it: its outcome stamped kept, and marked kept."""
    kwargs.setdefault('outcome', 'kept')
    data = triage_file(**kwargs)
    data['kept_or_sent'] = stamped('kept', KEPT_AT)
    data['kept'] = stamped(True, KEPT_AT)
    return data


# The values the capture copies from a part's pending triage file onto its kept record, under the same names.
KEPT_VALUES = ('kind', 'effort_unaided', 'decision_records', 'triage_persona', 'persona_facts', 'chosen_by',
               'overrides', 'below_line', 'triage_failure', 'harness_assigned', 'sender', 'custodians',
               'custody_binds', 'kept_or_sent', 'kept_or_sent_by', 'plan_request', 'task', 'kept')
# The values the custody and keep-or-send decisions add to a part's pending triage file, which a sent part's dispatch record carries too.
ADDED_VALUES = ('custodians', 'custody_binds', 'kept_or_sent', 'kept_or_sent_by', 'plan_request')


class World(unittest.TestCase):
    """A ledger folder, a working folder, the capture run as a hook runs it, and the count check."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='kept-record-'))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.ledger = self.tmp / 'ledger'
        self.ledger.mkdir()
        self.work = self.tmp / 'work'
        self.work.mkdir()
        self.config_dir = self.tmp / 'config'
        self.project = self.config_dir / 'projects' / 'p'
        self.project.mkdir(parents=True)
        (self.ledger / 'config.json').write_text(json.dumps({'fields': 'all'}), encoding='utf-8')

    def env(self):
        env = dict(os.environ, HOME=str(self.tmp / 'home'), CLAUDE_CONFIG_DIR=str(self.config_dir))
        env.pop('SUBAGENT_LEDGER_DIR', None)
        return env

    def hook(self, event, payload):
        done = subprocess.run([sys.executable, str(CAPTURE), event, '--ledger', str(self.ledger)],
                              input=json.dumps(payload), capture_output=True, text=True, env=self.env(),
                              cwd=str(self.work), timeout=60)
        self.assertEqual((done.returncode, done.stdout), (0, ''), done.stderr)

    def shell_post(self, call_id='toolu_bash_keep_1', command='python3 keep.py --pending x'):
        self.hook('PostToolUse', {'session_id': SESSION, 'cwd': str(self.work), 'tool_name': 'Bash',
                                  'hook_event_name': 'PostToolUse', 'tool_use_id': call_id,
                                  'tool_input': {'command': command},
                                  'tool_response': {'stdout': '', 'stderr': ''}})

    def dispatch(self, member, attempt, call_id):
        """A subagent call's dispatch, captured at its PreToolUse from a brief naming `member` and `attempt`."""
        brief = self.work / ('brief-%s-%s.md' % (member, attempt))
        brief.write_text('---\nmember: %s\nattempt: %s\n---\nDo the work.\n' % (member, attempt), encoding='utf-8')
        self.hook('PreToolUse', {'session_id': SESSION, 'transcript_path': str(self.tmp / 'none.jsonl'),
                                 'cwd': str(self.work), 'hook_event_name': 'PreToolUse', 'tool_name': 'Agent',
                                 'tool_use_id': call_id,
                                 'tool_input': {'description': 'a part', 'prompt': 'Read %s.' % brief,
                                                'subagent_type': 'general-purpose'}})
        return [r for r in self.records() if r.get('record') == 'dispatch' and r.get('call_id') == call_id][0]

    def pending(self):
        return self.ledger / '.pending' / SESSION

    def plant(self, member, attempt, data, raw=None):
        folder = self.pending()
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / ('triage-%s-%s.json' % (member, attempt))
        path.write_text(raw if raw is not None else json.dumps(data), encoding='utf-8')
        return path

    def records(self):
        return lines(self.ledger / ('%s.jsonl' % SESSION))

    def errors(self):
        return lines(self.ledger / 'capture-errors.jsonl')

    def kept_records(self):
        return [r for r in self.records() if r.get('record') == 'kept']

    def write(self, writer, **fields):
        import ledger
        found = getattr(ledger, writer)(ledger=str(self.ledger), session=SESSION, **fields)
        self.assertTrue(getattr(found, 'ok', False), self.errors())
        return found

    def one_call(self, call_id, **dispatch_fields):
        """A subagent call's two records, its dispatch carrying `dispatch_fields`."""
        self.write('dispatch', call_id=call_id, harness='claude-code', route='subagent', caller='parent',
                   project='p', brief='b', dispatched_at='2026-12-07T01:03:00.000Z', **dispatch_fields)
        self.write('ret', call_id=call_id, harness='claude-code', route='subagent', caller='parent', project='p',
                   agent_id='a-%s' % call_id, outcome='served', outcome_reason='none (served)',
                   returned_at='2026-12-07T01:05:00.000Z')

    def count_check(self, call_ids=(), *window):
        """The count check over a parent transcript that holds one Agent call for each id in `call_ids`, with
        `window`, such as --since and its time, passed on."""
        parent = self.project / ('%s.jsonl' % SESSION)
        parent.write_text(''.join(json.dumps({'type': 'assistant', 'uuid': 'p-%s' % c, 'message': {
            'id': 'p-%s' % c, 'role': 'assistant', 'model': 'test-model', 'stop_reason': 'tool_use',
            'content': [{'type': 'tool_use', 'id': c, 'name': 'Agent', 'input': {'prompt': 'x'}}],
            'usage': {'input_tokens': 1, 'output_tokens': 1}}}) + '\n' for c in call_ids), encoding='utf-8')
        done = subprocess.run([sys.executable, str(CALLS), '--session', SESSION, '--ledger', str(self.ledger),
                               '--json', '--count-check', '--harness', 'claude-code', '--transcript', str(parent)]
                              + list(window),
                              capture_output=True, text=True, env=self.env(), timeout=60)
        return done.returncode, json.loads(done.stdout)


# ---------------------------------------------------------------------------
# The kept record, written at the PostToolUse of the shell call that records the keep
# ---------------------------------------------------------------------------

class KeptRecordAtTheShellCall(World):

    def test_a_keep_recorded_in_a_shell_call_is_written_at_that_calls_post_tool_use(self):
        planted = self.plant('m-one', 2, kept_file(plan_request='pr-0001'))
        self.shell_post('toolu_bash_keep_1')
        found = self.kept_records()
        self.assertEqual(len(found), 1, self.errors())
        row = found[0]
        self.assertEqual((row['schema'], row['session'], row['member'], row['attempt'], row['recorded_at_call']),
                         ('subagent-ledger/1', SESSION, 'm-one', 2, 'toolu_bash_keep_1'))
        self.assertEqual(row['plan_request'], stamped('pr-0001', LATER))
        self.assertEqual(row['task'], stamped('a-task', LATER))
        self.assertEqual(row['kept'], stamped(True, KEPT_AT))
        self.assertEqual(row['kept_or_sent'], stamped('kept', KEPT_AT))
        self.assertFalse(planted.exists(), 'no kept file outlives its record')
        self.assertEqual(self.errors(), [])

    def test_the_kept_record_carries_every_value_the_file_holds_with_its_stamp(self):
        data = kept_file(plan_request='pr-0002')
        self.plant('m-two', 1, data)
        self.shell_post()
        row = self.kept_records()[0]
        for name in KEPT_VALUES:
            with self.subTest(value=name):
                if name in data:
                    self.assertEqual(row[name], data[name])
                else:
                    self.assertEqual(row[name], 'unrecorded (the pending triage file was copied and carries no '
                                                '%s)' % name)

    def test_a_kept_record_is_no_call_it_carries_no_call_id_agent_or_return(self):
        self.plant('m-three', 1, kept_file())
        self.shell_post()
        row = self.kept_records()[0]
        for name in ('call_id', 'agent_id', 'dispatched_at', 'returned_at', 'outcome', 'answer_path', 'tokens'):
            self.assertNotIn(name, row)
        self.assertEqual([r for r in self.records() if r.get('record') in ('dispatch', 'return')], [])

    def test_likeness_the_writer_refuses_a_kept_record_carrying_a_call_id(self):
        import ledger
        values = dict((name, value) for name, value in kept_file().items())
        written = ledger.kept(ledger=str(self.ledger), session=SESSION, member='m', attempt=1,
                              recorded_at_call='toolu_bash_1', call_id='toolu_x_1', **values)
        self.assertFalse(written.ok)
        self.assertEqual(self.kept_records(), [])
        self.assertEqual([e['record'] for e in self.errors()], ['kept'])

    def test_empty_a_shell_call_with_no_kept_file_writes_no_kept_record_and_no_error(self):
        self.shell_post()
        self.assertEqual(self.kept_records(), [])
        self.assertEqual(self.errors(), [])
        code, out = self.count_check()
        self.assertEqual(out['count_check'].get('kept'), 0, 'zero kept parts is reported as zero, never left out')

    def test_control_a_triage_file_not_marked_kept_is_left_for_its_dispatch(self):
        planted = self.plant('m-four', 1, triage_file())
        self.shell_post()
        self.assertEqual(self.kept_records(), [])
        self.assertTrue(planted.exists(), 'a part not kept keeps its file until its dispatch takes it')

    def test_likeness_a_malformed_kept_file_writes_an_error_line_at_stage_pending_and_is_removed(self):
        data = kept_file()
        data['kept'] = {'value': True}  # no stamp
        planted = self.plant('m-five', 1, data)
        self.shell_post()
        self.assertEqual(self.kept_records(), [])
        found = [e for e in self.errors() if e.get('stage') == 'pending']
        self.assertEqual([e['record'] for e in found], ['kept'], self.errors())
        self.assertFalse(planted.exists())

    def test_a_members_own_shell_call_writes_no_kept_record(self):
        planted = self.plant('m-six', 1, kept_file())
        self.hook('PostToolUse', {'session_id': SESSION, 'cwd': str(self.work), 'tool_name': 'Bash',
                                  'agent_id': 'a-member', 'hook_event_name': 'PostToolUse',
                                  'tool_use_id': 'toolu_bash_m_1', 'tool_input': {'command': 'ls'},
                                  'tool_response': {'stdout': '', 'stderr': ''}})
        self.assertEqual(self.kept_records(), [])
        self.assertTrue(planted.exists())
        self.shell_post('toolu_bash_parent_1')
        self.assertEqual(len(self.kept_records()), 1, 'the parent records its own keep')

    def test_the_error_line_names_a_kept_record_it_could_not_write(self):
        import ledger
        line = {'schema': 'subagent-ledger-error/1', 'at': '2026-12-07T01:00:00Z', 'session': SESSION,
                'call_id': 'unrecorded (none)', 'agent_id': 'unrecorded (none)', 'record': 'kept',
                'harness': 'claude-code', 'event': 'PostToolUse', 'stage': 'pending', 'reason': 'r',
                'payload_keys': []}
        self.assertEqual(ledger.validate(line, ledger.load_schema(), ref='#/$defs/error'), [])


# ---------------------------------------------------------------------------
# The custody and keep-or-send values on a sent part's dispatch record
# ---------------------------------------------------------------------------

class SentPartCarriesTheAddedValues(World):

    def test_a_sent_parts_dispatch_record_carries_the_added_values_with_their_stamps(self):
        brief = self.work / 'brief.md'
        brief.write_text('---\nmember: m-sent\nattempt: 1\n---\nDo the work.\n', encoding='utf-8')
        data = triage_file(answer='send', plan_request='pr-0003')
        planted = self.plant('m-sent', 1, data)
        self.hook('PreToolUse', {'session_id': SESSION, 'transcript_path': str(self.tmp / 'none.jsonl'),
                                 'cwd': str(self.work), 'hook_event_name': 'PreToolUse', 'tool_name': 'Agent',
                                 'tool_use_id': 'toolu_sent_1',
                                 'tool_input': {'description': 'a part', 'prompt': 'Read %s.' % brief,
                                                'subagent_type': 'general-purpose'}})
        sent = [r for r in self.records() if r.get('record') == 'dispatch'][0]
        for name in ADDED_VALUES:
            with self.subTest(value=name):
                self.assertEqual(sent[name], data[name])
        self.assertNotIn('kept', sent)
        self.assertFalse(planted.exists())
        self.assertEqual(self.errors(), [])


# ---------------------------------------------------------------------------
# A dispatch for a kept part, issued after the keep and before the parent's shell call ends
# ---------------------------------------------------------------------------

MARKED_KEPT = "unrecorded (the part's pending triage file is marked kept)"


class DispatchOfAKeptPart(World):

    def test_a_dispatch_leaves_a_file_marked_kept_and_carries_no_value_from_it(self):
        planted = self.plant('m-both', 1, kept_file(plan_request='pr-0006'))
        sent = self.dispatch('m-both', 1, 'toolu_sent_kept_1')
        self.assertTrue(planted.exists(), 'a file marked kept waits for the shell call that records the keep')
        for name in ADDED_VALUES + ('decision_records', 'overrides', 'effort_unaided'):
            with self.subTest(value=name):
                self.assertEqual(sent[name], MARKED_KEPT)
        self.assertNotIn('kept', sent)
        self.assertEqual(self.kept_records(), [])
        self.assertEqual(self.errors(), [])

    def test_the_next_parent_shell_call_writes_the_kept_record_and_removes_the_file(self):
        data = kept_file(plan_request='pr-0007')
        planted = self.plant('m-both', 2, data)
        self.dispatch('m-both', 2, 'toolu_sent_kept_2')
        self.shell_post('toolu_bash_after_1')
        found = self.kept_records()
        self.assertEqual(len(found), 1, self.errors())
        self.assertEqual((found[0]['member'], found[0]['attempt'], found[0]['recorded_at_call']),
                         ('m-both', 2, 'toolu_bash_after_1'))
        self.assertEqual(found[0]['kept'], data['kept'])
        self.assertEqual(found[0]['decision_records'], data['decision_records'])
        self.assertFalse(planted.exists(), 'no kept file outlives its record')
        self.assertEqual(self.errors(), [])

    def test_control_a_file_not_marked_kept_is_still_taken_by_its_dispatch(self):
        data = triage_file(answer='send')
        planted = self.plant('m-sent2', 1, data)
        sent = self.dispatch('m-sent2', 1, 'toolu_sent_plain_1')
        self.assertEqual(sent['decision_records'], data['decision_records'])
        self.assertFalse(planted.exists())


# ---------------------------------------------------------------------------
# At the count check: kept records counted apart from calls, and a kept file still pending reported
# ---------------------------------------------------------------------------

class CountedApart(World):

    def kept(self, member, attempt=1, **more):
        """A kept record as the capture writes it: every value, the file's or unrecorded where it carries none."""
        values = kept_file(**more)
        for name in KEPT_VALUES:
            values.setdefault(name, 'unrecorded (the pending triage file was copied and carries no %s)' % name)
        self.write('kept', member=member, attempt=attempt, recorded_at_call='toolu_bash_%s' % member, **values)

    def test_likeness_a_kept_record_is_not_counted_as_a_call(self):
        self.one_call('toolu_c_1')
        self.kept('m-k1')
        self.kept('m-k2', plan_request='pr-0004')
        code, out = self.count_check(['toolu_c_1'])
        self.assertEqual([row['call_id'] for row in out['calls']], ['toolu_c_1'])
        self.assertEqual(out['count_check']['difference'], 0)
        self.assertEqual(out['count_check']['kept'], 2)
        self.assertEqual(code, 0, out)

    def test_a_kept_parts_file_still_pending_at_the_count_check_is_reported_as_a_pending_file_with_no_record(self):
        self.one_call('toolu_c_2')
        self.plant('m-left', 3, kept_file())
        code, out = self.count_check(['toolu_c_2'])
        found = [a for a in out['absences'] if 'triage-m-left-3.json' in a.get('reason', '')]
        self.assertEqual(len(found), 1, out['absences'])
        self.assertTrue(found[0]['reason'].startswith("a kept part's pending file has no record"), found)
        self.assertEqual(out['count_check']['kept'], 0)

    def test_t7_a_count_difference_and_a_kept_part_with_no_record_each_carry_their_own_label(self):
        self.one_call('toolu_c_t7')
        self.plant('m-t7', 1, kept_file())
        for name, call_ids in (('more in the transcript', ['toolu_c_t7', 'toolu_c_t7_other']),
                               ('more in the ledger', [])):
            with self.subTest(name):
                code, out = self.count_check(call_ids)
                labels = dict((a['call_id'], a['reason']) for a in out['absences'])
                self.assertEqual(sorted(labels), ['unrecorded (a count names no call)',
                                                  'unrecorded (a kept part makes no call)'], out['absences'])
                self.assertIn('subagent dispatch', labels['unrecorded (a count names no call)'])
                self.assertIn('triage-m-t7-1.json', labels['unrecorded (a kept part makes no call)'])
                self.assertEqual(code, 4)

    def test_control_a_triage_file_not_marked_kept_is_not_reported_as_a_kept_file(self):
        self.one_call('toolu_c_3')
        self.plant('m-waiting', 1, triage_file())
        code, out = self.count_check(['toolu_c_3'])
        self.assertEqual([a for a in out['absences'] if 'triage-m-waiting-1.json' in a.get('reason', '')], [])


# ---------------------------------------------------------------------------
# A dispatch whose record carries a keep answer and no override of it is a count-check fault
# ---------------------------------------------------------------------------

class SentAgainstKeep(World):

    def sent(self, call_id, answer='keep', overrides=(), plan_request=None):
        data = triage_file(answer=answer, plan_request=plan_request, overrides=overrides)
        values = dict((name, data[name]) for name in ('decision_records', 'overrides'))
        if plan_request:
            values['plan_request'] = data['plan_request']
        self.one_call(call_id, **values)

    def test_a_part_sent_as_one_part_answered_keep_with_no_override_is_a_fault(self):
        self.sent('toolu_k_1')
        code, out = self.count_check(['toolu_k_1'])
        self.assertEqual(out['count_check']['faults'].get(FAULT_SENT_AGAINST_KEEP), 1, out['count_check'])
        self.assertEqual(code, 4)

    def test_the_same_in_a_divided_delegation_is_a_fault(self):
        self.sent('toolu_k_2', plan_request='pr-0005')
        self.sent('toolu_k_3', answer='send', plan_request='pr-0005')
        code, out = self.count_check(['toolu_k_2', 'toolu_k_3'])
        self.assertEqual(out['count_check']['faults'].get(FAULT_SENT_AGAINST_KEEP), 1, out['count_check'])
        self.assertEqual(code, 4)

    def test_control_the_same_with_an_override_of_the_answer_is_no_fault(self):
        override = {'decision': KEEP_QUESTION, 'decision_answer': 'keep', 'probability_send': 0.31,
                    'outcome_chosen': 'sent', 'reason': 'the parent is out of context', 'at': LATER}
        self.sent('toolu_k_4', overrides=[override])
        code, out = self.count_check(['toolu_k_4'])
        self.assertEqual((code, out['count_check']['faults']), (0, {}))

    def test_likeness_an_override_of_another_decision_does_not_answer_a_keep(self):
        override = {'decision': 'd4-effort', 'decision_level': 'high', 'level_passed': 'low', 'reason': 'r',
                    'at': LATER}
        self.sent('toolu_k_5', overrides=[override])
        code, out = self.count_check(['toolu_k_5'])
        self.assertEqual(out['count_check']['faults'].get(FAULT_SENT_AGAINST_KEEP), 1, out['count_check'])

    def test_control_a_part_answered_send_or_unrecorded_is_no_fault(self):
        self.sent('toolu_k_6', answer='send')
        self.sent('toolu_k_7', answer='unrecorded (the request timed out)')
        code, out = self.count_check(['toolu_k_6', 'toolu_k_7'])
        self.assertEqual((code, out['count_check']['faults']), (0, {}))

    def test_control_empty_a_dispatch_with_no_decision_records_is_no_fault(self):
        self.one_call('toolu_k_8')
        code, out = self.count_check(['toolu_k_8'])
        self.assertEqual((code, out['count_check']['faults']), (0, {}))


    def test_under_the_default_setting_a_part_answered_keep_and_sent_reads_the_note_and_keeps_the_exit(self):
        (self.ledger / 'config.json').write_text(json.dumps({'fields': 'default'}), encoding='utf-8')
        self.sent('toolu_k_9')
        code, out = self.count_check(['toolu_k_9'])
        self.assertEqual(code, 0, 'the note never changes the exit: the rest of the count check gives it')
        self.assertEqual(out['count_check']['faults'], {FAULT_SENT_AGAINST_KEEP: KEEP_NOTE % 1})

    def test_under_the_default_setting_a_session_with_no_triage_keeps_the_exit_it_gave_before_the_keep_check(self):
        (self.ledger / 'config.json').write_text(json.dumps({'fields': 'default'}), encoding='utf-8')
        self.one_call('toolu_k_17')
        self.one_call('toolu_k_18')
        code, out = self.count_check(['toolu_k_17', 'toolu_k_18'])
        self.assertEqual((code, out['count_check']['difference']), (0, 0))
        self.assertEqual(out['count_check']['faults'], {FAULT_SENT_AGAINST_KEEP: KEEP_NOTE % 2})

    def test_control_under_the_default_setting_another_fault_still_sets_the_exit(self):
        (self.ledger / 'config.json').write_text(json.dumps({'fields': 'default'}), encoding='utf-8')
        self.one_call('toolu_k_19')
        code, out = self.count_check(['toolu_k_19', 'toolu_k_20'])
        self.assertEqual(code, 4, 'a call the ledger missed is a difference, and the note does not hide it')
        self.assertIsInstance(out['count_check']['faults'].get(FAULT_SENT_AGAINST_KEEP), str)

    def test_under_a_list_leaving_out_overrides_the_keep_check_reads_unrecorded(self):
        (self.ledger / 'config.json').write_text(json.dumps({'fields': ['decision_records']}), encoding='utf-8')
        self.sent('toolu_k_10')
        self.sent('toolu_k_11', answer='send')
        code, out = self.count_check(['toolu_k_10', 'toolu_k_11'])
        self.assertEqual(code, 0)
        self.assertEqual(out['count_check']['faults'], {FAULT_SENT_AGAINST_KEEP: KEEP_NOTE % 2})

    def test_control_under_all_the_same_part_is_the_fault_as_before(self):
        self.sent('toolu_k_12')
        code, out = self.count_check(['toolu_k_12'])
        self.assertEqual((code, out['count_check']['faults']), (4, {FAULT_SENT_AGAINST_KEEP: 1}))

    def test_a_fault_before_since_is_not_reported(self):
        self.sent('toolu_k_13')  # dispatched at 01:03
        code, out = self.count_check((), '--since', '2026-12-07T01:10:00Z')
        self.assertEqual((code, out['count_check']['faults']), (0, {}), out['count_check'])

    def test_a_fault_after_until_is_not_reported(self):
        self.sent('toolu_k_14')  # dispatched at 01:03
        code, out = self.count_check((), '--until', '2026-12-07T01:01:00Z')
        self.assertEqual((code, out['count_check']['faults']), (0, {}), out['count_check'])

    def test_control_a_fault_inside_the_window_is_reported(self):
        self.sent('toolu_k_15')  # dispatched at 01:03
        code, out = self.count_check(['toolu_k_15'], '--since', '2026-12-07T01:00:00Z', '--until',
                                     '2026-12-07T01:10:00Z')
        self.assertEqual(out['count_check']['faults'].get(FAULT_SENT_AGAINST_KEEP), 1, out['count_check'])

    def test_control_a_dispatch_outside_the_window_under_the_default_setting_is_not_counted_unread(self):
        (self.ledger / 'config.json').write_text(json.dumps({'fields': 'default'}), encoding='utf-8')
        self.sent('toolu_k_16')  # dispatched at 01:03
        code, out = self.count_check((), '--since', '2026-12-07T01:10:00Z')
        self.assertEqual((code, out['count_check']['faults']), (0, {}), out['count_check'])


# ---------------------------------------------------------------------------
# A part custody binds, answered keep, whose sender is not among its custodians: the keep script refuses the keep, no
# override reaches it, and custody, not the parent, sends the part. The keep check passes over it, reading only the
# dispatch record's own values.
# ---------------------------------------------------------------------------

# The keep check's note where a dispatch answered keep, with no override, does not carry the custody values.
CUSTODY_NOTE = ('unrecorded (%d dispatches do not carry sender, custodians or custody_binds under the field setting; '
                'turn on sender, custodians and custody_binds in config.json\'s fields to read them)')
# The same note where dispatches leave out both the decision values and the custody values.
BOTH_NOTE = ('unrecorded (%d dispatches do not carry decision_records, overrides, sender, custodians or custody_binds '
             'under the field setting; turn on decision_records, overrides, sender, custodians and custody_binds in '
             'config.json\'s fields to read them)')


class CustodySentIt(World):

    def sent(self, call_id, sender='lead', custodians=('reviewer',), binds=True, answer='keep'):
        """A part's dispatch record carrying its keep-or-send answer and its custody values, each stamped."""
        data = triage_file(answer=answer)
        data['sender'] = stamped(sender, LATER)
        data['custodians'] = stamped(list(custodians) if isinstance(custodians, (list, tuple)) else custodians, LATER)
        data['custody_binds'] = stamped(binds, LATER)
        self.one_call(call_id, **dict((name, data[name]) for name in
                                      ('decision_records', 'overrides', 'sender', 'custodians', 'custody_binds')))

    def test_a_bound_part_answered_keep_sent_by_a_sender_not_among_its_custodians_is_no_fault(self):
        self.sent('toolu_cu_1', sender='lead', custodians=['reviewer', 'builder'])
        code, out = self.count_check(['toolu_cu_1'])
        self.assertEqual((code, out['count_check']['faults']), (0, {}), out['count_check'])

    def test_control_the_same_where_the_sender_is_among_the_custodians_is_the_fault(self):
        self.sent('toolu_cu_2', sender='lead', custodians=['reviewer', 'lead'])
        code, out = self.count_check(['toolu_cu_2'])
        self.assertEqual((code, out['count_check']['faults']), (4, {FAULT_SENT_AGAINST_KEEP: 1}), out['count_check'])

    def test_control_an_unbound_part_answered_keep_and_sent_with_no_override_is_the_fault(self):
        self.sent('toolu_cu_3', sender='lead', custodians=['reviewer'], binds=False)
        code, out = self.count_check(['toolu_cu_3'])
        self.assertEqual((code, out['count_check']['faults']), (4, {FAULT_SENT_AGAINST_KEEP: 1}), out['count_check'])

    def test_a_bound_part_whose_record_carries_no_sender_under_all_is_no_fault(self):
        # An unrecorded sender is no custodian, as the keep script reads it, so the keep was refused and custody
        # sent the part.
        self.sent('toolu_cu_4', sender='unrecorded (the session gave no persona)', custodians=['reviewer'])
        code, out = self.count_check(['toolu_cu_4'])
        self.assertEqual((code, out['count_check']['faults']), (0, {}), out['count_check'])

    def test_a_bound_part_whose_custodians_are_unrecorded_answered_keep_and_sent_is_the_fault(self):
        # With no list of custodians the record cannot show that custody, not the parent, sent the part.
        self.sent('toolu_cu_nl_1', sender='lead', custodians='unrecorded (the register names no custodian)')
        code, out = self.count_check(['toolu_cu_nl_1'])
        self.assertEqual((code, out['count_check']['faults']), (4, {FAULT_SENT_AGAINST_KEEP: 1}), out['count_check'])

    def test_a_bound_part_whose_custodians_are_a_single_name_not_a_list_answered_keep_and_sent_is_the_fault(self):
        self.sent('toolu_cu_nl_2', sender='lead', custodians='reviewer')
        code, out = self.count_check(['toolu_cu_nl_2'])
        self.assertEqual((code, out['count_check']['faults']), (4, {FAULT_SENT_AGAINST_KEEP: 1}), out['count_check'])

    def test_custody_passes_over_only_its_own_dispatch_and_an_unbound_one_beside_it_is_the_fault(self):
        self.sent('toolu_cu_5', sender='lead', custodians=['reviewer'])
        self.sent('toolu_cu_6', sender='lead', custodians=['reviewer'], binds=False)
        code, out = self.count_check(['toolu_cu_5', 'toolu_cu_6'])
        self.assertEqual((code, out['count_check']['faults']), (4, {FAULT_SENT_AGAINST_KEEP: 1}), out['count_check'])

    def test_under_a_list_leaving_out_the_custody_values_a_part_answered_keep_and_sent_reads_unrecorded(self):
        (self.ledger / 'config.json').write_text(json.dumps({'fields': ['decision_records', 'overrides']}),
                                                 encoding='utf-8')
        self.sent('toolu_cu_7')
        code, out = self.count_check(['toolu_cu_7'])
        self.assertEqual(code, 0, 'the note never changes the exit: the rest of the count check gives it')
        self.assertEqual(out['count_check']['faults'], {FAULT_SENT_AGAINST_KEEP: CUSTODY_NOTE % 1})

    def test_control_under_a_list_leaving_out_the_custody_values_a_part_answered_send_is_no_fault(self):
        (self.ledger / 'config.json').write_text(json.dumps({'fields': ['decision_records', 'overrides']}),
                                                 encoding='utf-8')
        self.sent('toolu_cu_8', answer='send')
        code, out = self.count_check(['toolu_cu_8'])
        self.assertEqual((code, out['count_check']['faults']), (0, {}), out['count_check'])

    def test_dispatches_leaving_out_both_kinds_of_value_read_one_note_naming_both(self):
        (self.ledger / 'config.json').write_text(json.dumps({'fields': ['decision_records', 'overrides']}),
                                                 encoding='utf-8')
        self.sent('toolu_cu_9')
        (self.ledger / 'config.json').write_text(json.dumps({'fields': 'default'}), encoding='utf-8')
        self.sent('toolu_cu_10')
        code, out = self.count_check(['toolu_cu_9', 'toolu_cu_10'])
        self.assertEqual(code, 0)
        self.assertEqual(out['count_check']['faults'], {FAULT_SENT_AGAINST_KEEP: BOTH_NOTE % 2})


# ---------------------------------------------------------------------------
# A kept part sent anyway: a dispatch whose member and attempt match a kept record's in the same session
# ---------------------------------------------------------------------------

FAULT_KEPT_SENT = 'a kept part was sent'
# The kept-part check's note where dispatches in the window do not carry the fields it reads.
KEPT_SENT_NOTE = ('unrecorded (%d dispatches do not carry member or attempt under the field setting; '
                  'turn on member and attempt in config.json\'s fields to read them)')
OTHER_SESSION = '0d0d0d0d-7777-4888-8999-bbbbbbbbbbbb'


class KeptPartSent(World):

    def kept(self, member, attempt=1, session=SESSION, **more):
        """A kept record as the capture writes it, in `session`'s ledger file."""
        import ledger
        values = kept_file(**more)
        for name in KEPT_VALUES:
            values.setdefault(name, 'unrecorded (the pending triage file was copied and carries no %s)' % name)
        found = ledger.kept(ledger=str(self.ledger), session=session, member=member, attempt=attempt,
                            recorded_at_call='toolu_bash_%s_%s' % (member, attempt), **values)
        self.assertTrue(found.ok, self.errors())

    def keep(self, member, attempt, call_id, **more):
        """A part kept as the keep script leaves it, its record written at the parent's shell call."""
        self.plant(member, attempt, kept_file(**more))
        self.shell_post(call_id)
        self.assertEqual([(r['member'], r['attempt']) for r in self.kept_records()
                          if (r['member'], r['attempt']) == (member, attempt)], [(member, attempt)], self.errors())

    def shell_failed(self, call_id='toolu_bash_failed_1', agent_id=None):
        """A shell call that exits non-zero: the harness sends PostToolUseFailure, not PostToolUse."""
        payload = {'session_id': SESSION, 'cwd': str(self.work), 'tool_name': 'Bash',
                   'hook_event_name': 'PostToolUseFailure', 'tool_use_id': call_id,
                   'tool_input': {'command': 'python3 keep.py --pending x'}, 'error': 'Exit code 1\nfailed'}
        if agent_id:
            payload['agent_id'] = agent_id
        self.hook('PostToolUseFailure', payload)

    def test_a_session_with_no_kept_record_reports_zero_kept_parts_sent(self):
        self.one_call('toolu_ks_1', member='m-a', attempt=1)
        code, out = self.count_check(['toolu_ks_1'])
        self.assertEqual(out['count_check'].get('kept_sent'), 0, 'zero kept parts sent is reported, never left out')
        self.assertNotIn(FAULT_KEPT_SENT, out['count_check']['faults'])
        self.assertEqual(code, 0, out)

    def test_empty_a_session_with_no_part_triaged_reports_zero_keep_or_send_answers(self):
        self.one_call('toolu_ka_1', member='m-a', attempt=1)
        code, out = self.count_check(['toolu_ka_1'])
        self.assertEqual(out['count_check'].get('answered'), 0, 'zero answers is reported, never left out')
        self.assertEqual(code, 0, out)

    def test_control_two_parts_answered_send_report_two_keep_or_send_answers(self):
        self.plant('m-b1', 1, triage_file(answer='send'))
        self.dispatch('m-b1', 1, 'toolu_ka_2')
        self.plant('m-b2', 1, triage_file(answer='send'))
        self.dispatch('m-b2', 1, 'toolu_ka_3')
        code, out = self.count_check(['toolu_ka_2', 'toolu_ka_3'])
        self.assertEqual(out['count_check'].get('answered'), 2, out['count_check'])
        self.assertEqual(code, 0, out)

    def test_a_failed_keep_or_send_request_is_no_answer(self):
        self.plant('m-f1', 1, triage_file(answer='unrecorded (the request failed: timed out)'))
        self.dispatch('m-f1', 1, 'toolu_ka_4')
        self.plant('m-f2', 1, triage_file(answer='unrecorded (the request failed: timed out)'))
        self.dispatch('m-f2', 1, 'toolu_ka_5')
        code, out = self.count_check(['toolu_ka_4', 'toolu_ka_5'])
        self.assertEqual(out['count_check'].get('answered'), 0, out['count_check'])

    def test_a_part_kept_with_the_keep_script_then_dispatched_under_its_member_and_attempt_is_a_fault(self):
        self.keep('m-k', 1, 'toolu_bash_keep_k')
        self.dispatch('m-k', 1, 'toolu_ks_2')
        code, out = self.count_check(['toolu_ks_2'])
        self.assertEqual(out['count_check']['faults'].get(FAULT_KEPT_SENT), 1, out['count_check'])
        self.assertEqual(out['count_check'].get('kept_sent'), 1)
        self.assertEqual(code, 4)

    def test_the_same_in_a_divided_delegation_is_a_fault(self):
        self.keep('m-p1', 1, 'toolu_bash_keep_p1', plan_request='pr-0101')
        self.plant('m-p2', 1, triage_file(answer='send', plan_request='pr-0101'))
        self.dispatch('m-p2', 1, 'toolu_ks_3')
        self.dispatch('m-p1', 1, 'toolu_ks_4')
        code, out = self.count_check(['toolu_ks_3', 'toolu_ks_4'])
        self.assertEqual(out['count_check']['faults'].get(FAULT_KEPT_SENT), 1, out['count_check'])
        self.assertEqual(code, 4)

    def test_a_part_answered_send_overridden_to_keep_kept_then_sent_is_this_fault_and_not_the_keep_answer_fault(self):
        override = {'decision': KEEP_QUESTION, 'decision_answer': 'send', 'probability_send': 0.82,
                    'outcome_chosen': 'kept', 'reason': 'the part is two lines', 'at': LATER}
        self.keep('m-o', 1, 'toolu_bash_keep_o', answer='send', overrides=[override])
        self.dispatch('m-o', 1, 'toolu_ks_5')
        code, out = self.count_check(['toolu_ks_5'])
        self.assertEqual(out['count_check']['faults'], {FAULT_KEPT_SENT: 1}, out['count_check'])
        self.assertEqual(code, 4)

    def test_the_same_member_dispatched_under_a_new_attempt_after_the_kept_record_is_no_fault(self):
        self.keep('m-n', 1, 'toolu_bash_keep_n')
        self.dispatch('m-n', 2, 'toolu_ks_6')
        code, out = self.count_check(['toolu_ks_6'])
        self.assertEqual((out['count_check'].get('kept_sent'), out['count_check']['faults']), (0, {}),
                         out['count_check'])

    def test_a_kept_record_and_a_dispatch_with_the_same_member_and_attempt_in_another_session_is_no_fault(self):
        self.kept('m-s', 1, session=OTHER_SESSION)
        self.one_call('toolu_ks_7', member='m-s', attempt=1)
        code, out = self.count_check(['toolu_ks_7'])
        self.assertEqual((out['count_check'].get('kept_sent'), out['count_check']['faults']), (0, {}),
                         out['count_check'])
        self.assertEqual(code, 0, out)

    def test_a_dispatch_while_the_file_is_marked_kept_then_its_record_at_the_next_shell_call_is_the_fault(self):
        planted = self.plant('m-w', 1, kept_file())
        sent = self.dispatch('m-w', 1, 'toolu_ks_8')
        self.assertEqual(sent['decision_records'], MARKED_KEPT)
        self.assertTrue(planted.exists(), 'a file marked kept waits for the shell call that records the keep')
        self.shell_post('toolu_bash_after_w')
        self.assertEqual(len(self.kept_records()), 1, self.errors())
        self.assertFalse(planted.exists())
        code, out = self.count_check(['toolu_ks_8'])
        self.assertEqual(out['count_check']['faults'].get(FAULT_KEPT_SENT), 1, out['count_check'])
        self.assertEqual(code, 4)

    def test_a_dispatch_before_the_kept_record_is_the_same_fault(self):
        self.one_call('toolu_ks_9', member='m-f', attempt=1)  # dispatched at 01:03
        self.kept('m-f', 1)  # kept after it
        code, out = self.count_check(['toolu_ks_9'])
        self.assertEqual(out['count_check']['faults'].get(FAULT_KEPT_SENT), 1, out['count_check'])
        self.assertEqual(code, 4)

    def test_a_resumption_of_a_kept_part_sent_is_not_counted_again(self):
        self.kept('m-r', 1)
        self.one_call('toolu_ks_10', member='m-r', attempt=1)
        self.write('dispatch', call_id='toolu_ks_11', harness='claude-code', route='subagent', caller='parent',
                   project='p', brief='b', dispatched_at='2026-12-07T01:06:00.000Z', member='m-r', attempt=1,
                   continues_call_id='toolu_ks_10')
        code, out = self.count_check(['toolu_ks_10'])
        self.assertEqual(out['count_check']['faults'].get(FAULT_KEPT_SENT), 1, out['count_check'])

    def test_under_the_default_setting_the_check_reads_the_note_and_keeps_the_exit(self):
        (self.ledger / 'config.json').write_text(json.dumps({'fields': 'default'}), encoding='utf-8')
        self.kept('m-d', 1)
        self.one_call('toolu_ks_12', member='m-d', attempt=1)
        code, out = self.count_check(['toolu_ks_12'])
        self.assertEqual(out['count_check']['faults'].get(FAULT_KEPT_SENT), KEPT_SENT_NOTE % 1, out['count_check'])
        self.assertEqual(out['count_check'].get('kept_sent'), KEPT_SENT_NOTE % 1)
        self.assertEqual(code, 0, 'the note never changes the exit: the rest of the count check gives it')

    def test_under_a_list_leaving_out_attempt_the_check_reads_the_note(self):
        (self.ledger / 'config.json').write_text(json.dumps({'fields': ['member', 'decision_records', 'overrides']}),
                                                 encoding='utf-8')
        self.kept('m-l', 1)
        self.one_call('toolu_ks_13', member='m-l')
        self.one_call('toolu_ks_14', member='m-x')
        code, out = self.count_check(['toolu_ks_13', 'toolu_ks_14'])
        self.assertEqual(out['count_check']['faults'], {FAULT_KEPT_SENT: KEPT_SENT_NOTE % 2}, out['count_check'])
        self.assertEqual(code, 0)

    def test_under_the_default_setting_a_session_with_no_kept_record_reports_zero_and_no_note(self):
        (self.ledger / 'config.json').write_text(json.dumps({'fields': 'default'}), encoding='utf-8')
        self.one_call('toolu_ks_15', member='m-e', attempt=1)
        code, out = self.count_check(['toolu_ks_15'])
        self.assertEqual(out['count_check'].get('kept_sent'), 0, 'with no kept record nothing can match')
        self.assertNotIn(FAULT_KEPT_SENT, out['count_check']['faults'])
        self.assertEqual(code, 0)

    def test_control_under_the_default_setting_another_fault_still_sets_the_exit(self):
        (self.ledger / 'config.json').write_text(json.dumps({'fields': 'default'}), encoding='utf-8')
        self.kept('m-g', 1)
        self.one_call('toolu_ks_16', member='m-g', attempt=1)
        code, out = self.count_check(['toolu_ks_16', 'toolu_ks_17'])
        self.assertEqual(code, 4, 'a call the ledger missed is a difference, and the note does not hide it')

    def test_a_kept_part_sent_before_since_is_not_reported(self):
        self.kept('m-b', 1)
        self.one_call('toolu_ks_18', member='m-b', attempt=1)  # dispatched at 01:03
        code, out = self.count_check((), '--since', '2026-12-07T01:10:00Z')
        self.assertEqual((out['count_check'].get('kept_sent'), out['count_check']['faults']), (0, {}),
                         out['count_check'])

    def test_a_kept_part_sent_after_until_is_not_reported(self):
        self.kept('m-u', 1)
        self.one_call('toolu_ks_19', member='m-u', attempt=1)  # dispatched at 01:03
        code, out = self.count_check((), '--until', '2026-12-07T01:01:00Z')
        self.assertEqual((out['count_check'].get('kept_sent'), out['count_check']['faults']), (0, {}),
                         out['count_check'])

    def test_a_kept_part_sent_inside_the_window_is_reported(self):
        self.kept('m-i', 1)
        self.one_call('toolu_ks_20', member='m-i', attempt=1)  # dispatched at 01:03
        code, out = self.count_check(['toolu_ks_20'], '--since', '2026-12-07T01:00:00Z', '--until',
                                     '2026-12-07T01:10:00Z')
        self.assertEqual(out['count_check']['faults'].get(FAULT_KEPT_SENT), 1, out['count_check'])

    # A keep whose shell call fails. These pass on the code before the kept-part check: they show that nothing is
    # written at PostToolUseFailure and that the parent's next successful shell call writes the record.

    def test_control_a_keep_whose_shell_call_fails_gets_its_record_at_the_parents_next_successful_shell_call(self):
        planted = self.plant('m-x', 1, kept_file())
        self.shell_failed('toolu_bash_failed_x')
        self.assertEqual(self.kept_records(), [], 'no kept record at PostToolUseFailure')
        self.assertTrue(planted.exists(), 'the file stays, marked kept')
        self.hook('PostToolUse', {'session_id': SESSION, 'cwd': str(self.work), 'tool_name': 'Bash',
                                  'agent_id': 'a-member', 'hook_event_name': 'PostToolUse',
                                  'tool_use_id': 'toolu_bash_member_x', 'tool_input': {'command': 'ls'},
                                  'tool_response': {'stdout': '', 'stderr': ''}})
        self.assertEqual(self.kept_records(), [], "a member's own shell call writes none")
        self.assertTrue(planted.exists())
        self.shell_post('toolu_bash_next_x')
        found = self.kept_records()
        self.assertEqual([(r['member'], r['attempt'], r['recorded_at_call']) for r in found],
                         [('m-x', 1, 'toolu_bash_next_x')], self.errors())
        self.assertFalse(planted.exists())

    def test_control_with_no_successful_shell_call_the_count_check_reports_the_file_as_pending_with_no_record(self):
        self.one_call('toolu_ks_21')
        self.plant('m-y', 1, kept_file())
        self.shell_failed('toolu_bash_failed_y')
        code, out = self.count_check(['toolu_ks_21'])
        found = [a for a in out['absences'] if 'triage-m-y-1.json' in a.get('reason', '')]
        self.assertEqual(len(found), 1, out['absences'])
        self.assertTrue(found[0]['reason'].startswith("a kept part's pending file has no record"), found)
        self.assertEqual(out['count_check']['kept'], 0)


# ---------------------------------------------------------------------------
# A dispatch a check refused sent no part: the count check leaves it out of the three figures, as the close does
# ---------------------------------------------------------------------------

REFUSING = "import json, sys; sys.stdin.read(); print(json.dumps({'refuse': True, 'reason': 'held by the check'}))"


class RefusedDispatchSentNoPart(World):

    def agent_call(self, member, call_id, refused=False):
        """The member's call through the wrapper, with a stand-in dispatch check that refuses it or with none."""
        config = {'fields': 'all'}
        if refused:
            check = self.tmp / 'refusing.py'
            check.write_text(REFUSING + '\n', encoding='utf-8')
            config['checks'] = {'dispatch': '"%s" "%s"' % (sys.executable, check)}
        (self.ledger / 'config.json').write_text(json.dumps(config), encoding='utf-8')
        brief = self.work / ('brief-%s.md' % member)
        brief.write_text('---\nmember: %s\nattempt: 1\n---\nDo the work.\n' % member, encoding='utf-8')
        payload = {'session_id': SESSION, 'transcript_path': str(self.tmp / 'none.jsonl'), 'cwd': str(self.work),
                   'hook_event_name': 'PreToolUse', 'tool_name': 'Agent', 'tool_use_id': call_id,
                   'tool_input': {'description': 'a part', 'prompt': 'Read %s.' % brief}}
        done = subprocess.run([sys.executable, str(SCRIPTS / 'wrapper.py'), 'PreToolUse', '--ledger',
                               str(self.ledger)], input=json.dumps(payload), capture_output=True, text=True,
                              env=self.env(), cwd=str(self.work), timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual('"deny"' in done.stdout, refused, done.stdout)

    def test_c1_a_part_answered_send_refused_then_sent_is_one_answer(self):
        self.plant('m-ra', 1, triage_file(answer='send'))
        self.agent_call('m-ra', 'toolu_rd_1', refused=True)
        self.agent_call('m-ra', 'toolu_rd_2')
        code, out = self.count_check(['toolu_rd_1', 'toolu_rd_2'])
        check = out['count_check']
        self.assertEqual(check['answered'], 1, check)
        self.assertEqual((check['difference'], check['faults'], code), (0, {}, 0))

    def test_c2_a_part_answered_keep_whose_only_dispatch_was_refused_is_no_fault(self):
        self.plant('m-rb', 1, triage_file(answer='keep'))
        self.agent_call('m-rb', 'toolu_rd_3', refused=True)
        code, out = self.count_check(['toolu_rd_3'])
        check = out['count_check']
        self.assertEqual((check['faults'], code), ({}, 0), check)
        self.assertEqual((check['difference'], check['answered']), (0, 0))

    def test_c3_a_part_refused_and_then_kept_is_no_fault(self):
        planted = self.plant('m-rc', 1, triage_file(answer='keep'))
        self.agent_call('m-rc', 'toolu_rd_4', refused=True)
        self.assertTrue(planted.exists(), 'the refusal leaves the file the keep needs')
        self.plant('m-rc', 1, kept_file())
        self.shell_post()
        code, out = self.count_check(['toolu_rd_4'])
        check = out['count_check']
        self.assertEqual((check['faults'], code), ({}, 0), check)
        self.assertEqual((check['kept'], check['kept_sent'], check['difference']), (1, 0, 0))


if __name__ == '__main__':
    unittest.main()
