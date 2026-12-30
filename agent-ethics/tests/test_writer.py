"""Tests for the failure writer, `skill/scripts/write_failure.py`.

They cover its owner-table check, its refusals and their error lines, the scrub, the duplicate check under its lock,
and the folder it writes to.

Every test writes only to a temporary folder: the writer is always given `--ledger` and `--subagent-ledger` there, or
run from a temporary folder with the folder variables cleared. The rows, owner tables and planted records are in
`fixtures-writer-reader/`.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from ledger_scripts import LEDGER_SCRIPTS  # noqa: E402

SCRIPTS = HERE.parent / 'skill' / 'scripts'
WRITER = SCRIPTS / 'write_failure.py'
FIXTURES = HERE / 'fixtures-writer-reader'
CLEARED = ('AGENT_ETHICS_LEDGER_DIR', 'AGENT_ETHICS_CONFIG', 'SUBAGENT_LEDGER_DIR')
UUID4 = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}')
SESSION = 'session-alpha-0001'


def fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding='utf-8'))


ROWS = fixture('rows.json')['rows']
TOKEN = fixture('rows.json')['token']
CALLS = fixture('calls.json')['records']
SEEN = fixture('seen.json')['lines']
FREE_TEXT = ('actor', 'attempted', 'claim', 'recovery', 'caught_by')


def naming_no_call(name, **changes):
    """The named row without its call's id."""
    row = dict(ROWS[name], **changes)
    del row['call_id']
    return row


def environment(**extra):
    env = dict((k, v) for k, v in os.environ.items() if k not in CLEARED)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    env['SUBAGENT_LEDGER_SCRIPTS'] = str(LEDGER_SCRIPTS)
    env.update(extra)
    return env


def lines(path):
    path = Path(path)
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def shown(done):
    return 'exit %d; stdout %r; stderr %r' % (done.returncode, done.stdout[-600:], done.stderr[-600:])


class Scratch(unittest.TestCase):
    """A scratch failure ledger and a scratch subagent ledger, each in a temporary folder."""

    def setUp(self):
        named = mock.patch.dict(os.environ, SUBAGENT_LEDGER_SCRIPTS=str(LEDGER_SCRIPTS))
        named.start()
        self.addCleanup(named.stop)
        self.root = Path(tempfile.mkdtemp(prefix='agent-ethics-writer-'))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.ledger = self.root / 'failures'
        self.calls = self.root / 'calls'
        self.ledger.mkdir()
        self.calls.mkdir()

    def command(self, *extra, owners=None, ledger=True):
        args = [sys.executable, str(WRITER)]
        if ledger:
            args += ['--ledger', str(self.ledger)]
        args += ['--subagent-ledger', str(self.calls)]
        if owners:
            args += ['--owners', str(FIXTURES / 'owners' / owners)]
        return args + list(extra)

    def write(self, row, *extra, owners=None, env=None, cwd=None, ledger=True):
        text = row if isinstance(row, str) else json.dumps(row)
        return subprocess.run(self.command(*extra, owners=owners, ledger=ledger), input=text, capture_output=True,
                              text=True, env=env or environment(), cwd=str(cwd or self.root), timeout=60)

    def session_rows(self, session=SESSION):
        return lines(self.ledger / ('%s.jsonl' % session))

    def capture(self):
        return lines(self.ledger / 'failure-capture.jsonl')

    def plant_seen(self, *names):
        with open(self.ledger / 'failure-capture.jsonl', 'a', encoding='utf-8') as handle:
            for name in names:
                handle.write(json.dumps(SEEN[name]) + '\n')

    def plant_calls(self, *names):
        for name in names:
            record = CALLS[name]
            with open(self.calls / ('%s.jsonl' % record['session']), 'a', encoding='utf-8') as handle:
                handle.write(json.dumps(record) + '\n')

    def accepted(self, done):
        self.assertEqual(done.returncode, 0, shown(done))
        row_id = done.stdout.strip()
        self.assertRegex(row_id, '^%s$' % UUID4.pattern, 'the writer printed no fresh row_id: ' + shown(done))
        return row_id

    def refused(self, done, code, *names):
        self.assertEqual(done.returncode, code, shown(done))
        for name in names:
            self.assertIn(name, done.stderr, shown(done))


class OwnerTable(Scratch):
    """TC-1: the owner table is checked before any row."""

    def test_an_owner_table_with_no_rows_is_refused_naming_rows(self):
        done = self.write(ROWS['agent_tool_failed'], owners='empty.json')
        self.refused(done, 1, 'rows')
        self.assertEqual(self.session_rows(), [])

    def test_a_class_with_two_owners_is_refused_naming_harness_install_state_and_class(self):
        done = self.write(ROWS['agent_tool_failed'], owners='two-owners.json')
        self.refused(done, 1, 'claude-code', 'ledger_hooks_present', 'tool_failed')
        self.assertEqual(self.session_rows(), [])

    def test_a_class_with_no_owner_is_refused_naming_harness_install_state_and_class(self):
        done = self.write(ROWS['agent_tool_failed'], owners='judgement-none.json')
        self.refused(done, 1, 'claude-code', 'ledger_hooks_present', 'judgement')
        self.assertEqual(self.session_rows(), [])

    def test_a_row_for_a_harness_the_table_does_not_name_is_refused_naming_harness(self):
        done = self.write(ROWS['unnamed_harness_row'])
        self.refused(done, 1, 'harness')
        self.assertEqual(lines(self.ledger / ('%s.jsonl' % SESSION)), [])

    def test_a_class_the_table_does_not_name_for_the_harness_is_refused_naming_class(self):
        done = self.write(ROWS['unknown_class'])
        self.refused(done, 1, 'class')
        self.assertEqual(self.session_rows(), [])

    def test_the_shipped_table_holds_claude_codes_sixteen_rows_verbatim(self):
        shipped = json.loads((SCRIPTS / 'owners.json').read_text(encoding='utf-8'))
        expected = fixture('owners/expected-claude-code.json')['rows']
        mine = [row for row in shipped.get('rows', []) if row.get('harness') == 'claude-code']
        self.assertEqual(len(mine), 16)
        self.assertEqual(sorted(mine, key=json.dumps), sorted(expected, key=json.dumps))


class AcceptByClassAndSeen(Scratch):
    """TC-2's writer parts: an agent row is accepted until the hook that owns its class has been seen."""

    def test_an_agent_mechanical_row_is_accepted_when_no_seen_line_exists(self):
        row = ROWS['agent_tool_failed']
        row_id = self.accepted(self.write(row))
        self.assertNotEqual(row_id, row['row_id'])
        written = self.session_rows()
        self.assertEqual(len(written), 1)
        self.assertEqual(written[0]['row_id'], row_id)
        self.assertRegex(written[0].get('at', ''), r'^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:.]+Z$')
        self.assertEqual(dict((k, v) for k, v in written[0].items() if k not in ('row_id', 'at')),
                         dict((k, v) for k, v in row.items() if k != 'row_id'))

    def test_the_same_row_is_refused_naming_the_hook_once_a_seen_line_exists(self):
        self.plant_seen('this_session')
        done = self.write(ROWS['agent_tool_failed'])
        self.refused(done, 4, 'hook', 'tool_failed')
        self.assertEqual(self.session_rows(), [])

    def test_a_seen_line_of_another_session_or_harness_does_not_count(self):
        self.plant_seen('other_session', 'other_harness')
        self.accepted(self.write(ROWS['agent_tool_failed']))

    def test_a_seen_line_under_an_eight_character_prefix_of_the_session_counts(self):
        self.plant_seen('prefix_only')
        self.refused(self.write(ROWS['agent_tool_failed']), 4, 'hook')

    def test_a_judgement_row_whose_follows_names_a_hook_row_is_accepted(self):
        self.plant_seen('this_session')
        hook_id = self.accepted(self.write(ROWS['hook_shell_exit']))
        judgement = dict(ROWS['judgement_follows'], follows=hook_id)
        judgement_id = self.accepted(self.write(judgement))
        written = self.session_rows()
        self.assertEqual([r['row_id'] for r in written], [hook_id, judgement_id])
        self.assertEqual(written[1]['follows'], hook_id)

    def test_a_planted_bearer_token_is_written_replaced_as_the_ledger_scrub_replaces_it(self):
        row = ROWS['bearer_claim']
        done = self.write(row)
        self.accepted(done)
        written = self.session_rows()
        self.assertEqual(len(written), 1)
        self.assertEqual(written[0]['claim'], row['claim'].replace(TOKEN, '[withheld]'))
        text = (self.ledger / ('%s.jsonl' % SESSION)).read_text(encoding='utf-8')
        self.assertNotIn('FAKEtoken', text + done.stdout + done.stderr)

    def test_the_error_line_of_a_refused_row_holding_a_token_is_scrubbed(self):
        done = self.write(ROWS['malformed_bearer_id'])
        self.refused(done, 1, 'source')
        errors = self.capture()
        self.assertEqual(len(errors), 1, shown(done))
        text = (self.ledger / 'failure-capture.jsonl').read_text(encoding='utf-8')
        self.assertNotIn('FAKEtoken', text + done.stdout + done.stderr)
        self.assertEqual(errors[0]['id'], 'Authorization: [withheld]')


class OneCallOneRow(Scratch):
    """TC-3's writer parts: one call, one row, across both id fields and two writers at once."""

    def test_a_tool_use_id_equal_to_an_earlier_call_id_is_refused_as_a_duplicate(self):
        first = self.accepted(self.write(ROWS['ledger_subagent_failed']))
        done = self.write(ROWS['hook_tool_use_id_dup'])
        self.refused(done, 3, 'tool_use_id', first)
        self.assertEqual(len(self.session_rows()), 1)

    def test_two_writers_at_once_with_one_call_id_leave_one_row_twenty_times_out_of_twenty(self):
        runs = []
        for run in range(20):
            folder = self.root / ('run-%02d' % run)
            folder.mkdir()
            args = [sys.executable, str(WRITER), '--ledger', str(folder), '--subagent-ledger', str(self.calls)]
            started = [subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                        text=True, env=environment(), cwd=str(self.root)) for _ in range(2)]
            text = json.dumps(ROWS['ledger_concurrent'])
            for process in started:
                process.stdin.write(text)
                process.stdin.close()
            codes = sorted(process.wait(timeout=60) for process in started)
            for process in started:
                process.stdout.close()
                process.stderr.close()
            written = lines(folder / ('%s.jsonl' % SESSION))
            errors = lines(folder / 'failure-capture.jsonl')
            runs.append({'run': run + 1, 'exits': codes, 'rows': len(written),
                         'stages': sorted(e.get('stage') for e in errors)})
        wrong = [r for r in runs if r['exits'] != [0, 3] or r['rows'] != 1 or r['stages'] != ['duplicate']]
        self.assertEqual(wrong, [], 'every run: %s' % json.dumps(runs))

    def test_a_ledger_record_routed_subagent_refuses_an_agents_subagent_row_naming_the_ledger(self):
        """A row that names no call is refused with the failed call's id; the same row naming that call is written."""
        self.plant_calls('route_subagent', 'route_subagent_return')
        done = self.write(naming_no_call('agent_subagent_failed'))
        self.refused(done, 4, 'ledger', 'subagent_failed', 'call-fake-0100')
        self.assertEqual(self.session_rows(), [])
        self.accepted(self.write(dict(ROWS['agent_subagent_failed'], call_id='call-fake-0100')))
        self.assertEqual([r['call_id'] for r in self.session_rows()], ['call-fake-0100'])

    def test_a_script_dispatch_with_no_failed_return_leaves_the_agents_subagent_row_accepted(self):
        self.plant_calls('route_script')
        self.accepted(self.write(naming_no_call('agent_subagent_failed')))

    def test_a_record_with_no_route_or_an_unrecorded_one_and_no_failed_return_leaves_the_row_accepted(self):
        self.plant_calls('route_unrecorded', 'no_route', 'other_harness', 'witness_line')
        self.accepted(self.write(naming_no_call('agent_subagent_failed')))


class SubagentLedgerFolder(Scratch):
    """Revision 1.8: the subagent ledger's folder is --subagent-ledger, then the config's subagent_ledger_folder,
    then subagent-ledger's own rule."""

    def setUp(self):
        super().setUp()
        self.config_folder = self.root / 'config'
        self.config_folder.mkdir()
        named = self.config_folder / 'calls-named'
        named.mkdir()
        record = CALLS['route_subagent_return']
        (named / ('%s.jsonl' % record['session'])).write_text(json.dumps(record) + '\n', encoding='utf-8')
        self.named = named

    def config(self, **keys):
        path = self.config_folder / 'config.json'
        path.write_text(json.dumps(keys), encoding='utf-8')
        return path

    def run_without_flag(self, config, env=None, flag=None):
        args = [sys.executable, str(WRITER), '--ledger', str(self.ledger), '--config', str(config)]
        if flag:
            args += ['--subagent-ledger', str(flag)]
        text = json.dumps(naming_no_call('agent_subagent_failed'))
        return subprocess.run(args, input=text, capture_output=True, text=True, env=env or environment(),
                              cwd=str(self.root), timeout=60)

    def test_the_configs_folder_alone_is_read_and_refuses_the_agents_row_naming_the_ledger(self):
        done = self.run_without_flag(self.config(subagent_ledger_folder='calls-named'))
        self.refused(done, 4, 'ledger', 'subagent_failed', 'call-fake-0100')
        self.assertEqual(self.session_rows(), [])

    def test_with_the_key_absent_the_writer_reads_subagent_ledgers_own_folder(self):
        config = self.config(ledger_folder='unused')
        self.accepted(self.run_without_flag(config))
        done = self.run_without_flag(config, env=environment(SUBAGENT_LEDGER_DIR=str(self.named)))
        self.refused(done, 4, 'ledger', 'call-fake-0100')

    def test_the_flag_comes_before_the_config(self):
        empty = self.root / 'calls-empty'
        empty.mkdir()
        self.accepted(self.run_without_flag(self.config(subagent_ledger_folder='calls-named'), flag=empty))


FULL = 'c0ffee00-1111-4222-8333-444455556666'
SHORT = 'c0ffee00'


class ReworkOne(Scratch):
    """Rework 1 (revision 1.9): both install states per harness (F1), one session rule for the writer (F2), and an
    unreadable owner table logged (F4)."""

    def test_f1_a_harness_named_in_one_install_state_only_is_refused(self):
        done = self.write(ROWS['hook_shell_exit'], owners='one-state-only.json')
        self.refused(done, 1, 'claude-code', 'ledger_hooks_absent', 'tool_failed')
        self.assertEqual(self.session_rows(), [])

    def plant_full_session(self):
        with open(self.ledger / 'failure-capture.jsonl', 'a', encoding='utf-8') as handle:
            handle.write(json.dumps(dict(SEEN['this_session'], session=FULL)) + '\n')
        hook = dict(ROWS['hook_shell_exit'], session=FULL, tool_use_id='toolu_shared_0001')
        return self.accepted(self.write(hook))

    def test_f2_a_row_under_a_prefix_of_the_session_is_checked_against_the_full_ids_rows(self):
        hook_id = self.plant_full_session()
        same_id = dict(ROWS['agent_tool_failed'], session=SHORT, tool_use_id='toolu_shared_0001')
        self.refused(self.write(same_id), 3, 'tool_use_id', hook_id)
        no_id = dict(ROWS['agent_tool_failed'], session=SHORT)
        del no_id['tool_use_id']
        self.refused(self.write(no_id), 4, 'hook')
        self.assertFalse((self.ledger / ('%s.jsonl' % SHORT)).exists())
        written = self.session_rows(FULL)
        self.assertEqual([r['tool_use_id'] for r in written if r['kind'] == 'mechanical'], ['toolu_shared_0001'])

    def test_f2_a_row_under_a_prefix_is_appended_to_the_first_matching_file(self):
        self.plant_full_session()
        judgement = dict(ROWS['judgement_follows'], session=SHORT)
        del judgement['follows']
        self.accepted(self.write(judgement))
        self.assertFalse((self.ledger / ('%s.jsonl' % SHORT)).exists())
        self.assertEqual([r['session'] for r in self.session_rows(FULL)], [FULL, SHORT])

    def test_f2_a_subagent_ledger_record_under_the_full_id_counts_for_a_prefix(self):
        record = dict(CALLS['route_subagent_return'], session=FULL)
        (self.calls / ('%s.jsonl' % FULL)).write_text(json.dumps(record) + '\n', encoding='utf-8')
        row = naming_no_call('agent_subagent_failed', session=SHORT)
        self.refused(self.write(row), 4, 'ledger', 'call-fake-0100')

    def test_f4_an_owner_table_that_cannot_be_read_writes_one_error_line(self):
        missing = self.root / 'no-such-owners.json'
        done = subprocess.run(self.command('--owners', str(missing)), input=json.dumps(ROWS['agent_tool_failed']),
                              capture_output=True, text=True, env=environment(), cwd=str(self.root), timeout=60)
        self.refused(done, 2, str(missing))
        errors = self.capture()
        self.assertEqual([(e['stage'], str(missing) in e['reason']) for e in errors], [('write', True)], shown(done))


class ReworkTwo(Scratch):
    """Rework 2 (revision 1.10): one lock on the ledger folder across the forms of a session id (F2), and an owner
    table that is not UTF-8 refused as malformed, write() never raising (F4)."""

    def test_f2_two_forms_of_one_session_writing_at_once_leave_one_row_every_time(self):
        hook = dict(ROWS['hook_shell_exit'], session=FULL, tool_use_id='call-race-0001')
        ledger_row = dict(ROWS['ledger_concurrent'], session=SHORT, call_id='call-race-0001')
        runs = []
        for run in range(100):
            folder = self.root / ('race-%03d' % run)
            folder.mkdir()
            args = [sys.executable, str(WRITER), '--ledger', str(folder), '--subagent-ledger', str(self.calls)]
            started = [subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                        text=True, env=environment(), cwd=str(self.root)) for _ in range(2)]
            for process, row in zip(started, (hook, ledger_row)):
                process.stdin.write(json.dumps(row))
                process.stdin.close()
            codes = sorted(process.wait(timeout=60) for process in started)
            for process in started:
                process.stdout.close()
                process.stderr.close()
            files = sorted(p.name for p in folder.glob('*.jsonl') if p.name != 'failure-capture.jsonl')
            count = sum(len(lines(folder / name)) for name in files)
            runs.append((codes, len(files), count))
        wrong = [r for r in runs if r[2] != 1 or r[0] != [0, 3]]
        tally = {}
        for codes, files, count in runs:
            key = 'exits %s, %d files, %d rows' % (codes, files, count)
            tally[key] = tally.get(key, 0) + 1
        self.assertEqual(len(wrong), 0, 'runs by result: %s' % json.dumps(tally, sort_keys=True))

    def check_undecodable(self, name):
        path = FIXTURES / 'owners' / name
        done = self.write(ROWS['agent_tool_failed'], owners=name)
        self.refused(done, 1, 'owners', str(path))
        self.assertNotIn('Traceback', done.stderr)
        errors = self.capture()
        self.assertEqual([(e['stage'], 'owners' in e['reason'], str(path) in e['reason']) for e in errors],
                         [('malformed', True, True)], shown(done))
        self.assertEqual(self.session_rows(), [])

    def test_f4_a_utf16_owner_table_is_refused_as_malformed_with_one_error_line(self):
        self.check_undecodable('utf16.json')

    def test_f4_an_owner_table_with_a_stray_byte_is_refused_as_malformed_with_one_error_line(self):
        self.check_undecodable('stray-byte.json')

    def test_f4_write_returns_a_refusal_for_an_undecodable_table_and_never_raises(self):
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.remove, str(SCRIPTS))
        sys.modules.pop('write_failure', None)
        import write_failure
        for name in ('utf16.json', 'stray-byte.json'):
            try:
                outcome = write_failure.write(dict(ROWS['agent_tool_failed']), ledger=str(self.ledger),
                                              owners=str(FIXTURES / 'owners' / name), subagent_ledger=str(self.calls))
            except Exception as exc:
                self.fail('%s: write() raised %s' % (name, exc.__class__.__name__))
            self.assertEqual(outcome.code, 1, name)
            self.assertIn('owners', outcome.message, name)


class ErrorLines(Scratch):
    """Every refusal writes one error line naming its stage and the row's keys, never a value."""

    def check_line(self, done, row, stage, before):
        errors = self.capture()[before:]
        self.assertEqual(len(errors), 1, '%s: %s; lines %s' % (stage, shown(done), errors))
        line = errors[0]
        self.assertEqual(line['line'], 'error')
        self.assertEqual(line['stage'], stage)
        self.assertEqual(line['field_names'], sorted(row))
        text = json.dumps(line)
        for key in FREE_TEXT:
            if isinstance(row.get(key), str) and len(row[key]) > 3:
                self.assertNotIn(row[key], text, '%s: the error line holds the value of %s' % (stage, key))

    def test_each_refusal_and_a_failed_write_write_one_error_line_with_its_stage(self):
        row = ROWS['malformed_source']
        done = self.write(row)
        self.refused(done, 1)
        self.check_line(done, row, 'malformed', 0)

        row = ROWS['agent_tool_failed']
        done = self.write(row, owners='two-owners.json')
        self.refused(done, 1)
        self.check_line(done, row, 'malformed', 1)

        self.accepted(self.write(ROWS['ledger_subagent_failed']))
        row = ROWS['hook_tool_use_id_dup']
        done = self.write(row)
        self.refused(done, 3)
        self.check_line(done, row, 'duplicate', 2)

        self.plant_calls('route_subagent', 'route_subagent_return')
        row = naming_no_call('agent_subagent_failed')
        done = self.write(row)
        self.refused(done, 4, 'call-fake-0100')
        self.check_line(done, row, 'owned', 3)

        (self.ledger / 'session-beta-0002.jsonl').mkdir()
        row = dict(ROWS['agent_tool_failed'], session='session-beta-0002')
        done = self.write(row)
        self.refused(done, 2, 'session-beta-0002.jsonl')
        self.check_line(done, row, 'write', 4)

    def test_with_the_capture_log_unwritable_the_line_goes_to_standard_error_and_the_exit_is_unchanged(self):
        (self.ledger / 'failure-capture.jsonl').mkdir()
        done = self.write(ROWS['malformed_source'])
        self.refused(done, 1)
        printed = [json.loads(text) for text in done.stderr.splitlines() if text.startswith('{')]
        self.assertEqual([(p['line'], p['stage']) for p in printed], [('error', 'malformed')], shown(done))

        self.accepted(self.write(ROWS['ledger_subagent_failed']))
        done = self.write(ROWS['hook_tool_use_id_dup'])
        self.refused(done, 3)
        printed = [json.loads(text) for text in done.stderr.splitlines() if text.startswith('{')]
        self.assertEqual([(p['line'], p['stage']) for p in printed], [('error', 'duplicate')], shown(done))


class WhereRowsGo(Scratch):
    """The folder: --ledger, then the variable, then the config, then the git top-level folder; else exit 2."""

    def test_with_no_folder_to_name_the_writer_exits_2_saying_why(self):
        outside = self.root / 'outside'
        outside.mkdir()
        done = self.write(ROWS['agent_tool_failed'], ledger=False, cwd=outside)
        self.refused(done, 2, 'folder')
        self.assertEqual(list(outside.iterdir()), [])

    def test_the_default_folder_is_inside_the_git_top_level_folder(self):
        repository = self.root / 'repository'
        (repository / 'deep').mkdir(parents=True)
        subprocess.run(['git', 'init', '-q', str(repository)], check=True, capture_output=True)
        self.accepted(self.write(ROWS['agent_tool_failed'], ledger=False, cwd=repository / 'deep'))
        self.assertEqual(len(lines(repository / '.agent-ethics' / 'failures' / ('%s.jsonl' % SESSION))), 1)

    def test_the_variable_comes_before_the_config_and_the_flag_before_both(self):
        named = self.root / 'named'
        config_folder = self.root / 'config'
        config_folder.mkdir()
        (config_folder / 'config.json').write_text(json.dumps({'ledger_folder': 'configured'}), encoding='utf-8')
        config = config_folder / 'config.json'
        self.accepted(self.write(ROWS['agent_tool_failed'], '--config', str(config), ledger=False))
        self.assertEqual(len(lines(config_folder / 'configured' / ('%s.jsonl' % SESSION))), 1)
        self.accepted(self.write(ROWS['hook_shell_exit'], '--config', str(config), ledger=False,
                                 env=environment(AGENT_ETHICS_LEDGER_DIR=str(named))))
        self.assertEqual(len(lines(named / ('%s.jsonl' % SESSION))), 1)
        self.accepted(self.write(ROWS['ledger_subagent_failed'], '--config', str(config),
                                 env=environment(AGENT_ETHICS_LEDGER_DIR=str(named))))
        self.assertEqual(len(self.session_rows()), 1)

    def test_two_rows_written_at_once_on_two_scratch_folders_get_distinct_row_ids(self):
        started = []
        for name in ('first', 'second'):
            args = [sys.executable, str(WRITER), '--ledger', str(self.root / name), '--subagent-ledger',
                    str(self.calls)]
            process = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                       text=True, env=environment(), cwd=str(self.root))
            started.append(process)
        for process in started:
            process.stdin.write(json.dumps(ROWS['agent_tool_failed']))
            process.stdin.close()
        printed = []
        for process in started:
            self.assertEqual(process.wait(timeout=60), 0)
            printed.append(process.stdout.read().strip())
            process.stdout.close()
            process.stderr.close()
        written = [lines(self.root / name / ('%s.jsonl' % SESSION)) for name in ('first', 'second')]
        ids = [rows[0]['row_id'] if rows else None for rows in written]
        self.assertEqual(ids, printed)
        for row_id in ids:
            self.assertRegex(row_id or '', '^%s$' % UUID4.pattern)
        self.assertNotEqual(ids[0], ids[1])


class WriteFunction(Scratch):
    """Captures call write(); it returns the outcome the command would exit with, and never exits."""

    def load(self):
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.remove, str(SCRIPTS))
        sys.modules.pop('write_failure', None)
        import write_failure
        return write_failure

    def test_write_returns_each_outcome_without_exiting(self):
        module = self.load()
        saved = dict((k, os.environ.pop(k)) for k in CLEARED if k in os.environ)
        self.addCleanup(os.environ.update, saved)
        written = module.write(dict(ROWS['agent_tool_failed']), ledger=str(self.ledger),
                               subagent_ledger=str(self.calls))
        self.assertEqual(written.code, 0)
        self.assertRegex(written.row_id or '', '^%s$' % UUID4.pattern)
        refused = module.write(dict(ROWS['unnamed_harness_row']), ledger=str(self.ledger), subagent_ledger=str(self.calls))
        self.assertEqual(refused.code, 1)
        self.assertIn('harness', refused.message)
        table = module.write(dict(ROWS['agent_tool_failed']), ledger=str(self.ledger),
                             owners=str(FIXTURES / 'owners' / 'empty.json'), subagent_ledger=str(self.calls))
        self.assertEqual(table.code, 1)
        self.assertIn('rows', table.message)



class OwnerTableNotJson(Scratch):
    """An owner table that decodes but is not JSON, a byte-order mark included, is refused as malformed, naming
    `owners` and the path, with one error line."""

    def check_not_json(self, name):
        path = FIXTURES / 'owners' / name
        done = self.write(ROWS['agent_tool_failed'], owners=name)
        self.refused(done, 1, 'owners', str(path))
        self.assertEqual(self.session_rows(), [])
        errors = self.capture()
        self.assertEqual([(e['stage'], 'owners' in e['reason'] and str(path) in e['reason']) for e in errors],
                         [('malformed', True)], shown(done))

    def test_an_owner_table_with_a_byte_order_mark_is_refused_naming_owners_and_the_path(self):
        self.check_not_json('bom.json')

    def test_an_owner_table_that_is_not_json_is_refused_naming_owners_and_the_path(self):
        self.check_not_json('not-json.json')

    def test_control_the_same_table_without_its_byte_order_mark_is_accepted(self):
        stripped = self.root / 'no-bom.json'
        stripped.write_bytes((FIXTURES / 'owners' / 'bom.json').read_bytes()[3:])
        done = subprocess.run(self.command('--owners', str(stripped)), input=json.dumps(ROWS['agent_tool_failed']),
                              capture_output=True, text=True, env=environment(), cwd=str(self.root), timeout=60)
        self.accepted(done)


if __name__ == '__main__':
    unittest.main()
