#!/usr/bin/env python3
"""Read the keep-or-send decision's answer key on a labelled set of parts, each run once kept and once sent.

    python3 keep_key.py --set <labelled set file>

The labelled set is one JSON object, {"parts": [<item>, ...]}. Each item is:

    {"part": "<id>",
     "record": <the part's record, as the ledger writes it: a dispatch record, or a kept record>,
     "runs": {"kept": <run>, "sent": <run>}}

and each run is {"done": true|false, "tokens": {"parent": {<counter>: <count>, ...},
"brought_in": {<counter>: <count>, ...}}}. `done` says whether the run's work met the test of done the part's brief
names, as its command's exit or its judge found. `parent` holds the parent's counters for the run, `brought_in` the
model brought in's, which a kept run may leave out or leave empty. Which counters a run carries is the set's to say:
every counter given is counted. `runs` may be left out of a part custody binds.

From the record it reads the keep-or-send answer, the last decision record whose question is `d8-keep`, and custody,
as the keep script reads it: a part is bound where its record shows custody binding it and the parent's persona, the
record's `sender`, not among its `custodians`; otherwise it is open. Overrides are not read: the key compares the
answer, and the ledger's count check reports a part sent against `keep` with no override.

**Custody.** A bound part is left out of the comparison. Its record is checked to go to a custodian: a dispatch record
whose `persona-name` is among its custodians. A kept record, or a dispatch to any other persona or naming none, is a
custody fault. A record whose custody cannot be read (no `custody_binds` and no custody in its persona record) is
listed under `custody_unread` and left out of the comparison.

**Settling.** An open part's better run is the one whose work met its test of done. Where both met it, the one that
used fewer tokens, the parent's and the model brought in's summed over every counter, each counter also reported; a
tie settles as kept, since a part is sent only where sending does the work better. Where neither met it, the part is
unsettled, and counted in the settled share.

**Matching.** On the settled open parts, an answer `keep` matches a better kept run, and `send` a better sent run.
Always sending matches every better sent run. Any other answer, such as `unrecorded (<reason>)`, matches neither run.

**The key.** Refused, with nothing read, where the set holds fewer than ten parts. Where fewer than ten open parts are
settled, the key reads `not run (<n> settled)`, never a pass. Otherwise it reads `yes` where the answer matches more
settled open parts than always sending does, no bound part has a custody fault, no part's custody is unread, and every
part's record carries an answer; else `no`, with the reasons. An answer `unrecorded (<reason>)` or `not asked
(<reason>)` is an answer the record carries; a record with no `d8-keep` answer, or whose decision records it does not
carry, has none. Each count is reported with its exact binomial interval (Clopper-Pearson, 95 per cent).

It takes no line, no definition and no setting from the set, so nothing is tuned on it.

Output: one JSON object, {"set", "parts", "open", "bound", "settled", "answer", "always_send", "interval",
"custody_faults", "custody_unread", "no_answer", "key", "reasons", "items"}; each count as {"count" or "matches",
"of", "interval"}. Exit codes: 0 read (whatever the key); 1 refused (the set unreadable, an item not in the shape
above, or fewer than ten parts). --help prints this text and exits 0; an argument it cannot read exits 1. It writes
nothing.
"""

import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import common  # noqa: E402

MINIMUM = 10
LEVEL = 0.95
NOT_RUN = 'not run (%d settled)'
SEND, KEEP = 'send', 'keep'
RECORDED = re.compile(r'^(unrecorded|not asked) \(.+\)$')
RECORD_SHAPES = ('dispatch', 'kept')


class Refused(Exception):
    pass


# ---------------------------------------------------------------------------
# The exact interval
# ---------------------------------------------------------------------------

def _at_most(k, n, p):
    """P(X <= k) for X binomial(n, p)."""
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))


def interval(k, n, level=LEVEL):
    """The exact (Clopper-Pearson) interval for k of n, each bound rounded to four places; None where n is 0."""
    if n == 0:
        return None
    tail = (1 - level) / 2

    def solve(holds):
        low, high = 0.0, 1.0
        for _ in range(200):
            middle = (low + high) / 2
            if holds(middle):
                low = middle
            else:
                high = middle
        return (low + high) / 2

    lower = 0.0 if k == 0 else solve(lambda p: 1 - _at_most(k - 1, n, p) < tail)
    upper = 1.0 if k == n else solve(lambda p: _at_most(k, n, p) > tail)
    return [round(lower, 4), round(upper, 4)]


def count(found, of, name='count'):
    return {name: found, 'of': of, 'interval': interval(found, of)}


# ---------------------------------------------------------------------------
# Reading a part
# ---------------------------------------------------------------------------

def answer_of(row):
    """The record's keep-or-send answer, or None where it carries none."""
    found = common.records_of(row, common.KEEP_DECISION)
    answer = found[-1].get('answer') if found else None
    if answer in (SEND, KEEP) or (isinstance(answer, str) and RECORDED.match(answer)):
        return answer
    return None


def custody_of(row):
    """`bound`, `open`, or None where the record carries no custody to read."""
    if not isinstance(common.value_of(row, 'custody_binds'), bool) and common.custody_record(row) is None:
        return None
    return 'bound' if common.parent_outside_custody(row) else 'open'


def custody_fault(row):
    """Why a bound part's record does not show it went to a custodian, or None."""
    custodians = common.value_of(row, 'custodians')
    custodians = custodians if isinstance(custodians, list) else []
    if row.get('record') == 'kept':
        return 'a part custody binds was kept'
    persona = row.get('persona-name')
    if not common.text(persona) or persona.startswith('unrecorded ('):
        return 'its dispatch record names no persona, so it is not shown to go to a custodian'
    if persona not in custodians:
        return 'sent to %s, not among its custodians (%s)' % (persona, ', '.join(custodians) or 'none')
    return None


def read_run(name, run):
    """{done, parent, brought_in, counters, total} for a run, or Refused naming what is wrong."""
    if not isinstance(run, dict) or not isinstance(run.get('done'), bool):
        raise Refused('its %s run carries no done of true or false' % name)
    tokens = run.get('tokens')
    if not isinstance(tokens, dict) or not isinstance(tokens.get('parent'), dict) or not tokens['parent']:
        raise Refused("its %s run carries no parent's tokens" % name)
    brought = tokens.get('brought_in') or {}
    if not isinstance(brought, dict):
        raise Refused("its %s run's brought_in tokens are not an object" % name)
    counters, sides = {}, {}
    for side, held in (('parent', tokens['parent']), ('brought_in', brought)):
        for counter, value in held.items():
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise Refused("its %s run's %s counter %s is not a count" % (name, side, counter))
            counters[counter] = counters.get(counter, 0) + value
        sides[side] = sum(held.values())
    return {'done': run['done'], 'parent': sides['parent'], 'brought_in': sides['brought_in'], 'counters': counters,
            'total': sides['parent'] + sides['brought_in']}


def settle(kept, sent):
    """(`kept`, `sent` or `unsettled`, how): done first, then fewer tokens; a tie settles as kept."""
    if kept['done'] != sent['done']:
        return ('kept' if kept['done'] else 'sent'), 'done'
    if not kept['done']:
        return 'unsettled', 'neither run met its test of done'
    if kept['total'] == sent['total']:
        return 'kept', 'tie'
    return ('kept' if kept['total'] < sent['total'] else 'sent'), 'tokens'


# ---------------------------------------------------------------------------
# The key
# ---------------------------------------------------------------------------

def read_set(path):
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise Refused('the labelled set could not be read: %s' % exc)
    parts = data.get('parts') if isinstance(data, dict) else None
    if not isinstance(parts, list):
        raise Refused('the labelled set holds no list at "parts"')
    if len(parts) < MINIMUM:
        raise Refused('the labelled set holds fewer than ten parts (%d): nothing is run' % len(parts))
    seen = set()
    for index, part in enumerate(parts):
        name = part.get('part') if isinstance(part, dict) else None
        if not common.text(name):
            raise Refused('item %d names no part' % index)
        if name in seen:
            raise Refused('part %s is named twice' % name)
        seen.add(name)
        if not isinstance(part.get('record'), dict) or part['record'].get('record') not in RECORD_SHAPES:
            raise Refused('part %s carries no dispatch or kept record' % name)
    return parts


def key(parts):
    out = {'parts': len(parts), 'custody_faults': [], 'custody_unread': [], 'no_answer': [], 'items': []}
    opened = settled = matched = always = bound = 0
    for part in parts:
        name, row = part['part'], part['record']
        answer = answer_of(row)
        if answer is None:
            out['no_answer'].append(name)
        custody = custody_of(row)
        found = {'part': name, 'record': row.get('record'), 'answer': answer, 'custody': custody}
        out['items'].append(found)
        if custody is None:
            out['custody_unread'].append(name)
            continue
        if custody == 'bound':
            bound += 1
            fault = custody_fault(row)
            found['custody_fault'] = fault
            if fault:
                out['custody_faults'].append({'part': name, 'fault': fault})
            continue
        opened += 1
        runs = part.get('runs')
        if not isinstance(runs, dict):
            raise Refused('open part %s carries no runs' % name)
        try:
            read = {way: read_run(way, runs.get(way)) for way in ('kept', 'sent')}
        except Refused as exc:
            raise Refused('part %s: %s' % (name, exc))
        better, how = settle(read['kept'], read['sent'])
        found.update(runs=read, better=better, settled_by=how)
        if better == 'unsettled':
            continue
        settled += 1
        found['matches'] = (answer == KEEP and better == 'kept') or (answer == SEND and better == 'sent')
        matched += found['matches']
        always += better == 'sent'
    out.update(open=opened, bound=bound, settled=count(settled, opened), answer=count(matched, settled, 'matches'),
               always_send=count(always, settled, 'matches'),
               interval={'method': 'exact binomial (Clopper-Pearson)', 'level': LEVEL})
    reasons = []
    if matched <= always:
        reasons.append('the answer matches the better run on %d settled open parts, always sending on %d: not more'
                       % (matched, always))
    if out['custody_faults']:
        reasons.append('%d parts custody binds are not shown to go to a custodian' % len(out['custody_faults']))
    if out['custody_unread']:
        reasons.append("%d parts' custody could not be read from their records" % len(out['custody_unread']))
    if out['no_answer']:
        reasons.append("%d parts' records carry no keep-or-send answer" % len(out['no_answer']))
    if settled < MINIMUM:
        out['key'] = NOT_RUN % settled
    else:
        out['key'] = 'no' if reasons else 'yes'
    out['reasons'] = reasons
    return out


def main(argv=None):
    parser = common.parser(__doc__)
    parser.add_argument('--set', required=True)
    args, code = common.read_arguments(parser, sys.argv[1:] if argv is None else argv)
    if args is None:
        return code
    try:
        result = dict({'set': args.set}, **key(read_set(args.set)))
    except Refused as exc:
        return common.fail(1, str(exc))
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
