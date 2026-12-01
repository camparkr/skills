#!/usr/bin/env python3
"""Report what a plan's team's records show, once its work is done.

    python3 team_report.py --plan <plan file> --session <id> [--ledger <folder>] [--parent <persona>]

Run at the close, beside mark_hops.py. It reads the plan file and the session's ledger file and writes nothing; a
plan open or closed is read alike.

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
check it fails is listed beside its efforts, under `checks_failed`, not among the faults. A dispatch of a member the
plan names, at an attempt the plan does not list, and a dispatch whose member the plan does not name and whose record
gives no reason, stay dispatches the plan does not list (common.sort_dispatches()).

**What it reports**, as one JSON object:

  * `dispatches`: the plan's entries and how many were dispatched, the entries not dispatched, and the dispatches
    the plan does not list, those outside the plan with the reason for each, the planner's, members' own, refused,
    those with no persona and the resumptions left out;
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
    the time; for a dispatch with no persona: the reason and the time); a
    passed effort (`effort_assigned`) other than the one to pass (the last effort override's level, else the effort
    decision's level, else, where it gave none, the unaided level); an unaided level stamped after the decision
    records; a passed model (`model_requested`) other than the one to pass (the last model override's, else the
    model decision's, else, where it gave none, the parent's own); and, where the dispatch carries a harness assigned
    (`harness_assigned`), a dispatch run on another harness, or a return naming no harness run and no reason.

Output: one JSON object, {"plan_file", "plan_request", "dispatches", "below_line", "overrides", "efforts",
"pending_never_dispatched", "faults"}. Exit codes: 0 no fault; 3 faults reported; 1 refused (a plan unreadable or not a
plan file); 2 cannot run (the ledger skill not found). --help prints this text and exits 0; an argument it cannot read
exits 1.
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
NEEDS = {PERSONA: ('decision_persona', 'adequacy_probability', 'parent_persona', 'persona_chosen', 'reason', 'at'),
         EFFORT: ('decision_level', 'level_passed', 'reason', 'at'),
         HARNESS: ('decision_harness', 'harness_passed', 'reason', 'at'),
         MODEL: ('decision_model', 'model_passed', 'reason', 'at'),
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
    level = decision(row, EFFORT)
    level = level.get('answer') if isinstance(level, dict) else None
    passed = row.get('effort_assigned')
    chosen = [o for o in overrides_of(row) if o.get('decision') == EFFORT]
    if chosen:
        expected, why = chosen[-1].get('level_passed'), 'the effort override records %s' % chosen[-1].get(
            'level_passed')
    elif level in common.LEVELS:
        expected, why = level, 'the effort decision\'s level is %s and no override is recorded' % level
    else:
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

def report(args):
    common.ledger_scripts()
    import ledger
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
    entries = [(m.get('member'), m.get('attempt', 1)) for m in plan.get('members') or []]
    return {'plan_file': str(path), 'plan_request': plan.get('plan_request'),
            'dispatches': {'planned': len(entries), 'dispatched': sum(1 for e in entries if e in planned),
                           'planned_not_dispatched': [{'member': m, 'attempt': a} for m, a in entries
                                                      if (m, a) not in planned],
                           'not_in_plan': sorted_out['not_in_plan'], 'outside_plan': sorted_out['outside_plan'],
                           'planner': sorted_out['planner'],
                           'members_own': sorted_out['members_own'], 'refused': sorted_out['refused'],
                           'no_persona': sorted_out['no_persona'],
                           'resumptions_left_out': sorted_out['resumptions_left_out']},
            'below_line': {'count': len(below), 'parts': below},
            'overrides': override_rates(parents, args.parent),
            'efforts': efforts(parents, set(entries), sorted_out['outside_rows']),
            'pending_never_dispatched': pending_left(folder, args.session),
            'faults': faults}


def main(argv=None):
    parser = common.parser(__doc__)
    parser.add_argument('--plan', required=True)
    parser.add_argument('--session', required=True)
    parser.add_argument('--ledger')
    parser.add_argument('--parent')
    args, code = common.read_arguments(parser, sys.argv[1:] if argv is None else argv)
    if args is None:
        return code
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
