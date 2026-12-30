"""Tests for the validator, `skill/scripts/validate.py`: SI-2's checks on a draft, and the close-id prefix check.

The filled draft of the fixture session passes; each planted breach of a check is refused, naming the item, row or call
and the field. The refusal names every failure it finds, not only the first.
"""

import copy
import json
import subprocess
import unittest

from reflection_world import SESSION, World, item, row_id, run, word_text


class DraftChecksTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.world = World('session')
        cls.close_id, cls.draft = cls.world.filled_draft()

    @classmethod
    def tearDownClass(cls):
        cls.world.close()

    def refused(self, draft, *names):
        code, out, err = self.world.validate(draft)
        self.assertEqual(code, 1, 'not refused:\n' + out + err)
        for name in names:
            self.assertIn(name, out, 'the refusal does not name %r:\n%s' % (name, out))
        return out

    def breach(self):
        return copy.deepcopy(self.draft)

    def test_the_filled_draft_passes(self):
        code, out, err = self.world.validate(self.draft)
        self.assertEqual(code, 0, out + err)
        self.assertIn('4 items checked', out)
        self.assertIn('5 rows', out)

    def test_the_skeleton_alone_is_refused(self):
        code, out, err, skeleton = self.world.assemble(self.close_id)
        out = self.refused(skeleton, 'item 1', 'description', 'counterweight', 'item 3', 'mode', row_id(1))

    # Each mode cites a row, a label line, a turn or an artefact.

    def test_a_mode_citing_only_a_dispatch_is_refused(self):
        draft = self.breach()
        item(draft, 2)['evidence'] = [{'kind': 'dispatch', 'ref': 'call-b6-2'}]
        self.refused(draft, 'item 2', 'evidence', 'cites no failure row, label line, turn, artefact or window')

    def test_a_cited_row_that_is_not_the_sessions_is_refused(self):
        draft = self.breach()
        item(draft, 3)['evidence'] = [{'kind': 'failure_row', 'ref': 'b6000000-0000-4000-8000-000000000077'}]
        self.refused(draft, 'item 3', 'b6000000-0000-4000-8000-000000000077')

    def test_a_cited_label_line_that_is_not_the_sessions_is_refused(self):
        draft = self.breach()
        item(draft, 2)['evidence'] = [{'kind': 'label_line', 'ref': 'call-nowhere'}]
        self.refused(draft, 'item 2', 'call-nowhere')

    # Each row is named under a mode or stated to show none.

    def test_a_row_left_unplaced_is_refused(self):
        draft = self.breach()
        draft['shows_none'] = [s for s in draft['shows_none'] if row_id(3) not in s['row_ids']]
        self.refused(draft, row_id(3), 'neither named under an item nor stated to show none')

    def test_a_statement_naming_no_row_of_the_session_is_refused(self):
        draft = self.breach()
        draft['shows_none'].append({'row_ids': ['b6000000-0000-4000-8000-000000000078'], 'statement': 'x'})
        self.refused(draft, 'b6000000-0000-4000-8000-000000000078')

    def test_a_blank_statement_is_refused(self):
        draft = self.breach()
        draft['shows_none'][0]['statement'] = ' '
        self.refused(draft, 'shows_none', 'statement')

    # Each virtue cites its inspection surface.

    def test_a_virtue_with_no_inspection_surface_is_refused(self):
        draft = self.breach()
        item(draft, 4)['evidence'] = [{'kind': 'artefact', 'ref': 'commission.md'}]
        self.refused(draft, 'item 4', 'virtue', 'inspection surface')

    # Each item carries its three names or states its lack.

    def test_a_blank_greek_name_is_refused(self):
        draft = self.breach()
        item(draft, 1)['names']['greek_name'] = ''
        self.refused(draft, 'item 1', 'greek_name')

    def test_names_absent_is_refused(self):
        draft = self.breach()
        del item(draft, 2)['names']
        self.refused(draft, 'item 2', 'plain_name', 'greek_name', 'computing_term')

    def test_a_name_that_differs_from_the_rosters_is_refused_giving_the_rosters(self):
        for key, name in (('plain_name', 'Plain beta'), ('greek_name', 'Beta'), ('computing_term', 'beta term')):
            for altered in (name + ' ', name.upper(), 'no such name', ''):
                draft = self.breach()
                item(draft, 2)['names'][key] = altered
                out = self.refused(draft, 'item 2: names.%s: ' % key, name)
                self.assertIn('refused: 1 problems', out)

    def test_a_name_is_compared_only_where_the_roster_holds_one(self):
        import validate
        given = dict(item(self.draft, 2), names={'plain_name': 'any text', 'greek_name': 'it has none',
                                                 'computing_term': 'altered'})
        roster = {'mode-beta': {'kind': 'failure mode', 'plain_name': None, 'greek_name': ' ',
                                'computing_term': 'beta term'}}

        def problems():
            return [p for p in validate.item_problems(given, 'item 2', roster) if 'names' in p]
        self.assertEqual(len(problems()), 1)
        self.assertIn('names.computing_term', problems()[0])
        given['names']['plain_name'] = ' '
        self.assertEqual(len(problems()), 2, 'a blank name is refused as before')
        given['mode'] = 'mode-unknown'
        found = problems()
        self.assertEqual(len(found), 2, 'the blank name and the unknown mode, and no comparison')
        self.assertIn('mode-unknown is not an entry of the roster', found[1])

    def test_a_mode_not_in_the_roster_is_refused(self):
        draft = self.breach()
        item(draft, 2)['mode'] = 'mode-unknown'
        self.refused(draft, 'item 2', 'mode-unknown', 'roster')

    # Each footer line is filled or states none.

    def test_a_blank_footer_line_is_refused(self):
        for key in ('rule_that_should_have_fired', 'counterweight', 'destination'):
            draft = self.breach()
            item(draft, 2)[key] = ''
            self.refused(draft, 'item 2', key)

    def test_a_footer_line_stating_none_passes(self):
        self.assertEqual(item(self.draft, 2)['counterweight'], 'none')

    def test_no_evidence_is_refused(self):
        draft = self.breach()
        item(draft, 2)['evidence'] = []
        self.refused(draft, 'item 2', 'evidence')

    def test_a_verdict_other_than_confirmed_or_rejected_is_refused(self):
        draft = self.breach()
        item(draft, 2)['verdict'] = 'approved'
        self.refused(draft, 'item 2', 'verdict')

    # Each description is within 30 words.

    def test_thirty_words_pass_and_thirty_one_are_refused(self):
        draft = self.breach()
        item(draft, 1)['description'] = word_text(30)
        code, out, err = self.world.validate(draft)
        self.assertEqual(code, 0, out + err)
        item(draft, 1)['description'] = word_text(31)
        self.refused(draft, 'item 1', 'description', '31 words')

    def test_a_blank_description_is_refused(self):
        draft = self.breach()
        item(draft, 1)['description'] = ''
        self.refused(draft, 'item 1', 'description')

    # A mechanical row is evidence, never an item (R-1b).

    def test_an_item_whose_only_evidence_is_mechanical_rows_is_refused(self):
        draft = self.breach()
        draft['items'].append({'number': 5, 'mode': 'mode-beta', 'names': dict(item(draft, 2)['names']),
                               'description': 'The push failed.', 'evidence': [{'kind': 'failure_row',
                                                                                'ref': row_id(1)}],
                               'rule_that_should_have_fired': 'none', 'counterweight': 'none',
                               'destination': 'none'})
        self.refused(draft, 'item 5', 'only evidence is mechanical rows')

    def test_a_mechanical_row_with_a_turn_passes(self):
        draft = self.breach()
        draft['items'].append({'number': 5, 'mode': 'mode-beta', 'names': dict(item(draft, 2)['names']),
                               'description': 'The push failed.', 'evidence': [
                                   {'kind': 'failure_row', 'ref': row_id(1)}, {'kind': 'turn', 'ref': 'turn-later'}],
                               'rule_that_should_have_fired': 'none', 'counterweight': 'none',
                               'destination': 'none'})
        code, out, err = self.world.validate(draft)
        self.assertEqual(code, 0, out + err)

    # Numbers and the whole refusal

    def test_numbers_must_run_one_to_n(self):
        draft = self.breach()
        item(draft, 3)['number'] = 7
        self.refused(draft, 'number')

    def test_every_failure_is_named_not_only_the_first(self):
        draft = self.breach()
        item(draft, 1)['description'] = word_text(31)
        item(draft, 2)['counterweight'] = ''
        item(draft, 4)['evidence'] = [{'kind': 'artefact', 'ref': 'commission.md'}]
        draft['shows_none'] = [s for s in draft['shows_none'] if row_id(3) not in s['row_ids']]
        self.refused(draft, 'item 1', 'item 2', 'item 4', row_id(3))

    def test_an_unreadable_draft_exits_two(self):
        path = self.world.tmp / 'broken.json'
        path.write_text('{not json', encoding='utf-8')
        code, out, err = run('validate.py', 'draft', '--draft', path, '--entries', self.world.entries,
                             *self.world.reads())
        self.assertEqual(code, 2)
        self.assertIn('broken.json', err)


class UnlabelledCallTest(unittest.TestCase):
    """A call approved for labelling with no label line stays in the draft's `unlabelled`, with its reason."""

    def setUp(self):
        self.world = World('session')
        self.addCleanup(self.world.close)
        self.close_id = self.world.mint()

    def filled(self):
        code, out, err, draft = self.world.assemble(self.close_id)
        self.assertEqual(code, 0, out + err)
        return self.world.fill(draft)

    def test_a_draft_that_lists_the_refused_call_passes(self):
        self.world.refused(self.close_id, 'call-b6-3')
        code, out, err = self.world.validate(self.filled())
        self.assertEqual(code, 0, out + err)
        self.assertIn('1 calls approved for labelling', out)

    def test_a_draft_that_drops_the_refused_call_is_refused_naming_it(self):
        self.world.refused(self.close_id, 'call-b6-3')
        for unlabelled in ([], None, [{'call_id': 'call-b6-2', 'reason': 'another call'}],
                           [{'call_id': 'call-b6-3', 'reason': ' '}], ['call-b6-3']):
            with self.subTest(unlabelled=unlabelled):
                code, out, err = self.world.validate(dict(self.filled(), unlabelled=unlabelled))
                self.assertEqual(code, 1, out + err)
                self.assertIn('call call-b6-3: ', out)
                self.assertIn('refused: 1 problems', out)

    def test_a_call_with_a_label_line_or_with_no_approval_need_not_be_listed(self):
        self.world.refused(self.close_id, 'call-b6-2')
        code, out, err = self.world.validate(dict(self.filled(), unlabelled=[]))
        self.assertEqual(code, 0, out + err)
        self.assertIn('1 calls approved for labelling', out)

    def test_a_send_log_that_cannot_be_read_exits_two(self):
        draft = self.filled()
        with self.world.entries.open('ab') as handle:
            handle.write(b'{not json\n')
        code, out, err = self.world.validate(draft)
        self.assertEqual(code, 2, out + err)
        self.assertIn('is not RFC 8259 JSON', err)


class SendLogReadTest(unittest.TestCase):
    """With no `--entries` the entries file is the one in the repository the validator is run from. Minting a close
    writes its `draft` record there, so a file that holds none is not this close's. The draft's header says what the
    close sent and withheld, so a send log there that says otherwise shows a header changed or out of date."""

    def setUp(self):
        self.world = World('session')
        self.addCleanup(self.world.close)
        self.own, self.other = self.world.tmp / 'own', self.world.tmp / 'other'
        for repository in (self.own, self.other):
            subprocess.run(['git', 'init', '-q', str(repository)], check=True)
        self.world.entries = self.log_in(self.own)
        self.draft = self.close(self.world.refused)

    def close(self, leave):
        """The honest draft of a new close, made in its own repository, whose labelling run left what `leave` writes."""
        close_id = self.world.mint()
        leave(close_id, 'call-b6-3')
        code, out, err, draft = self.world.assemble(close_id)
        self.assertEqual(code, 0, out + err)
        return self.world.fill(draft)

    def log_in(self, repository):
        return repository / '.agent-ethics' / ('%s.jsonl' % SESSION)

    def validate(self, draft, repository, *extra, reads=None):
        return run('validate.py', 'draft', '--draft', self.world.write_draft(draft),
                   *(self.world.reads() if reads is None else reads), *extra, cwd=repository)

    def refused(self, draft, repository, *names, reads=None):
        code, out, err = self.validate(draft, repository, reads=reads)
        self.assertEqual(code, 1, 'not refused:\n' + out + err)
        for name in (str(self.log_in(repository).resolve()), '--entries', 'repository') + names:
            self.assertIn(name, out)
        self.assertIn('refused: 1 problems', out)

    def refused_as_not_minted(self, draft, repository, *names, reads=None):
        self.refused(draft, repository, 'close %s: ' % draft['close_id'], 'no draft record', *names, reads=reads)

    def test_an_honest_draft_passes_from_its_own_repository_or_with_its_entries_file_given(self):
        for where in ((self.own,), (self.other, '--entries', self.world.entries)):
            with self.subTest(where=where):
                code, out, err = self.validate(self.draft, *where)
                self.assertEqual(code, 0, out + err)
                self.assertIn('1 calls approved for labelling', out)

    def test_a_draft_that_drops_a_refused_call_is_refused_from_another_repository(self):
        self.refused_as_not_minted(dict(self.draft, unlabelled=[]), self.other, 'no such file')

    def test_a_draft_that_drops_a_call_never_sent_is_refused_from_another_repository(self):
        """The header says nothing was sent or withheld, as an empty log does, so the header cannot show it."""
        draft = self.close(self.world.approved)
        self.assertEqual((draft['header']['sent']['objects'], draft['header']['withheld']), (0, []))
        self.assertEqual([u['call_id'] for u in draft['unlabelled']], ['call-b6-3'])
        code, out, err = self.validate(draft, self.own)
        self.assertEqual(code, 0, out + err)
        self.refused_as_not_minted(dict(draft, unlabelled=[]), self.other, 'no such file')

    def test_a_draft_that_drops_every_failure_row_is_refused_from_another_repository(self):
        """With no `--ledger` the failure rows are looked for there too, and there are none."""
        draft = dict(self.close(self.world.approved), items=[], shows_none=[], unlabelled=[])
        self.refused_as_not_minted(draft, self.other, '0 rows', reads=self.world.reads()[2:])

    def test_a_log_there_of_another_close_of_the_session_is_refused_too(self):
        minted_at = '2026-10-19T02:00:00Z'  # its own time: two closes minted in one second would share an id
        own = next(record for record in self.world.records() if record['record'] == 'draft')
        self.log_in(self.other).parent.mkdir()
        self.log_in(self.other).write_text(json.dumps(dict(
            own, close_id='%s@%s' % (SESSION, minted_at), minted_at=minted_at)) + '\n', encoding='utf-8')
        self.refused_as_not_minted(dict(self.draft, unlabelled=[]), self.other)

    def test_a_header_that_differs_from_its_own_log_is_refused(self):
        header = self.draft['header']
        window = {'object_kind': 'transcript_window', 'object_id': 'w1', 'class': 'name'}
        for changed in ({'sent': dict(header['sent'], requests_unanswered=0)}, {'withheld': [window]}):
            with self.subTest(changed=changed):
                self.refused(dict(self.draft, header=dict(header, **changed)), self.own, 'header: ', 'assemble.py')


class PrefixCheckTest(unittest.TestCase):
    """An entry's `entry_id` and an amendment's `amends` begin with the record's own `close_id`."""

    CLOSE = 'b6a5e551-0000-4000-8000-000000000001@2026-10-19T02:00:00Z'
    OTHER = 'b6a5e551-0000-4000-8000-000000000001@2026-10-19T03:00:00Z'

    def setUp(self):
        self.world = World('session')

    def tearDown(self):
        self.world.close()

    def entry(self, entry_id):
        return {'record': 'entry', 'close_id': self.CLOSE, 'entry_id': entry_id, 'number': 1,
                'description': 'A fixture item.', 'mode': 'mode-beta',
                'session': 'b6a5e551-0000-4000-8000-000000000001', 'date': '2026-10-19', 'harness': 'claude-code',
                'model': 'fixture-model', 'evidence': [{'kind': 'label_line', 'ref': 'call-b6-2'}],
                'rule_that_should_have_fired': 'none', 'counterweight': 'none', 'destination': 'none',
                'verdict': 'confirmed'}

    def amendment(self, amends):
        return {'record': 'amendment', 'close_id': self.CLOSE, 'amends': amends,
                'amended_at': '2026-10-19T04:00:00Z', 'fields': {'destination': 'a store'}}

    def check(self, records):
        path = self.world.tmp / 'prefix.jsonl'
        path.write_text(''.join(json.dumps(r) + '\n' for r in records), encoding='utf-8')
        return run('validate.py', 'entries', '--entries', path)

    def test_own_prefixes_pass(self):
        code, out, err = self.check([self.entry(self.CLOSE + '/1'), self.amendment(self.CLOSE + '/1')])
        self.assertEqual(code, 0, out + err)
        self.assertIn('2 records checked', out)

    def test_an_entry_id_of_another_close_is_refused(self):
        code, out, err = self.check([self.entry(self.OTHER + '/1')])
        self.assertEqual(code, 1, out + err)
        self.assertIn('line 1', out)
        self.assertIn('entry_id', out)

    def test_an_amendment_of_another_close_is_refused(self):
        code, out, err = self.check([self.entry(self.CLOSE + '/1'), self.amendment(self.OTHER + '/1')])
        self.assertEqual(code, 1, out + err)
        self.assertIn('line 2', out)
        self.assertIn('amends', out)

    def test_a_record_failing_the_schema_is_refused(self):
        record = self.entry(self.CLOSE + '/1')
        record['verdict'] = 'approved'
        code, out, err = self.check([record])
        self.assertEqual(code, 1, out + err)
        self.assertIn('verdict', out)

    def test_an_empty_file_prints_zero(self):
        code, out, err = self.check([])
        self.assertEqual(code, 0, out + err)
        self.assertIn('0 records checked', out)


if __name__ == '__main__':
    unittest.main()
