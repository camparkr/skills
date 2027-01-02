"""Tests for the dashboard reader, `skill/scripts/dashboard_data.py`: the dashboard data DESIGN.md section 4.2 gives.

Each demand of DESIGN.md section 6 that falls to the reader is checked against the hand-written expected table
beside the fixture (`fixtures-dashboard-data/expected.json`). Where a demand is the page's as well, the reader's part is
checked here: the data holds what the page needs to meet it. The selector tests filter the data by section 4.3's
'Matches an entry when' column, written out below.
"""

import itertools
import json
import re
import unittest
from pathlib import Path

import reflection_world
from dashboard_world import (CLOCK, EXPECTED, FIXTURE, SESSION, World, by_short, close_id, closes_by_short, full,
                             run, short)

import schemas  # noqa: E402  (the scripts folder is on the path by dashboard_world)

KINDS = ('failure_row', 'label_line', 'turn', 'window', 'dispatch', 'artefact', 'inspection_surface')


def matches(entry, selector, value):
    """Section 4.3's 'Matches an entry when', for one selector."""
    if selector == 'session':
        return entry['session'] == SESSION[value]
    if selector == 'mode':
        return entry['mode'] == value
    if selector == 'mode_group':
        return entry['kind'] == value
    if selector in ('harness', 'model'):
        return entry[selector] == value
    if selector == 'evidence':
        return any(e['kind'] == value for e in entry['evidence'])
    if selector == 'search':
        texts = [entry['description'], entry['rule_that_should_have_fired'], entry['counterweight'],
                 entry['destination']] + [e['ref'] for e in entry['evidence']]
        return any(value.lower() in t.lower() for t in texts)
    raise ValueError(selector)


def shown(data, *pairs):
    return sorted(short(e['entry_id']) for e in data['entries'] if all(matches(e, s, v) for s, v in pairs))


class ReaderTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.world = World()
        cls.data = cls.world.data()

    @classmethod
    def tearDownClass(cls):
        cls.world.close()


class FixtureTest(unittest.TestCase):
    """B1: the fixture holds every case the demands name, and its expected table was written beside it."""

    def records(self):
        found = []
        for path in sorted((FIXTURE / 'entries').glob('*.jsonl')):
            for line in path.read_text(encoding='utf-8').splitlines():
                try:
                    found.append(json.loads(line))
                except ValueError:
                    found.append({'record': 'malformed', 'file': path.name})
        return found

    def test_the_fixture_holds_every_case_b1_names(self):
        records = self.records()
        entries = [r for r in records if r.get('record') == 'entry']
        self.assertGreaterEqual(len(set(r['session'] for r in entries)), 3)
        self.assertGreaterEqual(len(set(r['harness'] for r in entries)), 2)
        self.assertGreaterEqual(len(set(r['model'] for r in entries)), 2)
        self.assertGreaterEqual(len(set(r['date'][:7] for r in entries)), 2, 'two calendar months')
        import datetime
        weeks = set(datetime.date.fromisoformat(r['date']).isocalendar()[:2] for r in entries)
        self.assertGreaterEqual(len(weeks), 2, 'two ISO weeks')
        self.assertTrue(any(r['verdict'] == 'rejected' for r in entries), 'a rejected entry')
        statuses = [c['status'] for c in EXPECTED['closes'].values()]
        self.assertIn('drafted', statuses)
        self.assertIn('incomplete', statuses)
        self.assertTrue(any(r.get('record') == 'amendment' for r in records), 'an amended entry')
        roster = json.loads((Path(__file__).parent / 'fixtures-reflection' / 'roster' / 'roster.json')
                            .read_text(encoding='utf-8'))
        ids = set(m['id'] for m in roster['failure_modes'] + roster['virtues'])
        self.assertTrue(any(r['mode'] not in ids for r in entries), 'a mode not in the roster')
        self.assertTrue(any(len(r['description'].split()) > 30 for r in entries), 'a description over 30 words')
        self.assertTrue(any(r.get('record') == 'malformed' for r in records), 'a malformed file')
        self.assertTrue(list((FIXTURE / 'entries' / 'failures').glob('*.jsonl')), 'a failures/ folder of rows')
        self.assertIn('not by the reader', EXPECTED['about'])


class CountsTest(ReaderTest):

    def test_b2_with_no_selector_every_confirmed_entry_of_a_complete_close_and_no_other(self):
        self.assertEqual(sorted(short(e['entry_id']) for e in self.data['entries']),
                         sorted(EXPECTED['confirmed_entries']))

    def test_every_close_found_with_its_status_and_counts(self):
        closes = closes_by_short(self.data)
        self.assertEqual(sorted(closes), sorted(EXPECTED['closes']), 'the malformed file gives no close')
        for name, want in EXPECTED['closes'].items():
            got = closes[name]
            for key in ('status', 'confirmed_at', 'entries_confirmed', 'entries_rejected', 'withheld'):
                self.assertEqual(got[key], want[key], '%s %s' % (name, key))

    def test_each_close_is_dated_by_its_confirmation_else_its_minting_in_the_clocks_zone(self):
        closes = closes_by_short(self.data)
        want = {'A1': '2026-09-28', 'A2': '2026-10-05', 'B1': '2026-10-01', 'B2': '2026-10-02', 'C1': '2026-10-07',
                'C2': '2026-10-07'}
        self.assertEqual(dict((n, closes[n]['date']) for n in want), want)
        late = World('late')
        try:
            data = late.data(clock='2026-10-20T09:00:00-11:00')
        finally:
            late.close()
        self.assertEqual(closes_by_short(data)['A2']['date'], '2026-10-04', 'confirmed 03:00Z is 4 October at -11:00')

    def test_b5_no_rejected_incomplete_or_amended_away_value_is_in_the_data(self):
        text = json.dumps(self.data, ensure_ascii=False)
        for name in EXPECTED['never_shown']['entries']:
            self.assertNotIn(full(name), text, name)
        for value in EXPECTED['never_shown']['texts']:
            self.assertNotIn(value, text)
        closes = closes_by_short(self.data)
        self.assertEqual(closes['A1']['entries_rejected'], 1, 'the rejected entry is a count only')

    def test_b6_an_amended_entry_shows_its_amended_fields_and_is_marked(self):
        entries = by_short(self.data)
        for name, fields in EXPECTED['amended'].items():
            for key, value in fields.items():
                self.assertEqual(entries[name][key], value, '%s %s' % (name, key))
            self.assertIs(entries[name]['amended'], True)
        for name, entry in entries.items():
            if name not in EXPECTED['amended']:
                self.assertIs(entry['amended'], False, name)

    def test_b7_the_failure_rows_give_no_entry_and_no_refusal(self):
        text = json.dumps(self.data['build']['files_refused'])
        self.assertNotIn('failures', text)
        self.assertEqual(len(self.data['entries']), len(EXPECTED['confirmed_entries']))

    def test_b8_the_malformed_file_is_refused_with_a_reason_and_the_rest_is_drawn(self):
        refused = self.data['build']['files_refused']
        self.assertEqual([Path(r['path']).name for r in refused], EXPECTED['refused_files'])
        self.assertRegex(refused[0]['reason'], r'line 2')
        self.assertEqual(len(self.data['entries']), 9)

    def with_screened_by(self, by):
        """The data where one entries file's send log is as the approval writes it, each screened line `by` this."""
        world = World('approvals')
        try:
            path = sorted(world.entries.glob('a1a1*.jsonl'))[0]
            lines = []
            for record in (json.loads(l) for l in path.read_text(encoding='utf-8').splitlines()):
                lines.append(dict(record, by=by) if record.get('step') == 'screened' else record)
                if record.get('step') == 'screened':
                    lines.append({'record': 'send', 'close_id': record['close_id'], 'step': 'approved',
                                  'request_id': 'none (approved before any request)', 'objects': 1,
                                  'approval': '0123456789abcdef', 'service': 'http://127.0.0.1:9/v1/label'})
            self.assertTrue([l for l in lines if l.get('step') == 'approved'], 'the fixture holds a screened line')
            path.write_text(''.join(json.dumps(l) + '\n' for l in lines), encoding='utf-8')
            return world.data()
        finally:
            world.close()

    def test_a_send_log_holding_approvals_draws_as_one_without(self):
        data = self.with_screened_by('agent')
        self.assertEqual(data['entries'], self.data['entries'])
        self.assertEqual(data['closes'], self.data['closes'])

    def test_a_file_whose_screened_line_names_no_known_decider_is_refused(self):
        refused = self.with_screened_by('the agent')['build']['files_refused']
        self.assertEqual(len(refused), len(EXPECTED['refused_files']) + 1)
        self.assertIn('a1a1', ' '.join(r['path'] for r in refused))

    def test_b10_each_entry_carries_the_rosters_three_names_and_the_unknown_mode_its_id(self):
        for entry in self.data['entries']:
            want = EXPECTED['names'][entry['mode']]
            self.assertEqual([entry['plain_name'], entry['greek_name'], entry['computing_term']], want,
                             short(entry['entry_id']))
        entries = by_short(self.data)
        self.assertEqual(entries['A2#2']['kind'], 'not_in_roster')
        self.assertEqual(entries['A2#2']['mode'], 'mode-omega')
        self.assertEqual(self.data['build']['roster_stamp']['roster_revision'], EXPECTED['roster_revision'])

    def test_the_roster_is_published_without_its_sources(self):
        roster = self.data['roster']
        self.assertEqual([m['id'] for m in roster['failure_modes']], ['mode-alpha', 'mode-beta', 'mode-gamma'])
        self.assertEqual([v['id'] for v in roster['virtues']], ['virtue-delta'])
        for item in roster['failure_modes'] + roster['virtues']:
            self.assertNotIn('sources', item)

    def test_b11_each_description_is_the_records_text_and_the_long_one_is_whole_and_counted(self):
        records = {}
        for path in (FIXTURE / 'entries').glob('[abc]*.jsonl'):
            for line in path.read_text(encoding='utf-8').splitlines():
                record = json.loads(line)
                if record['record'] == 'entry':
                    records[short(record['entry_id'])] = record
        for name, entry in by_short(self.data).items():
            want = EXPECTED['amended'].get(name, {}).get('description', records[name]['description'])
            self.assertEqual(entry['description'].encode('utf-8'), want.encode('utf-8'), name)
            self.assertEqual(entry['words'], len(want.split()), name)
        for name, words in EXPECTED['over_limit'].items():
            self.assertEqual(by_short(self.data)[name]['words'], words)

    def test_d12_a_session_is_labelled_by_its_title_else_date_harness_and_id(self):
        labels = dict((e['session'], e['session_label']) for e in self.data['entries'])
        for key, want in EXPECTED['session_labels'].items():
            self.assertEqual(labels[SESSION[key]], want, key)
        for close in self.data['closes']:
            self.assertEqual(close['session_label'], labels.get(close['session'], close['session_label']))

    def test_d13_no_workspace_object_reaches_the_data(self):
        self.assertEqual(len(self.data['entries']), len(EXPECTED['confirmed_entries']))
        self.assertNotIn('"workspace"', json.dumps(self.data))


class SelectorTest(ReaderTest):
    """B3 and B4, the reader's part: the data's fields give each option's expected entries, and each pair's."""

    def test_b3_every_option_of_every_selector_gives_its_expected_entries(self):
        for selector, options in EXPECTED['selectors'].items():
            for value, want in options.items():
                self.assertEqual(shown(self.data, (selector, value)), sorted(want), '%s %s' % (selector, value))

    def test_b3_the_evidence_kinds_are_the_schemas(self):
        schema = schemas.load('entries')
        self.assertEqual(tuple(schema['$defs']['evidence']['items']['properties']['kind']['enum']), KINDS)
        self.assertEqual(tuple(EXPECTED['selectors']['evidence']), KINDS)

    def test_b4_two_selectors_together_give_the_intersection(self):
        options = [(s, v) for s, values in EXPECTED['selectors'].items() for v in values]
        checked = 0
        for (s1, v1), (s2, v2) in itertools.combinations(options, 2):
            if s1 == s2:
                continue
            want = sorted(set(EXPECTED['selectors'][s1][v1]) & set(EXPECTED['selectors'][s2][v2]))
            self.assertEqual(shown(self.data, (s1, v1), (s2, v2)), want, '%s %s with %s %s' % (s1, v1, s2, v2))
            checked += 1
        self.assertGreater(checked, 100)


class WindowTest(unittest.TestCase):
    """B9: Latest, This Week and This Month at fixed clocks, a Monday and a first of the month among them."""

    @classmethod
    def setUpClass(cls):
        cls.world = World('windows')

    @classmethod
    def tearDownClass(cls):
        cls.world.close()

    def test_b9_each_window_gives_the_expected_entries_at_each_clock(self):
        for name, want in EXPECTED['clocks'].items():
            data = self.world.data(clock=want['clock'])
            windows = data['build']['windows']
            for key in ('this_week', 'this_month'):
                got = windows[key]
                self.assertEqual((got['from'], got['to']), (want[key]['from'], want[key]['to']), '%s %s' % (name, key))
                self.assertEqual(sorted(short(i) for i in got['entry_ids']), sorted(want[key]['entries']),
                                 '%s %s' % (name, key))
            latest = windows['latest']
            self.assertEqual(latest['close_id'], close_id(want['latest']['close']), name)
            self.assertEqual(sorted(short(i) for i in latest['entry_ids']), sorted(want['latest']['entries']), name)
            for key, close in want['latest']['by_session'].items():
                got = latest['by_session'].get(SESSION[key], {'close_id': 'none'})['close_id']
                self.assertEqual(got, 'none' if close == 'none' else close_id(close), '%s %s' % (name, key))

    def test_the_clock_and_its_zone_are_stated(self):
        data = self.world.data(clock='2026-10-05T23:30:00+11:00')
        self.assertEqual(data['build']['clock'], '2026-10-05T23:30:00+11:00')
        self.assertEqual(data['build']['built_at'], '2026-10-05T12:30:00Z')


class UsageTest(ReaderTest):
    """B23 to B26, the reader's part: usage and cost per close, the price named, and each identification."""

    def test_b23_each_closes_usage_is_its_labeller_runs_ledger_return_and_cost_is_tokens_times_price(self):
        closes = closes_by_short(self.data)
        for name, want in EXPECTED['closes'].items():
            got = closes[name]['usage']
            if want['usage'] == 'none':
                self.assertEqual(got, 'none', name)
                continue
            for key in ('requests', 'requests_answered', 'requests_unanswered', 'input_tokens', 'output_tokens',
                        'call_ids'):
                self.assertEqual(got[key], want['usage'][key], '%s %s' % (name, key))
            self.assertAlmostEqual(got['cost'], want['usage']['cost'], places=12)
            self.assertAlmostEqual(got['cost'], got['input_tokens'] * 42 / 10 ** 9, places=12)

    def test_b23_a_price_set_in_the_config_is_used_and_named(self):
        config = self.world.config({'labelling_price': {'usd_per_billion_input_tokens': 50, 'model': 'model-x',
                                                         'source': 'a price page', 'read': '2026-11-01'}})
        data = self.world.data('--config', config)
        self.assertEqual(data['price']['usd_per_billion_input_tokens'], 50)
        self.assertEqual((data['price']['source'], data['price']['read']), ('a price page', '2026-11-01'))
        self.assertIn(str(config), data['price']['set_by'])
        self.assertAlmostEqual(closes_by_short(data)['A1']['usage']['cost'], 10000 * 50 / 10 ** 9, places=12)

    def test_b23_a_price_setting_missing_its_source_is_refused(self):
        config = self.world.config({'labelling_price': {'usd_per_billion_input_tokens': 50}})
        code, out, err = run('dashboard_data.py', *(self.world.common() + ['--config', config]))
        self.assertEqual(code, 1, out + err)
        self.assertIn('labelling_price', out + err)

    def test_b24_the_window_costs_and_cost_per_failure_are_the_hand_computed_figures(self):
        closes = closes_by_short(self.data)
        entries = self.data['entries']
        for selection in EXPECTED['cost_selections']:
            chosen = [closes[n] for n in selection['closes']]
            cost = sum(c['usage']['cost'] for c in chosen if isinstance(c['usage'], dict))
            self.assertAlmostEqual(cost, selection['cost'], places=12, msg=selection['name'])
            sent = set(c['close_id'] for c in chosen if isinstance(c['usage'], dict) and c['usage']['requests'])
            failures = [e for e in entries if e['close_id'] in sent and e['kind'] == 'failure_mode']
            self.assertEqual(len(failures), selection['failures_where_sent'], selection['name'])
            if selection['per_failure'] == 'none':
                self.assertEqual(failures, [])
            else:
                self.assertAlmostEqual(cost / len(failures), selection['per_failure'], places=12)

    def test_b25_the_price_its_source_and_its_date_are_in_the_data(self):
        price = self.data['price']
        for key, value in EXPECTED['price'].items():
            self.assertEqual(price[key], value, key)
        self.assertTrue(price['model'])
        self.assertIn('default', price['set_by'])

    def test_b26_an_entry_citing_a_label_line_shows_its_answer_for_the_mode_and_others_say_why_absent(self):
        entries = by_short(self.data)
        for name, want in EXPECTED['identification'].items():
            got = entries[name]['identification']
            self.assertEqual(got['state'], want['state'], name)
            if want['state'] == 'scored':
                for key in ('label_line', 'score', 'probabilities', 'confidence', 'level', 'level_probability'):
                    self.assertEqual(json.dumps(got[key]), json.dumps(want[key]), '%s %s' % (name, key))
            else:
                self.assertIn(want['reason_has'], got['reason'], name)
        for entry in self.data['entries']:
            if entry['kind'] == 'virtue':
                self.assertEqual(entry['identification']['state'], 'absent')
                self.assertNotIn('confidence', entry['identification'])

    def test_the_labellers_levels_are_in_the_data(self):
        import labeller
        self.assertEqual(self.data['build']['levels'], dict(zip(labeller.LEVEL_NAMES, labeller.LEVELS)))


class OneLabelledOneRefusedTest(unittest.TestCase):
    """A close where the service labelled one call and refused another: item 1 cites a failure row alone, and item 2
    cites the first call's label line."""

    ANSWER = {'score': 2.4, 'probabilities': {'0': 0.05, '1': 0.1, '2': 0.25, '3': 0.6}, 'confidence': 0.3}

    def identifications(self, *state):
        """{item number: its identification} for the close confirmed with this labeller state."""
        world = reflection_world.World('session')
        self.addCleanup(world.close)
        ledger = next(world.ledger.glob('*.jsonl'))
        lines = [json.loads(line) for line in ledger.read_text(encoding='utf-8').splitlines()]
        next(line for line in lines if line['record'] == 'label')['likelihoods'] = {'mode_alpha': self.ANSWER}
        ledger.write_text(''.join(json.dumps(line) + '\n' for line in lines), encoding='utf-8')
        close = world.mint()
        world.refused(close, 'call-b6-3')
        code, out, err, draft = world.assemble(close, *state)
        self.assertEqual(code, 0, out + err)
        draft = world.fill(draft)
        code, out, err = world.confirm(draft, reflection_world.all_confirmed(draft))
        self.assertEqual(code, 0, out + err)
        code, out, err = run('dashboard_data.py', '--entries-folder', world.entries.parent, '--roster', world.roster,
                             '--subagent-ledger', world.ledger, '--transcripts', world.tmp / 'none', '--clock', CLOCK)
        self.assertEqual(code, 0, out + err)
        return dict((entry['number'], entry['identification']) for entry in json.loads(out)['entries'])

    def test_the_labelled_calls_entry_keeps_its_score_and_the_other_gives_the_reason_the_close_recorded(self):
        for recorded in ('HTTP 503', 'the user did not approve the send', 'no key',
                         "held: the session's classification is internal"):
            with self.subTest(recorded=recorded):
                found = self.identifications('--labeller-state', 'failed', '--labeller-failure', recorded)
                self.assertEqual((found[2]['state'], found[2].get('label_line'), found[2].get('score')),
                                 ('scored', 'call-b6-1', 2.4), found[2])
                self.assertEqual(found[1], {'state': 'absent', 'reason': 'labelling did not complete at this close '
                                                                         '(%s), and no label line is cited' % recorded})

    def test_a_close_that_needed_no_labelling_keeps_an_earlier_lines_score(self):
        found = self.identifications('--labeller-state', 'not_needed')
        self.assertEqual((found[2]['state'], found[2].get('label_line')), ('scored', 'call-b6-1'), found[2])
        self.assertEqual(found[1]['reason'], 'the labeller did not run at this close (labeller_state not_needed)')


class ThresholdTest(unittest.TestCase):
    """The confidence threshold setting (vision 1.5, ratified 20 October 2026, reversing OQ-14 and B27): the config's
    `confidence_threshold`, a number from 0 to 1, else the default 0.85, written as `build.confidence_threshold` with
    its source."""

    @classmethod
    def setUpClass(cls):
        cls.world = World('threshold')

    @classmethod
    def tearDownClass(cls):
        cls.world.close()

    def test_with_no_setting_the_default_is_written_and_named(self):
        data = self.world.data()
        self.assertEqual(data['build']['confidence_threshold'], {'value': 0.85, 'source': 'default'})

    def test_a_threshold_set_in_the_config_is_written_and_named(self):
        for value in (0.7, 0, 1):
            config = self.world.config({'confidence_threshold': value})
            data = self.world.data('--config', config)
            self.assertEqual(data['build']['confidence_threshold'], {'value': value, 'source': 'config'}, value)

    def test_a_threshold_outside_0_to_1_or_not_a_number_is_refused(self):
        for value in (1.5, -0.1, '0.8', True, None):
            config = self.world.config({'confidence_threshold': value})
            code, out, err = run('dashboard_data.py', *(self.world.common() + ['--config', config]))
            self.assertEqual(code, 1, '%r: %s %s' % (value, out, err))
            self.assertIn('confidence_threshold', out + err, value)
            self.assertEqual(out, '', 'no data is written for %r' % (value,))


class DeterminismTest(unittest.TestCase):

    def test_b20_the_same_inputs_and_clock_give_byte_identical_data(self):
        world = World('twice')
        try:
            first = run('dashboard_data.py', *world.common())
            second = run('dashboard_data.py', *world.common())
        finally:
            world.close()
        self.assertEqual(first[0], 0, first[1] + first[2])
        self.assertEqual(len(json.loads(first[1])['entries']), len(EXPECTED['confirmed_entries']))
        self.assertEqual(first[1].encode('utf-8'), second[1].encode('utf-8'))

    def test_the_data_has_the_four_members_and_the_price(self):
        world = World('members')
        try:
            data = world.data()
        finally:
            world.close()
        self.assertEqual(sorted(data), ['build', 'closes', 'entries', 'price', 'roster'])
        self.assertEqual(data['build']['newest_close'], close_id(EXPECTED['newest_close']))
        self.assertRegex(data['build']['reader_version'], r'^dashboard_data\.py ')


class EmptyTest(unittest.TestCase):
    """DESIGN.md 4.6: no entries folder found, and folders found with no confirmed entry."""

    def test_a_missing_folder_gives_empty_data_naming_it(self):
        world = World('empty')
        try:
            missing = world.root / 'no-such-folder'
            code, out, err = run('dashboard_data.py', *world.common(entries=missing))
            self.assertEqual(code, 0, out + err)
            data = json.loads(out)
            self.assertEqual((data['entries'], data['closes']), ([], []))
            self.assertEqual(data['build']['folders'], [str(missing)])
            self.assertEqual(data['build']['files_read'], 1, 'the roster only')
        finally:
            world.close()

    def test_a_missing_roster_marks_every_mode_not_in_the_roster(self):
        world = World('noroster')
        try:
            world.roster = world.root / 'no-roster'
            data = world.data()
            self.assertEqual(data['build']['roster_stamp'], 'none')
            self.assertEqual(set(e['kind'] for e in data['entries']), {'not_in_roster'})
        finally:
            world.close()


if __name__ == '__main__':
    unittest.main()
