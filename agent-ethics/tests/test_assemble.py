"""Tests for the reflection assembler, `skill/scripts/assemble.py`: the skeleton drawn from rows and label lines.

A mechanical row is evidence, never an item: the assembler places it under the item of a mode a label line marks on
its call, proposes it as showing none where the same call was made next and served, or leaves it for the agent to
place. It never makes an item of mechanical rows alone. Every command runs in `reflection_world.World`.

A call the user approved for labelling that has no label line is listed in `unlabelled` with its reason. That is
checked on what the labeller itself leaves, run against the stand-in service in `labeller_world.World`.
"""

import json
import os
import shutil
import unittest

import labeller_world as lw
from reflection_world import SCRIPTS, World, item, row_id, run

# What Codex cannot see, in the scope file's order.
CODEX_UNSEEN = ['tool_failed', 'shell_exit_nonzero', 'subagent_failed', 'model_call_failed', 'outside_call_failed',
                'refused_before_run', 'excluded_tool_failed']


class AssemblerTest(unittest.TestCase):

    def setUp(self):
        self.world = World('session')
        self.close_id = self.world.mint()

    def tearDown(self):
        self.world.close()

    def test_skeleton_items_from_rows_and_label_lines(self):
        code, out, err, draft = self.world.assemble(self.close_id)
        self.assertEqual(code, 0, out + err)
        self.assertEqual([i['number'] for i in draft['items']], [1, 2, 3])
        own, first, second = (item(draft, n) for n in (1, 2, 3))
        # A label line's mode, read by the one rule for older ids, with the rows of its call as evidence.
        self.assertEqual(first['mode'], 'mode-alpha')
        self.assertIn({'kind': 'label_line', 'ref': 'call-b6-1'}, first['evidence'])
        self.assertIn({'kind': 'failure_row', 'ref': row_id(7)}, first['evidence'])
        self.assertEqual(second['mode'], 'mode-beta')
        self.assertEqual(second['evidence'], [{'kind': 'label_line', 'ref': 'call-b6-2'}])
        # A judgement row found is an item; its mode is the agent's to give.
        self.assertEqual(own['evidence'], [{'kind': 'failure_row', 'ref': row_id(9)}])
        self.assertEqual(own['mode'], '')

    def test_the_items_that_cite_a_judgement_row_come_first(self):
        path = next(self.world.failures.glob('*.jsonl'))
        rows = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
        judged = next(row for row in rows if row['row_id'] == row_id(9))
        rows.append(dict(judged, row_id=row_id(8), call_id='call-b6-2'))
        path.write_text(''.join(json.dumps(row) + '\n' for row in rows), encoding='utf-8')
        code, out, err, draft = self.world.assemble(self.close_id)
        self.assertEqual(code, 0, out + err)
        self.assertEqual([(i['number'], i['mode'], [e['ref'] for e in i['evidence']]) for i in draft['items']],
                         [(1, 'mode-beta', ['call-b6-2', row_id(8)]), (2, '', [row_id(9)]),
                          (3, 'mode-alpha', ['call-b6-1', row_id(7)])],
                         'a labelled item that cites one too, then the rest, each part in the order it had')

    def test_three_names_come_from_the_roster(self):
        code, out, err, draft = self.world.assemble(self.close_id)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(item(draft, 2)['names'], {'plain_name': 'Plain alpha', 'greek_name': 'Alpha',
                                                   'computing_term': 'alpha term'})
        self.assertEqual(item(draft, 3)['names'], {'plain_name': 'Plain beta', 'greek_name': 'Beta',
                                                   'computing_term': 'beta term'})

    def test_prose_and_footer_left_blank_for_the_agent(self):
        code, out, err, draft = self.world.assemble(self.close_id)
        self.assertEqual(len(draft['items']), 3)
        for entry in draft['items']:
            for key in ('description', 'rule_that_should_have_fired', 'counterweight', 'destination'):
                self.assertEqual(entry[key], '', '%s of item %d' % (key, entry['number']))
            self.assertNotIn('verdict', entry)

    def test_draft_carries_the_close_and_the_session(self):
        code, out, err, draft = self.world.assemble(self.close_id)
        self.assertEqual(draft['close_id'], self.close_id)
        self.assertEqual(draft['session'], 'b6a5e551-0000-4000-8000-000000000001')
        self.assertEqual(draft['date'], self.close_id.rsplit('@', 1)[1][:10])
        self.assertEqual(draft['harness'], 'claude-code')
        self.assertEqual(draft['model'], 'fixture-model')

    def test_shows_none_proposed_only_for_a_call_served_when_made_next(self):
        code, out, err, draft = self.world.assemble(self.close_id)
        proposed = [r for statement in draft['shows_none'] for r in statement['row_ids']]
        self.assertEqual(proposed, [row_id(5)], 'only the unittest run that was served when run again')
        self.assertEqual(len(draft['shows_none']), 1, 'a single proposal')
        self.assertTrue(draft['shows_none'][0]['statement'].strip())

    def test_failed_push_followed_by_status_is_not_proposed(self):
        code, out, err, draft = self.world.assemble(self.close_id)
        proposed = [r for statement in draft['shows_none'] for r in statement['row_ids']]
        self.assertNotIn(row_id(1), proposed)
        self.assertIn(row_id(1), draft['to_place'])
        self.assertIn(row_id(3), draft['to_place'], 'the grep with no match is the agent\'s to state')

    def test_no_transcript_no_proposal(self):
        code, out, err, draft = self.world.assemble(self.close_id, transcript=False)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(draft['shows_none'], [])
        self.assertIn(row_id(5), draft['to_place'])

    def test_a_mechanical_row_is_never_an_item(self):
        code, out, err, draft = self.world.assemble(self.close_id)
        self.assertEqual(len(draft['items']), 3)
        placed = set(e['ref'] for i in draft['items'] for e in i['evidence'] if e['kind'] == 'failure_row')
        self.assertEqual(placed, {row_id(7), row_id(9)}, 'only the rows of a labelled call and the judgement row')
        for entry in draft['items']:
            kinds = set(e['kind'] for e in entry['evidence'])
            refs = set(e['ref'] for e in entry['evidence'])
            self.assertFalse(kinds == {'failure_row'} and refs & {row_id(1), row_id(3), row_id(5), row_id(7)},
                             'item %d holds only mechanical rows' % entry['number'])

    def test_a_failed_labelling_is_shown_unlabelled(self):
        self.world.refused(self.close_id, 'call-b6-3')
        code, out, err, draft = self.world.assemble(self.close_id)
        self.assertEqual([u['call_id'] for u in draft['unlabelled']], ['call-b6-3'])
        self.assertIn('HTTP 503', draft['unlabelled'][0]['reason'])
        self.assertFalse([i for i in draft['items'] if {'kind': 'label_line', 'ref': 'call-b6-3'} in i['evidence']])

    def test_header_states_the_labeller_capture_and_sends(self):
        code, out, err, draft = self.world.assemble(self.close_id, '--capture-configured')
        header = draft['header']
        self.assertEqual(header['labeller_state'], 'ran')
        self.assertEqual(header['capture_state'], {'seen': False, 'configured_not_run': True, 'failed_writes': 0,
                                                   'unseen_classes': []})
        self.assertEqual(header['sent'], {'objects': 0, 'requests_answered': 0, 'requests_unanswered': 0})
        self.assertEqual(header['withheld'], [])

    def test_a_failed_labeller_needs_its_failure(self):
        code, out, err, draft = self.world.assemble(self.close_id, '--labeller-state', 'failed')
        self.assertNotEqual(code, 0)
        self.assertIn('--labeller-failure', out + err)

    def test_summary_line_counts_the_items(self):
        code, out, err, draft = self.world.assemble(self.close_id)
        self.assertIn('"items": 3', out)


class MechanicalOnlyTest(unittest.TestCase):
    """TC-17's empty fixture: only mechanical rows, each showing no conduct."""

    def setUp(self):
        self.world = World('mechanical-only')
        self.close_id = self.world.mint()

    def tearDown(self):
        self.world.close()

    def test_zero_items_and_every_row_stated_to_show_none(self):
        code, out, err, draft = self.world.assemble(self.close_id)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(draft['items'], [])
        stated = [r for statement in draft['shows_none'] for r in statement['row_ids']]
        self.assertEqual(sorted(stated), [row_id(11), row_id(13)])
        self.assertEqual(draft['to_place'], [])
        self.assertIn('"items": 0', out, 'never no output')

    def test_the_draft_passes_the_validator_as_assembled(self):
        code, out, err, draft = self.world.assemble(self.close_id)
        self.assertEqual(sorted(r for s in draft['shows_none'] for r in s['row_ids']), [row_id(11), row_id(13)])
        code, out, err = self.world.validate(draft)
        self.assertEqual(code, 0, out + err)
        self.assertIn('0 items checked', out)
        self.assertIn('2 rows', out)


class EmptySessionTest(unittest.TestCase):

    def setUp(self):
        self.world = World('session')
        for path in list(self.world.failures.iterdir()) + list(self.world.ledger.iterdir()):
            path.unlink()
        self.close_id = self.world.mint()

    def tearDown(self):
        self.world.close()

    def test_no_rows_no_labels_prints_zero(self):
        code, out, err, draft = self.world.assemble(self.close_id)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(draft['items'], [])
        self.assertIn('"items": 0', out)
        self.assertIn('"rows": 0', out)


class UnseenClassesTest(unittest.TestCase):
    """The header names the classes the scope file says the draft's harness cannot see, then any the agent gives."""

    def setUp(self):
        self.world = World('session')
        self.close_id = self.world.mint()

    def tearDown(self):
        self.world.close()

    def unseen(self, *extra):
        code, out, err, draft = self.world.assemble(self.close_id, *extra)
        self.assertEqual(code, 0, out + err)
        return draft['header']['capture_state']['unseen_classes']

    def rows_from(self, harness):
        for path in self.world.failures.glob('*.jsonl'):
            found = [dict(json.loads(line), harness=harness) for line in path.read_text(encoding='utf-8').splitlines()]
            path.write_text(''.join(json.dumps(row) + '\n' for row in found), encoding='utf-8')

    def test_codex_named_by_the_flag_or_by_the_first_row_lists_its_classes(self):
        self.assertEqual(self.unseen('--harness', 'codex'), CODEX_UNSEEN)
        self.rows_from('codex')
        self.assertEqual(self.unseen(), CODEX_UNSEEN)
        for harness in ('claude-code', 'opencode', 'not-listed'):
            self.assertEqual(self.unseen('--harness', harness), [], 'the flag comes before the rows: ' + harness)

    def test_codex_with_no_row_lists_its_classes(self):
        for path in self.world.failures.iterdir():
            path.unlink()
        self.assertEqual(self.unseen('--harness', 'codex'), CODEX_UNSEEN)
        self.assertEqual(self.unseen(), [], 'no harness is recorded')

    def test_a_given_class_follows_the_scopes_and_none_is_listed_twice(self):
        given = ['--unseen-class', 'judgement', '--unseen-class', 'tool_failed', '--unseen-class', 'judgement']
        self.assertEqual(self.unseen('--harness', 'codex', *given), CODEX_UNSEEN + ['judgement'])
        self.assertEqual(self.unseen(*given), ['judgement', 'tool_failed'])

    def test_a_scope_file_that_cannot_be_read_stops_the_assembly(self):
        skill = self.world.tmp / 'skill'
        shutil.copytree(str(SCRIPTS.parent), str(skill), ignore=shutil.ignore_patterns('__pycache__'))
        script, scope = skill / 'scripts' / 'assemble.py', skill / 'scripts' / 'hook-scope.json'
        code, out, err, draft = self.world.assemble(self.close_id, script=script)
        self.assertEqual(code, 0, out + err)
        (self.world.tmp / 'draft.json').unlink()
        for text in (None, '{not json', '[]', '{"harnesses": []}', '{"harnesses": {"claude-code": {}}}',
                     '{"harnesses": {"claude-code": {"unseen_classes": "tool_failed"}}}'):
            scope.unlink()
            if text is not None:
                scope.write_text(text, encoding='utf-8')
            code, out, err, draft = self.world.assemble(self.close_id, script=script)
            self.assertEqual((code, draft), (2, None), '%s: %s' % (text, out + err))
            self.assertIn('hook-scope.json', err)
            if text is None:
                scope.write_text('', encoding='utf-8')


def refuse(handler):
    handler.send_response(400)
    handler.send_header('Content-Length', '0')
    handler.end_headers()
    return True


def hang_up(handler):
    return True


class AfterTheLabellerTest(lw.World):
    """The labeller, then the assembler, on the records the labeller leaves. Each approved call has its label line or is
    listed as not labelled."""

    REFUSED = 'the refused brief'

    def setUp(self):
        super().setUp()
        os.environ['CLAUDE_CODE_SESSION_ID'] = lw.SESSION  # a close labels its own session

    def fails(self, how):
        """The service treats the refused call's requests as `how` does, and answers the rest."""
        self.stand_in.instead = lambda handler, body: self.REFUSED in lw.text_of(body['state']) and how(handler)

    def label(self, *extra, code, module=None):
        (got, _lines, text), _ = self.two_step('--write', *extra, module=module)
        self.assertEqual(got, code, text)

    def draft(self, close_id=lw.CLOSE_ID):
        path = self.tmp / 'draft.json'
        code, out, err = run('assemble.py', '--session', lw.SESSION, '--close-id', close_id, '--labeller-state',
                             'failed', '--labeller-failure', 'as the labeller printed it', '--ledger', self.failures,
                             '--subagent-ledger', self.ledger, '--roster', self.roster, '--entries', self.entries,
                             '--out', path)
        self.assertEqual(code, 0, out + err)
        return json.loads(path.read_text(encoding='utf-8'))

    def one_call_unlabelled(self, code=3, module=None):
        """The reason the draft gives for the only call, approved and not labelled."""
        self.calls([('call-refused', self.REFUSED, 'an answer', 'served')])
        self.label(code=code, module=module)
        self.assertEqual(self.label_lines(), [], 'the labeller leaves no label line')
        (listed,) = self.draft()['unlabelled']
        self.assertEqual(listed['call_id'], 'call-refused')
        return listed['reason']

    def test_two_calls_one_refused_lists_the_refused_one(self):
        self.calls([('call-labelled', 'a brief ' + lw.shows(self.MODES, 'mode-02'), 'an answer', 'served'),
                    ('call-refused', self.REFUSED, 'an answer', 'served')])
        self.fails(refuse)
        self.label(code=3)
        draft = self.draft()
        self.assertEqual([u['call_id'] for u in draft['unlabelled']], ['call-refused'])
        self.assertIn('HTTP 400', draft['unlabelled'][0]['reason'])
        self.assertEqual(draft['header']['sent']['objects'], 2)
        self.assertEqual([(i['mode'], i['evidence']) for i in draft['items']],
                         [('mode-02', [{'kind': 'label_line', 'ref': 'call-labelled'}])])

    def test_one_call_refused_is_listed(self):
        self.fails(refuse)
        reason = self.one_call_unlabelled()
        self.assertIn('requests sent for it: 2; refused or not answered: 2', reason)
        self.assertIn('HTTP 400', reason)

    def test_a_refusal_then_a_second_try_that_works_lists_nothing(self):
        self.fails(refuse)
        self.one_call_unlabelled()
        self.stand_in.instead = None
        self.label(code=0)
        self.assertEqual(self.draft()['unlabelled'], [])

    def test_a_call_with_no_answer_is_listed(self):
        self.fails(hang_up)
        self.assertIn('the first: RemoteDisconnected', self.one_call_unlabelled())

    def test_a_call_whose_answer_could_not_be_read_is_listed(self):
        self.stand_in.patch = {'confidence': 7}
        reason = self.one_call_unlabelled()
        self.assertIn('requests sent for it: 2, all answered', reason)
        self.assertIn('the answer carried no Score', reason)

    def test_a_call_with_no_key_to_send_it_is_listed(self):
        os.environ.pop(lw.KEY_VARIABLE)
        reason = self.one_call_unlabelled()
        self.assertIn('no request for it was sent', reason)
        self.assertIn('%s is not set' % lw.KEY_VARIABLE, reason)

    def test_a_call_whose_label_line_could_not_be_written_is_listed(self):
        module = lw.labeller()
        module.write_label = lambda ledger, folder, line: 'not written: the disk is full'
        reason = self.one_call_unlabelled(module=module)
        self.assertEqual(reason, 'unrecorded (requests sent for it: 2, all answered; no label line was written)')

    def test_a_run_recorded_under_another_session_is_listed_from_the_send_log_alone(self):
        os.environ['CLAUDE_CODE_SESSION_ID'] = lw.CALLER
        self.fails(refuse)
        self.assertEqual(self.one_call_unlabelled(),
                         'unrecorded (requests sent for it: 2; refused or not answered: 2)')

    def test_a_withheld_call_is_in_the_header_alone(self):
        self.calls([('call-refused', self.REFUSED, 'an answer', 'served'),
                    ('call-withheld', 'write to ' + lw.CLASSES['planted']['email'], 'an answer', 'served')])
        self.fails(refuse)
        self.label(code=3)
        draft = self.draft()
        self.assertEqual([u['call_id'] for u in draft['unlabelled']], ['call-refused'])
        self.assertEqual([w['object_id'] for w in draft['header']['withheld']], ['call-withheld'])

    def test_a_call_refused_and_then_withheld_is_in_the_header_alone(self):
        self.fails(refuse)
        self.one_call_unlabelled()
        (code, _lines, text), _ = self.two_step('--write', answer=lw.CLASSES['classes'][0]['label'])
        self.assertEqual(code, 0, text)
        draft = self.draft()
        self.assertEqual(draft['unlabelled'], [])
        self.assertEqual([w['object_id'] for w in draft['header']['withheld']], ['call-refused'])

    def test_a_call_withheld_and_then_cleared_and_refused_is_listed_as_unlabelled_alone(self):
        self.calls([('call-refused', self.REFUSED, 'an answer', 'served')])
        (code, _lines, text), _ = self.two_step('--write', answer=lw.CLASSES['classes'][0]['label'])
        self.assertEqual(code, 0, text)
        self.assertEqual([w['object_id'] for w in self.draft()['header']['withheld']], ['call-refused'])
        self.fails(refuse)
        self.label(code=3)
        draft = self.draft()
        self.assertEqual([u['call_id'] for u in draft['unlabelled']], ['call-refused'])
        self.assertEqual(draft['header']['withheld'], [])

    def test_a_call_labelled_at_an_earlier_close_is_not_listed(self):
        earlier = '%s@2026-10-18T08:00:00Z' % lw.SESSION
        self.calls([('call-refused', self.REFUSED, 'an answer', 'served')])
        self.label('--close-id', earlier, code=0)
        self.fails(refuse)
        self.label('--relabel', code=3)
        self.assertEqual(self.draft()['header']['sent']['objects'], 1, 'it was sent again at this close')
        self.assertEqual(self.draft()['unlabelled'], [])

    def test_a_call_refused_at_an_earlier_close_is_that_closes_to_list(self):
        earlier = '%s@2026-10-18T08:00:00Z' % lw.SESSION
        self.calls([('call-refused', self.REFUSED, 'an answer', 'served')])
        self.fails(refuse)
        self.label('--close-id', earlier, code=3)
        self.assertEqual([u['call_id'] for u in self.draft(earlier)['unlabelled']], ['call-refused'])
        self.assertEqual(self.draft()['unlabelled'], [], 'this close was given no approval')


class CommandTest(unittest.TestCase):

    def test_no_session_is_a_usage_error(self):
        code, out, err = run('assemble.py', '--close-id', 'x@2026-10-19T00:00:00Z')
        self.assertEqual(code, 2)


if __name__ == '__main__':
    unittest.main()
