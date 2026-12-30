#!/usr/bin/env python3
"""The draft reflection: what the assembler writes, the agent fills, the validator checks and the entries writer keeps.

The entry each draft item becomes is defined once, in `entries.schema.json` (the `entry` record); this module holds
only what a draft adds to it and the reads the three scripts share. A draft is one JSON document:

    {"close_id", "session", "date", "harness", "model",      the entry fields every item of the close shares
     "header": {...},                                       the header record's fields less `shows_none`
     "items": [{"number", "mode", "names": {"plain_name", "greek_name", "computing_term"}, "description",
                "evidence", "rule_that_should_have_fired", "counterweight", "destination"[, "workspace"]}],
     "shows_none": [{"row_ids", "statement"}],              the header's statements that rows show no conduct
     "close_entries": [{"workspace"}],                       optional: close-level entries, fed by no item
     "to_place": [<row id>], "unlabelled": [{"call_id", "reason"}]}   the assembler's notes for the agent

An item's verdict is not in the draft: the user gives it at confirmation, and it is written in the confirmation
record and in each entry. A blank string in a draft is a field the agent has still to write.

The roster is read from a folder in the published shape, `roster.json` (its stamp checked as the labeller checks
it): each failure mode's and virtue's id, its three names and, for a virtue, its inspection surface.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import labeller  # noqa: E402
import schemas  # noqa: E402

NAME_KEYS = ('plain_name', 'greek_name', 'computing_term')
FOOTER_TEXT = ('rule_that_should_have_fired', 'counterweight', 'destination')
# The entry fields a draft holds once for the close, and the ones the entries writer sets.
DRAFT_LEVEL = ('session', 'date', 'harness', 'model')
RECORD_KEYS = ('record', 'close_id', 'entry_id')
FAILURE_MODE = 'failure mode'
VIRTUE = 'virtue'


class DraftError(Exception):
    """A draft or a roster could not be read."""


def entry_keys():
    """The entry record's keys, read from the schema, their one home."""
    return list(schemas.load('entries')['$defs']['entry']['properties'])


def item_keys():
    """The entry keys an item carries for itself: the entry's keys less the close's and the writer's."""
    return [key for key in entry_keys() if key not in RECORD_KEYS and key not in DRAFT_LEVEL]


def close_session(close_id):
    """The session part of a close id (`<session>@<time>`)."""
    return close_id.rsplit('@', 1)[0]


def close_date(close_id):
    """The calendar date of the close id's time."""
    return close_id.rsplit('@', 1)[1][:10]


def read(path):
    """The draft document at `path`."""
    try:
        value = schemas.read_json(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise DraftError('the draft %s could not be read as JSON: %s' % (path, exc))
    if not isinstance(value, dict) or not isinstance(value.get('items'), list):
        raise DraftError('the draft %s is not a JSON object holding an items list' % path)
    return value


def write(path, draft):
    Path(path).write_text(json.dumps(draft, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')


def read_roster(folder=None):
    """{id: {'kind': 'failure mode' or 'virtue', the three names, 'inspection_surface'}} from a published roster."""
    try:
        labeller.read_roster(folder)
    except labeller.RosterError as exc:
        raise DraftError(str(exc))
    path = Path(folder or labeller.ROSTER_FOLDER) / labeller.ROSTER_FILE
    data = json.loads(path.read_text(encoding='utf-8'))
    found = {}
    for key, kind in (('failure_modes', FAILURE_MODE), ('virtues', VIRTUE)):
        for entry in data.get(key) or []:
            if isinstance(entry, dict) and isinstance(entry.get('id'), str):
                found[entry['id']] = dict({'kind': kind, 'inspection_surface': entry.get('inspection_surface')},
                                          **dict((name, entry.get(name)) for name in NAME_KEYS))
    return found


def label_lines(folder, session):
    """The session's newest label line for each call, in the subagent ledger's order; none where it has no file."""
    read, _why = labeller.session_lines(folder, session)
    if read is None:
        return []
    return labeller.newest_labels(read[2])
