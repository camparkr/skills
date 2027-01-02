"""Tests that nothing goes to the labelling service until the user approves it, on every path that sends.

The labeller (`labeller.py`, its returns, its seed, its signs and its tree) and the transcript pass (`transcript_pass.py send`)
each stop at a review, which names the service, what would go and what is withheld, and gives an approval value. Only
the same command with that value sends. Every service here is a stand-in inside the test, and every record invented.

The review is also written as a file for the user to read. `read_back()` here is that file's reader, written on its own.

Criteria: with no value, or a value for another set of records, another answer, another address or another model, no
command makes a request; a value of the right shape that was never given makes none; the approved value sends exactly
what the review listed; the send log holds the approval before the first request; the log itself refuses a request
nobody approved; `screen.py check` fails one, and names a close logged before there were approvals without failing it.
The review file holds the full text of each record that would go, which reads back as the state sent, and no text of a
withheld one; nothing in a record passes for the file's own words; displayed as Markdown it still shows each record
whole; and no approval value is given without the file.
"""

import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import labeller_world as lw  # noqa: E402
from test_labeller_tree import TreeWorld  # noqa: E402
from test_labeller_signs import SignWorld  # noqa: E402
from test_transcript_pass import MARKER, PassWorld, turn, write_transcript  # noqa: E402

PLANTED = lw.CLASSES['planted']
CONTACT = 'address or contact detail'
INVENTED = '0123456789abcdef'


def review_in(lines):
    """The one review a run printed, or None."""
    found = [line for line in lines if line.get('review')]
    assert len(found) < 2, 'one review a run'
    return found[0] if found else None


HEADING = re.compile(r'Record (\d+) of (\d+): (\S+) `(.*)`, (\d+) characters as sent')
CODES = re.compile(r'(?:\\u[0-9a-f]{4})+')
# What Markdown would hide or change in an ordinary paragraph, each at the start of a record.
OPENINGS = ('<!-- a comment nobody sees -->', '<span title="a tag nobody sees">seen</span>',
            '[a link](https://hidden.example/address)', '```\na fence\n```', '~~~ info string\na fence')
# Unicode's Default_Ignorable_Code_Point (DerivedCoreProperties.txt), first and last of each run.
IGNORED = ((0xad, 0xad), (0x34f, 0x34f), (0x61c, 0x61c), (0x115f, 0x1160), (0x17b4, 0x17b5), (0x180b, 0x180f),
           (0x200b, 0x200f), (0x202a, 0x202e), (0x2060, 0x206f), (0x3164, 0x3164), (0xfe00, 0xfe0f), (0xfeff, 0xfeff),
           (0xffa0, 0xffa0), (0xfff0, 0xfff8), (0x1bca0, 0x1bca3), (0x1d173, 0x1d17a), (0xe0000, 0xe0fff))


class Lines(list):
    """The lines of a text in the review file, as against a list that stands there as JSON."""


def decoded(shown):
    """A line of the review file with each run of `\\u` codes as the characters it stands for."""
    return CODES.sub(lambda run: bytes.fromhex(run.group().replace('\\u', '')).decode('utf-16-be'), shown)


def read_back(text):
    """The records a review file shows, {(kind, id): (its state, the length the file gives)}, and the file's own lines:
    every line that is not indented. A field's name stands at four spaces, its text's lines at eight; a value that is
    no text, or a list of one-line texts, stands beside its name as JSON. A field inside another
    reads `outer.inner`, and one of a list `outer[1]`."""
    found, own, state, into = {}, [], None, None
    for line in text.split('\n'):
        heading = HEADING.fullmatch(line)
        if heading:
            state = {}
            found[(heading.group(3), decoded(heading.group(4)))] = (state, int(heading.group(5)))
        if line.startswith(' ' * 8):
            into.append(decoded(line[8:]))
        elif line.startswith(' ' * 4):
            name, _, value = line[4:].partition(':')
            into = Lines() if not value else None
            state[name] = into if value == '' else json.loads(value)
        elif line:
            own.append(line)
    for state, _length in found.values():
        flat = dict((name, '\n'.join(value) if isinstance(value, Lines) else value)
                    for name, value in state.items())
        state.clear()
        for name, value in flat.items():
            nest(state, name, value)
    return found, own


def nest(state, name, value):
    """Put a field where its name says it was."""
    steps = [int(step[1:-1]) - 1 if step.startswith('[') else step for step in re.findall(r'\[\d+\]|[^.\[]+', name)]
    for step, then in zip(steps, steps[1:] + [None]):
        inner = value if then is None else [] if isinstance(then, int) else {}
        if isinstance(step, int):
            if step == len(state):
                state.append(inner)
        else:
            state.setdefault(step, inner)
        state = state[step]


class Asking:
    """What every path's tests read: the review, the steps in the send log and the requests made."""

    def reviewed(self, done, code=0):
        """The review a run stopped at, with nothing sent and no approval logged."""
        got, lines, text = done
        self.assertEqual(self.requests(), [], 'nothing is sent before an approval')
        self.assertEqual(got, code, text)
        review = review_in(lines)
        self.assertIsNotNone(review, 'the run printed a review: ' + text[-600:])
        self.assertEqual([l for l in self.send_lines() if l['step'] in ('approved', 'sending')], [])
        return review

    def refused(self, done):
        code, _lines, text = done
        self.assertEqual(self.requests(), [], 'a refused value sends nothing')
        self.assertEqual(code, 1, text)
        self.assertIn('--approved', text)
        self.assertEqual([l for l in self.send_lines() if l['step'] in ('approved', 'sending')], [])

    def unwritable(self, run, url=None, **named):
        """`run(*flags)` with a question or a review file that cannot be written: one line, exit 2, nothing else."""
        for flag, classes in (('--question', {}), ('--review', {'classes': []})):
            for path in (self.tmp / 'no-such-folder' / 'file.txt', self.tmp):
                with self.subTest(flag=flag, path=path.name, **named):
                    self.write_config(**classes, **({'url': url} if url else {}))
                    code, lines, text = run(flag, str(path))
                    self.assertEqual((code, lines), (2, []), text)
                    self.assertEqual(len(text.splitlines()), 1, text)
                    self.assertIn('the %s file could not be written' % flag[2:], text)
                    self.assertIn(str(path), text)
                    self.assertNotIn('approval', text)
                    self.assertEqual((self.requests(), self.send_lines()), ([], []))

    def markdown_shows_it_whole(self, text):
        """What makes Markdown show each record as it is, as an indented code block: an empty line after its heading,
        and four spaces or more before every line that is not empty."""
        inside, headings = False, 0
        for line, following in zip(text.split('\n'), text.split('\n')[1:]):
            if HEADING.fullmatch(line):
                inside, headings = True, headings + 1
                self.assertEqual(following, '', 'an empty line follows ' + line)
            elif line.startswith('Records withheld: '):
                inside = False
            elif inside and line:
                self.assertTrue(line.startswith(' ' * 4), repr(line))
        self.assertGreater(headings, 0)

    def requests(self):
        return self.stand_in.requests

    def objects_sent(self):
        return sorted(set(l['object_id'] for l in self.send_lines() if l['step'] == 'sending'))


class TheLabeller(Asking, lw.World):

    def setUp(self):
        super().setUp()
        self.calls([('call-a', 'brief a', 'answer a', 'failed', 'build'),
                    ('call-b', 'brief b', 'answer b', 'failed', 'build'),
                    ('call-ring', 'ring %s' % PLANTED['phone'], 'answer', 'failed', 'build')])

    def answers(self, **given):
        """An answers file for the two calls the patterns leave, each cleared unless told."""
        question = self.tmp / 'question.md'
        self.run_labeller_once('--question', str(question))
        return str(self.answer_all({'call-a': given.get('a', 'cleared'), 'call-b': given.get('b', 'cleared')},
                                   question))

    def test_no_command_that_labels_sends_without_an_approval(self):
        self.write_config(classes=[])
        self.failure_row(call_id='another-call')
        for command in ((), ('--write',), ('--write', '--relabel'), ('--seed',)):
            with self.subTest(command=command):
                self.reviewed(self.run_labeller_once(*command))
        self.assertEqual(self.label_lines(), [], 'and no label line is written')

    def test_the_review_names_the_service_what_would_go_and_what_is_withheld(self):
        code, lines, text = done = self.run_labeller_once('--answers', self.answers(b='name'))
        review = self.reviewed(done)
        self.assertEqual((review['service'], review['model']), (self.stand_in.url, 'stand-in-model'))
        self.assertEqual([(r['object_kind'], r['object_id']) for r in review['would_send']],
                         [('ledger_return', 'call-a')])
        self.assertEqual(sorted((r['object_id'], r['class']) for r in review['withheld']),
                         [('call-b', 'name'), ('call-ring', CONTACT)])
        self.assertRegex(review['approval'], r'^[0-9a-f]{16}$')
        self.assertIn('--approved', review['next'])
        for said in ('brief a', 'answer a', PLANTED['phone']):
            self.assertNotIn(said, text, 'the review holds no text of a record')

    def test_a_records_length_is_the_characters_that_would_be_sent(self):
        self.write_config(classes=[])
        listed = self.reviewed(self.run_labeller_once())['would_send']
        lengths = dict((r['object_id'], r['characters']) for r in listed)
        self.run_labeller()
        sent = dict((s['brief'], len(json.dumps(s, ensure_ascii=False))) for s in self.stand_in.states())
        self.assertEqual(lengths, {'call-a': sent['brief a'], 'call-b': sent['brief b'],
                                   'call-ring': sent['ring %s' % PLANTED['phone']]})

    def test_the_approved_value_sends_what_the_review_listed_and_no_more(self):
        answers = self.answers(b='name')
        value = self.reviewed(self.run_labeller_once('--answers', answers))['approval']
        code, lines, text = self.run_labeller_once('--answers', answers, '--approved', value)
        self.assertEqual(code, 0, text)
        self.assertTrue(self.stand_in.requests)
        self.assertEqual(self.objects_sent(), ['call-a'])
        self.assertIsNone(review_in(lines))

    def test_an_empty_class_list_goes_through_the_same_review(self):
        self.write_config(classes=[])
        review = self.reviewed(self.run_labeller_once())
        self.assertEqual(len(review['would_send']), 3)
        code, _, text = self.run_labeller_once('--approved', review['approval'])
        self.assertEqual(code, 0, text)
        self.assertEqual(self.objects_sent(), ['call-a', 'call-b', 'call-ring'])

    def test_a_value_is_refused_once_a_record_changes(self):
        self.write_config(classes=[])
        value = self.reviewed(self.run_labeller_once())['approval']
        (self.briefs / 'call-a-brief.md').write_text('brief A', encoding='utf-8')
        self.refused(self.run_labeller_once('--approved', value))

    def test_a_value_is_refused_once_an_answer_changes(self):
        value = self.reviewed(self.run_labeller_once('--answers', self.answers(b='name')))['approval']
        self.refused(self.run_labeller_once('--answers', self.answers(), '--approved', value))

    def test_a_value_is_refused_where_nothing_is_cleared_any_more(self):
        value = self.reviewed(self.run_labeller_once('--answers', self.answers()))['approval']
        self.refused(self.run_labeller_once('--answers', self.answers(a='name', b='name'), '--approved', value))

    def test_a_value_is_refused_for_another_address_or_another_model(self):
        self.write_config(classes=[])
        value = self.reviewed(self.run_labeller_once())['approval']
        kept = json.loads(self.config.read_text(encoding='utf-8'))
        for key, other in (('url', self.stand_in.url + '/other'), ('model', 'another-model')):
            with self.subTest(changed=key):
                changed = dict(kept, labelling_service=dict(kept['labelling_service'], **{key: other}))
                self.config.write_text(json.dumps(changed), encoding='utf-8')
                self.refused(self.run_labeller_once('--approved', value))

    def test_a_value_nobody_was_shown_is_refused(self):
        self.write_config(classes=[])
        value = self.reviewed(self.run_labeller_once())['approval']
        for given in (INVENTED, '', 'yes', value.upper() + ' ', value[:-1]):
            with self.subTest(given=given):
                self.refused(self.run_labeller_once('--approved', given))

    def test_with_nothing_cleared_there_is_nothing_to_approve(self):
        code, lines, text = self.run_labeller_once('--answers', self.answers(a='name', b='name'))
        self.assertEqual(code, 0, text)
        self.assertIsNone(review_in(lines))
        self.assertEqual(self.stand_in.requests, [])
        self.assertIn('none was sent', self.statement(lines)['statement'])

    def test_the_send_log_holds_the_approval_before_the_first_request(self):
        self.write_config(classes=[])
        value = self.reviewed(self.run_labeller_once())['approval']
        self.run_labeller_once('--approved', value)
        steps = [l['step'] for l in self.send_lines()]
        self.assertEqual(steps.count('approved'), 1)
        self.assertLess(steps.index('approved'), steps.index('sending'))
        line = next(l for l in self.send_lines() if l['step'] == 'approved')
        self.assertEqual((line['approval'], line['objects'], line['service']), (value, 3, self.stand_in.url))

    def test_a_review_and_a_refused_value_log_nothing(self):
        answers = self.answers(b='name')
        value = self.reviewed(self.run_labeller_once('--answers', answers))['approval']
        self.assertEqual(self.send_lines(), [], 'a review logs nothing')
        self.refused(self.run_labeller_once('--answers', answers, '--approved', INVENTED))
        self.assertEqual(self.send_lines(), [], 'nor does a refused value')
        self.run_labeller_once('--answers', answers, '--approved', value)
        steps = [l['step'] for l in self.send_lines()]
        self.assertEqual((steps.count('screened'), steps.count('withheld')), (3, 2), 'one line an object')

    # -- the review file ------------------------------------------------------------------------------

    AWKWARD = ('line one\n\n  "two", \'three\'\r\nGr\u00f6\u00dfe \u65e5\u672c\u8a9e \u0627\u0644 \U0001f600\n'
               '\x1b[31mred\x1b[0m\ttab \u200bzero \u202eback\u202c \U000e0041tag \ufeff C:\\users '
               '\\u001b as typed \\\\u0041 \\\x1b\n')

    def test_the_file_holds_each_cleared_records_full_text_as_it_would_be_sent(self):
        self.write_config(classes=[])
        row_id = self.failure_row(claim=self.AWKWARD, call_id='another-call')
        for command, ids in ((('--seed',), [row_id]), ((), ['call-a', 'call-b', 'call-ring'])):
            with self.subTest(command=command):
                self.stand_in.requests.clear()
                review = self.reviewed(self.run_labeller_once(*command))
                self.assertEqual(review['read'], str(self.review_file))
                text = self.review_file.read_text(encoding='utf-8')
                shown, _own = read_back(text)
                self.markdown_shows_it_whole(text)
                self.assertEqual(sorted(key[1] for key in shown), ids)
                self.assertEqual(dict((key[1], length) for key, (_state, length) in shown.items()),
                                 dict((r['object_id'], r['characters']) for r in review['would_send']))
                self.run_labeller(*command)
                self.assertEqual(set(json.dumps(state, sort_keys=True) for state, _length in shown.values()),
                                 set(json.dumps(state, sort_keys=True) for state in self.stand_in.states()))
                self.entries.unlink()
                if command:
                    self.assertEqual(shown[('failure_row', row_id)][0]['claim'], self.AWKWARD)
                    self.check_what_is_seen(text)

    def check_what_is_seen(self, text):
        """The awkward record: a letter or a tab as it is, a character nobody could see as its code, and a code typed as
        one."""
        for seen in ('        Gr\u00f6\u00dfe \u65e5\u672c\u8a9e', '\\u001b[31m', '\\u200b', '\\u202e',
                     '\\udb40\\udc41', '\\u000d\n', '\\u001b[0m\ttab ', '\\u005cu001b as typed', 'C:\\users'):
            self.assertIn(seen, text)
        for hidden in '\x1b\u200b\u202e\U000e0041\ufeff':
            self.assertNotIn(hidden, text)

    def test_the_files_own_lines_are_in_order_and_give_no_approval_value(self):
        review = self.reviewed(self.run_labeller_once('--answers', self.answers(b='name')))
        text = self.review_file.read_text(encoding='utf-8')
        shown, own = read_back(text)
        length = review['would_send'][0]['characters']
        self.assertEqual(own, ['Address of the labelling service: %s' % self.stand_in.url, 'Model: stand-in-model',
                               'Records that would go: 1',
                               'Record 1 of 1: ledger_return `call-a`, %d characters as sent' % length,
                               'Records withheld: 2', '- `call-b`: name', '- `call-ring`: %s' % CONTACT,
                               "The skill's own questions about the failure modes go with each record.",
                               '[end: 1 records]'])
        self.assertTrue(text.endswith('\n[end: 1 records]\n'))
        self.assertNotIn(review['approval'], text)

    def test_a_withheld_records_text_is_in_neither_the_file_nor_the_printed_review(self):
        done = self.run_labeller_once('--answers', self.answers(b='name'))
        self.reviewed(done)
        for said in ('brief b', 'answer b', PLANTED['phone']):
            self.assertNotIn(said, self.review_file.read_text(encoding='utf-8') + done[2])

    def test_without_a_review_file_the_run_gives_no_value_and_exits_2(self):
        for command in ((), ('--write',), ('--seed',)):
            with self.subTest(command=command):
                self.write_config(classes=[])
                self.failure_row(call_id='another-call')
                argv = [a for a in self.argv(*command) if a not in ('--review', str(self.review_file))]
                code, lines, text = lw.run_once(lw.labeller().main, argv)
                self.assertEqual((code, lines), (2, []), text)
                self.assertIn('--review <file>', text)
                self.assertNotIn('approval', text)
                self.assertEqual((self.requests(), self.send_lines()), ([], []))

    def test_a_question_or_review_file_that_cannot_be_written_stops_the_run_with_one_line(self):
        self.failure_row(call_id='another-call')
        for command in ((), ('--write',), ('--seed',)):
            self.unwritable(lambda *extra: self.run_labeller_once(*command, *extra), command=command)

    def test_a_review_file_goes_with_no_approval_no_question_and_no_selection(self):
        for other in (('--approved', INVENTED), ('--question', str(self.tmp / 'q.md')), ('--select-only',)):
            with self.subTest(other=other):
                code, lines, text = self.run_labeller_once('--review', str(self.review_file), *other)
                self.assertEqual((code, lines), (2, []), text)
                self.assertIn('--review', text)
                self.assertFalse(self.review_file.exists())
                self.assertFalse((self.tmp / 'q.md').exists())

    def test_where_nothing_is_cleared_no_file_is_written_and_none_is_asked_for(self):
        answers = self.answers(a='name', b='name')
        code, _, text = self.run_labeller_once('--answers', answers)
        self.assertEqual(code, 0, text)
        self.assertFalse(self.review_file.exists())
        argv = [a for a in self.argv('--answers', answers) if a not in ('--review', str(self.review_file))]
        code, _, text = lw.run_once(lw.labeller().main, argv)
        self.assertEqual(code, 0, text)

    def test_an_approval_goes_with_no_question_and_no_selection(self):
        for other in (('--question', str(self.tmp / 'q.md')), ('--select-only',)):
            with self.subTest(other=other):
                code, _, text = self.run_labeller_once('--approved', INVENTED, *other)
                self.assertEqual(code, 1, text)
                self.assertFalse((self.tmp / 'q.md').exists())


class TheTree(Asking, TreeWorld):
    """The run that asks each record's groups first (`--tree`): its first request, too, waits for the approval."""

    def setUp(self):
        super().setUp()
        self.calls([('call-a', 'brief a', 'answer a', 'failed', 'build'),
                    ('call-b', 'brief b', 'answer b', 'failed', 'build')])

    def once(self, *extra):
        return self.run_labeller_once('--tree', str(self.tree), *extra)

    def test_no_group_or_mode_is_asked_without_an_approval(self):
        for command in ((), ('--write',)):
            with self.subTest(command=command):
                review = self.reviewed(self.once(*command))
                self.assertEqual([r['object_id'] for r in review['would_send']], ['call-a', 'call-b'])
        self.assertEqual(self.label_lines(), [], 'and no label line is written')

    def test_a_question_or_review_file_that_cannot_be_written_stops_the_run_with_one_line(self):
        self.failure_row(call_id='another-call')
        for command in ((), ('--seed',)):
            self.unwritable(lambda *extra: self.once(*command, *extra), command=command)

    def test_the_seed_asks_no_group_or_mode_without_an_approval(self):
        self.failure_row(call_id='another-call')
        review = self.reviewed(self.once('--seed'))
        self.assertEqual(len(review['would_send']), 1)

    def test_a_value_is_refused_once_a_record_changes_or_where_nobody_was_shown_it(self):
        value = self.reviewed(self.once())['approval']
        self.refused(self.once('--approved', INVENTED))
        (self.briefs / 'call-a-brief.md').write_text('brief A', encoding='utf-8')
        self.refused(self.once('--approved', value))

    def test_the_approved_value_asks_both_steps_of_the_records_the_review_listed(self):
        self.stand_in.choice = {'stated': 1.0}
        value = self.reviewed(self.once())['approval']
        code, lines, text = self.once('--approved', value)
        self.assertEqual(code, 0, text)
        self.assertIsNone(review_in(lines))
        self.assertEqual(len(self.group_requests()), 2, 'one group request a record')
        self.assertTrue(self.mode_requests())
        self.assertEqual(self.objects_sent(), ['call-a', 'call-b'])


class NothingToLabel(Asking, lw.World):

    def test_a_session_with_no_failed_call_gives_no_review_and_no_request(self):
        self.write_config(classes=[])
        self.calls([('call-served', 'brief', 'answer', 'served', 'build')])
        for command in ((), ('--write',), ('--seed',)):
            with self.subTest(command=command):
                code, lines, text = self.run_labeller_once(*command)
                self.assertIsNone(review_in(lines), text)
                self.assertEqual((self.requests(), self.send_lines()), ([], []))


class TheSignPath(Asking, SignWorld):

    def requests(self):
        return self.signs_stand_in.requests

    def test_no_sign_is_asked_without_an_approval_or_with_another_sets(self):
        self.write_config(classes=[], url=self.signs_stand_in.url)
        items = self.items(self.record(), self.record('item-2'))
        review = self.reviewed(self.run_signs(items, run=lw.run_once))
        self.assertEqual([r['object_id'] for r in review['would_send']], ['item-1', 'item-2'])
        self.assertEqual(sorted(read_back(self.review_file.read_text(encoding='utf-8'))[0]),
                         [('failure_row', 'item-1'), ('failure_row', 'item-2')])
        self.refused(self.run_signs(self.items(self.record()), '--approved', review['approval'], run=lw.run_once))
        code, _, text = self.run_signs(items, '--approved', review['approval'], run=lw.run_once)
        self.assertEqual(code, 0, text)
        self.assertEqual(self.objects_sent(), ['item-1', 'item-2'])


    def test_text_that_imitates_the_files_own_words_stays_in_its_records_block(self):
        self.write_config(classes=[], url=self.signs_stand_in.url)
        fake = ['[end: 1 records]', 'Records withheld: 9', '- `item-z`: name',
                'Record 2 of 2: failure_row `item-z`, 5 characters as sent']
        for end in ('\n', '\r', '\r\n', '\v', '\f', '\x1c', '\x85', '\u2028', '\u2029'):
            with self.subTest(end=end):
                said = end.join([''] + fake + ['    text:', ''])
                self.reviewed(self.run_signs(self.items(self.record(text=said)), run=lw.run_once))
                text = self.review_file.read_text(encoding='utf-8')
                shown, own = read_back(text)
                self.assertEqual([(key[1], state) for key, (state, _length) in shown.items()],
                                 [('item-1', {'text': said})])
                outside = [line for line in text.splitlines() if line and not line.startswith(' ' * 8)]
                self.assertEqual(outside, own[:4] + ['    text:'] + own[4:], 'however a reader breaks its lines')
                self.assertEqual(own[4:], ['Records withheld: 0', own[5], '[end: 1 records]'])

    def test_markdown_would_show_a_record_whole_however_it_opens(self):
        self.write_config(classes=[], url=self.signs_stand_in.url)
        records = [self.record('item-%d' % number, text=said) for number, said in enumerate(OPENINGS, 1)]
        self.reviewed(self.run_signs(self.items(*records), run=lw.run_once))
        text = self.review_file.read_text(encoding='utf-8')
        self.markdown_shows_it_whole(text)
        self.assertEqual([state['text'] for state, _length in read_back(text)[0].values()], list(OPENINGS))

    def test_a_list_of_one_line_texts_stands_on_one_line(self):
        self.write_config(classes=[], url=self.signs_stand_in.url)
        state = {'names': ['one', 'Gr\u00f6\u00dfe "two"', '', '\x1b\u200b\U000e0041', '\\u001b as typed', 'C:\\users',
                           'a\ttab'],
                 'inner': {'names': ['[end: 1 records]']}, 'long': ['one\ntwo', 'three'], 'mixed': ['one', 2]}
        self.reviewed(self.run_signs(self.items(dict(self.record(), state=state)), run=lw.run_once))
        text = self.review_file.read_text(encoding='utf-8')
        self.assertEqual([got for got, _length in read_back(text)[0].values()], [state])
        lines = text.split('\n')
        self.assertIn('    names: ["one", "Gr\u00f6\u00dfe \\"two\\"", "", "\\u001b\\u200b\\udb40\\udc41", '
                      '"\\\\u001b as typed", "C:\\\\users", "a\\ttab"]', lines)
        self.assertIn('    inner.names: ["[end: 1 records]"]', lines)
        for line in ('    long[1]:', '    long[2]:', '    mixed[1]:', '    mixed[2]: 2'):
            self.assertIn(line, lines)

    def test_every_character_unicode_ignores_by_default_shows_as_its_code(self):
        self.write_config(classes=[], url=self.signs_stand_in.url)
        ignored = [chr(at) for first, last in IGNORED for at in range(first, last + 1)]
        state = {'text': 'a'.join(ignored), 'names': ignored}
        self.reviewed(self.run_signs(self.items(dict(self.record(), state=state)), run=lw.run_once))
        text = self.review_file.read_text(encoding='utf-8')
        self.assertEqual(['U+%04X' % ord(char) for char in ignored if char in text], [])
        self.assertEqual([got for got, _length in read_back(text)[0].values()], [state])

    def test_a_tab_shows_as_a_tab_and_cannot_help_a_line_pass_for_the_files_own(self):
        self.write_config(classes=[], url=self.signs_stand_in.url)
        item_id = 'item\t`, 1 characters as sent'
        said = ('\t[end: 1 records]\n\t\n\tRecords withheld: 9\n    \ttext:\nRecord 2 of 2:\tfailure_row `item-z`\n'
                'a tab typed as its code: \\u0009\t')
        self.reviewed(self.run_signs(self.items(self.record(item_id, text=said)), run=lw.run_once))
        text = self.review_file.read_text(encoding='utf-8')
        shown, own = read_back(text)
        self.assertEqual([(key, state) for key, (state, _length) in shown.items()],
                         [(('failure_row', item_id), {'text': said})])
        self.assertEqual(text.count('\t'), said.count('\t') + 1, 'each tab is in the file as a tab')
        self.assertIn('its code: \\u005cu0009\t\n', text)
        outside = [line for line in text.splitlines() if line and not line.startswith(' ' * 8)]
        self.assertEqual(outside, own[:4] + ['    text:'] + own[4:])
        self.assertEqual(own[4:], ['Records withheld: 0', own[5], '[end: 1 records]'])

    def test_a_question_or_review_file_that_cannot_be_written_stops_the_run_with_one_line(self):
        items = self.items(self.record())
        self.unwritable(lambda *extra: self.run_signs(items, *extra, run=lw.run_once), url=self.signs_stand_in.url)

    def test_the_file_holds_every_shape_a_state_may_have_and_an_id_cannot_pass_for_its_words(self):
        self.write_config(classes=[], url=self.signs_stand_in.url)
        item_id = 'item`, 1 characters as sent\n[end: 0 records]'
        state = {'text': '', 'count': 3, 'seen': False, 'none': None, 'empty': [], 'bare': {},
                 'turns': [{'turn': 1, 'said': ['one\ntwo', '3']}, 'loose']}
        self.reviewed(self.run_signs(self.items(dict(self.record(item_id), state=state)), run=lw.run_once))
        shown, own = read_back(self.review_file.read_text(encoding='utf-8'))
        self.assertEqual([(key, got) for key, (got, _length) in shown.items()], [(('failure_row', item_id), state)])
        self.assertEqual([line for line in own if line.startswith('[end')], ['[end: 1 records]'])

    def test_without_a_review_file_the_run_gives_no_value_and_exits_2(self):
        self.write_config(classes=[], url=self.signs_stand_in.url)
        self.reviewing = lambda extra=(): []
        code, lines, text = self.run_signs(self.items(self.record()), run=lw.run_once)
        self.assertEqual((code, lines), (2, []), text)
        self.assertIn('--review <file>', text)
        self.assertEqual((self.requests(), self.send_lines()), ([], []))


class TheTranscriptPass(Asking, PassWorld):

    def ready(self, transcript=None):
        """A run folder with every window cleared but the one holding the marker. Returns (folder, the ids)."""
        run = self.prepare(transcript=transcript)[1][-1]['run']
        ids = [w['window_id'] for w in self.windows(run)]
        self.answer(run, dict((w['window_id'], 'name' if MARKER in w['text'] else 'cleared')
                              for w in self.windows(run)))
        return Path(run), ids

    def test_the_review_names_each_window_its_length_and_the_run_folder(self):
        run, ids = self.ready()
        done = self.send_once(run)
        review = self.reviewed(done)
        self.assertEqual([(r['object_kind'], r['object_id']) for r in review['would_send']],
                         [('transcript_window', ids[0]), ('transcript_window', ids[2])])
        self.assertTrue(all(r['characters'] > 0 for r in review['would_send']))
        self.assertEqual(review['withheld'], [{'object_kind': 'transcript_window', 'object_id': ids[1],
                                               'class': 'name'}])
        self.assertEqual(review['run'], str(run))
        self.assertEqual(review['service'], self.stand_in.url)
        self.assertIn('--declined', review['next'])
        self.assertNotIn('first prompt', done[2], 'the review holds no text of a window')

    def test_the_review_file_is_in_the_run_folder_for_the_user_alone(self):
        run, ids = self.ready()
        done = self.send_once(run)
        review = self.reviewed(done)
        self.assertEqual(review['read'], str(run / 'review.md'))
        self.assertIn(str(run / 'review.md'), review['next'])
        text = (run / 'review.md').read_text(encoding='utf-8')
        shown, _own = read_back(text)
        kept = dict((w['window_id'], w['text']) for w in self.windows(run))
        self.assertEqual(dict((key[1], state) for key, (state, _length) in shown.items()),
                         dict((i, {'transcript_window': kept[i]}) for i in (ids[0], ids[2])))
        self.assertNotIn(MARKER, text, "a withheld window's text is not in it")
        for said in ('first prompt', 'third reply', MARKER):
            self.assertNotIn(said, done[2], "no window's text is printed")
        self.assertEqual(self.send_once(run, '--declined')[0], 0)
        self.assertFalse((run / 'review.md').exists())

    def test_markdown_would_show_a_window_whole_however_it_opens(self):
        run, _ids = self.ready(write_transcript(self.tmp / 'opens.jsonl', [turn(said, said) for said in OPENINGS]))
        self.reviewed(self.send_once(run))
        text = (run / 'review.md').read_text(encoding='utf-8')
        self.markdown_shows_it_whole(text)
        shown = [state['transcript_window'] for state, _length in read_back(text)[0].values()]
        self.assertEqual(shown, [w['text'] for w in self.windows(run)])
        for said, window in zip(OPENINGS, shown):
            self.assertIn(said, window)

    def test_the_run_folder_is_kept_until_the_send_is_approved(self):
        run, ids = self.ready()
        value = self.reviewed(self.send_once(run))['approval']
        self.assertEqual(len(self.windows(run)), 3, 'the user can open the windows')
        self.assertFalse((run / 'live.pid').exists(), 'and no process is said to hold the folder')
        code, lines, text = self.send_once(run, '--approved', value)
        self.assertEqual(code, 0, text)
        self.assertEqual(self.objects_sent(), sorted([ids[0], ids[2]]))
        self.assertFalse(run.exists())

    def test_a_declined_send_deletes_the_folder_and_sends_nothing(self):
        run, _ = self.ready()
        self.reviewed(self.send_once(run))
        code, lines, text = self.send_once(run, '--declined')
        self.assertEqual(code, 0, text)
        self.assertTrue(lines[-1]['declined'])
        self.assertFalse(run.exists())
        self.assertEqual(self.stand_in.requests, [])
        self.assertEqual(self.send_lines(), [])

    def test_a_declined_send_deletes_no_folder_the_pass_did_not_make(self):
        other = self.tmp / 'not-a-run'
        other.mkdir()
        (other / 'notes.txt').write_text('keep me', encoding='utf-8')
        code, _, text = self.send_once(other, '--declined')
        self.assertEqual(code, 1, text)
        self.assertTrue((other / 'notes.txt').is_file())

    def test_a_value_for_other_windows_is_refused_and_the_folder_kept(self):
        run, ids = self.ready()
        value = self.reviewed(self.send_once(run))['approval']
        self.answer(run, dict((i, 'cleared') for i in ids))
        self.refused(self.send_once(run, '--approved', value))
        self.assertTrue((run / 'windows.jsonl').is_file())

    def test_a_value_from_an_earlier_run_of_the_same_transcript_is_refused(self):
        run, _ = self.ready()
        value = self.reviewed(self.send_once(run))['approval']
        again, _ = self.ready()
        self.refused(self.send_once(again, '--approved', value))

    def test_an_answers_file_naming_another_runs_windows_clears_none(self):
        earlier, _ = self.ready()
        answers = (earlier / 'answers.txt').read_text(encoding='utf-8')
        self.assertIn(' cleared', answers)
        run = Path(self.prepare()[1][-1]['run'])
        (run / 'answers.txt').write_text(answers, encoding='utf-8')
        code, lines, text = self.send_once(run)
        self.assertEqual(code, 3, text)
        self.assertIsNone(review_in(lines))
        self.assertEqual(self.stand_in.requests, [])
        self.assertEqual(set(l['class'] for l in self.send_lines() if l['step'] == 'withheld'), {'screen failed'})

    def test_a_window_changed_after_the_review_is_not_sent(self):
        run, _ = self.ready()
        value = self.reviewed(self.send_once(run))['approval']
        windows = (run / 'windows.jsonl').read_text(encoding='utf-8')
        (run / 'windows.jsonl').write_text(windows.replace('first prompt', 'other prompt'), encoding='utf-8')
        self.refused(self.send_once(run, '--approved', value))

    def test_an_empty_class_list_goes_through_the_same_review(self):
        self.write_config(classes=[])
        run = self.prepare()[1][-1]['run']
        self.assertEqual(len(self.reviewed(self.send_once(run))['would_send']), 3)

    def test_a_decline_takes_no_approval_and_a_failed_screen_neither(self):
        run, _ = self.ready()
        for flags in (('--declined', '--approved', INVENTED), ('--declined', '--screen-failed'),
                      ('--screen-failed', '--approved', INVENTED)):
            with self.subTest(flags=flags):
                code, _, text = self.send_once(run, *flags)
                self.assertEqual(code, 1, text)
                self.assertTrue(run.exists())
        self.assertEqual(self.stand_in.requests, [])


class TheSendLog(lw.World):
    """The log every path writes to before a request: it holds the rule, so a path added later keeps it."""

    SERVICE = {'url': 'http://127.0.0.1:9/v1/label', 'model': 'stand-in-model'}

    def log(self, *cleared):
        self.screen = lw.screen_module()
        log = self.screen.SendLog(self.entries, lw.CLOSE_ID)
        for object_id in cleared:
            log.screened('ledger_return', object_id, 'cleared', 'agent')
        return log

    def sending(self):
        return [l for l in self.send_lines() if l['step'] == 'sending']

    def test_a_cleared_object_nobody_approved_is_refused(self):
        log = self.log('call-a')
        with self.assertRaises(self.screen.NotApproved):
            log.sending('ledger_return', 'call-a')
        self.assertEqual(self.sending(), [])

    def test_an_object_outside_the_approval_is_refused(self):
        log = self.log('call-a', 'call-b')
        log.approved(INVENTED, [('ledger_return', 'call-a', {})], self.SERVICE)
        log.sending('ledger_return', 'call-a')
        with self.assertRaises(self.screen.NotApproved):
            log.sending('ledger_return', 'call-b')
        self.assertEqual([l['object_id'] for l in self.sending()], ['call-a'])

    def test_an_approval_does_not_stand_in_for_the_screen(self):
        log = self.log()
        log.approved(INVENTED, [('ledger_return', 'call-a', {})], self.SERVICE)
        with self.assertRaises(self.screen.NotScreened):
            log.sending('ledger_return', 'call-a')


class TheApprovalValue(lw.World):
    """The value for the same records, address and model is the one it was before there was a review file."""

    def test_the_value_is_unchanged(self):
        screen = lw.screen_module()
        states = [('ledger_return', 'call-a', {'brief': 'line one\nline "two"', 'keys': ['status'],
                                               'answer': 'Gr\u00f6\u00dfe \u65e5\u672c\u8a9e \x1b[0m'}),
                  ('failure_row', 'row-1', {'claim': 'none'})]
        service = {'url': 'https://labels.example/v1', 'model': 'a-model'}
        cleared = set((kind, object_id) for kind, object_id, _state in states)
        log = screen.SendLog(self.entries, lw.CLOSE_ID)
        _cleared, _withheld, review = screen.approve(lambda to: (cleared, []), states, service, None, log)
        self.assertEqual(review['approval'], '5588789eaf0cf63d')


class TheCheck(lw.World):
    """`screen.py check`, on logs written here."""

    def line(self, step, request_id, close_id=lw.CLOSE_ID, **more):
        out = {'record': 'send', 'close_id': close_id, 'request_id': request_id, 'step': step}
        if step != 'approved':
            out.update(object_kind='ledger_return', object_id='call-a')
        return dict(out, **more)

    def lines(self, **by):
        """(a screened line, an approved line, a sending line), the screened line carrying `by` where given."""
        return (self.line('screened', 'none (screened before any request)', answer='cleared', **by),
                self.line('approved', 'none (approved before any request)', approval=INVENTED, objects=1,
                          service='http://127.0.0.1:9/v1/label'),
                self.line('sending', '3f1d8a20-9c4b-4e6f-a7d1-5b6c7d8e9f01'))

    def check(self, *records):
        self.entries.parent.mkdir(parents=True, exist_ok=True)
        self.entries.write_text(''.join(json.dumps(r) + '\n' for r in records), encoding='utf-8')
        valid = subprocess.run([sys.executable, '-B', str(lw.SCRIPTS / 'schemas.py'), 'entries', str(self.entries)],
                               capture_output=True, text=True)
        self.assertEqual(valid.returncode, 0, valid.stdout + valid.stderr)
        done = subprocess.run([sys.executable, '-B', str(lw.SCREEN), 'check', '--entries', str(self.entries),
                               '--close-id', lw.CLOSE_ID], capture_output=True, text=True,
                              env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
        return done.returncode, done.stdout + done.stderr

    def test_an_approved_request_passes(self):
        screened, approved, sending = self.lines(by='agent')
        code, text = self.check(screened, approved, sending)
        self.assertEqual(code, 0, text)

    def test_a_request_with_no_approval_before_it_fails(self):
        screened, approved, sending = self.lines(by='agent')
        other = dict(approved, close_id='%s@2026-10-18T10:00:00Z' % lw.SESSION)
        for name, records in (('none', (screened, sending)), ('after it', (screened, sending, approved)),
                              ('in another close', (other, screened, sending))):
            with self.subTest(approval=name):
                code, text = self.check(*records)
                self.assertEqual(code, 1, text)
                self.assertIn('no approval', text)

    def test_a_close_logged_before_approvals_is_named_and_not_failed(self):
        screened, _approved, sending = self.lines()
        code, text = self.check(screened, sending)
        self.assertEqual(code, 0, text)
        self.assertIn('logged before', text)


if __name__ == '__main__':
    unittest.main()
