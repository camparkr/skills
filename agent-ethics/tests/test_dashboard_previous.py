"""The dashboard reader's previous windows (DESIGN.md 0.13): each window's period before it, for the cards' badges.

`build.windows.this_week.previous` is the ISO week before This Week and `this_month.previous` the calendar month before
This Month, each `{from, to, entry_ids, close_ids}` by the rules the current windows use. `latest.previous`, and each
`latest.by_session[s].previous`, is the complete close confirmed last before Latest's close, `{close_id, entry_ids}`.
A period holding nothing is written with empty lists. The fixture is `fixtures-dashboard-data/` (closes A1, A2, B1,
B2 incomplete, C1 drafted, C2); the expected values below were written by hand from its records' dates.
"""

import datetime
import json
import unittest

from dashboard_world import World, close_id, run, short, SESSION

import dashboard_data  # noqa: E402  (the scripts folder is on the path by dashboard_world)

NONE = {'close_id': 'none', 'entry_ids': []}


def span(window):
    return (window['from'], window['to'], sorted(short(i) for i in window['entry_ids']),
            sorted(window['close_ids']))


def ids(*names):
    return sorted(close_id(n) for n in names)


class PreviousWindowTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.world = World('previous')
        cls.at = {}

    @classmethod
    def tearDownClass(cls):
        cls.world.close()

    def windows(self, clock):
        if clock not in self.at:
            self.at[clock] = self.world.data(clock=clock)['build']['windows']
        return self.at[clock]

    def test_the_week_before_is_the_iso_week_before_monday_to_sunday(self):
        w = self.windows('2026-10-05T23:30:00+11:00')
        self.assertEqual(span(w['this_week']['previous']),
                         ('2026-09-28', '2026-10-04', ['A1#1', 'A1#2', 'B1#1', 'B1#2', 'B1#3'], ids('A1', 'B1', 'B2')))

    def test_this_weeks_monday_is_in_this_week_and_the_monday_before_in_the_week_before(self):
        w = self.windows('2026-10-12T09:00:00+11:00')
        self.assertEqual(span(w['this_week']['previous']),
                         ('2026-10-05', '2026-10-11', ['A2#1', 'A2#2', 'C2#1', 'C2#2'], ids('A2', 'C1', 'C2')))
        self.assertNotIn('A2#1', [short(i) for i in w['this_week']['entry_ids']])
        monday = self.windows('2026-10-05T23:30:00+11:00')
        self.assertIn('A2#1', [short(i) for i in monday['this_week']['entry_ids']])
        self.assertNotIn('A2#1', [short(i) for i in monday['this_week']['previous']['entry_ids']])

    def test_the_month_before_is_the_calendar_month_before(self):
        w = self.windows('2026-10-20T09:00:00+11:00')
        self.assertEqual(span(w['this_month']['previous']), ('2026-09-01', '2026-09-30', ['A1#1', 'A1#2'], ids('A1')))

    def test_a_close_falls_in_the_previous_month_by_the_clocks_zone(self):
        w = self.windows('2026-10-20T09:00:00-11:00')
        self.assertEqual(span(w['this_month']['previous']),
                         ('2026-09-01', '2026-09-30', ['A1#1', 'A1#2'], ids('A1', 'B1')))

    def test_a_period_holding_nothing_is_written_with_empty_lists(self):
        w = self.windows('2026-10-20T09:00:00+11:00')
        self.assertEqual(w['this_week']['previous'], {'from': '2026-10-12', 'to': '2026-10-18', 'entry_ids': [],
                                                      'close_ids': []})
        early = self.windows('2026-09-30T23:30:00+10:00')
        self.assertEqual(early['this_month']['previous'], {'from': '2026-08-01', 'to': '2026-08-31', 'entry_ids': [],
                                                           'close_ids': []})
        self.assertEqual(early['latest']['previous'], NONE)

    def test_across_a_year_a_leap_february_and_a_31_day_month(self):
        for clock, week, month in (
                ('2027-01-04T10:00:00+11:00', ('2026-12-28', '2027-01-03'), ('2026-12-01', '2026-12-31')),
                ('2028-03-15T10:00:00+11:00', ('2028-03-06', '2028-03-12'), ('2028-02-01', '2028-02-29')),
                ('2026-08-10T10:00:00+10:00', ('2026-08-03', '2026-08-09'), ('2026-07-01', '2026-07-31'))):
            w = self.windows(clock)
            self.assertEqual((w['this_week']['previous']['from'], w['this_week']['previous']['to']), week, clock)
            self.assertEqual((w['this_month']['previous']['from'], w['this_month']['previous']['to']), month, clock)

    def test_latest_previous_is_the_complete_close_confirmed_last_before_latest(self):
        for clock, latest, previous, entries in (
                ('2026-10-20T09:00:00+11:00', 'C2', 'A2', ['A2#1', 'A2#2']),
                ('2026-10-05T23:30:00+11:00', 'A2', 'B1', ['B1#1', 'B1#2', 'B1#3']),
                ('2026-10-01T12:00:00+10:00', 'B1', 'A1', ['A1#1', 'A1#2'])):
            w = self.windows(clock)
            self.assertEqual(w['latest']['close_id'], close_id(latest), clock)
            got = w['latest']['previous']
            self.assertEqual(got['close_id'], close_id(previous), clock)
            self.assertEqual(sorted(short(i) for i in got['entry_ids']), entries, clock)

    def test_each_sessions_previous_is_drawn_from_its_own_closes(self):
        by = self.windows('2026-10-20T09:00:00+11:00')['latest']['by_session']
        self.assertEqual(by[SESSION['A']]['previous']['close_id'], close_id('A1'))
        self.assertEqual(sorted(short(i) for i in by[SESSION['A']]['previous']['entry_ids']), ['A1#1', 'A1#2'])
        self.assertEqual(by[SESSION['B']]['previous'], NONE)
        self.assertEqual(by[SESSION['C']]['previous'], NONE)

    def test_the_reader_names_its_version_two(self):
        data = self.world.data(clock='2026-10-20T09:00:00+11:00')
        self.assertEqual(data['build']['reader_version'], 'dashboard_data.py 2')

    def test_the_same_inputs_and_clock_give_the_same_previous_windows_byte_for_byte(self):
        first = run('dashboard_data.py', *self.world.common())
        second = run('dashboard_data.py', *self.world.common())
        self.assertEqual(first[1], second[1])
        self.assertIn('previous', json.loads(first[1])['build']['windows']['this_week'])


class LatestRuleTest(unittest.TestCase):
    """Latest's previous close by the reader's own function, on closes written here."""

    def close(self, name, session, confirmed, status='complete'):
        return {'close_id': name, 'session': session, 'status': status, 'confirmed_at': confirmed,
                'minted_at': confirmed}

    def windows(self, closes, clock='2026-10-20T00:00:00+00:00'):
        clock = datetime.datetime.fromisoformat(clock)
        entries = [{'entry_id': c['close_id'] + '/1', 'close_id': c['close_id'], 'session': c['session'],
                    'date': c['confirmed_at'][:10]} for c in closes]
        return dashboard_data.windows(closes, entries, clock, clock.tzinfo)

    def test_a_tie_on_confirmation_goes_by_close_id_and_the_other_is_previous(self):
        w = self.windows([self.close('s@b', 's', '2026-10-10T00:00:00Z'), self.close('s@a', 's', '2026-10-10T00:00:00Z')])
        self.assertEqual((w['latest']['close_id'], w['latest']['previous']['close_id']), ('s@b', 's@a'))
        self.assertEqual(w['latest']['previous']['entry_ids'], ['s@a/1'])

    def test_incomplete_drafted_and_later_closes_are_never_previous(self):
        w = self.windows([self.close('s@1', 's', '2026-10-01T00:00:00Z'),
                          self.close('s@2', 's', '2026-10-05T00:00:00Z', 'incomplete'),
                          self.close('s@3', 's', '2026-10-06T00:00:00Z', 'drafted'),
                          self.close('s@4', 's', '2026-10-08T00:00:00Z'),
                          self.close('s@5', 's', '2026-10-30T00:00:00Z')])
        self.assertEqual((w['latest']['close_id'], w['latest']['previous']['close_id']), ('s@4', 's@1'))
        self.assertEqual(w['latest']['by_session']['s']['previous']['close_id'], 's@1')

    def test_with_one_complete_close_or_none_there_is_no_previous(self):
        self.assertEqual(self.windows([self.close('s@1', 's', '2026-10-01T00:00:00Z')])['latest']['previous'], NONE)
        empty = self.windows([])
        self.assertEqual(empty['latest'], {'close_id': 'none', 'entry_ids': [], 'previous': NONE, 'by_session': {}})


if __name__ == '__main__':
    unittest.main()
