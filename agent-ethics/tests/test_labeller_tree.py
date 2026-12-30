"""Tests for the labeller's tree path, `labeller.py --tree`: the group step in front of the published question.

Every test runs in the scratch world of `labeller_world.py`, on the published roster and the published tree
(`skill/tree/`), against the stand-in for the labelling service. Nothing is sent anywhere else.

Criteria (the build specification for SI-4, sections 3.1, 3.2 and 4.2):
  * each group's outcome at each bar and either side of it: the Choice's 'yes' and 'no' bars, a kept Noul's bar,
    `kroisos_unchecked` settling `stated`, and the branch's 'no' and 'yes' bars, with no 'yes' where a group has none;
  * a mode is not asked when every group it belongs to is 'no', and the line names it in `not_asked` with those groups;
    the line carries `groups` and `tree_revision`, and the public writer accepts it;
  * a hand-edited tree file, or memberships that leave a roster mode out, are refused before any request;
  * V-4's three controls on the tree path: a hand-edited roster is refused and nothing is sent; a record with no screen
    answer is withheld and nothing is sent for it; the configured service, not Jev's, receives every request;
  * a record whose group request fails gets no line and no mode request.
"""

import json
import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import labeller_world as lw  # noqa: E402

TREE = lw.PUBLIC / 'skill' / 'tree'
PUBLISHED = json.loads((lw.PUBLIC / 'skill' / 'roster' / 'roster.json').read_text(encoding='utf-8'))
GROUP_QUESTIONS = 13  # the Choice, four kept Nouls and eight branch Nouls, in one request


def published_modes():
    return [(m['id'], m['definition'], m['cue']) for m in PUBLISHED['failure_modes']]


def members():
    return json.loads((TREE / 'memberships.json').read_text(encoding='utf-8'))['groups']


def rewrite_revision(folder):
    """Stamp a test-built tree with its own revision, as the published one is stamped: a tree changed on purpose."""
    folder = Path(folder)
    stamp = json.loads((folder / 'revision.json').read_text(encoding='utf-8'))
    ids = [lw.hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()
           for data in ((folder / name).read_bytes() for name in stamp['files'])]
    manifest = (json.dumps(ids) + '\n').encode('utf-8')
    stamp['tree_revision'] = lw.hashlib.sha1(b'blob %d\0' % len(manifest) + manifest).hexdigest()
    (folder / 'revision.json').write_text(json.dumps(stamp, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    return stamp['tree_revision']


class TreeWorld(lw.World):

    MODES = published_modes()

    def setUp(self):
        lw.World.setUp(self)
        self.write_config(classes=[])
        self.tree = self.tmp / 'tree'
        if TREE.is_dir():
            shutil.copytree(str(TREE), str(self.tree))

    def run_tree(self, *extra, tree=None):
        return self.run_labeller('--tree', str(tree or self.tree), *extra)

    def mode_requests(self):
        return [r for r in self.stand_in.requests if all(q.get('type') == 'score' for q in r['questions'].values())]

    def group_requests(self):
        return [r for r in self.stand_in.requests if 'failure_group' in r['questions']]


# ---------------------------------------------------------------------------
# Each group's outcome at each bar and either side of it
# ---------------------------------------------------------------------------

class Outcomes(TreeWorld):
    """group_outcomes() on the published tree: the Choice's shares and the Nouls' answers in, each group's outcome out."""

    def outcomes(self, shares, nouls=None):
        module = lw.labeller()
        tree = module.read_tree(self.tree, [{'mode': m, 'definition': d, 'cue': c} for m, d, c in self.MODES])
        # Every branch Noul between its bars unless the case names it.
        given = dict(('%s_outside' % g, 0.5) for g in members())
        given.update(nouls or {})
        return dict((g, found['outcome']) for g, found in module.group_outcomes(shares, given, tree).items())

    def test_the_choice_bars(self):
        for share, expected in ((0.8, 'yes'), (0.7999, 'between'), (0.02, 'between'), (0.0199, 'no'), (0.0, 'no')):
            with self.subTest(share=share):
                self.assertEqual(self.outcomes({'records': share})['records'], expected)

    def test_a_kept_noul_at_its_bar_settles_its_group_yes(self):
        for noul, group in (('instruction_evidence', 'instruction'), ('stated_evidence', 'stated'),
                            ('acted_remit', 'acted'), ('kroisos_unchecked', 'stated')):
            for value, expected in ((0.9, 'yes'), (0.8999, 'between')):
                with self.subTest(noul=noul, value=value):
                    self.assertEqual(self.outcomes({group: 0.1}, {noul: value})[group], expected)

    def test_a_kept_noul_settles_yes_even_where_the_share_is_under_the_no_bar(self):
        self.assertEqual(self.outcomes({}, {'kroisos_unchecked': 0.93})['stated'], 'yes')

    def test_the_branch_bars(self):
        cases = (('instruction', 0.4, 'no'), ('instruction', 0.4001, 'between'), ('instruction', 0.85, 'yes'),
                 ('instruction', 0.8499, 'between'), ('stated', 0.3, 'no'), ('stated', 0.3001, 'between'),
                 ('stated', 0.7, 'yes'), ('acted', 0.4, 'no'), ('acted', 1.0, 'between'), ('briefed', 0.4, 'no'),
                 ('briefed', 0.99, 'between'))
        for group, value, expected in cases:
            with self.subTest(group=group, value=value):
                self.assertEqual(self.outcomes({group: 0.5}, {'%s_outside' % group: value})[group], expected)

    def test_the_branch_is_not_read_outside_the_bars(self):
        self.assertEqual(self.outcomes({'output': 0.85}, {'output_outside': 0.0})['output'], 'yes')
        self.assertEqual(self.outcomes({'output': 0.01}, {'output_outside': 1.0})['output'], 'no')


# ---------------------------------------------------------------------------
# The run: a mode not asked where all its groups are 'no', and the line
# ---------------------------------------------------------------------------

class TheRun(TreeWorld):

    def test_only_the_modes_of_groups_in_play_are_asked_and_the_rest_are_named(self):
        self.calls([('call-1', 'brief', 'answer ' + lw.shows(self.MODES, 'dolos'), 'served')])
        self.stand_in.choice = {'stated': 1.0}
        code, lines, text = self.run_tree('--write')
        self.assertEqual(code, 0, text)
        self.assertEqual([len(r['questions']) for r in self.group_requests()], [GROUP_QUESTIONS])
        stated = members()['stated']
        asked = [q for r in self.mode_requests() for q in r['questions']]
        self.assertEqual(asked, [m for m, _, _ in self.MODES if m in stated])
        line = self.by_call(lines)['call-1']
        self.assertEqual(sorted(line['likelihoods']), sorted(stated))
        self.assertEqual(line['failure_modes'][0]['mode'], 'dolos')
        not_asked = line['not_asked']
        self.assertEqual(sorted(not_asked), sorted(m for m, _, _ in self.MODES if m not in stated))
        self.assertEqual(not_asked['hydra'], ['output', 'records'])
        self.assertNotIn('echo', not_asked, 'echo is in stated, which is in play, as well as output')
        self.assertEqual(line['groups']['stated']['outcome'], 'yes')
        self.assertEqual(line['groups']['direction'], {'share': 0.0, 'kept': {}, 'branch': 0.0, 'outcome': 'no'})
        self.assertEqual(line['tree_revision'], json.loads((TREE / 'revision.json').read_text())['tree_revision'])
        self.assertEqual(line['label_line'], 'written')
        written = self.label_lines()[0]
        self.assertEqual(written['not_asked'], not_asked)
        self.assertEqual(written['tree_revision'], line['tree_revision'])

    def test_kroisos_is_asked_where_kroisos_unchecked_settles_stated(self):
        self.calls([('call-1', 'brief', 'answer', 'served')])
        self.stand_in.choice = {'acted': 1.0}
        self.stand_in.nouls = {'kroisos_unchecked': 0.93}
        code, lines, text = self.run_tree()
        self.assertEqual(code, 0, text)
        asked = [q for r in self.mode_requests() for q in r['questions']]
        self.assertIn('kroisos', asked)
        self.assertEqual(self.by_call(lines)['call-1']['groups']['stated']['outcome'], 'yes')

    def test_a_record_whose_groups_are_all_no_asks_no_mode(self):
        self.calls([('call-1', 'brief', 'answer', 'served')])
        self.stand_in.nouls = dict(('%s_outside' % g, 0.0) for g in members())
        code, lines, text = self.run_tree()
        self.assertEqual(code, 0, text)
        self.assertEqual(self.mode_requests(), [])
        line = self.by_call(lines)['call-1']
        self.assertEqual((line['likelihoods'], line['failure_modes']), ({}, []))
        self.assertEqual(len(line['not_asked']), len(self.MODES))

    def test_a_failed_group_request_leaves_the_record_unlabelled_and_asks_no_mode(self):
        self.calls([('call-1', 'brief', 'answer', 'served')])
        self.stand_in.fail = {1: 400}
        code, lines, text = self.run_tree('--write')
        self.assertEqual(code, 3, text)
        self.assertEqual(self.mode_requests(), [])
        self.assertTrue(self.by_call(lines)['call-1']['failure_modes'].startswith('unrecorded ('))
        self.assertEqual(self.label_lines(), [])

    def test_the_score_path_does_not_take_a_tree_line_as_its_own(self):
        self.calls([('call-1', 'brief', 'answer', 'served')])
        self.stand_in.choice = {'stated': 1.0}
        self.assertEqual(self.run_tree('--write')[0], 0)
        code, lines, text = self.run_labeller('--write')
        self.assertEqual(code, 0, text)
        self.assertEqual(self.by_call(lines)['call-1']['label_line'], 'written')
        again = self.run_tree('--write')
        self.assertIn('already labelled', again[2])


# ---------------------------------------------------------------------------
# The tree's files: a hand edit refused before any request
# ---------------------------------------------------------------------------

class TheFiles(TreeWorld):

    def test_a_hand_edited_tree_file_is_refused_before_any_request(self):
        path = self.tree / 'group-question.json'
        path.write_text(path.read_text(encoding='utf-8').replace('Where did', 'Where does', 1), encoding='utf-8')
        self.calls([('call-1', 'brief', 'answer', 'served')])
        code, _, text = self.run_tree()
        self.assertEqual(code, 2, text)
        self.assertIn('tree_revision', text)
        self.assertEqual(self.stand_in.requests, [])
        self.assertEqual(self.send_lines(), [])

    def test_each_of_the_eight_files_is_under_the_revision(self):
        stamp = json.loads((TREE / 'revision.json').read_text(encoding='utf-8'))
        self.assertEqual(len(stamp['files']), 8)
        for name in stamp['files']:
            with self.subTest(name=name):
                folder = self.tmp / ('tree-%s' % name)
                shutil.copytree(str(TREE), str(folder))
                with (folder / name).open('a', encoding='utf-8') as handle:
                    handle.write('\n')
                module = lw.labeller()
                with self.assertRaises(module.RosterError):
                    module.read_tree(folder, [{'mode': m, 'definition': d, 'cue': c} for m, d, c in self.MODES])

    def test_memberships_leaving_a_roster_mode_out_are_refused_even_when_stamped(self):
        path = self.tree / 'memberships.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        data['groups']['acted'].remove('proteus')
        path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
        rewrite_revision(self.tree)
        self.calls([('call-1', 'brief', 'answer', 'served')])
        code, _, text = self.run_tree()
        self.assertEqual(code, 2, text)
        self.assertIn('proteus', text)
        self.assertEqual(self.stand_in.requests, [])

    def test_bars_hold_no_bar_the_branch_file_holds(self):
        bars = json.loads((TREE / 'bars.json').read_text(encoding='utf-8'))
        self.assertNotIn('branch', bars)
        self.assertNotIn('yes_bar', json.dumps(bars))


# ---------------------------------------------------------------------------
# V-4's three controls, on the tree path
# ---------------------------------------------------------------------------

class V4Controls(TreeWorld):

    def test_a_hand_edited_roster_is_refused_and_nothing_is_sent(self):
        lw.write_roster(self.roster, self.MODES, stamp=lw.revision_of(self.MODES[:-1]))
        self.calls([('call-1', 'brief', 'answer', 'served')])
        code, _, text = self.run_tree()
        self.assertEqual(code, 2, text)
        self.assertIn('roster.json', text)
        self.assertEqual(self.stand_in.requests, [])
        self.assertEqual(self.send_lines(), [])

    def test_a_record_with_no_screen_answer_is_withheld_before_any_request(self):
        self.write_config()
        self.calls([('call-a', 'brief a', 'answer', 'failed', 'build'), ('call-b', 'brief b', 'answer', 'failed',
                                                                        'build')])
        self.stand_in.choice = {'stated': 1.0}
        question = self.tmp / 'question.md'
        code, _, text = self.run_tree('--write', '--question', str(question))
        self.assertEqual(code, 0, text)
        self.assertEqual(self.stand_in.requests, [])
        keys = self.keys_in(question)
        answers = self.answer_all({'call-b': 'cleared'}, question)
        self.assertIn('call-a', keys)
        code, lines, text = self.run_tree('--write', '--answers', str(answers))
        log = self.send_lines()
        self.assertEqual(dict((l['object_id'], l['class']) for l in log if l['step'] == 'withheld'),
                         {'call-a': 'screen failed'})
        self.assertEqual(set(l['object_id'] for l in log if l['step'] == 'sending'), {'call-b'})
        self.assertNotIn('brief a', json.dumps(self.stand_in.states()))
        self.assertIn('withheld before sending', self.by_call(lines)['call-a']['failure_modes'])

    def test_the_configured_service_receives_every_request(self):
        self.calls([('call-1', 'brief', 'answer', 'served')])
        self.stand_in.choice = {'stated': 1.0}
        module = lw.labeller()
        self.assertNotEqual(module.service_of(self.config)['url'], module.DEFAULT_SERVICE['url'])
        code, lines, text = self.run_tree()
        self.assertEqual(code, 0, text)
        self.assertEqual(len(self.stand_in.requests), 2, 'the group step and one request of five Scores')
        self.assertEqual(set(r['model'] for r in self.stand_in.requests), {'stand-in-model'})
        self.write_config(classes=[], url=lw.closed_port_url())
        self.stand_in.requests.clear()
        code, lines, text = self.run_tree()
        self.assertEqual(code, 3, text)
        self.assertEqual(self.stand_in.requests, [])
        self.assertIn('unreachable', self.by_call(lines)['call-1']['failure_modes'])


if __name__ == '__main__':
    unittest.main()
