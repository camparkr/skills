#!/usr/bin/env python3
"""Delete whole sessions' records: each session's failure ledger file and entries file.

    python3 delete_records.py --session <id> [--delete] [--config <file>]
    python3 delete_records.py --before <YYYY-MM-DD> [--delete] [--config <file>]

Without `--delete` it lists the files it would delete, and deletes nothing. `--session` chooses one session, matched to
its files as `rows.py` matches them; an id that names two sessions is refused. `--before` chooses every session last
written before the start of that day, in this machine's time zone. A session's date is the time of its last line, the
later one where it has both files.

The folders are the two the skill writes to: the failure ledger's, as `rows.py` finds it, and the entries files', as
`screen.py` finds it. A folder that only the config's `entries_folders` names is not read.

It deletes whole files and edits none. A file is deleted only where every line reads as a record of this skill, so
another skill's file in the same folder is kept, as is a damaged one. A link is kept, since deleting it would leave the
records it points to. `--before` keeps every file of a session it cannot date.

It prints one JSON line for each file listed or deleted, with its session and the time of its last line; one for each
file kept, with the reason; and a last line of what was done, what remains and what to do next.

Exit codes: 0, listed or deleted, or nothing matched; 1, the id names more than one session; 2, the command was wrong,
a folder could not be named, or a file could not be read or deleted; 3, done, but a file was kept.
"""

import argparse
import datetime
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import rows  # noqa: E402
import schemas  # noqa: E402
import screen  # noqa: E402

TIMES = ('at', 'minted_at', 'confirmed_at', 'amended_at')
REMAINS = ("subagent-ledger's records of the session and any copies it keeps; the capture's log, "
           'failure-capture.jsonl, which holds ids and no text; and any backup or copy made outside this skill')
LISTED = ('Nothing was deleted. Show the user this list. Only if they ask for these files to be deleted, run the same '
          'command with --delete.')
REBUILD = 'Tell the user to rebuild the dashboard (dashboard.py build): its page holds the deleted records until then.'
NOTHING = 'No file was deleted.'


class Ambiguous(Exception):
    """An id that names more than one session."""


def last_line(path, kinds):
    """(the time of the file's last line, None), or (None, why this command will not delete the file)."""
    if path.is_symlink():
        return None, 'it is a link, and deleting it would leave the records it points to'
    record = None
    for number, text in rows.lines_of(path.read_bytes()):
        try:
            record = schemas.read_json(text) if text is not None else None
        except ValueError:
            record = None
        if not isinstance(record, dict) or all(schemas.validate(record, kind) for kind in kinds):
            return None, 'line %d does not read as a record of this skill' % number
    if record is None:
        return None, 'it holds no record'
    return next((record[name] for name in TIMES if name in record), None) or record['close_id'].rsplit('@', 1)[1], None


def instant(time):
    """A record's UTC time as a datetime, without its fraction of a second."""
    return datetime.datetime.strptime(time[:19], '%Y-%m-%dT%H:%M:%S').replace(tzinfo=datetime.timezone.utc)


def by_session(paths):
    """The files in groups, one a session, their names matched by the reader's prefix rule."""
    groups = []
    for path in paths:
        mine = [g for g in groups if any(rows.same_session(path.stem, other.stem) for other in g)]
        groups = [g for g in groups if g not in mine] + [sum(mine, []) + [path]]
    return groups


def of_session(session, found):
    """{file: why it is kept, or None} for the one session an id names."""
    name = rows.file_name(session)[:-len('.jsonl')]
    chosen = [p for p in found if rows.same_session(p.stem, name)]
    names = sorted(set(p.stem for p in chosen))
    if not all(rows.same_session(a, b) for a in names for b in names):
        raise Ambiguous('that id names more than one session; give one in full: %s' % ', '.join(names))
    return dict((p, found[p][1]) for p in chosen)


def before(day, found):
    """{file: why it is kept, or None} for each session last written before a day, and each that cannot be dated."""
    chosen = {}
    for group in by_session(found):
        if any(found[p][1] for p in group):
            chosen.update((p, found[p][1] or 'another file of its session cannot be dated') for p in group)
        elif max(instant(found[p][0]) for p in group) < day:
            chosen.update((p, None) for p in group)
    return chosen


def run(args):
    # Neither folder is made where it is not there.
    folders = [rows.ledger_folder(config=args.config),
               screen.entries_file('any', config=args.config, make=False).parent]
    kinds = [schemas.load('failure-row'), schemas.load('entries')]
    paths = sorted(set(p for folder in folders for p in folder.glob('*.jsonl') if p.name != rows.CAPTURE_LOG))
    found = dict((p, last_line(p, kinds)) for p in paths)
    chosen = before(args.before, found) if args.session is None else of_session(args.session, found)
    count = 0
    for path, kept in sorted(chosen.items()):
        line = {'file': str(path), 'session': path.stem}
        if kept:
            print(json.dumps(dict(line, kept=kept), ensure_ascii=False))
            continue
        if args.delete:
            path.unlink()
        count += 1
        print(json.dumps(dict(line, last_line=found[path][0]), ensure_ascii=False))
    print(json.dumps({'deleted': args.delete and count > 0, 'files': count, 'files_kept': len(chosen) - count,
                      'remains': REMAINS, 'next': NOTHING if not count else REBUILD if args.delete else LISTED},
                     ensure_ascii=False))
    return 3 if any(chosen.values()) else 0


def a_day(text):
    """The start of a day in this machine's time zone."""
    return datetime.datetime.strptime(text, '%Y-%m-%d').astimezone()


def an_id(text):
    if not text:
        raise ValueError('no session was given')
    return text


def main(argv=None):
    parser = argparse.ArgumentParser(prog='delete_records.py', description="Delete whole sessions' records.")
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument('--session', type=an_id)
    choice.add_argument('--before', type=a_day, metavar='YYYY-MM-DD')
    parser.add_argument('--delete', action='store_true')
    parser.add_argument('--config')
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    try:
        return run(args)
    except Ambiguous as exc:
        print('delete_records.py: refused: %s' % exc, file=sys.stderr)
        return 1
    except (rows.ReadFailed, screen.ScreenRefused, OSError) as exc:
        print('delete_records.py: cannot run: %s' % exc, file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
