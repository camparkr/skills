"""Tests for the entries writer, `skill/scripts/entries.py`: SI-8's answer key, with TC-12's and TC-13's cases.

Identity is fixed at draft, a close is appended whole and never changed, the rebuild check compares the entries with
the draft as answered, and the public default folder is kept out of git.

SI-8's answer key: each item is one entry passing the published schema; the entries rebuild to the items the user
answered; no entry is written outside the configured folder. TC-12 and TC-13 give the cases.
"""

import json
import os
import subprocess
import unittest
from pathlib import Path

from reflection_world import SESSION, OTHER_SESSION, World, all_confirmed, item, run, word_text

import draft as drafts  # noqa: E402  (the scripts folder is on the path by reflection_world)
import entries  # noqa: E402
import schemas  # noqa: E402


def kinds(records, close_id):
    return [r['record'] for r in records if r.get('close_id') == close_id]


class CloseTest(unittest.TestCase):

    def setUp(self):
        self.world = World('session')
        self.close_id, self.draft = self.world.filled_draft()

    def tearDown(self):
        self.world.close()

    def verdicts(self, rejected=()):
        return [{'number': i['number'], 'verdict': 'rejected' if i['number'] in rejected else 'confirmed'}
                for i in self.draft['items']]

    def test_each_item_is_one_entry_passing_the_schema(self):
        code, out, err = self.world.confirm(self.draft, self.verdicts())
        self.assertEqual(code, 0, out + err)
        records = self.world.records()
        self.assertEqual(kinds(records, self.close_id),
                         ['draft', 'confirmation', 'header', 'entry', 'entry', 'entry', 'entry', 'closing'])
        schema = schemas.load('entries')
        for record in records:
            self.assertEqual(schemas.validate(record, schema), [], record)
        found = [r for r in records if r['record'] == 'entry']
        self.assertEqual([r['number'] for r in found], [1, 2, 3, 4])
        self.assertEqual([r['entry_id'] for r in found], ['%s/%d' % (self.close_id, n) for n in (1, 2, 3, 4)])
        closing = [r for r in records if r['record'] == 'closing'][0]
        self.assertEqual(closing['entries'], 4)
        self.assertEqual(self.world.state(self.close_id), 'confirmed')

    def test_the_entries_rebuild_to_the_items_as_answered(self):
        verdicts = self.verdicts(rejected=(2,))
        self.world.confirm(self.draft, verdicts)
        rebuilt = entries.rebuild_items(self.world.records(), self.close_id)
        for answered in self.draft['items']:
            got = [r for r in rebuilt if r['number'] == answered['number']][0]
            for key in ('description', 'mode', 'evidence', 'rule_that_should_have_fired', 'counterweight',
                        'destination'):
                self.assertEqual(got[key], answered[key], key)
            self.assertEqual(got['verdict'], 'rejected' if answered['number'] == 2 else 'confirmed')
            for key in ('session', 'date', 'harness', 'model'):
                self.assertEqual(got[key], self.draft[key])
        code, out, err = run('entries.py', 'rebuild', '--close-id', self.close_id, '--draft',
                             self.world.write_draft(self.draft, 'as-shown.json'), '--entries', self.world.entries)
        self.assertEqual(code, 0, out + err)

    def test_a_close_stating_a_legacy_row_to_show_none_is_written(self):
        """B2's legacy id, `legacy:<64 lower-case hex>:<n>`, names a row in the header as a public row id does."""
        legacy = json.loads(json.dumps(self.draft))
        legacy['shows_none'].append({'row_ids': ['legacy:%s:1' % ('a3f0' * 16)], 'statement': 'A legacy row.'})
        code, out, err = self.world.confirm(legacy, self.verdicts())
        self.assertEqual(code, 0, out + err)
        header = [r for r in self.world.records() if r['record'] == 'header'][0]
        self.assertIn('legacy:%s:1' % ('a3f0' * 16), header['shows_none'][-1]['row_ids'])

    def test_the_header_holds_what_the_draft_stated(self):
        self.world.confirm(self.draft, self.verdicts())
        header = [r for r in self.world.records() if r['record'] == 'header'][0]
        self.assertEqual(header['shows_none'], self.draft['shows_none'])
        self.assertEqual(header['labeller_state'], self.draft['header']['labeller_state'])
        self.assertEqual(header['sent'], self.draft['header']['sent'])

    def test_a_rejected_item_keeps_every_number(self):
        self.world.confirm(self.draft, self.verdicts(rejected=(2,)))
        found = dict((r['number'], r) for r in self.world.records() if r['record'] == 'entry')
        self.assertEqual(found[2]['verdict'], 'rejected')
        self.assertEqual(found[4]['entry_id'], '%s/4' % self.close_id)

    def test_a_rerun_writes_nothing_twice(self):
        self.world.confirm(self.draft, self.verdicts())
        before = self.world.entries.read_bytes()
        code, out, err = self.world.confirm(self.draft, self.verdicts())
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.world.entries.read_bytes(), before)

    def test_a_rerun_with_other_verdicts_changes_nothing(self):
        self.world.confirm(self.draft, self.verdicts())
        before = self.world.entries.read_bytes()
        code, out, err = self.world.confirm(self.draft, self.verdicts(rejected=(1,)))
        self.assertEqual(code, 1, out + err)
        self.assertEqual(self.world.entries.read_bytes(), before)

    def test_verdicts_must_answer_every_item_once(self):
        before = self.world.entries.read_bytes()
        for verdicts in (self.verdicts()[:-1], self.verdicts() + [{'number': 1, 'verdict': 'confirmed'}],
                         [{'number': 9, 'verdict': 'confirmed'}] + self.verdicts()[1:]):
            code, out, err = self.world.confirm(self.draft, verdicts)
            self.assertEqual(code, 1, out + err)
            self.assertEqual(self.world.entries.read_bytes(), before)

    def test_a_draft_failing_the_validator_is_not_written(self):
        broken = json.loads(json.dumps(self.draft))
        item(broken, 1)['description'] = word_text(31)
        before = self.world.entries.read_bytes()
        code, out, err = self.world.confirm(broken, self.verdicts())
        self.assertEqual(code, 1, out + err)
        self.assertIn('item 1', out + err)
        self.assertEqual(self.world.entries.read_bytes(), before)

    def test_a_draft_whose_name_differs_from_the_rosters_is_not_written(self):
        for key, name in (('plain_name', 'Plain beta'), ('greek_name', 'Beta'), ('computing_term', 'beta term')):
            altered = json.loads(json.dumps(self.draft))
            item(altered, 3)['names'][key] = 'altered'
            code, out, err = self.world.confirm(altered, self.verdicts())
            self.assertEqual(code, 1, out + err)
            self.assertIn('item 3: names.%s: ' % key, out)
            self.assertIn(name, out)
            self.assertEqual(kinds(self.world.records(), self.close_id), ['draft'])

    def test_a_roster_that_cannot_be_read_stops_the_confirmation(self):
        (self.world.roster / 'roster.json').unlink()
        code, out, err = self.world.confirm(self.draft, self.verdicts())
        self.assertEqual(code, 2, out + err)
        self.assertIn('cannot check the draft', err)
        self.assertEqual(kinds(self.world.records(), self.close_id), ['draft'])

    def test_a_second_close_leaves_the_first_unchanged(self):
        self.world.confirm(self.draft, self.verdicts())
        first = self.world.entries.read_bytes()
        second_id = self.world.mint()
        self.assertNotEqual(second_id, self.close_id)
        code, out, err, skeleton = self.world.assemble(second_id)
        second = self.world.fill(skeleton)
        code, out, err = self.world.confirm(second, all_confirmed(second))
        self.assertEqual(code, 0, out + err)
        data = self.world.entries.read_bytes()
        self.assertTrue(data.startswith(first))
        self.assertEqual(self.world.state(self.close_id), 'confirmed')
        self.assertEqual(self.world.state(second_id), 'confirmed')


class DraftedTest(unittest.TestCase):

    def setUp(self):
        self.world = World('session')
        self.close_id, self.draft = self.world.filled_draft()

    def tearDown(self):
        self.world.close()

    def test_a_draft_never_confirmed_reads_as_drafted(self):
        self.assertEqual(self.world.state(self.close_id), 'drafted')
        self.assertEqual(kinds(self.world.records(), self.close_id), ['draft'])

    def test_a_later_session_never_completes_a_draft(self):
        before = self.world.entries.read_bytes()
        code, out, err = self.world.confirm(self.draft, all_confirmed(self.draft), session=OTHER_SESSION)
        self.assertEqual(code, 1, out + err)
        self.assertEqual(self.world.entries.read_bytes(), before)
        self.assertEqual(self.world.state(self.close_id), 'drafted')

    def test_no_draft_record_no_close(self):
        self.world.entries.unlink()
        code, out, err = self.world.confirm(self.draft, all_confirmed(self.draft))
        self.assertEqual(code, 1, out + err)
        self.assertFalse(self.world.entries.exists() and self.world.records())

    def test_sends_before_the_draft_is_shown_carry_the_close_id(self):
        import screen
        log = screen.SendLog(self.world.entries, self.close_id)
        log.screened('ledger_return', 'call-b6-2', 'cleared')
        log.approved('0123456789abcdef', [('ledger_return', 'call-b6-2', {})], {'url': 'http://127.0.0.1:9/label'})
        request = log.sending('ledger_return', 'call-b6-2')
        log.outcome(request, 'ledger_return', 'call-b6-2', True)
        records = self.world.records()
        self.assertEqual(records[0]['record'], 'draft')
        sends = [r for r in records if r['record'] == 'send']
        self.assertEqual([r['step'] for r in sends], ['screened', 'approved', 'sending', 'outcome'])
        self.assertTrue(all(r['close_id'] == self.close_id for r in sends))

    def test_mint_writes_one_draft_record(self):
        draft = [r for r in self.world.records() if r['record'] == 'draft']
        self.assertEqual(len(draft), 1)
        self.assertEqual(draft[0]['close_id'], self.close_id)
        self.assertEqual(draft[0]['session'], SESSION)
        self.assertTrue(self.close_id.startswith(SESSION + '@'))
        self.assertEqual(self.close_id, '%s@%s' % (SESSION, draft[0]['minted_at']))


class EmptyCloseTest(unittest.TestCase):

    def test_a_draft_with_zero_items(self):
        world = World('mechanical-only')
        try:
            close_id = world.mint()
            code, out, err, draft = world.assemble(close_id)
            self.assertEqual(draft['items'], [])
            code, out, err = world.confirm(draft, [])
            self.assertEqual(code, 0, out + err)
            records = world.records()
            self.assertEqual(kinds(records, close_id), ['draft', 'confirmation', 'header', 'closing'])
            self.assertEqual([r for r in records if r['record'] == 'closing'][0]['entries'], 0)
            self.assertEqual([r for r in records if r['record'] == 'confirmation'][0]['verdicts'], [])
        finally:
            world.close()


class KilledTest(unittest.TestCase):
    """A write killed part way: the close is incomplete, never read as confirmed, and a re-run completes it."""

    def setUp(self):
        self.world = World('session')
        self.close_id, self.draft = self.world.filled_draft()
        self.path = self.world.write_draft(self.draft, 'answered.json')

    def tearDown(self):
        self.world.close()

    def kill_after(self, appends):
        """Run confirm in this process with the writer stopping after `appends` whole appends."""
        real, count = entries._append, {'n': 0}

        def stopping(handle, data):
            if count['n'] >= appends:
                raise KeyboardInterrupt('killed')
            count['n'] += 1
            return real(handle, data)

        entries._append = stopping
        try:
            with self.assertRaises(KeyboardInterrupt):
                entries.confirm(entries.read_draft(self.path), all_confirmed(self.draft), SESSION,
                                self.world.entries, drafts.read_roster(self.world.roster))
        finally:
            entries._append = real

    def test_killed_after_the_confirmation_record(self):
        self.kill_after(1)
        self.assertEqual(kinds(self.world.records(), self.close_id), ['draft', 'confirmation'])
        self.assertEqual(self.world.state(self.close_id), 'incomplete')
        code, out, err = self.world.confirm(self.draft, all_confirmed(self.draft))
        self.assertEqual(code, 0, out + err)
        self.assertEqual(kinds(self.world.records(), self.close_id),
                         ['draft', 'confirmation', 'header', 'entry', 'entry', 'entry', 'entry', 'closing'])
        self.assertEqual(self.world.state(self.close_id), 'confirmed')

    def test_killed_half_way_through_the_records(self):
        """A torn last line: two records whole, the third cut off, which a reader reads as absent."""
        code, out, err = self.world.confirm(self.draft, all_confirmed(self.draft))
        data = self.world.entries.read_bytes()
        lines = data.split(b'\n')
        cut = b'\n'.join(lines[:4]) + b'\n' + lines[4][:20]
        self.world.entries.write_bytes(cut)
        self.assertEqual(self.world.state(self.close_id), 'incomplete')
        code, out, err = self.world.confirm(self.draft, all_confirmed(self.draft))
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.world.entries.read_bytes(), data, 'completed whole, each entry once')

    def test_a_completion_takes_the_verdicts_already_written(self):
        self.kill_after(1)
        code, out, err = self.world.confirm(self.draft, [{'number': i['number'], 'verdict': 'rejected'}
                                                         for i in self.draft['items']])
        self.assertEqual(code, 1, out + err)
        self.assertEqual(self.world.state(self.close_id), 'incomplete')


class AmendmentTest(unittest.TestCase):

    def setUp(self):
        self.world = World('session')
        self.close_id, self.draft = self.world.filled_draft()
        self.world.confirm(self.draft, all_confirmed(self.draft))

    def tearDown(self):
        self.world.close()

    def amend(self, entry_id, fields):
        return run('entries.py', 'amend', '--close-id', self.close_id, '--entry-id', entry_id, '--fields',
                   json.dumps(fields), '--roster', self.world.roster, '--entries', self.world.entries)

    def test_an_amendment_is_its_own_record_and_the_entry_stands(self):
        before = self.world.entries.read_bytes()
        code, out, err = self.amend('%s/2' % self.close_id, {'destination': 'a later store'})
        self.assertEqual(code, 0, out + err)
        data = self.world.entries.read_bytes()
        self.assertTrue(data.startswith(before))
        added = [json.loads(line) for line in data[len(before):].decode('utf-8').splitlines()]
        self.assertEqual(len(added), 1)
        self.assertEqual(added[0]['record'], 'amendment')
        self.assertEqual(added[0]['amends'], '%s/2' % self.close_id)
        self.assertEqual(added[0]['fields'], {'destination': 'a later store'})

    def test_amendments_refused_before_they_are_written(self):
        before = self.world.entries.read_bytes()
        for entry_id, fields, named in (
                ('%s/2' % self.close_id, {}, 'fields'),
                ('%s/2' % self.close_id, {'description': word_text(31)}, 'description'),
                ('%s/2' % self.close_id, {'counterweight': ''}, 'counterweight'),
                ('%s/4' % self.close_id, {'evidence': [{'kind': 'artefact', 'ref': 'x'}]}, 'inspection surface'),
                ('%s/9' % self.close_id, {'destination': 'x'}, '/9'),
                ('%s@2026-10-19T09:09:09Z/1' % SESSION, {'destination': 'x'}, 'amends')):
            code, out, err = self.amend(entry_id, fields)
            self.assertEqual(code, 1, 'not refused: %s %s\n%s%s' % (entry_id, fields, out, err))
            self.assertIn(named, out + err)
            self.assertEqual(self.world.entries.read_bytes(), before)

    def test_a_half_written_amendment_is_absent_and_the_close_unchanged(self):
        before = self.world.entries.read_bytes()
        with open(str(self.world.entries), 'ab') as handle:
            handle.write(b'{"record": "amendment", "close_id": "' + self.close_id.encode('utf-8') + b'", "am')
        self.assertEqual(self.world.state(self.close_id), 'confirmed')
        self.assertEqual([r for r in entries.read_records(self.world.entries) if r['record'] == 'amendment'], [])
        code, out, err = self.amend('%s/1' % self.close_id, {'destination': 'a later store'})
        self.assertEqual(code, 0, out + err)
        data = self.world.entries.read_bytes()
        self.assertTrue(data.startswith(before), 'the close before the torn line is unchanged')
        records = entries.read_records(self.world.entries)
        self.assertEqual(len([r for r in records if r['record'] == 'amendment']), 1)

    def test_an_unconfirmed_close_takes_no_amendment(self):
        second = self.world.mint()
        before = self.world.entries.read_bytes()
        code, out, err = run('entries.py', 'amend', '--close-id', second, '--entry-id', '%s/1' % second,
                             '--fields', json.dumps({'destination': 'x'}), '--roster', self.world.roster,
                             '--entries', self.world.entries)
        self.assertEqual(code, 1, out + err)
        self.assertEqual(self.world.entries.read_bytes(), before)


class RebuildCheckTest(unittest.TestCase):
    """TC-13: entries equal the draft items as answered (R-19)."""

    def setUp(self):
        self.world = World('session')
        self.close_id, self.draft = self.world.filled_draft()

    def tearDown(self):
        self.world.close()

    def test_entries_matching_no_draft_fail(self):
        self.world.confirm(self.draft, all_confirmed(self.draft))
        other = json.loads(json.dumps(self.draft))
        item(other, 3)['description'] = 'Another account of item three.'
        code, out, err = run('entries.py', 'rebuild', '--close-id', self.close_id, '--draft',
                             self.world.write_draft(other, 'other.json'), '--entries', self.world.entries)
        self.assertEqual(code, 1, out + err)
        self.assertIn('item 3', out)

    def test_a_close_with_no_entries_for_the_draft_fails(self):
        code, out, err = run('entries.py', 'rebuild', '--close-id', self.close_id, '--draft',
                             self.world.write_draft(self.draft, 'unwritten.json'), '--entries', self.world.entries)
        self.assertEqual(code, 1, out + err)

    def test_confirm_says_whether_the_entries_match_the_draft(self):
        code, out, err = self.world.confirm(self.draft, all_confirmed(self.draft))
        self.assertEqual((code, json.loads(out.splitlines()[-1]).get('matches_draft')), (0, True), out + err)
        other = json.loads(json.dumps(self.draft))
        item(other, 3)['description'] = 'Another account of item three.'
        code, out, err = self.world.confirm(other, all_confirmed(other))
        self.assertEqual((code, json.loads(out.splitlines()[-1]).get('matches_draft')), (1, False), out + err)
        self.assertNotIn('rebuilt', out)

    def test_a_writer_that_changes_an_item_fails_the_check(self):
        real = entries.entry_record

        def changing(draft, answered, verdict):
            record = real(draft, answered, verdict)
            if record['number'] == 2:
                record['description'] = 'Changed between the proposal and the close.'
            return record

        entries.entry_record = changing
        try:
            result = entries.confirm(json.loads(json.dumps(self.draft)), all_confirmed(self.draft), SESSION,
                                     self.world.entries, drafts.read_roster(self.world.roster))
        finally:
            entries.entry_record = real
        self.assertFalse(result['matches_draft'])
        self.assertTrue(any('item 2' in p and 'description' in p for p in result['problems']), result)


def git(*args, cwd):
    return subprocess.run(['git'] + list(args), cwd=str(cwd), capture_output=True, text=True)


class FolderTest(unittest.TestCase):
    """R-18a: the public default entries folder is excluded from git; nothing is written outside the folder set."""

    def setUp(self):
        self.world = World('session')
        self.close_id, self.draft = self.world.filled_draft()
        self.repo = self.world.tmp / 'repo'
        self.repo.mkdir()
        self.assertEqual(git('init', '-q', cwd=self.repo).returncode, 0)

    def tearDown(self):
        self.world.close()

    def default_file(self):
        return self.repo / '.agent-ethics' / ('%s.jsonl' % SESSION)

    def confirm_in_default(self):
        code, out, err = run('entries.py', 'mint', '--session', SESSION, cwd=self.repo)
        self.assertEqual(code, 0, out + err)
        close_id = json.loads(out.strip().splitlines()[-1])['close_id']
        draft = json.loads(json.dumps(self.draft))
        draft['close_id'] = close_id
        draft['date'] = close_id.rsplit('@', 1)[1][:10]
        code, out, err = self.world.confirm(draft, all_confirmed(draft), entries=False, cwd=self.repo)
        self.assertEqual(code, 0, out + err)

    def assert_ignored(self):
        path = self.default_file()
        self.assertTrue(path.is_file())
        self.assertEqual(git('check-ignore', '-q', str(path), cwd=self.repo).returncode, 0,
                         'git check-ignore does not report the entries file ignored')
        status = git('status', '--porcelain', '--untracked-files=all', cwd=self.repo).stdout
        self.assertNotIn('.agent-ethics', status)

    def test_the_default_folder_is_ignored_in_a_fresh_repository(self):
        self.confirm_in_default()
        self.assertEqual((self.repo / '.agent-ethics' / '.gitignore').read_text(encoding='utf-8'), '*\n')
        self.assert_ignored()

    def test_ignored_where_the_failure_ledger_made_the_folder_first(self):
        (self.repo / '.agent-ethics' / 'failures').mkdir(parents=True)
        (self.repo / '.agent-ethics' / 'failures' / ('%s.jsonl' % SESSION)).write_text('', encoding='utf-8')
        self.confirm_in_default()
        self.assert_ignored()
        self.assertEqual(git('check-ignore', '-q', str(self.repo / '.agent-ethics' / 'failures' /
                                                     ('%s.jsonl' % SESSION)), cwd=self.repo).returncode, 0)

    def test_the_check_fails_with_the_exclusion_removed(self):
        self.confirm_in_default()
        (self.repo / '.agent-ethics' / '.gitignore').unlink()
        self.assertNotEqual(git('check-ignore', '-q', str(self.default_file()), cwd=self.repo).returncode, 0)
        self.assertIn('.agent-ethics', git('status', '--porcelain', '--untracked-files=all', cwd=self.repo).stdout)

    def test_no_entry_is_written_outside_the_configured_folder(self):
        config = self.repo / 'config.json'
        config.write_text(json.dumps({'entries_folder': 'kept/'}), encoding='utf-8')
        code, out, err = run('entries.py', 'mint', '--session', SESSION, '--config', config, cwd=self.repo)
        self.assertEqual(code, 0, out + err)
        close_id = json.loads(out.strip().splitlines()[-1])['close_id']
        draft = json.loads(json.dumps(self.draft))
        draft['close_id'] = close_id
        draft['date'] = close_id.rsplit('@', 1)[1][:10]
        code, out, err = self.world.confirm(draft, all_confirmed(draft), config=config, cwd=self.repo)
        self.assertEqual(code, 0, out + err)
        kept = self.repo / 'kept' / ('%s.jsonl' % SESSION)
        self.assertIn('entry', kinds(self.world.records(kept), close_id))
        self.assertFalse((self.repo / '.agent-ethics').exists())
        holding = []
        for folder, _dirs, files in os.walk(str(self.world.tmp)):
            for name in files:
                path = Path(folder) / name
                if path.suffix != '.jsonl' or path == kept:
                    continue
                if b'"entry_id"' in path.read_bytes() and close_id.encode('utf-8') in path.read_bytes():
                    holding.append(str(path))
        self.assertEqual(holding, [], 'entries of this close outside the configured folder')


if __name__ == '__main__':
    unittest.main()
