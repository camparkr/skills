"""Checks C-1 to C-9: the classification reader, `skill/scripts/classification.py`, called directly.

A script that sends work to an outside model asks the reader first. The reader answers with the session's
classification, and with the reason the work may not go, which is None only where the ledger folder lets that
classification go: `public`, or those its `classifications_sent` setting lists.

  C-1  public: the work may go
  C-2  sensitive: held, with the classification in the reason
  C-3  no classification can be read: `none`, with the reason for each case, in the order the cases are tested. The
       empty record and another session's line are among them
  C-4  `Public`: held; the comparison does not ignore case
  C-5  several lines for the session: the last in the file counts, whatever times the lines carry; dated after the
       read, it holds the work, and no earlier line counts
  C-6  the record's path is read against the ledger folder, with ~ expanded, whatever the working folder
  C-7  the record and config.json are left as they were, and nothing is added beside them
  C-8  a classification `classifications_sent` lists may go, and no other; with no such setting only `public` may go,
       and with an empty list none may
  C-9  a `classifications_sent` that is not a list of texts lets nothing go

Each check writes its own classification record in its scratch folder and names it through the `classification` setting
of its own ledger folder's config.json. The reader is imported at each call, so where it is missing each check fails
by itself. No check calls a live service.

Run from the skill's folder:  python3 -m unittest discover -s tests
"""

import datetime
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / 'skill' / 'scripts'
SESSION = 'c1a55c1a-0000-4000-8000-00000000c1a5'
OTHER_SESSION = SESSION[:-1] + '6'                    # the likeness: only the last character differs
UNRECORDED = 'unrecorded (no session id was given)'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

# The reasons, word for word.
NOT_CONFIGURED = 'held: no classification source is configured'
CONFIG_UNREADABLE = "held: the ledger's config.json could not be read"
SESSION_UNKNOWN = 'held: the session is not known'
NO_RECORD = 'held: no classification record at the path configured'
RECORD_UNREADABLE = 'held: the classification record could not be read (%s)'
NONE_RECORDED = 'held: no classification is recorded for this session'
SENT_UNREADABLE = 'held: the classifications_sent setting could not be read'
CLASSIFIED = "held: the session's classification is %s"


def stamp(hours, offset=0):
    """The time `hours` from now, written with a UTC offset of `offset` hours."""
    zone = datetime.timezone(datetime.timedelta(hours=offset))
    return (datetime.datetime.now(zone) + datetime.timedelta(hours=hours)).isoformat()


def line(classification, at=None, session=SESSION):
    """One change of a session's classification, an hour ago unless `at` says otherwise."""
    return {'session': session, 'classification': classification, 'at': stamp(-1) if at is None else at}


class ClassificationReader(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='classification-test-'))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.ledger = self.tmp / 'ledger'
        self.ledger.mkdir()
        self.config = self.ledger / 'config.json'
        self.record = self.tmp / 'sessions.jsonl'

    def configure(self, **settings):
        self.config.write_text(json.dumps(dict({'fields': 'all'}, **settings)), encoding='utf-8')

    def write(self, *lines):
        """The record holding `lines`, each an object or raw text, and the setting that names it."""
        self.record.write_text(''.join((item if isinstance(item, str) else json.dumps(item)) + '\n'
                                       for item in lines), encoding='utf-8')
        self.configure(classification=str(self.record))

    def read(self, session=SESSION):
        import classification
        return classification.read(self.ledger, session)

    def test_c1_public_may_go(self):
        self.write(line('public'))
        self.assertEqual(self.read(), ('public', None))

    def test_c2_sensitive_is_held(self):
        self.write(line('sensitive'))
        self.assertEqual(self.read(), ('sensitive', CLASSIFIED % 'sensitive'))

    def test_c3_no_config_file(self):
        self.assertEqual(self.read(), ('none', NOT_CONFIGURED))

    def test_c3_config_that_cannot_be_read(self):
        for name, data in (('not JSON', b'{"classification": '), ('not an object', b'["classification"]'),
                           ('not UTF-8', b'{"classification": "\xff"}')):
            with self.subTest(name):
                self.config.write_bytes(data)
                self.assertEqual(self.read(), ('none', CONFIG_UNREADABLE))

    def test_t9_a_config_that_is_a_broken_link_or_a_folder_could_not_be_read(self):
        self.assertEqual(self.read(), ('none', NOT_CONFIGURED), 'absent')
        self.config.mkdir()
        folder = self.read()
        self.config.rmdir()
        try:
            self.config.symlink_to(self.tmp / 'nothing-there.json')
        except OSError as exc:    # Windows lets only some accounts make a link
            link = 'no link could be made: %s' % exc
        else:
            link = self.read()
        with self.subTest('a folder'):
            self.assertEqual(folder, ('none', CONFIG_UNREADABLE))
        with self.subTest('a broken link'):
            if isinstance(link, str):
                self.skipTest(link)
            self.assertEqual(link, ('none', CONFIG_UNREADABLE))

    def test_c3_no_setting(self):
        self.configure()
        self.assertEqual(self.read(), ('none', NOT_CONFIGURED))
        for value in ('', '  ', None, 7, ['sessions.jsonl']):
            with self.subTest(value=value):
                self.configure(classification=value)
                self.assertEqual(self.read(), ('none', NOT_CONFIGURED))

    def test_c3_unrecorded_session(self):
        self.write(line('public', session=UNRECORDED))
        for session in (UNRECORDED, None):
            with self.subTest(session=session):
                self.assertEqual(self.read(session), ('none', SESSION_UNKNOWN))

    def test_c3_no_file_at_the_path(self):
        for name, path in (('nothing there', self.record), ('a folder', self.tmp)):
            with self.subTest(name):
                self.configure(classification=str(path))
                self.assertEqual(self.read(), ('none', NO_RECORD))

    def test_c3_record_that_cannot_be_read(self):
        no_text = 'line 2 has no classification text'
        no_offset = 'line 2 has no `at` with a UTC offset'
        without_at = line('public')
        del without_at['at']
        for name, second, what in (
                ('not JSON', 'public', 'line 2 is not JSON'),
                ('classification missing', {'session': SESSION, 'at': stamp(-1)}, no_text),
                ('classification not text', line(1), no_text),
                ('at missing', without_at, no_offset),
                ('at not a time', line('public', at='yesterday'), no_offset),
                ('at with no offset', line('public', at='2026-12-01T09:00:00'), no_offset)):
            with self.subTest(name):
                self.write(line('public'), second)
                self.assertEqual(self.read(), ('none', RECORD_UNREADABLE % what))
        with self.subTest('not UTF-8'):
            self.record.write_bytes(b'\xff\n')
            self.assertEqual(self.read(), ('none', RECORD_UNREADABLE % 'UnicodeDecodeError'))

    def test_c3_another_session_s_line_is_not_checked(self):
        self.write({'session': OTHER_SESSION}, line('public'))
        self.assertEqual(self.read(), ('public', None))

    def test_c3_empty_record(self):
        self.write()
        self.assertEqual(self.read(), ('none', NONE_RECORDED))

    def test_c3_likeness_another_session_s_line(self):
        self.write(line('public', session=OTHER_SESSION))
        self.assertEqual(self.read(), ('none', NONE_RECORDED))

    def test_c3_line_dated_after_the_read(self):
        self.write(line('public', at=stamp(1)))
        self.assertEqual(self.read(), ('none', NONE_RECORDED))

    def test_c3_the_first_case_that_applies_gives_the_reason(self):
        self.configure()
        self.assertEqual(self.read(UNRECORDED), ('none', NOT_CONFIGURED))
        self.configure(classification=str(self.record))
        self.assertEqual(self.read(UNRECORDED), ('none', SESSION_UNKNOWN))

    def test_c4_another_case_is_held(self):
        self.write(line('Public'))
        self.assertEqual(self.read(), ('Public', CLASSIFIED % 'Public'))

    def test_c5_the_session_s_last_line_counts(self):
        answers = {'public': ('public', None), 'sensitive': ('sensitive', CLASSIFIED % 'sensitive')}
        for first, last in (('public', 'sensitive'), ('sensitive', 'public')):
            with self.subTest('the last line has the earlier time', last=last):
                self.write(line(first, at=stamp(-1, 11)), line(last, at=stamp(-2).replace('+00:00', 'Z')))
                self.assertEqual(self.read(), answers[last])
        with self.subTest('the last line is dated after the read'):
            self.write(line('public'), line('sensitive', at=stamp(1)))
            self.assertEqual(self.read(), ('none', NONE_RECORDED))

    def test_c6_the_path_is_read_against_the_ledger_folder(self):
        self.write(line('public'))
        # One level deeper than the ledger folder, so the relative path names no record from here.
        elsewhere = self.tmp / 'elsewhere' / 'deeper'
        elsewhere.mkdir(parents=True)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(str(elsewhere))
        # Windows reads USERPROFILE where the others read HOME.
        with mock.patch.dict(os.environ, {'HOME': str(self.tmp), 'USERPROFILE': str(self.tmp)}):
            for path in ('../sessions.jsonl', '~/sessions.jsonl'):
                with self.subTest(path=path):
                    self.configure(classification=path)
                    self.assertEqual(self.read(), ('public', None))

    def test_c7_the_reader_changes_nothing(self):
        for classification in ('public', 'sensitive'):
            with self.subTest(classification=classification):
                self.write(line(classification))
                before = self.contents()
                self.assertEqual(self.read()[0], classification)
                self.assertEqual(self.contents(), before)

    def write_with_sent(self, classification, sent):
        """One line for the session, and a setting that lists the classifications that may go."""
        self.write(line(classification))
        self.configure(classification=str(self.record), classifications_sent=sent)

    def test_c8_a_listed_classification_may_go(self):
        for classification, sent, reason in (
                ('internal', ['public', 'internal'], None),
                ('public', ['public', 'internal'], None),
                ('client-confidential', ['public', 'internal'], CLASSIFIED % 'client-confidential'),
                ('internal', [], CLASSIFIED % 'internal')):
            with self.subTest(classification=classification, sent=sent):
                self.write_with_sent(classification, sent)
                self.assertEqual(self.read(), (classification, reason))
        with self.subTest('no setting'):
            self.write(line('internal'))
            self.assertEqual(self.read(), ('internal', CLASSIFIED % 'internal'))

    def test_c9_a_setting_that_is_not_a_list_of_texts_lets_nothing_go(self):
        for sent in ('public, internal', ['public', 'internal', 7]):
            with self.subTest(sent=sent):
                self.write_with_sent('internal', sent)
                self.assertEqual(self.read(), ('none', SENT_UNREADABLE))

    def contents(self):
        """Every path in the scratch folder, with the bytes of each file."""
        return {str(path): path.read_bytes() if path.is_file() else None for path in self.tmp.rglob('*')}


if __name__ == '__main__':
    unittest.main()
