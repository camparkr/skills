#!/usr/bin/env python3
"""Report what a plan's team's records show, once its work is done.

    python3 team_report.py --plan <plan file> --session <id> [--ledger <folder>] [--parent <persona>]
                           [--history <folder> ...]
    python3 team_report.py --plan-request <id> --session <id> --history <folder> [--history <folder> ...]
                           [--ledger <folder>]

Run at the close, beside mark_hops.py. It reads the plan file, the session's ledger file and the plan request's
unaided effort file in the session's pending folder, and writes nothing; a plan open or closed is read alike.

The team's dispatches are the session's subagent dispatch records written at or after the plan's `written_at`, and
the planner's own dispatch whose record names the plan's request, whenever it was written (common.sort_dispatches()).
A resumption (a record continuing an earlier call) is left out of every count. The rest
are told apart: the planner's own dispatch; a member's own dispatch (its caller is an agent, not the parent); a
dispatch the dispatch check refused; a dispatch outside the plan; a dispatch matching a plan entry by member and
attempt; and a parent's dispatch the plan does not list. A dispatch whose persona is unrecorded is listed as one with
no persona, beside its other place.

**Outside the plan.** A parent's dispatch whose member the plan names at no attempt is outside it where its record
gives the triage's reason: a stamped `chosen_by`, which the triage writes for every part it triaged on its own. Where
its d3-figure record names `fixed_by`, the reason is the pipeline that fixes its figure; otherwise it is a delegation
sent as one part or a part of another plan, which the record does not tell apart. Each is listed under `outside_plan`
with its reason. It is no fault, and is left out of every count, rate and fault below: it belongs to no plan, or to
its own plan's close. Its efforts are still reported, under `efforts`, and its effort and model checks are run: a
check it fails is listed beside its efforts, under `checks_failed`, not among the faults. Its kept-part and
keep-or-send checks are run too, and a fault either finds is among the faults. A dispatch of a member the
plan names, at an attempt the plan does not list, and a dispatch whose member the plan does not name and whose record
gives no reason, stay dispatches the plan does not list (common.sort_dispatches()).

**What it reports**, as one JSON object:

  * `dispatches`: the plan's entries and how many were dispatched, the entries not dispatched, and the dispatches
    the plan does not list, those outside the plan with the reason for each, the planner's, members' own, refused,
    those with no persona and the resumptions left out. A kept record of the session that names the plan's request,
    and whose member and attempt are an entry's, clears that entry: the part is counted under `kept`, and is not
    among the entries not dispatched;
  * `below_line`: the count of parts dispatched below the persona decision's line, and each part with its
    probability, line and line version;
  * `overrides`: the persona decision's override rate over the dispatches it decided, overall, by adequacy band
    (tenths from 0.0 to 1.0) and by parent, and the effort decision's overall, each a count of a count, never a
    percentage. The parent is --parent, or else the parent persona the overrides name where they name one. A
    dispatch whose figure a pipeline fixed (its d3-figure record names `fixed_by`) was neither chosen nor overridden:
    it is left out of the persona's rate and counted apart, as `fixed_left_out`;
  * `efforts`: for each of the parent's dispatches, those outside the plan among them, the parent's unaided effort
    and the effort decision's level, each as its record holds it, with the member and attempt, and `in_plan`: true
    where the plan lists the member at that attempt, false otherwise. A dispatch outside the plan carries
    `checks_failed` too: each effort and model check it fails (the effort and model faults below), empty where it
    fails none;
  * `pending_never_dispatched`: every pending triage file and planner's file still in the session's pending folder,
    whose dispatch never happened. None is removed;
  * `faults`: a dispatch the plan does not list; an override lacking any value it records (for the persona
    decision: the decision's persona, its adequacy probability, the parent's persona, the persona chosen, the reason
    and the time; for the effort, harness and model decisions: the decision's value, the value passed, the reason and
    the time; for the keep-or-send decision: its answer, its probability of `send`, the outcome chosen, the reason and
    the time; for a dispatch with no persona: the reason and the time); a
    passed effort (`effort_assigned`) other than the one to pass (the last effort override's level, else the effort
    decision's level, else, where it gave none, the unaided level); an unaided level stamped after the decision
    records; a passed model (`model_requested`) other than the one to pass (the last model override's, else the
    model decision's, else, where it gave none, the parent's own); and, where the dispatch carries a harness assigned
    (`harness_assigned`), a dispatch run on another harness, or a return naming no harness run and no reason; a
    dispatch of the parent's, in or outside the plan, whose member and attempt match a kept record's in the session,
    whichever came first: `a kept part was sent`; a dispatch of the parent's, in or outside the plan, whose record
    carries the keep-or-send answer `keep` and no override of that decision, as `keep_answers` below says:
    `a part answered keep was sent with no override of the answer`; and the planner's fault below;
  * `pattern`: the plan's pattern beside the pattern of the kinds the parent named to planner.py, read from the
    effort file (`named`, or `unrecorded (<why>)` where the file names none), and whether they differ. The plan's
    pattern, read by the act decision, is the one the planner's check reads;
  * `planner_lock`: whether the planner ran (the plan lists his hop, or his dispatch naming the plan's request is on
    the record), the restore the effort file records, and the most recent plan of the plan's own pattern closed
    before the plan was written, found under the --history folders (by default the plan file's own folder), the plan
    itself left out, with whether it marked his hop not cited. Where he ran, no restore was recorded and that plan
    marked his hop not cited, it is a fault;
  * `kept`: the kept parts in the plan's window, each a kept record of the session whose kept mark is at or after the
    plan's `written_at`, or whose record names the plan's request whenever it was kept: their count, zero included,
    and each part's member, attempt, plan request and time. A kept part is no call: it is counted apart from the
    plan's members and dispatches, and is no fault;
  * `keep_answers`: the keep-or-send answers on the parent's dispatches, in or outside the plan, read as the ledger's
    count check reads them: `read`, the dispatches whose answer could be read, zero included; `answered`, those whose
    record carries the answer `keep` or `send`, zero included, so a session with no part triaged reads 0 and is not
    taken for one whose parts were all answered `send`, and a failed request's `unrecorded` answer is none;
    `answered_keep`, those answered `keep` (the decision record whose question is `d8-keep`), zero included;
    `sent_against_keep`, those answered `keep` with no override of that decision, each also a fault, zero included;
    `custody_sent`, each such dispatch passed over because it is an old record, from when custody bound a part, that
    shows `custody_binds` true and its `sender` not among its `custodians`, an unrecorded sender among none: custody,
    not the parent, sent it. A new record carries neither value, so none is passed over; and
    `unrecorded`, each dispatch whose record does not carry `decision_records` or `overrides`, or, answered `keep` with
    no override, `sender`, `custodians` or `custody_binds`, under the ledger's field setting, with why. An unrecorded
    dispatch is no fault and changes no exit. A dispatch whose member and attempt match a kept record's is `a kept part
    was sent` alone: it counts among `answered_keep` where it carries `keep`, and is not reported under both.

Kept records are read from the session's ledger file as dispatch records are, by the ledger skill's scripts, under
the names its count check uses.

**A plan request with no plan.** Given --plan-request in place of --plan, it reads that plan request's effort file.
Where the file marks the planner left out and no plan file under the --history folders names the plan request, the
parent was to write the plan itself before its first dispatch: each dispatch of the session whose record names the
plan request is a fault, the delegation divided with no plan. A kept record naming it is counted under `kept`, and is
no fault. Refused, with exit 1: no --history; an effort file it cannot read; one that does not mark the planner left
out; and a plan file under the --history folders that names the plan request, which is closed with --plan.

Output: one JSON object, {"plan_file", "plan_request", "dispatches", "below_line", "overrides", "efforts",
"pending_never_dispatched", "pattern", "planner_lock", "kept", "keep_answers", "faults"}; given --plan-request,
{"plan_file" (null), "plan_request", "effort_file", "left_out", "dispatches", "kept", "faults"}. Exit codes: 0 no
fault; 3 faults reported; 1 refused (a plan unreadable or not a plan file, or a plan request as above); 2 cannot run
(the ledger skill not found). --help prints this text and exits 0; an argument it cannot read exits 1.
"""

import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import common  # noqa: E402

PERSONA, EFFORT = 'd3-figure', 'd4-effort'
HARNESS, MODEL = common.HARNESS_DECISION, common.MODEL_DECISION
KEEP, KEEP_ANSWER = common.KEEP_DECISION, 'keep'
# The keep-or-send decision's two answers; a failed request reads `unrecorded (<reason>)`, which is neither.
ANSWERS = (KEEP_ANSWER, 'send')
# The values the keep check reads on a dispatch record, as the ledger's count check reads them. The custody fields are
# an old record's: no script writes `custodians` or `custody_binds` now.
KEEP_FIELDS = ('decision_records', 'overrides')
CUSTODY_FIELDS = ('sender', 'custodians', 'custody_binds')
NEEDS = {PERSONA: ('decision_persona', 'adequacy_probability', 'parent_persona', 'persona_chosen', 'reason', 'at'),
         EFFORT: ('decision_level', 'level_passed', 'reason', 'at'),
         HARNESS: ('decision_harness', 'harness_passed', 'reason', 'at'),
         MODEL: ('decision_model', 'model_passed', 'reason', 'at'),
         KEEP: ('decision_answer', 'send_probability', 'outcome_chosen', 'reason', 'at'),
         common.NO_PERSONA: ('reason', 'at')}
NO_PARENT = 'unrecorded (no parent named)'


class Refused(Exception):
    pass


def stamp_of(row, name):
    held = row.get(name)
    return held.get('stamped_at') if isinstance(held, dict) else None


def decision(row, question):
    found = [r for r in common.value_of(row, 'decision_records') or []
             if isinstance(r, dict) and r.get('question') == question]
    return found[-1] if found else None


def overrides_of(row):
    return [o for o in common.value_of(row, 'overrides') or [] if isinstance(o, dict)]

def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)

# ---------------------------------------------------------------------------
# The records' report
# ---------------------------------------------------------------------------

def band_of(probability):
    return min(int(math.floor(probability * 10 + 1e-9)), 9)


def band_label(index):
    return '%.1f to %.1f' % (index / 10.0, (index + 1) / 10.0)


def rate(count, total):
    return '%d of %d' % (count, total)


def override_rates(parents, parent):
    bands = dict((band_label(i), [0, 0]) for i in range(10))
    decided, overridden, named, fixed = 0, 0, set(), 0
    effort_decided, effort_overridden = 0, 0
    for row in parents:
        found = decision(row, PERSONA)
        basis = found.get('uncertainty_basis') if isinstance(found, dict) else None
        probability = basis.get('adequacy') if isinstance(basis, dict) else None
        persona_overrides = [o for o in overrides_of(row) if o.get('decision') == PERSONA]
        if is_fixed(found):
            fixed += 1
        elif number(probability):
            label = band_label(band_of(probability))
            decided += 1
            bands[label][1] += 1
            if persona_overrides:
                overridden += 1
                bands[label][0] += 1
        named.update(o.get('parent_persona') for o in persona_overrides if common.text(o.get('parent_persona')))
        if decision(row, EFFORT) is not None:
            effort_decided += 1
            if any(o.get('decision') == EFFORT for o in overrides_of(row)):
                effort_overridden += 1
    who = parent or (sorted(named)[0] if len(named) == 1 else NO_PARENT)
    return {'persona': {'overall': rate(overridden, decided),
                        'by_band': dict((label, rate(*counts)) for label, counts in bands.items()),
                        'by_parent': {who: rate(overridden, decided)}, 'fixed_left_out': fixed},
            'effort': {'overall': rate(effort_overridden, effort_decided)}}


def is_fixed(found):
    """Whether a d3-figure record names the figure a pipeline fixed, so that none was chosen or overridden."""
    basis = found.get('uncertainty_basis') if isinstance(found, dict) else None
    return isinstance(basis, dict) and common.text(basis.get('fixed_by'))


def efforts(rows, entries, outside=()):
    """The parent's unaided effort and the effort decision's level, for each of the parent's dispatches in `rows`
    and then in `outside`, each marked `in_plan` where its member and attempt are among the plan's `entries`. A
    dispatch in `outside` carries the effort and model checks it fails, as `checks_failed`."""
    out = []
    for row, apart in [(row, False) for row in rows] + [(row, True) for row in outside]:
        found = decision(row, EFFORT)
        unaided = common.value_of(row, 'effort_unaided')
        out.append(dict(common.summary(row), unaided=unaided if unaided is not None else
                        'unrecorded (the dispatch carries no effort_unaided)',
                        triage=found.get('answer') if isinstance(found, dict) else
                        'unrecorded (the dispatch carries no %s record)' % EFFORT,
                        in_plan=(row.get('member'), row.get('attempt')) in entries))
        if apart:
            out[-1]['checks_failed'] = effort_faults(row) + model_faults(row)
    return out


def override_faults(row):
    out = []
    for entry in overrides_of(row):
        needs = NEEDS.get(entry.get('decision'))
        if needs is None:
            out.append('an override names no decision this skill records: %r' % entry.get('decision'))
            continue
        missing = [key for key in needs if entry.get(key) in (None, '') or (isinstance(entry.get(key), str)
                                                                             and not entry[key].strip())]
        if entry.get('decision') == PERSONA and 'adequacy_probability' not in missing \
                and not number(entry.get('adequacy_probability')) \
                and entry.get('adequacy_probability') != common.MAP_CHOSEN:
            missing.append('adequacy_probability')
        if missing:
            out.append('the %s override lacks %s' % (entry['decision'], ', '.join(missing)))
    return out


def effort_faults(row):
    import ledger
    unaided = common.value_of(row, 'effort_unaided')
    if unaided is None:
        return []
    out = []
    passed = row.get('effort_assigned')
    expected, source = common.recorded_level(row)
    if source == common.BY_OVERRIDE:
        why = 'the effort override records %s' % expected
    elif source == common.BY_DECISION:
        why = 'the effort decision\'s level is %s and no override is recorded' % expected
    else:
        level = decision(row, EFFORT)
        level = level.get('answer') if isinstance(level, dict) else None
        expected, why = unaided, 'the effort decision gave no level (%s), so the unaided level %s is the one to ' \
                                 'pass' % (level, unaided)
    if passed != expected:
        out.append('passed effort %s, but %s' % (passed, why))
    first = ledger.parse_time(stamp_of(row, 'effort_unaided'))
    then = ledger.parse_time(stamp_of(row, 'decision_records'))
    if first is not None and then is not None and first > then:
        out.append('the unaided level was stamped after the decision records (%s after %s)'
                   % (stamp_of(row, 'effort_unaided'), stamp_of(row, 'decision_records')))
    return out


def model_faults(row):
    """A passed model (`model_requested`) other than the one to pass: the last model override's, else the model
    decision's, else, where it gave none, the parent's own its record names. Read only where a d7-model record is."""
    found = decision(row, MODEL)
    if not isinstance(found, dict):
        return []
    answer = found.get('answer')
    exact = found.get('exact_evidence') if isinstance(found.get('exact_evidence'), dict) else {}
    chosen = [o for o in overrides_of(row) if o.get('decision') == MODEL]
    if chosen:
        expected, why = chosen[-1].get('model_passed'), 'the model override records %s' % chosen[-1].get(
            'model_passed')
    elif isinstance(answer, str) and not answer.startswith('unrecorded ('):
        expected, why = answer, 'the model decision\'s model is %s and no override is recorded' % answer
    else:
        expected = exact.get('parent_model')
        why = 'the model decision gave none (%s), so the parent\'s own model %s is the one to pass' % (
            answer, expected)
    passed = row.get('model_requested')
    return [] if passed == expected else ['passed model %s, but %s' % (passed, why)]


def harness_faults(row, returned):
    """A dispatch carrying a harness assigned that ran on another harness, or whose return names no harness run and
    no reason."""
    assigned = common.value_of(row, 'harness_assigned')
    if not isinstance(assigned, str) or assigned.startswith('unrecorded ('):
        return []
    out = []
    ran = row.get('harness')
    if isinstance(ran, str) and ran.strip() and not ran.startswith('unrecorded (') and ran != assigned:
        out.append('ran on the harness %s, but the harness assigned is %s' % (ran, assigned))
    if isinstance(returned, dict):
        named = returned.get('harness')
        if not isinstance(named, str) or not named.strip():
            out.append('the return names no harness run and no reason, beside the harness assigned %s' % assigned)
    return out


def pending_left(folder, session):
    import capture_claude_code as capture
    directory = Path(capture.pending_dir(folder, session))
    if not directory.is_dir():
        return []
    return sorted(path.name for path in directory.glob('*.json')
                  if path.name.startswith(('triage-', common.PLANNER_PREFIX)))

def effort_data(folder, session, request):
    """(the effort file's path, its data or None, why there is none)."""
    if not common.text(request):
        return None, None, 'unrecorded (the plan names no plan request)'
    path = common.effort_file(folder, session, request)
    try:
        return path, common.read_effort_file(path), None
    except ValueError as exc:
        return path, None, 'unrecorded (%s)' % exc


def pattern_named(plan, data, why):
    """The plan's pattern beside the pattern of the kinds the effort file names."""
    kinds = data.get('kinds') if isinstance(data, dict) else None
    if isinstance(kinds, dict) and kinds:
        named = sorted(set(str(kind) for kind in kinds.values()))
    else:
        named = why or 'unrecorded (the effort file names no kind for any piece)'
    return {'plan': plan.get('pattern'), 'named': named, 'differs': isinstance(named, list)
            and named != plan.get('pattern')}


def planner_lock(plan, path, data, planner, folders):
    """(the planner's check, its faults)."""
    ran = common.planner_hop(plan) is not None or bool(planner)
    restore = data.get('restore') if isinstance(data, dict) and isinstance(data.get('restore'), dict) else None
    found, previous = common.last_closed(folders, plan.get('pattern'), exclude=path, before=plan.get('written_at'))
    marked = common.planner_not_cited(previous)
    out = {'ran': ran, 'restore': restore, 'history': [str(f) for f in folders], 'last_closed_plan': found,
           'its_hop_not_cited': marked if previous is not None else None}
    faults = []
    if ran and restore is None and marked:
        faults.append({'call_id': planner[-1].get('call_id') if planner else None,
                       'fault': 'the planner ran, but the last closed plan of the pattern %s, %s (plan request %s, '
                                'closed at %s), marked his hop not cited, and no restore was recorded'
                                % (', '.join(plan.get('pattern') or []), found, previous.get('plan_request'),
                                   previous.get('closed_at'))})
    return out, faults


def kept_parts(rows, request, start=None):
    """The kept records of the session that name `request`, or whose kept mark is at or after `start`."""
    import calls
    import ledger
    parts = []
    for row in rows:
        if row.get('record') != calls.KEPT_RECORD:
            continue
        mark = row.get('kept')
        when = mark.get('stamped_at') if isinstance(mark, dict) else None
        moment = ledger.parse_time(when)
        named = common.named_request(row)
        if (common.text(request) and named == request) or (start is not None and moment is not None
                                                           and moment >= start):
            parts.append({'member': row.get('member'), 'attempt': row.get('attempt'), 'plan_request': named,
                          'kept_at': when})
    return {'count': len(parts), 'parts': parts}


def kept_entries(rows, request):
    """The (member, attempt) of each kept record of the session that names `request`: each clears the plan entry
    with that member and attempt, the parent having kept the part after the plan was written."""
    import calls
    if not common.text(request):
        return set()
    return set((row.get('member'), row.get('attempt')) for row in rows
               if row.get('record') == calls.KEPT_RECORD and common.named_request(row) == request)


def kept_sent(rows, sent):
    """A fault for each dispatch in `sent` whose member and attempt match a kept record's in the session."""
    import calls
    kept = set((row.get('member'), row.get('attempt')) for row in rows if row.get('record') == calls.KEPT_RECORD)
    return [{'call_id': row.get('call_id'), 'fault': '%s: member %s, attempt %s, has a kept record in this session'
             % (calls.FAULT_KEPT_SENT, row.get('member'), row.get('attempt'))}
            for row in sent if (row.get('member'), row.get('attempt')) in kept]


def custody_sent(row):
    """True where an old dispatch record's own values show that custody, not the parent, sent the part: `custody_binds`
    stamped true, `custodians` a stamped list, and `sender` not among them. An unrecorded sender is no custodian. The
    ledger's count check reads the record the same way."""
    custodians = common.value_of(row, 'custodians')
    if common.value_of(row, 'custody_binds') is not True or not isinstance(custodians, list):
        return False
    sender = common.value_of(row, 'sender')
    return not (common.text(sender) and not sender.startswith('unrecorded (') and sender in custodians)


def not_carried(row, names):
    """Why the record cannot be read for `names`, or None: the names among them its `fields_not_chosen` lists."""
    missing = [name for name in names if name in (row.get('fields_not_chosen') or [])]
    if not missing:
        return None
    return 'unrecorded (the dispatch does not carry %s under the field setting; turn on %s in config.json\'s ' \
           'fields to read them)' % (' or '.join(missing), ' and '.join(missing))


def sent_against_keep(sent, kept_faults):
    """(the keep check's report, its faults): each dispatch in `sent` whose record carries the keep-or-send answer
    `keep` and no override of that decision, worded as the ledger's count check words it. It passes over a dispatch
    whose record shows custody sent the part (custody_sent()), and one already in `kept_faults`, a kept part sent,
    which is that fault alone. A record that does not carry the values it reads is listed with why, and is no
    fault."""
    import calls
    already = set(f['call_id'] for f in kept_faults)
    out = {'read': 0, 'answered': 0, 'answered_keep': 0, 'sent_against_keep': 0, 'custody_sent': [], 'unrecorded': []}
    faults = []
    for row in sent:
        why = not_carried(row, KEEP_FIELDS)
        if why is not None:
            out['unrecorded'].append(dict(common.summary(row), why=why))
            continue
        out['read'] += 1
        answers = [r.get('answer') for r in common.value_of(row, 'decision_records') or []
                   if isinstance(r, dict) and r.get('question') == KEEP]
        if any(answer in ANSWERS for answer in answers):
            out['answered'] += 1
        if KEEP_ANSWER not in answers:
            continue
        out['answered_keep'] += 1
        if any(o.get('decision') == KEEP for o in overrides_of(row)) or row.get('call_id') in already:
            continue
        why = not_carried(row, CUSTODY_FIELDS)
        if why is not None:
            out['unrecorded'].append(dict(common.summary(row), why=why))
        elif custody_sent(row):
            out['custody_sent'].append(common.summary(row))
        else:
            out['sent_against_keep'] += 1
            faults.append({'call_id': row.get('call_id'), 'fault': '%s: member %s, attempt %s' % (
                calls.FAULT_SENT_AGAINST_KEEP, row.get('member'), row.get('attempt'))})
    return out, faults


def report_request(args):
    """The report for a plan request with no plan file."""
    common.ledger_scripts()
    import ledger
    request = args.plan_request.strip()
    if not args.history:
        raise Refused('name the folder that holds every plan folder with --history, so the plan files can be read')
    folder = ledger.ledger_folder(args.ledger)
    path, data, why = effort_data(folder, args.session, request)
    if data is None:
        raise Refused('the plan request %s has no effort file to read: %s' % (request, why))
    if not isinstance(data.get('left_out'), dict):
        raise Refused('the effort file %s does not mark the planner left out, so he was to write the plan: close '
                      'it with --plan' % path)
    for where in args.history:
        for found in sorted(Path(where).rglob('*.json')) if Path(where).is_dir() else []:
            try:
                plan = json.loads(found.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            if common.is_plan(plan) and plan.get('plan_request') == request:
                raise Refused('the plan file %s names the plan request %s: close it with --plan' % (found, request))
    rows = common.ledger_rows(folder, args.session)
    named = [row for row in rows if row.get('record') == 'dispatch' and common.named_request(row) == request]
    faults = [{'call_id': row.get('call_id'),
               'fault': 'dispatched under the plan request %s, whose effort file marks the planner left out, and no '
                        'plan file names it: the delegation divided with no plan' % request} for row in named]
    return {'plan_file': None, 'plan_request': request, 'effort_file': str(path), 'left_out': data['left_out'],
            'dispatches': [common.summary(row) for row in named], 'kept': kept_parts(rows, request),
            'faults': faults}


def report(args):
    common.ledger_scripts()
    import ledger
    if not args.plan:
        return report_request(args)
    path = Path(args.plan)
    try:
        plan = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise Refused('the plan could not be read: %s' % exc)
    if not common.is_plan(plan):
        raise Refused('%s is not a plan file' % path)
    folder = ledger.ledger_folder(args.ledger)
    rows = common.ledger_rows(folder, args.session)
    sorted_out, returns, parents = common.sort_dispatches(plan, rows)
    planned = sorted_out['planned']
    faults = [{'call_id': d['call_id'], 'fault': 'dispatched as member %s, attempt %s, which the plan does not list'
               % (d['member'], d['attempt'])} for d in sorted_out['not_in_plan']]
    below = []
    for row in parents:
        mark = common.value_of(row, 'below_line')
        if isinstance(mark, dict):
            below.append(dict(common.summary(row), probability=mark.get('probability'), line=mark.get('line'),
                              line_version=mark.get('line_version')))
        for fault in override_faults(row) + effort_faults(row) + model_faults(row) + harness_faults(
                row, returns.get(row.get('call_id'))):
            faults.append({'call_id': row.get('call_id'), 'fault': fault})
    sent = parents + sorted_out['outside_rows']
    kept_faults = kept_sent(rows, sent)
    keep_answers, keep_faults = sent_against_keep(sent, kept_faults)
    faults += kept_faults + keep_faults
    effort_path, data, why = effort_data(folder, args.session, plan.get('plan_request'))
    lock, lock_faults = planner_lock(plan, path, data, sorted_out['planner'], args.history or [str(path.parent)])
    lock['effort_file'] = str(effort_path) if effort_path is not None else None
    faults += lock_faults
    entries = [(m.get('member'), m.get('attempt', 1)) for m in plan.get('members') or []]
    cleared = kept_entries(rows, plan.get('plan_request'))
    return {'plan_file': str(path), 'plan_request': plan.get('plan_request'),
            'dispatches': {'planned': len(entries), 'dispatched': sum(1 for e in entries if e in planned),
                           'planned_not_dispatched': [{'member': m, 'attempt': a} for m, a in entries
                                                      if (m, a) not in planned and (m, a) not in cleared],
                           'not_in_plan': sorted_out['not_in_plan'], 'outside_plan': sorted_out['outside_plan'],
                           'planner': sorted_out['planner'],
                           'members_own': sorted_out['members_own'], 'refused': sorted_out['refused'],
                           'no_persona': sorted_out['no_persona'],
                           'resumptions_left_out': sorted_out['resumptions_left_out']},
            'below_line': {'count': len(below), 'parts': below},
            'overrides': override_rates(parents, args.parent),
            'efforts': efforts(parents, set(entries), sorted_out['outside_rows']),
            'pending_never_dispatched': pending_left(folder, args.session),
            'pattern': pattern_named(plan, data, why), 'planner_lock': lock,
            'kept': kept_parts(rows, plan.get('plan_request'), ledger.parse_time(plan.get('written_at'))),
            'keep_answers': keep_answers, 'faults': faults}


def main(argv=None):
    parser = common.parser(__doc__)
    parser.add_argument('--plan')
    parser.add_argument('--plan-request')
    parser.add_argument('--session', required=True)
    parser.add_argument('--ledger')
    parser.add_argument('--parent')
    parser.add_argument('--history', action='append')
    args, code = common.read_arguments(parser, sys.argv[1:] if argv is None else argv)
    if args is None:
        return code
    if bool(args.plan) == bool(common.text(args.plan_request)):
        return common.fail(1, 'give the plan file with --plan, or, where no plan file was written, the plan request '
                              'with --plan-request: one of them')
    try:
        out = report(args)
    except Refused as exc:
        return common.fail(1, str(exc))
    except common.CannotRun as exc:
        return common.fail(2, str(exc))
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 3 if out['faults'] else 0


if __name__ == '__main__':
    sys.exit(main())
