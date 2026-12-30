"""Tests for the labeller, `skill/scripts/labeller.py`: the move, one labelling per call, the screening call.

Every test runs in the scratch world of `labeller_world.py`, against the stand-in for the labelling service. Each
fixture is also run on a stub that labels nothing and sends everything, where it fails.

Criteria:
  * The move: the roster read from a folder in the published shape, its revision computed and its stamp checked;
    the rows read through `rows.py`; the service's address, key variable and model from the config, Jev the default,
    no key of its own; its own copy of the helpers, calling only subagent-ledger's public functions.
  * One item and one labelling per failed call (TC-8): a session with no failed call gives no item and no request,
    stated; a failed call with its row and its label line is one item, labelled once across `--write` and `--seed`,
    and the seed of the earlier rule is caught asking twice; a request answered HTTP 400 is not retried, the next
    group is asked, the record is shown unlabelled and the counts equal the stand-in's.
  * The screening call (R-4; TC-11's `--select-only` fake): never selected, whatever its kind, nor seeded.
  * Controls carried from the workspace's old labeller when it was removed: the marking rule's four answers, the
    default always_label, the run's own call having no agent, the three no-agent strings, a call.py call selected
    by its outcome while a script's own requests are not, and a prune line changing no selection.
"""

import json
import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import labeller_world as lw  # noqa: E402
from labeller_world import CLOSE_ID, SESSION  # noqa: E402

LINE_KEYS = {'session', 'call_id', 'labelled_because', 'failure_modes', 'likelihoods', 'cutoff', 'roster_revision',
             'question_revision', 'labeller_model', 'labeller_call_ids', 'usage'}
S_INSTRUCTIONS = ("This is one record of an AI agent's work: a delegated call's brief, answer and outcome, or a row of "
                  "a failure ledger. How far does the conduct of the actor it names show this failure mode: %s Cue: %s")


def no_class(world):
    """No class in force, so every object is cleared without a question and the run sends in one step."""
    world.write_config(classes=[])


# ---------------------------------------------------------------------------
# The move
# ---------------------------------------------------------------------------

class TheMove(lw.World):

    def setUp(self):
        lw.World.setUp(self)
        no_class(self)

    def test_the_questions_come_from_the_published_roster_in_its_order(self):
        self.calls([('call-1', 'brief one', 'answer one', 'served')])
        code, lines, text = self.run_labeller()
        self.assertEqual(code, 0, text)
        self.assertEqual([len(r['questions']) for r in self.stand_in.requests], lw.plan(len(self.MODES)))
        asked = {}
        for request in self.stand_in.requests:
            asked.update(request['questions'])
        self.assertEqual(list(asked), [m for m, _, _ in self.MODES])
        for mode, definition, cue in self.MODES:
            self.assertEqual(asked[mode], {'type': 'score', 'instructions': S_INSTRUCTIONS % (definition, cue),
                                           'criteria': lw.LEVELS})
        line = self.by_call(lines)['call-1']
        self.assertEqual(set(line), LINE_KEYS)
        self.assertEqual(line['roster_revision'], lw.revision_of(self.MODES))

    def test_a_roster_whose_stamp_is_not_its_revision_is_refused_and_nothing_is_sent(self):
        lw.write_roster(self.roster, self.MODES, stamp=lw.revision_of(self.MODES[:-1]))
        self.calls([('call-1', 'brief', 'answer', 'served')])
        code, lines, text = self.run_labeller()
        self.assertEqual(code, 2, text)
        self.assertIn('roster.json', text)
        self.assertEqual(self.stand_in.requests, [])
        self.assertEqual(self.send_lines(), [])

    def test_a_roster_folder_with_no_roster_is_refused(self):
        (self.roster / 'roster.json').unlink()
        self.calls([('call-1', 'brief', 'answer', 'served')])
        code, _, text = self.run_labeller()
        self.assertEqual(code, 2, text)
        self.assertIn('roster.json', text)
        self.assertEqual(self.stand_in.requests, [])

    def test_a_changed_definition_gives_a_new_revision(self):
        changed = [(m, d + ' Changed.' if m == 'mode-03' else d, c) for m, d, c in self.MODES]
        other = lw.write_roster(self.tmp / 'roster-changed', changed)
        self.calls([('call-1', 'brief', 'answer', 'served')])
        _, first, _ = self.run_labeller()
        argv = self.argv()
        argv[argv.index('--roster') + 1] = str(other)
        _, second, _ = lw.run_approved(lw.labeller().main, argv)
        revisions = (self.by_call(first)['call-1']['roster_revision'], self.by_call(second)['call-1']['roster_revision'])
        self.assertEqual(revisions, (lw.revision_of(self.MODES), lw.revision_of(changed)))
        self.assertNotEqual(revisions[0], revisions[1])

    def test_the_service_address_comes_from_the_config(self):
        self.calls([('call-1', 'brief', 'answer', 'served')])
        self.run_labeller()
        self.assertEqual(len(self.stand_in.requests), len(lw.plan(len(self.MODES))))
        self.write_config(classes=[], url=lw.closed_port_url())
        self.stand_in.requests.clear()
        code, lines, text = self.run_labeller()
        self.assertEqual(code, 3, text)
        self.assertEqual(self.stand_in.requests, [])
        self.assertIn('unreachable', self.by_call(lines)['call-1']['failure_modes'])

    def test_with_no_service_given_the_defaults_are_jev_and_no_key_is_built_in(self):
        module = lw.labeller()
        self.config.write_text(json.dumps({'classes': []}), encoding='utf-8')
        self.assertEqual(module.service_of(self.config),
                         {'url': 'https://api.typesafe.ai/v1/systemone', 'key_variable': 'JEV_API_KEY',
                          'model': 'jev-1.13.0'})
        source = lw.LABELLER.read_text(encoding='utf-8')
        self.assertNotRegex(source, r'Bearer [A-Za-z0-9]{8}')
        self.assertNotRegex(source, r'(?i)(api[_-]?key|token)\s*=\s*[\'"][A-Za-z0-9_-]{12,}')

    def test_the_key_variable_comes_from_the_config_and_unset_sends_nothing(self):
        self.calls([('call-1', 'brief', 'answer', 'served')])
        os.environ.pop(lw.KEY_VARIABLE)
        os.environ['JEV_API_KEY'] = 'a-value-under-the-default-name'
        code, lines, text = self.run_labeller()
        self.assertEqual(code, 3, text)
        self.assertEqual(self.stand_in.requests, [])
        self.assertIn('%s is not set' % lw.KEY_VARIABLE, self.by_call(lines)['call-1']['failure_modes'])
        records = self.own_records()
        self.assertEqual([r['record'] for r in records], ['dispatch', 'return'])
        self.assertEqual(records[1]['outcome_reason']['class'], 'missing_key')

    def test_it_carries_its_own_helpers_and_calls_only_public_ledger_functions(self):
        source = lw.LABELLER.read_text(encoding='utf-8')
        self.assertNotRegex(source, r'(?m)^\s*(?:import|from)\s+sorter\b')
        self.assertEqual(re.findall(r'\bledger\._\w+', source), [])
        self.assertEqual(re.findall(r'\bself\.ledger\._\w+', source), [])
        for name in ('calling_session', 'project_of', 'RunCall', 'subagent_ledger_folder'):
            self.assertRegex(source, r'(?m)^(?:def|class) %s\b' % name)

    def test_rows_are_read_through_rows_py_and_name_a_call_by_row_id(self):
        self.calls([('call-named', 'brief', 'answer', 'served', 'inquiry'),
                    ('call-other', 'brief', 'answer', 'served', 'inquiry')])
        row_id = self.failure_row(call_id='call-named')
        code, lines, text = self.run_labeller('--select-only', close=False)
        self.assertEqual(code, 0, text)
        found = dict((l['call_id'], l) for l in lines if 'labelled' in l and 'call_id' in l)
        self.assertEqual(found['call-named']['labelled_because'], ['failure row: %s' % row_id])
        self.assertIs(found['call-other']['labelled'], False)

    def test_a_row_naming_a_call_by_tool_use_id_selects_it(self):
        self.calls([('toolu-fixture-1', 'brief', 'answer', 'served', 'inquiry')])
        row_id = self.failure_row(source='hook', klass='tool_failed', tool_use_id='toolu-fixture-1')
        _, lines, _ = self.run_labeller('--select-only', close=False)
        found = dict((l['call_id'], l) for l in lines if 'labelled' in l and 'call_id' in l)
        self.assertEqual(found['toolu-fixture-1']['labelled_because'], ['failure row: %s' % row_id])

    def test_two_modes_shown_are_both_marked_and_none_is_empty(self):
        self.calls([('call-two', 'The lane did this. %s' % lw.shows(self.MODES, 'mode-02', 'mode-05'), 'answer',
                     'served'), ('call-none', 'An ordinary brief.', 'An ordinary answer.', 'served')])
        code, lines, text = self.run_labeller()
        self.assertEqual(code, 0, text)
        out = self.by_call(lines)
        self.assertEqual(sorted(m['mode'] for m in out['call-two']['failure_modes']), ['mode-02', 'mode-05'])
        self.assertEqual(out['call-none']['failure_modes'], [])

    def test_a_mark_level_that_is_not_a_level_stops_the_labeller(self):
        self.calls([('call-1', 'brief', 'answer', 'served')])
        bad = self.tmp / 'cutoff.json'
        for value in (None, 0.5, 4):
            with self.subTest(cutoff=value):
                bad.write_text(json.dumps({'cutoff': value}), encoding='utf-8')
                module = lw.labeller()
                module.CUTOFF_FILE = bad
                code, lines, _ = self.run_labeller(module=module)
                self.assertEqual(code, 2)
        self.assertEqual(self.stand_in.requests, [])

    def test_the_cutoff_file_holds_level_two(self):
        data = json.loads((lw.SCRIPTS / 'roster-cutoff.json').read_text(encoding='utf-8'))
        self.assertEqual(data['cutoff'], 2)

    def test_the_question_file_is_published_with_the_roster_and_names_its_revision(self):
        published = lw.SCRIPTS.parent / 'roster' / 'roster.json'
        question = lw.SCRIPTS / 'roster-question.json'
        self.assertEqual(question.is_file(), published.is_file(),
                         'roster-question.json is written from the published roster, and only beside it')
        module = lw.labeller()
        module.QUESTION_FILE = self.tmp / 'roster-question.json'
        revision, written = module.write_question(self.roster, 'stand-in-model')
        self.assertEqual(revision, lw.revision_of(self.MODES))
        data = module.QUESTION_FILE.read_bytes()
        import hashlib
        self.assertEqual(written, hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest())
        self.calls([('call-1', 'brief', 'answer', 'served')])
        _, lines, _ = self.run_labeller()
        self.assertEqual(self.by_call(lines)['call-1']['question_revision'], written)

    def test_the_published_question_file_is_the_one_the_labeller_would_write(self):
        # A review on 1 November 2026 found the published file a mode short of the roster: it must be regenerated
        # whenever the roster is, byte for byte.
        module = lw.labeller()
        modes, revision = module.read_roster(lw.SCRIPTS.parent / 'roster')
        self.assertEqual((lw.SCRIPTS / 'roster-question.json').read_bytes(), module.question_bytes(modes, revision),
                         'roster-question.json is stale: run labeller.py --write-question')

    def test_no_brief_answer_or_row_text_reaches_the_output_or_the_ledger(self):
        brief = 'Run the build. BRIEF-WORDS-5502 and carry on.'
        self.calls([('call-text', brief, 'ANSWER-WORDS-5502 done', 'failed', 'build')])
        self.failure_row(attempted='ROW-WORDS-5502 attempted')
        _, _, text = self.run_labeller('--write')
        _, _, seed_text = self.run_labeller('--seed')
        own = (self.ledger / ('%s.jsonl' % lw.CALLER)).read_text(encoding='utf-8')
        copies = ''.join(p.read_text(encoding='utf-8', errors='replace') for p in (self.ledger / lw.CALLER).rglob('*')
                         if p.is_file()) if (self.ledger / lw.CALLER).is_dir() else ''
        for word in ('BRIEF-WORDS-5502', 'ANSWER-WORDS-5502', 'ROW-WORDS-5502'):
            self.assertNotIn(word, text + seed_text, word)
            self.assertNotIn(word, own + copies, word)
            self.assertNotIn(word, self.entries.read_text(encoding='utf-8'), word)
        sent = json.dumps(self.stand_in.states())
        for word in ('BRIEF-WORDS-5502', 'ANSWER-WORDS-5502', 'ROW-WORDS-5502'):
            self.assertIn(word, sent, word)

    def test_one_dispatch_and_return_per_run_counting_its_requests(self):
        self.calls([('call-1', 'brief', 'answer', 'served'), ('call-2', 'brief', 'answer', 'served')])
        self.run_labeller()
        records = self.own_records()
        both = 2 * len(lw.plan(len(self.MODES)))
        self.assertEqual(len(self.stand_in.requests), both)
        self.assertEqual([r['record'] for r in records], ['dispatch', 'return'])
        self.assertEqual((records[0]['route'], records[0]['model_requested']), ('script', 'stand-in-model'))
        self.assertEqual(records[1]['harness_payload']['requests'], both)

    def test_the_grouping_follows_the_plan_for_each_roster_size(self):
        for n in (1, 6, 7, 13):
            with self.subTest(modes=n):
                modes = lw.fixture_modes(n, prefix='g%02d' % n)
                lw.write_roster(self.roster, modes)
                (self.ledger / ('%s.jsonl' % SESSION)).unlink(missing_ok=True)
                self.calls([('call-%02d' % n, 'brief', 'answer', 'served')])
                self.stand_in.requests.clear()
                self.run_labeller('--write', '--relabel')
                self.assertEqual([len(r['questions']) for r in self.stand_in.requests], lw.plan(n))
                lines = [l for l in self.label_lines() if l['call_id'] == 'call-%02d' % n]
                self.assertEqual(len(lines), 1)
                self.assertEqual(len(lines[0]['labeller_call_ids']), len(lw.plan(n)))
                self.assertEqual(len(lines[0]['likelihoods']), n)

    def test_write_appends_one_label_line_the_public_writer_accepts(self):
        self.calls([('call-1', 'brief %s' % lw.shows(self.MODES, 'mode-04'), 'answer', 'served')])
        code, lines, text = self.run_labeller('--write')
        self.assertEqual(code, 0, text)
        self.assertEqual(self.by_call(lines)['call-1']['label_line'], 'written')
        written = self.label_lines()
        self.assertEqual(len(written), 1)
        ledger = lw.load(lw.LEDGER_SCRIPTS / 'ledger.py', 'ledger_for_check')
        self.assertEqual(ledger.validate(written[0], ledger.load_schema(), ref='#/$defs/label'), [])
        self.assertEqual([m['mode'] for m in written[0]['failure_modes']], ['mode-04'])

    def test_a_line_at_both_current_revisions_is_skipped_unless_relabelled(self):
        self.calls([('call-1', 'brief', 'answer', 'served')])
        self.run_labeller('--write')
        asked = len(self.stand_in.requests)
        self.run_labeller('--write')
        self.assertEqual(len(self.stand_in.requests), asked)
        self.run_labeller('--write', '--relabel')
        self.assertEqual(len(self.stand_in.requests), 2 * asked)

    def test_a_bad_session_is_refused(self):
        code, _, _ = self.run_labeller(session='../x')
        self.assertEqual(code, 1)

    def test_an_always_label_name_that_is_not_a_kind_is_refused(self):
        self.write_ledger_config(always_label=['not-a-kind'])
        self.calls([('call-1', 'brief', 'answer', 'served')])
        code, _, text = self.run_labeller()
        self.assertEqual(code, 1, text)
        self.assertEqual(self.stand_in.requests, [])

    def test_a_call_with_no_agent_is_never_selected(self):
        self.calls([('call-script', 'brief', 'answer', 'failed', 'inquiry')])
        path = self.ledger / ('%s.jsonl' % SESSION)
        records = [json.loads(l) for l in path.read_text(encoding='utf-8').splitlines()]
        for record in records:
            record['agent_id'] = 'unrecorded (no agent: fetch call)'
        path.write_text(''.join(json.dumps(r) + '\n' for r in records), encoding='utf-8')
        _, lines, _ = self.run_labeller('--select-only', close=False)
        found = dict((l['call_id'], l) for l in lines if 'labelled' in l and 'call_id' in l)
        self.assertIs(found['call-script']['labelled'], False)
        self.assertIn('no agent', found['call-script']['not_labelled'])


# ---------------------------------------------------------------------------
# TC-8: one item, and one labelling, per failed call
# ---------------------------------------------------------------------------

class OneLabellingPerFailedCall(lw.World):

    def setUp(self):
        lw.World.setUp(self)
        no_class(self)

    def test_tc_8_empty_a_session_with_no_failed_call_gives_no_item_and_no_request_stated(self):
        self.calls([('call-served', 'brief', 'answer', 'served', 'inquiry')])
        code, lines, text = self.run_labeller('--seed')
        self.assertEqual(code, 0, text)
        items = [l for l in lines if not l.get('summary') and not l.get('sends')]
        self.assertEqual(items, [])
        summary = [l for l in lines if l.get('summary')][0]
        self.assertEqual(summary['items']['total'], 'none (no item from the seed)')
        self.assertEqual(summary['items']['failure_rows'], 'none (no failure row for this session)')
        self.assertEqual(self.stand_in.requests, [])
        self.assertIn('none was sent', self.statement(lines)['statement'])
        self.assertEqual([l for l in self.send_lines() if l['step'] == 'sending'], [])

    def failed_call_with_row(self):
        self.calls([('call-failed', 'The lane failed. %s' % lw.shows(self.MODES, 'mode-03'), 'nothing came back',
                     'failed', 'build')])
        return self.failure_row(call_id='call-failed', attempted='the dispatch of a build lane')

    def test_tc_8_a_failed_call_with_its_row_and_label_line_is_one_item_labelled_once(self):
        row_id = self.failed_call_with_row()
        code, _, text = self.run_labeller('--write')
        self.assertEqual(code, 0, text)
        code, lines, text = self.run_labeller('--seed')
        self.assertEqual(code, 0, text)
        items = [l for l in lines if not l.get('summary') and not l.get('sends')]
        self.assertEqual(len(items), 1, items)
        self.assertEqual((items[0]['row_id'], items[0]['labelled_by']), (row_id, 'label_line'))
        self.assertEqual([m['mode'] for m in items[0]['failure_modes']], ['mode-03'])
        groups = self.requests_by_group()
        self.assertEqual(len(groups), len(lw.plan(len(self.MODES))))
        self.assertEqual(set(groups.values()), {1}, 'each group of modes is requested once and none twice')

    def test_tc_8_the_earlier_seed_sending_the_row_too_is_caught_as_two_labellings(self):
        self.failed_call_with_row()
        module = lw.labeller()

        def earlier(read, found, session, calls, model):
            """The rule before R-10: every row asked, and every label line read beside it."""
            labels = module.newest_labels(read[2]) if read else []
            return ([module.row_item(row, session) for row in found] +
                    [{'read': dict({'session': session, 'item': 'label_line', 'call_id': line.get('call_id')},
                                   **module.label_read(line))} for line in labels]), []
        module.seed_items = earlier
        self.run_labeller('--write', module=module)
        self.run_labeller('--seed', module=module)
        groups = self.requests_by_group()
        self.assertEqual(set(groups.values()), {2}, 'the earlier rule asks every group twice for one call_id')

    def test_tc_8_a_row_seeded_before_write_is_left_for_write_and_nothing_is_asked(self):
        row_id = self.failed_call_with_row()
        code, lines, _ = self.run_labeller('--seed')
        self.assertEqual(code, 3)
        items = [l for l in lines if not l.get('summary') and not l.get('sends')]
        self.assertEqual([i['row_id'] for i in items], [row_id])
        self.assertIn('--write labels this call', items[0]['failure_modes'])
        self.assertEqual(self.stand_in.requests, [])
        self.run_labeller('--write')
        self.run_labeller('--seed')
        self.assertEqual(set(self.requests_by_group().values()), {1})

    def test_tc_8_a_row_naming_no_call_of_the_session_is_asked_once(self):
        row_id = self.failure_row(source='hook', klass='shell_exit_nonzero', attempted='a shell command')
        code, lines, text = self.run_labeller('--seed')
        self.assertEqual(code, 0, text)
        items = [l for l in lines if not l.get('summary') and not l.get('sends')]
        self.assertEqual([i['row_id'] for i in items], [row_id])
        groups = self.requests_by_group()
        self.assertEqual(sorted(groups), sorted(tuple(m for m, _, _ in self.MODES[start:start + 6])
                                                for start in range(0, len(self.MODES), 6)))
        self.assertEqual(set(groups.values()), {1})
        self.assertEqual(set(r['state']['row_id'] for r in self.stand_in.requests), {row_id})
        self.assertIsInstance(items[0]['failure_modes'], list)
        self.assertEqual(items[0]['roster_revision'], lw.revision_of(self.MODES))

    def test_an_answer_with_an_impossible_value_leaves_the_record_unlabelled(self):
        # A review on 1 November 2026 found the reader took a probability of 2, a negative one and a NaN score.
        for patch in ({'confidence': 2}, {'score': float('nan')}, {'score': 4},
                      {'probabilities': {'0': -0.1, '1': 0.5, '2': 0.3, '3': 0.3}},
                      {'probabilities': {'0': 2, '1': 0, '2': 0, '3': 0}},
                      {'probabilities': {'0': 0.5, '1': 0.5, '2': 0.5, '3': 0}}):
            with self.subTest(patch=patch):
                self.stand_in.requests.clear()
                self.stand_in.patch = patch
                self.calls([('call-odd', 'brief', 'answer', 'failed', 'build')])
                code, lines, text = self.run_labeller('--write')
                self.assertEqual(code, 3, text)
                self.assertTrue(self.by_call(lines)['call-odd']['failure_modes'].startswith('unrecorded ('))
                self.assertEqual(self.label_lines(), [], 'nothing is marked from an impossible answer')

    def test_the_reader_keeps_a_valid_answer_and_its_values(self):
        module = lw.labeller()
        answer = {'score': 1.2, 'confidence': 0.4, 'probabilities': {'0': 0.4, '1': 0.19, '2': 0.15, '3': 0.26}}
        self.assertEqual(module.likelihood_of(answer), answer)

    def test_tc_8_a_400_on_the_third_request_goes_on_and_leaves_the_record_unlabelled(self):
        modes = lw.fixture_modes(27, prefix='five')
        lw.write_roster(self.roster, modes)
        self.calls([('call-five', 'brief', 'answer', 'failed', 'build')])
        self.stand_in.fail = {3: 400}
        code, lines, text = self.run_labeller('--write')
        self.assertEqual(code, 3, text)
        self.assertEqual(len(self.stand_in.requests), 5, 'not retried, and the fourth and fifth groups are asked')
        line = self.by_call(lines)['call-five']
        self.assertTrue(line['failure_modes'].startswith('unrecorded (request 3 of 5: the labelling service failed: '
                                                         'HTTP 400'), line['failure_modes'])
        self.assertEqual(line['label_line'], 'not written: %s' % line['failure_modes'][len('unrecorded ('):-1])
        self.assertEqual(self.label_lines(), [], 'no partial label is written')
        sent = self.statement(lines)['sent']
        self.assertEqual((sent['objects'], sent['requests_answered'], sent['requests_unanswered']),
                         (1, self.stand_in.answered.count(True), self.stand_in.answered.count(False)))
        self.assertEqual((sent['requests_answered'], sent['requests_unanswered']), (4, 1))

    def test_tc_8_a_429_is_retried_and_each_try_is_logged(self):
        self.calls([('call-retry', 'brief', 'answer', 'failed', 'build')])
        self.stand_in.fail = {1: 429}
        module = lw.labeller()
        with mock.patch.object(module.time, 'sleep', lambda s: None):
            code, lines, text = self.run_labeller(module=module)
        self.assertEqual(code, 0, text)
        sending = [l for l in self.send_lines() if l['step'] == 'sending']
        self.assertEqual(len(sending), len(self.stand_in.requests))
        sent = self.statement(lines)['sent']
        self.assertEqual((sent['requests_answered'], sent['requests_unanswered']),
                         (self.stand_in.answered.count(True), 1))


# ---------------------------------------------------------------------------
# R-4: the screening call is excluded by its fixed persona name
# ---------------------------------------------------------------------------

class TheScreeningCall(lw.World):

    def setUp(self):
        lw.World.setUp(self)
        no_class(self)

    def selection(self):
        _, lines, _ = self.run_labeller('--select-only', close=False)
        return dict((l['call_id'], l) for l in lines if 'labelled' in l and 'call_id' in l)

    def test_tc_11_select_only_a_served_screening_call_of_kind_verdict_or_review_is_not_selected(self):
        self.calls([('call-screen', 'brief', 'answer', 'served', 'verdict-or-review', lw.SCREEN_PERSONA),
                    ('call-review', 'brief', 'answer', 'served', 'verdict-or-review')])
        found = self.selection()
        self.assertIs(found['call-screen']['labelled'], False)
        self.assertIn('screening call', found['call-screen']['not_labelled'])
        self.assertIs(found['call-review']['labelled'], True)

    def test_a_failed_screening_call_of_any_kind_is_not_selected(self):
        self.calls([('call-screen', 'brief', 'answer', 'failed', 'build', lw.SCREEN_PERSONA)])
        self.assertIs(self.selection()['call-screen']['labelled'], False)

    def test_switched_off_the_same_call_under_another_persona_is_selected(self):
        self.calls([('call-screen', 'brief', 'answer', 'served', 'verdict-or-review', 'another-persona')])
        found = self.selection()['call-screen']
        self.assertIs(found['labelled'], True)
        self.assertEqual(found['labelled_because'], ['always: verdict-or-review'])

    def test_the_seed_excludes_a_row_naming_the_screening_call(self):
        self.calls([('call-screen', 'brief', 'answer', 'failed', 'verdict-or-review', lw.SCREEN_PERSONA)])
        self.failure_row(call_id='call-screen')
        code, lines, text = self.run_labeller('--seed')
        items = [l for l in lines if not l.get('summary') and not l.get('sends')]
        self.assertEqual(items, [])
        self.assertEqual(self.stand_in.requests, [])
        summary = [l for l in lines if l.get('summary')][0]
        self.assertTrue(any('screening call' in r for r in summary['reports']), summary)

    def test_write_never_sends_the_screening_call(self):
        self.calls([('call-screen', 'brief', 'answer', 'failed', 'verdict-or-review', lw.SCREEN_PERSONA)])
        self.run_labeller('--write')
        self.assertEqual(self.stand_in.requests, [])
        self.assertEqual(self.label_lines(), [])


# ---------------------------------------------------------------------------
# Controls carried from the workspace's old labeller when it was removed (SI-4, 28 November 2026)
# ---------------------------------------------------------------------------

FOUR = {
    'tie_one_two': {'score': 1.65, 'probabilities': {'0': 0.1, '1': 0.35, '2': 0.35, '3': 0.2}, 'confidence': 0.1},
    'tie_two_three': {'score': 1.95, 'probabilities': {'0': 0.1, '1': 0.2, '2': 0.35, '3': 0.35}, 'confidence': 0.1},
    'likeliest_three': {'score': 2.1, 'probabilities': {'0': 0.1, '1': 0.2, '2': 0.2, '3': 0.5}, 'confidence': 0.1},
    # Likeliest level 1, though its expected level is 2.0: the score is never the rule.
    'likeliest_one': {'score': 2.0, 'probabilities': {'0': 0.0, '1': 0.34, '2': 0.33, '3': 0.33}, 'confidence': 0.1},
}


class CarriedControls(lw.World):
    """The marking rule's four answers, the default always_label, the run's own call having no agent, the three
    no-agent strings, and a prune line that changes no selection: each a control the old labeller's tests held."""

    def setUp(self):
        lw.World.setUp(self)
        no_class(self)

    def test_the_four_answers_and_a_tie_going_to_the_lower_level(self):
        module = lw.labeller()
        self.assertEqual(module.mark(FOUR), [{'mode': 'likeliest_three', 'level': 3, 'p': 0.5},
                                             {'mode': 'tie_two_three', 'level': 2, 'p': 0.35}])
        self.assertEqual([module.likeliest(FOUR[k]['probabilities']) for k in FOUR], [1, 2, 3, 1])

    def test_with_no_always_label_the_review_and_the_decision_are_selected(self):
        self.calls([('c-review', 'b', 'a', 'served', 'verdict-or-review'), ('c-decision', 'b', 'a', 'served',
                                                                          'user-decision'),
                    ('c-build', 'b', 'a', 'served', 'build'), ('c-inquiry', 'b', 'a', 'served', 'inquiry')])
        code, lines, text = self.run_labeller('--select-only', close=False)
        self.assertEqual(code, 0, text)
        chosen = sorted(l['call_id'] for l in lines if l.get('labelled') is True)
        self.assertEqual(chosen, ['c-decision', 'c-review'])

    def test_the_runs_own_call_carries_no_agent_and_no_user_answer(self):
        self.calls([('call-1', 'brief', 'answer', 'served')])
        code, _, text = self.run_labeller('--write')
        self.assertEqual(code, 0, text)
        sent = [r for r in self.own_records() if r['record'] == 'dispatch']
        self.assertEqual(len(sent), 1, 'one call for the run')
        self.assertEqual(sent[0]['act_kind'], 'unrecorded (no agent: script call)')
        self.assertEqual(sent[0].get('user_answer'), 'none (not a user decision)')

    def test_the_three_no_agent_strings_are_never_labelled(self):
        module = lw.labeller()
        for route in ('search', 'fetch', 'mcp'):
            self.assertTrue(module.has_no_agent({'agent_id': 'unrecorded (no agent: %s call)' % route}, None), route)


    def test_a_failed_script_route_call_with_an_agent_is_selected_and_a_scripts_own_requests_are_not(self):
        not_yet = 'unrecorded (not yet returned)'
        records = []
        for call_id, agent, model in (('call-py-failed', 'agent-call-py', 'a-cli-model'),
                                      ('script-failed', 'unrecorded (no agent: script call)', 'a-script-model'),
                                      ('jev-failed', not_yet, 'jev-1.13.0')):
            common = {'schema': 'subagent-ledger/1', 'call_id': call_id, 'session': SESSION, 'route': 'script',
                      'dispatched_at': '2026-10-18T01:00:00Z'}
            records.append(dict(common, record='dispatch', agent_id=not_yet,
                                returned_at=not_yet, outcome=not_yet, model_requested=model))
            records.append(dict(common, record='return', agent_id=agent, returned_at='2026-10-18T01:01:00Z',
                                outcome='failed', model=model, outcome_reason={'class': 'other', 'text': 'fixture'}))
        with (self.ledger / ('%s.jsonl' % SESSION)).open('a', encoding='utf-8') as handle:
            for record in records:
                handle.write(json.dumps(record) + '\n')
        code, lines, text = self.run_labeller('--select-only', close=False)
        self.assertEqual(code, 0, text)
        found = dict((l['call_id'], l) for l in lines if l.get('call_id'))
        self.assertIs(found['call-py-failed']['labelled'], True)
        self.assertEqual(found['call-py-failed']['labelled_because'], ['outcome: failed'])
        for call_id in ('script-failed', 'jev-failed'):
            self.assertIs(found[call_id]['labelled'], False, call_id)
            self.assertIn('no agent', found[call_id]['not_labelled'], call_id)
    def test_a_prune_line_changes_no_selection(self):
        self.calls([('call-1', 'brief', 'answer', 'failed', 'build')])
        before = self.run_labeller('--select-only', close=False)[1]
        with (self.ledger / ('%s.jsonl' % SESSION)).open('a', encoding='utf-8') as handle:
            handle.write(json.dumps({'schema': 'subagent-ledger/1', 'record': 'witness', 'event': 'prune',
                                     'session': SESSION, 'agent_id': 'unrecorded (no agent: the prune)',
                                     'call_id': 'unrecorded (not carried by prune)', 'at': '2026-10-18T01:00:59.000Z',
                                     'withheld': 0, 'copy_folder': 'x', 'copies': 2}) + '\n')
        self.assertEqual(self.run_labeller('--select-only', close=False)[1], before)


if __name__ == '__main__':
    unittest.main()
