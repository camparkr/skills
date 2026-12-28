#!/usr/bin/env python3
"""Say whether a session's work may go to an outside model, with the reason where it may not.

    import classification
    recorded, reason = classification.read(folder, session)

`folder` is the ledger folder and `session` the id of the session whose work would be sent, which need not be the one
running. The work may go only where `reason` is None, which is only where the ledger folder lets the session's
classification go. Otherwise `reason` says why the work is held, and `recorded` is the classification as read, or `none`
where none could be.

The `classification` setting in the ledger folder's config.json names the classification record: a path read against
the ledger folder, with ~ expanded. The record is JSON Lines, one change a line:

    {"session": <id>, "classification": <text>, "at": <ISO 8601 time with a UTC offset or Z>}

The classification in force is the one on the session's last line in the file, whatever times its lines carry: a clock
may step back between two changes, so a time does not show which came last. Where that line is dated after the read, the
work is held and no earlier line counts. A line for another session needs only to be JSON.

The `classifications_sent` setting in the same config.json lists the classifications that may go, each matched as exact
text, case included. With no such setting only `public` may go. An empty list, or a setting that is not a list of texts,
lets nothing go.

Every call reads both files afresh and keeps nothing, so several threads may call at once. This module writes nothing
and sends nothing: the caller records the answer. It has no command line. Standard library only, and ledger.py.
"""

import datetime
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import ledger  # noqa: E402

SETTING = 'classification'
SENT = 'classifications_sent'
PUBLIC = 'public'
NONE = 'none'
UNRECORDED = 'unrecorded'
NOT_CONFIGURED = 'held: no classification source is configured'
CONFIG_UNREADABLE = "held: the ledger's config.json could not be read"
SESSION_UNKNOWN = 'held: the session is not known'
NO_RECORD = 'held: no classification record at the path configured'
RECORD_UNREADABLE = 'held: the classification record could not be read (%s)'
NONE_RECORDED = 'held: no classification is recorded for this session'
SENT_UNREADABLE = 'held: the classifications_sent setting could not be read'
CLASSIFIED = "held: the session's classification is %s"


def read(folder, session):
    """(the session's classification or `none`, None where its work may go or the reason it is held)."""
    config = Path(folder) / ledger.CONFIG_FILE
    if not config.is_file():
        # A broken link or a folder stands where the settings should be: there are settings, and they cannot be read.
        return NONE, CONFIG_UNREADABLE if os.path.lexists(str(config)) else NOT_CONFIGURED
    try:
        settings = json.loads(config.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        settings = None
    if not isinstance(settings, dict):
        return NONE, CONFIG_UNREADABLE
    named = settings.get(SETTING)
    if not isinstance(named, str) or not named.strip():
        return NONE, NOT_CONFIGURED
    if not isinstance(session, str) or session.startswith(UNRECORDED):
        return NONE, SESSION_UNKNOWN
    record = Path(folder) / os.path.expanduser(named)    # an absolute path replaces the folder
    if not record.is_file():
        return NONE, NO_RECORD
    recorded, problem = in_force(record, session)
    if problem:
        return NONE, RECORD_UNREADABLE % problem
    if recorded is None:
        return NONE, NONE_RECORDED
    allowed = settings.get(SENT, [PUBLIC])
    if not isinstance(allowed, list) or not all(isinstance(name, str) for name in allowed):
        return NONE, SENT_UNREADABLE
    return recorded, None if recorded in allowed else CLASSIFIED % recorded


def in_force(record, session):
    """(the classification in force for the session or None, what stopped the record being read or None)."""
    try:
        lines = record.read_text(encoding='utf-8').split('\n')
    except (OSError, UnicodeDecodeError) as exc:
        return None, type(exc).__name__
    # Taken once the file is read, so a line written just before the read is never taken as dated after it.
    moment = datetime.datetime.now(datetime.timezone.utc)
    dated, recorded = None, None
    for number, text in enumerate(lines, 1):
        if not text.strip():
            continue
        try:
            change = json.loads(text)
        except ValueError:
            return None, 'line %d is not JSON' % number
        if not isinstance(change, dict) or change.get('session') != session:
            continue
        if not isinstance(change.get('classification'), str):
            return None, 'line %d has no classification text' % number
        at = ledger.parse_time(change.get('at'))
        if at is None or at.utcoffset() is None:
            return None, 'line %d has no `at` with a UTC offset' % number
        dated, recorded = at, change['classification']
    if dated is None or dated > moment:
        return None, None
    return recorded, None
