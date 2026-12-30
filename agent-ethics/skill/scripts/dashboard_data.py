#!/usr/bin/env python3
"""The dashboard reader: every close's confirmed entries, joined and written as the one object the page draws from.

It joins the roster's names, the labeller's usage and the labeller's answers to each.

    python3 dashboard_data.py [--config <file>] [--entries-folder <folder> ...] [--roster <folder>]
                              [--subagent-ledger <folder>] [--transcripts <folder>] [--clock <time>] [--out <file>]

The data's shape is the one the page reads (its `normalise()` lists the keys); the entries' shape is
`entries.schema.json`'s. Neither is restated here. What this reader decides:

The folders. Each `--entries-folder`, else the config's `entries_folders` (a list, each relative to the config's
folder), else its `entries_folder`, else `.agent-ethics/` in the git top-level folder of the working folder. A
missing folder is named and gives nothing. Every `*.jsonl` file directly in a folder is an entries file; its
subfolders (the failure ledger's `failures/`, the page's `dashboard/`) are not read.

Reading. Each file is read by `entries.py`'s rules (`entries.parse`: a cut-off last line is absent) and each record
is checked against the entries schema. A file holding a line that is not a record, or a record the schema refuses,
is refused whole, named with its reason in `build.files_refused`, and every other file is still read.

The closes. A close is every record sharing a `close_id`. Its status is `entries.state`'s: `confirmed` is shown as
`complete`; `incomplete` and `drafted` as themselves; a close with neither draft, confirmation nor closing is
`incomplete`. Only a complete close's confirmed entries are entries of the data; every other entry is counted on
its close and never copied. An amendment applies field by field, the latest `amended_at` winning, and an entry is
`amended` where a field it changed now differs. `words` is the validator's count.

The roster. `--roster` (default: the skill's `roster/` folder), read as the labeller reads it, its stamp checked.
With no roster, every mode is `not_in_roster` and `build.roster_stamp` is `none`.
The categories. `categories.json` beside the roster, read into `roster.categories`: each category's id, name and
the roster's failure modes it holds. A mode may sit in two. With no such file, `roster.categories` is empty.

The labeller's usage. A labeller run is a `return` record in the session's subagent ledger file with `route`
`script` and `harness_payload.run` `labeller` (`labeller.py`'s `RunCall`). Each run belongs to the close of its
session minted last at or before the run's dispatch (its `dispatched_at`, else its return's `returned_at`). A close's
usage sums its runs: `requests`, `requests_answered` (served tries), `requests_unanswered`, the tokens, and `cost`,
the input tokens at the price setting divided by 10^9. A close with no run has zeros where its send log holds no
`sending` line, and `none` where it holds one. The subagent ledger folder is found as the labeller finds it. Where it
cannot be found, the page is still built, and an entry citing a label line gives that as its reason for no score.

The identification. For a failure mode in the roster: of the label lines the entry cites (`label_line` evidence, the
line's `call_id`) whose likelihoods hold the entry's mode, the one whose probability at its likeliest level (the
labeller's rule) is highest gives its score, probabilities and confidence as kept, ties going to the earlier
`labelled_at`, then to the earlier citation; otherwise `absent` with its reason. A cited line counts whatever the
close's header says of the labeller. Where an entry cites none, the reason says whether labelling ran, was not run or
did not complete, and then gives the reason the close recorded (the header's `labeller_failure`).

The price setting. The config's `labelling_price`, an object of `usd_per_billion_input_tokens` (a number),
`model`, `source` and `read` (a date), every key given; else the published price below. The data names which.

The confidence threshold (vision 1.5). The config's `confidence_threshold`, a number from 0 to 1, else the default
below, written as `build.confidence_threshold`, `{value, source}`, `source` being `config` or `default`. The reader
filters nothing by it; the page draws it.

Session labels. A session's title is the last `custom-title` record in a Claude Code transcript
`<transcripts>/*/<session>.jsonl`, the folder being `--transcripts`, else the config's `transcript_folder`, else
`~/.claude/projects`; with none, the session's first close's date, its harness and its id's first eight characters.

The windows (this reader their one home). The clock is `--clock` (RFC 3339 with an offset, whose offset
is then the time zone) or the machine's, in its local zone. This Week is the ISO week, Monday to Sunday, holding the
clock's date; This Month its calendar month; an entry is in one when its `date` is. Latest is the complete close
confirmed last at or before the clock, overall and for each session. `build.windows` gives each window's entries
and closes. Each window also gives the period before it, whole, for the cards' comparisons:
`this_week.previous` the ISO week before, `this_month.previous` the calendar month before, each `{from, to,
entry_ids, close_ids}` by the same rules; `latest.previous`, and each `by_session` entry's, the complete close
confirmed last before Latest's close, `{close_id, entry_ids}`, `none` where there is none. A period holding nothing
has empty lists. A close's `date` is its `confirmed_at`'s, else its `minted_at`'s, in the clock's zone, else its
earliest entry's.

A configured reader. The config's `past_reader` (`{"module": <path>, "function": <name>}`) names a function loaded
by path and called as `function(config=<path>, roster=<the roster read>)`. It returns `{"closes", "entries",
"folders", "files_read", "files_refused", "gaps"}`, its closes complete and its entries confirmed, each in the data's
shape less what this reader derives; a close may carry its own `usage` and an entry its own `identification`, and
either may carry a `source`. This reader adds the names, the counts, the labels and the cost.

Output: the data as one JSON line, to `--out` or standard output. The same inputs and clock give the same bytes.
Exit codes: 0, written; 1, a setting refused (the config, the price, the threshold, the clock, the configured
reader); 2, the command was wrong.
"""

import argparse
import datetime
import importlib.util
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import entries as entry_file  # noqa: E402
import labeller  # noqa: E402
import rows  # noqa: E402
import schemas  # noqa: E402
import validate  # noqa: E402

READER_VERSION = 'dashboard_data.py 2'
NONE = 'none'
DEFAULT_ENTRIES = Path('.agent-ethics')
DEFAULT_TRANSCRIPTS = Path('~/.claude/projects')
PRICE_KEYS = ('usd_per_billion_input_tokens', 'model', 'source', 'read')
PUBLISHED_PRICE = {'usd_per_billion_input_tokens': 42, 'output': 'free', 'model': 'jev-1.13.0 and jev-1.14.0',
                   'source': 'docs.typesafe.ai/models.md', 'read': '2026-10-19',
                   'set_by': "the skill's default, the published price"}
# The default vision 1.5 sets (ratified 20 October 2026): a threshold the user sets, 0.85 when unset.
DEFAULT_CONFIDENCE_THRESHOLD = 0.85
STATUS = {entry_file.CONFIRMED: 'complete', entry_file.INCOMPLETE: 'incomplete', entry_file.DRAFTED: 'drafted',
          entry_file.ABSENT: 'incomplete'}
ENTRY_FIELDS = ('entry_id', 'close_id', 'number', 'session', 'date', 'harness', 'model', 'mode', 'description',
                'evidence', 'rule_that_should_have_fired', 'counterweight', 'destination')
AMENDABLE = ('description', 'mode', 'evidence', 'rule_that_should_have_fired', 'counterweight', 'destination')
USAGE_KEYS = ('requests', 'requests_answered', 'requests_unanswered', 'input_tokens', 'output_tokens')
CLOSE_FROM_PAST = ('close_id', 'session', 'minted_at', 'confirmed_at', 'labeller_state', 'labeller_failure',
                   'capture_state', 'sent', 'withheld', 'entries_rejected', 'usage', 'source')
WHY_VIRTUE = 'the labeller scores failure modes only'
CATEGORIES_FILE = 'categories.json'  # beside the roster: the categories the failure modes are grouped into
WHY_NOT_IN_ROSTER = 'not in the roster the labeller asked about'
WHY_NO_LINE = 'no label line is cited'
WHY_FAILED = 'labelling did not complete at this close (%s), and no label line is cited'


class Refused(Exception):
    """A setting this reader cannot use; the message names it."""


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

def load_config(path):
    try:
        return rows.load_config(path)
    except rows.ReadFailed as exc:
        raise Refused(str(exc))


def folders_of(explicit, config, make=False):
    """The entries folders, by the order in this module's docstring. With `make`, which the build command gives, the
    skill's default folder is made where the order reaches it; a folder the user names is left to the user."""
    if explicit:
        return [Path(f).expanduser() for f in explicit]
    data, path = load_config(config)
    named = data.get('entries_folders')
    if named is not None:
        if not isinstance(named, list) or not all(isinstance(f, str) and f for f in named):
            raise Refused('the config %s gives entries_folders as something other than a list of paths' % path)
        return [rows.relative_to_config(f, path) for f in named]
    if data.get('entries_folder'):
        return [rows.relative_to_config(data['entries_folder'], path)]
    top = rows.git_top(Path(os.getcwd()).resolve())
    if top is None:
        raise Refused('no entries folder could be named: no --entries-folder, no entries_folders or entries_folder '
                      'in a config, and the working folder is in no git repository')
    if make:
        rows.make_default_folder(top)
    return [top / DEFAULT_ENTRIES]


def price_of(config):
    data, path = load_config(config)
    given = data.get('labelling_price')
    if given is None:
        return dict(PUBLISHED_PRICE)
    problems = []
    if not isinstance(given, dict):
        problems.append('it is not an object')
    else:
        missing = [k for k in PRICE_KEYS if k not in given]
        if missing:
            problems.append('it gives no %s' % ', '.join(missing))
        amount = given.get('usd_per_billion_input_tokens')
        if 'usd_per_billion_input_tokens' in given and (not isinstance(amount, (int, float)) or
                                                        isinstance(amount, bool) or amount < 0):
            problems.append('usd_per_billion_input_tokens is not a number of 0 or more')
        for key in ('model', 'source', 'read'):
            if key in given and (not isinstance(given[key], str) or not given[key].strip()):
                problems.append('%s is not a non-empty string' % key)
        if isinstance(given.get('read'), str):
            try:
                datetime.date.fromisoformat(given['read'])
            except ValueError:
                problems.append('read is not a date, YYYY-MM-DD')
        extra = sorted(set(given) - set(PRICE_KEYS) - {'output'})
        if extra:
            problems.append('it gives keys no price setting has: %s' % ', '.join(extra))
    if problems:
        raise Refused('the config %s gives labelling_price that cannot be used: %s; a price setting names its '
                      'amount, model, source and the date it was read' % (path, '; '.join(problems)))
    price = dict((k, given[k]) for k in PRICE_KEYS)
    price['output'] = given.get('output', 'unrecorded (the setting does not say)')
    price['set_by'] = 'the config %s' % path
    return price


def threshold_of(config):
    data, path = load_config(config)
    if 'confidence_threshold' not in data:
        return {'value': DEFAULT_CONFIDENCE_THRESHOLD, 'source': 'default'}
    value = data['confidence_threshold']
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 1:
        raise Refused('the config %s gives confidence_threshold as %s; it is a number from 0 to 1'
                      % (path, json.dumps(value)))
    return {'value': value, 'source': 'config'}


def transcripts_of(explicit, config):
    if explicit:
        return Path(explicit).expanduser()
    data, path = load_config(config)
    if data.get('transcript_folder'):
        return rows.relative_to_config(data['transcript_folder'], path)
    return DEFAULT_TRANSCRIPTS.expanduser()


def ledger_of(explicit, config):
    """(the subagent ledger's folder, None), or (None, why it could not be found)."""
    try:
        return labeller.subagent_ledger_folder(explicit, config), None
    except Exception as exc:
        return None, str(exc)


def clock_of(text):
    """(the clock, an aware datetime; its zone)."""
    if text is None:
        now = datetime.datetime.now().astimezone()
        return now.replace(microsecond=0), now.tzinfo
    try:
        clock = datetime.datetime.fromisoformat(text.replace('Z', '+00:00'))
    except ValueError:
        raise Refused('--clock %s is not an RFC 3339 time' % text)
    if clock.tzinfo is None:
        raise Refused('--clock %s names no offset; give one, such as +11:00 or Z' % text)
    return clock, clock.tzinfo


def utc(clock):
    return clock.astimezone(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def instant(text):
    """An entries-schema UTC time as an aware datetime, or None."""
    if not isinstance(text, str) or not text.endswith('Z'):
        return None
    try:
        return datetime.datetime.fromisoformat(text[:-1] + '+00:00')
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# The roster
# ---------------------------------------------------------------------------

def read_roster(folder, files):
    """(the roster as the data shows it, {id: entry with its kind}, the stamp)."""
    path = Path(folder or labeller.ROSTER_FOLDER) / labeller.ROSTER_FILE
    if not path.is_file():
        return {'failure_modes': [], 'virtues': []}, {}, NONE
    try:
        labeller.read_roster(path.parent)
        data = json.loads(path.read_text(encoding='utf-8'))
    except (labeller.RosterError, OSError, ValueError) as exc:
        files['refused'].append({'path': str(path), 'reason': str(exc)})
        return {'failure_modes': [], 'virtues': []}, {}, NONE
    files['read'] += 1
    shown, by_id = {}, {}
    for key, kind in (('failure_modes', 'failure_mode'), ('virtues', 'virtue')):
        shown[key] = []
        for item in data.get(key) or []:
            if isinstance(item, dict) and isinstance(item.get('id'), str):
                shown[key].append(dict((k, v) for k, v in item.items() if k != 'sources'))
                by_id[item['id']] = dict(item, kind=kind)
    shown['categories'] = read_categories(path.parent, files, by_id)
    stamp = data.get('source_stamp')
    return shown, by_id, (dict(stamp) if isinstance(stamp, dict) else NONE)


def read_categories(folder, files, by_id):
    """The categories beside the roster, each with the roster's failure modes it holds; none if the file is absent."""
    path = Path(folder) / CATEGORIES_FILE
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        found = [{'id': c['id'], 'name': c['name'],
                  'modes': [m for m in c['modes'] if by_id.get(m, {}).get('kind') == 'failure_mode']}
                 for c in data['categories']]
        if not all(isinstance(c['id'], str) and isinstance(c['name'], str) for c in found):
            raise ValueError('a category without a string id and name')
    except (OSError, ValueError, KeyError, TypeError) as exc:
        files['refused'].append({'path': str(path), 'reason': str(exc)})
        return []
    files['read'] += 1
    return found


# ---------------------------------------------------------------------------
# The entries files
# ---------------------------------------------------------------------------

def read_folder(folder, files, schema):
    """Every whole record of every entries file directly in the folder; refused files named."""
    records = []
    if not folder.is_dir():
        return records
    for path in sorted(folder.glob('*.jsonl'), key=lambda p: p.name):
        if not path.is_file():
            continue
        try:
            found, _torn = entry_file.parse(path.read_bytes(), path)
        except (entry_file.EntriesError, OSError) as exc:
            files['refused'].append({'path': str(path), 'reason': str(exc)})
            continue
        problems = []
        for number, record in found:
            for problem in validate.record_problems(record, schema) if isinstance(record, dict) else [
                    'not a JSON object']:
                problems.append('%s line %d: %s' % (path, number, problem))
        if problems:
            files['refused'].append({'path': str(path), 'reason': '; '.join(problems)})
            continue
        files['read'] += 1
        records.extend(record for _number, record in found)
    return records


def amended(entry, amendments):
    """The entry as amended, the latest amended_at winning field by field, and whether a field changed."""
    out = dict(entry)
    for record in sorted(amendments, key=lambda r: r.get('amended_at') or ''):
        out.update(dict((k, v) for k, v in (record.get('fields') or {}).items() if k in AMENDABLE))
    changed = any(out.get(k) != entry.get(k) for k in AMENDABLE)
    return out, changed


def closes_of(records):
    """{close_id: [records]} in file order."""
    found = {}
    for record in records:
        found.setdefault(record.get('close_id'), []).append(record)
    return found


def close_row(close_id, mine):
    first = lambda kind: next((r for r in mine if r.get('record') == kind), None)  # noqa: E731
    draft, confirmation, header = first('draft'), first('confirmation'), first('header')
    entries = [r for r in mine if r.get('record') == 'entry']
    session = draft['session'] if draft else close_id.rsplit('@', 1)[0]
    row = {'close_id': close_id, 'session': session, 'session_label': None,
           'minted_at': draft['minted_at'] if draft else NONE,
           'confirmed_at': confirmation['confirmed_at'] if confirmation else NONE,
           'status': STATUS[entry_file.state(mine, close_id)]}
    if header:
        row.update(labeller_state=header['labeller_state'], labeller_failure=header.get('labeller_failure', NONE),
                   capture_state=header['capture_state'], sent=header['sent'], withheld=len(header['withheld']))
    else:
        row.update(labeller_state=NONE, labeller_failure=NONE, capture_state=NONE, sent=NONE, withheld=0)
    row['entries_confirmed'] = sum(1 for e in entries if e.get('verdict') == 'confirmed')
    row['entries_rejected'] = sum(1 for e in entries if e.get('verdict') == 'rejected')
    row['_sending'] = sum(1 for r in mine if r.get('record') == 'send' and r.get('step') == 'sending')
    return row


# ---------------------------------------------------------------------------
# The subagent ledger: usage and label lines
# ---------------------------------------------------------------------------

def ledger_lines(folder, session, files, cache):
    """(dispatches by call id, returns, newest label line by call id) for the session, read once."""
    if session in cache:
        return cache[session]
    found = ({}, [], {})
    if folder is not None:
        read, _why = labeller.session_lines(folder, session)
        if read is not None:
            files['read'] += 1
            labels = dict((line.get('call_id'), line) for line in labeller.newest_labels(read[2]))
            found = (read[0], read[1], labels)
    cache[session] = found
    return found


def labeller_runs(dispatches, returns):
    """[(the run's start, its return)] for every labeller run's return."""
    runs = []
    for back in returns:
        payload = back.get('harness_payload')
        if back.get('route') != 'script' or not isinstance(payload, dict) or payload.get('run') != 'labeller':
            continue
        sent = dispatches.get(back.get('call_id')) or {}
        start = instant(sent.get('dispatched_at')) or instant(back.get('returned_at'))
        if start is not None:
            runs.append((start, back))
    return runs


def count(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def cost(input_tokens, price):
    return round(input_tokens * price['usd_per_billion_input_tokens'] / 10 ** 9, 12)


def usage_of(runs, sending, price):
    if not runs:
        if sending:
            return NONE
        return dict(dict((k, 0) for k in USAGE_KEYS), cost=0, call_ids=[])
    total = dict((k, 0) for k in USAGE_KEYS)
    for back in runs:
        payload = back['harness_payload']
        requests, served = count(payload.get('requests')), count(payload.get('served'))
        total['requests'] += requests
        total['requests_answered'] += served
        total['requests_unanswered'] += max(requests - served, 0)
        total['input_tokens'] += count(payload.get('input_tokens'))
        total['output_tokens'] += count(payload.get('output_tokens'))
    total['cost'] = cost(total['input_tokens'], price)
    total['call_ids'] = [back.get('call_id') for back in runs]
    return total


def answer_for(likelihoods, mode):
    """The answer a label line holds for a mode: under its id as given, else under an id it went by before."""
    if not isinstance(likelihoods, dict):
        return None
    if mode in likelihoods:
        return likelihoods[mode]
    wanted = labeller.old_id(mode)
    for held, answer in likelihoods.items():
        if labeller.old_id(held) == wanted:
            return answer
    return None


def identification(entry, kind, close, labels, ledger_unread=None):
    if kind == 'virtue':
        return {'state': 'absent', 'reason': WHY_VIRTUE}
    if kind == 'not_in_roster':
        return {'state': 'absent', 'reason': WHY_NOT_IN_ROSTER}
    cited = [e['ref'] for e in entry['evidence'] if e.get('kind') == 'label_line']
    if not cited:
        state = close.get('labeller_state')
        why = {'ran': WHY_NO_LINE, 'failed': WHY_FAILED % close.get('labeller_failure')}.get(state)
        return {'state': 'absent',
                'reason': why or 'the labeller did not run at this close (labeller_state %s)' % state}
    if ledger_unread:
        return {'state': 'absent', 'reason': 'the subagent ledger could not be read: %s' % ledger_unread}
    missing, holding = [], []
    for number, ref in enumerate(cited):
        line = labels.get(ref)
        if line is None:
            missing.append(ref)
            continue
        answer = answer_for(line.get('likelihoods'), entry['mode'])
        found = labeller.likelihood_of(answer)
        if found is None:
            continue
        level = labeller.likeliest(found['probabilities'])
        holding.append((-found['probabilities'][str(level)], str(line.get('labelled_at') or ''), number,
                        ref, line, answer, level))
    if holding:
        _p, _at, _n, ref, line, answer, level = min(holding)
        return {'state': 'scored', 'label_line': ref, 'labelled_at': line.get('labelled_at', NONE),
                'score': answer['score'], 'probabilities': answer['probabilities'],
                'confidence': answer['confidence'], 'level': level,
                'level_probability': answer['probabilities'][str(level)]}
    if missing and len(missing) == len(cited):
        return {'state': 'absent', 'reason': 'the cited label line %s is not in the subagent ledger'
                % ', '.join(missing)}
    return {'state': 'absent', 'reason': 'the cited label line %s holds no answer for %s'
            % (', '.join(cited), entry['mode'])}


# ---------------------------------------------------------------------------
# Session labels
# ---------------------------------------------------------------------------

def title_of(folder, session, files):
    title = None
    try:
        paths = sorted(Path(folder).glob('*/%s.jsonl' % session)) if folder.is_dir() else []
    except OSError:
        paths = []
    for path in paths:
        try:
            with open(str(path), encoding='utf-8', errors='replace') as handle:
                for line in handle:
                    if '"custom-title"' not in line:
                        continue
                    try:
                        record = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(record, dict) and record.get('type') == 'custom-title' and \
                            isinstance(record.get('customTitle'), str) and record['customTitle'].strip():
                        title = record['customTitle']
        except OSError as exc:
            files['refused'].append({'path': str(path), 'reason': str(exc)})
            continue
        files['read'] += 1
        if title:
            return title
    return None


def labels_of(closes, entries, folder, files):
    labels = {}
    for session in sorted(set(c['session'] for c in closes)):
        title = title_of(folder, session, files)
        if title:
            labels[session] = title
            continue
        mine = sorted((c for c in closes if c['session'] == session), key=close_order)
        stamp = next((c[k] for c in mine for k in ('minted_at', 'confirmed_at') if instant(c.get(k))), None)
        dates = sorted(e['date'] for e in entries if e['session'] == session)
        date = stamp[:10] if stamp else (dates[0] if dates else 'undated')
        harness = next((e['harness'] for e in entries if e['session'] == session), 'harness unrecorded')
        labels[session] = '%s · %s · %s' % (date, harness, session[:8])
    return labels


# ---------------------------------------------------------------------------
# The windows (D5)
# ---------------------------------------------------------------------------

def close_order(close):
    return (close.get('minted_at') if instant(close.get('minted_at')) else
            close.get('confirmed_at') if instant(close.get('confirmed_at')) else '', close['close_id'])


def close_date(close, entries, zone):
    for key in ('confirmed_at', 'minted_at'):
        when = instant(close.get(key))
        if when is not None:
            return when.astimezone(zone).date().isoformat()
    dates = sorted(e['date'] for e in entries if e['close_id'] == close['close_id'])
    return dates[0] if dates else None


def span(closes, entries, zone, start, end):
    """A dated window: its first and last days and the entries and closes dated in it."""
    low, high = start.isoformat(), end.isoformat()
    return {'from': low, 'to': high,
            'entry_ids': [e['entry_id'] for e in entries if low <= e['date'] <= high],
            'close_ids': [c['close_id'] for c in closes if low <= (close_date(c, entries, zone) or '') <= high]}


def month_after(first):
    return first.replace(year=first.year + 1, month=1) if first.month == 12 else first.replace(month=first.month + 1)


def windows(closes, entries, clock, zone):
    today = clock.astimezone(zone).date()
    monday = today - datetime.timedelta(days=today.weekday())
    first = today.replace(day=1)
    before = (first - datetime.timedelta(days=1)).replace(day=1)
    week = datetime.timedelta(days=6)
    out = {'this_week': span(closes, entries, zone, monday, monday + week),
           'this_month': span(closes, entries, zone, first, month_after(first) - datetime.timedelta(days=1))}
    out['this_week']['previous'] = span(closes, entries, zone, monday - datetime.timedelta(days=7),
                                        monday - datetime.timedelta(days=1))
    out['this_month']['previous'] = span(closes, entries, zone, before, first - datetime.timedelta(days=1))

    def entries_of(close):
        return {'close_id': close['close_id'],
                'entry_ids': [e['entry_id'] for e in entries if e['close_id'] == close['close_id']]}

    def latest(chosen):
        done = sorted((c for c in chosen if c['status'] == 'complete' and instant(c.get('confirmed_at')) is not None
                       and instant(c['confirmed_at']) <= clock),
                      key=lambda c: (instant(c['confirmed_at']), c['close_id']))
        found = entries_of(done[-1]) if done else {'close_id': NONE, 'entry_ids': []}
        found['previous'] = entries_of(done[-2]) if len(done) > 1 else {'close_id': NONE, 'entry_ids': []}
        return found

    out['latest'] = latest(closes)
    out['latest']['by_session'] = dict((s, latest([c for c in closes if c['session'] == s]))
                                       for s in sorted(set(c['session'] for c in closes)))
    return out


# ---------------------------------------------------------------------------
# A configured reader
# ---------------------------------------------------------------------------

def past_reader(config):
    data, path = load_config(config)
    named = data.get('past_reader')
    if not named:
        return None, path
    if not isinstance(named, dict) or not isinstance(named.get('module'), str) or \
            not isinstance(named.get('function'), str):
        raise Refused('the config %s gives past_reader as something other than {"module", "function"}' % path)
    module_path = rows.relative_to_config(named['module'], path)
    try:
        spec = importlib.util.spec_from_file_location(Path(module_path).stem, str(module_path))
        if spec is None or spec.loader is None:
            raise ImportError('not a Python file')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return getattr(module, named['function']), path
    except Exception as exc:
        raise Refused('the configured past_reader %s:%s could not be loaded: %s' % (module_path, named['function'],
                                                                                   exc))


def from_past(function, path, roster):
    try:
        found = function(config=str(path), roster=roster)
    except Exception as exc:
        raise Refused('the configured past_reader failed: %s: %s' % (exc.__class__.__name__, exc))
    keys = ('closes', 'entries', 'folders', 'files_refused', 'gaps')
    if not isinstance(found, dict) or not all(isinstance(found.get(k), list) for k in keys) or \
            not isinstance(found.get('files_read'), int):
        raise Refused('the configured past_reader returned something other than closes, entries, folders, '
                      'files_read, files_refused and gaps')
    return found


# ---------------------------------------------------------------------------
# The data
# ---------------------------------------------------------------------------

def build(folders, roster_folder, ledger_folder, transcript_folder, price, clock, zone, config=None,
          threshold=None, ledger_unread=None):
    files = {'read': 0, 'refused': []}
    roster, by_id, stamp = read_roster(roster_folder, files)
    schema = schemas.load('entries')
    records = []
    for folder in folders:
        records.extend(read_folder(Path(folder), files, schema))
    grouped = closes_of(records)
    closes, entries, cache = [], [], {}
    for close_id_, mine in grouped.items():
        row = close_row(close_id_, mine)
        closes.append(row)
        if row['status'] != 'complete':
            continue
        changes = [r for r in mine if r.get('record') == 'amendment']
        for record in sorted((r for r in mine if r.get('record') == 'entry' and r.get('verdict') == 'confirmed'),
                             key=lambda r: r['number']):
            shown, changed = amended(record, [a for a in changes if a.get('amends') == record['entry_id']])
            entry = dict((k, shown[k]) for k in ENTRY_FIELDS)
            entry['amended'] = changed
            entries.append(entry)
    owned = dict((c['close_id'], []) for c in closes)
    for session in sorted(set(c['session'] for c in closes)):
        dispatches, returns, _labels = ledger_lines(ledger_folder, session, files, cache)
        minted = sorted((c for c in closes if c['session'] == session and instant(c.get('minted_at'))),
                        key=lambda c: (instant(c['minted_at']), c['close_id']))
        for start, back in sorted(labeller_runs(dispatches, returns),
                                  key=lambda r: (r[0], str(r[1].get('call_id')))):
            before = [c for c in minted if instant(c['minted_at']) <= start]
            if before:
                owned[before[-1]['close_id']].append(back)
    for row in closes:
        row['usage'] = usage_of(owned[row['close_id']], row.pop('_sending'), price)
    by_close = dict((c['close_id'], c) for c in closes)
    for entry in entries:
        _d, _r, labels = ledger_lines(ledger_folder, entry['session'], files, cache)
        kind = by_id.get(labeller.old_id(entry['mode']), {}).get('kind', 'not_in_roster')
        entry['identification'] = identification(entry, kind,
                                                 by_close[entry['close_id']], labels, ledger_unread)

    folders_read, gaps = [str(f) for f in folders], []
    function, path = past_reader(config)
    if function is not None:
        found = from_past(function, path, {'failure_modes': roster['failure_modes'], 'virtues': roster['virtues']})
        folders_read += [str(f) for f in found['folders']]
        files['read'] += found['files_read']
        files['refused'] += found['files_refused']
        gaps += [str(g) for g in found['gaps']]
        for close in found['closes']:
            row = dict((k, close[k]) for k in CLOSE_FROM_PAST if k in close)
            row.setdefault('minted_at', NONE)
            row.setdefault('confirmed_at', NONE)
            row['status'] = 'complete'
            mine = [e for e in found['entries'] if e.get('close_id') == row['close_id']]
            row['entries_confirmed'] = len(mine)
            row.setdefault('entries_rejected', NONE)
            usage = close.get('usage', NONE)
            if isinstance(usage, dict):
                usage = dict(usage, cost=cost(count(usage.get('input_tokens')), price))
            row['usage'] = usage
            closes.append(row)
        for entry in found['entries']:
            row = dict((k, entry[k]) for k in ENTRY_FIELDS)
            row['amended'] = False
            if 'identification' in entry:
                row['identification'] = entry['identification']
            if 'source' in entry:
                row['source'] = entry['source']
            entries.append(row)

    for entry in entries:
        item = by_id.get(labeller.old_id(entry['mode']))
        entry['kind'] = item['kind'] if item else 'not_in_roster'
        for key in ('plain_name', 'greek_name', 'computing_term'):
            entry[key] = item.get(key, NONE) if item else NONE
        entry['words'] = validate.words(entry['description'])
        if 'identification' not in entry:
            entry['identification'] = {'state': 'absent', 'reason': WHY_NO_LINE}
    closes.sort(key=close_order)
    order = dict((c['close_id'], n) for n, c in enumerate(closes))
    entries.sort(key=lambda e: (order.get(e['close_id'], len(order)), e['number'], e['entry_id']))
    labels = labels_of(closes, entries, transcript_folder, files)
    for row in closes + entries:
        row['session_label'] = labels[row['session']] if row['session'] in labels else row['session']
    entries = [dict((k, e[k]) for k in entry_keys(e)) for e in entries]
    for close in closes:
        close['date'] = close_date(close, entries, zone) or NONE
    closes = [dict((k, c[k]) for k in close_keys(c)) for c in closes]
    complete = [c for c in closes if c['status'] == 'complete' and instant(c.get('confirmed_at'))]
    newest = max(complete, key=lambda c: (instant(c['confirmed_at']), c['close_id']))['close_id'] if complete else NONE
    return {
        'build': {'built_at': utc(clock), 'clock': clock.isoformat(), 'folders': folders_read,
                  'files_read': files['read'], 'files_refused': files['refused'], 'roster_stamp': stamp,
                  'reader_version': READER_VERSION, 'newest_close': newest,
                  'confidence_threshold': threshold or {'value': DEFAULT_CONFIDENCE_THRESHOLD, 'source': 'default'},
                  'levels': dict(zip(labeller.LEVEL_NAMES, labeller.LEVELS)), 'gaps': gaps,
                  'windows': windows(closes, entries, clock, zone)},
        'roster': roster,
        'closes': closes,
        'entries': entries,
        'price': price,
    }


CLOSE_KEYS = ('close_id', 'session', 'session_label', 'minted_at', 'confirmed_at', 'date', 'status', 'labeller_state',
              'labeller_failure', 'capture_state', 'sent', 'withheld', 'entries_confirmed', 'entries_rejected',
              'usage', 'source')
ENTRY_KEYS = ENTRY_FIELDS[:5] + ('session_label',) + ENTRY_FIELDS[5:] + (
    'kind', 'plain_name', 'greek_name', 'computing_term', 'amended', 'words', 'identification', 'source')


def close_keys(close):
    return [k for k in CLOSE_KEYS if k in close]


def entry_keys(entry):
    return [k for k in ENTRY_KEYS if k in entry]


def render(data):
    return json.dumps(data, ensure_ascii=False, separators=(',', ':'))


def read(args):
    """The dashboard data for parsed arguments; raises Refused."""
    config = rows.config_path(args.config)
    clock, zone = clock_of(args.clock)
    ledger_folder, ledger_unread = ledger_of(args.subagent_ledger, config)
    return build(folders_of(args.entries_folder, config), args.roster, ledger_folder,
                 transcripts_of(args.transcripts, config), price_of(config), clock, zone, config,
                 threshold_of(config), ledger_unread)


def arguments(parser):
    parser.add_argument('--config')
    parser.add_argument('--entries-folder', action='append')
    parser.add_argument('--roster')
    parser.add_argument('--subagent-ledger')
    parser.add_argument('--transcripts')
    parser.add_argument('--clock')
    return parser


def main(argv=None):
    parser = arguments(argparse.ArgumentParser(prog='dashboard_data.py', description='Write the dashboard data.'))
    parser.add_argument('--out')
    try:
        args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    try:
        text = render(read(args))
    except Refused as exc:
        print('dashboard_data.py: refused: %s' % exc, file=sys.stderr)
        return 1
    if args.out:
        Path(args.out).write_text(text + '\n', encoding='utf-8')
    else:
        sys.stdout.write(text + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
