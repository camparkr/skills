#!/usr/bin/env python3
"""Record, in a member's pending triage file, a decision the parent overrides, or a dispatch it sends with no persona.

The override, when the parent passes a level other than the effort decision's:

    python3 override.py --pending <file> --decision d4-effort --level <level> --reason <text>

It appends to the pending file's `overrides` list the decision's level (read from the file's own d4-effort record),
the level passed instead, the reason and the time, and restamps the list. It refuses, with exit 1 and the file
unchanged, a file with no d4-effort record, an unknown level, a level the assigned model is not offered (after a
model override, the model passed, by the d7-model record's `levels_offered`), an empty reason or another decision.

The override, when the parent passes a harness or a model other than the decision's:

    python3 override.py --pending <file> --decision d6-harness --harness <name> --reason <text>
    python3 override.py --pending <file> --decision d7-model --model <name> --reason <text>

It appends to the `overrides` list the decision's value (`decision_harness` or `decision_model`, read from the file's
own record), the value passed instead (`harness_passed` or `model_passed`), the reason and the time. An override of
the harness also sets `harness_assigned` to the harness passed, restamped. It refuses, with exit 1 and the file
unchanged, a file with no such record, a value off the reachable list the record names (the parent's own where it
names none), the decision's own value and an empty reason.

The override, when the parent sends the part to a persona other than the persona decision's:

    python3 override.py --pending <file> --decision d3-figure --persona <name> --parent-persona <name>
                          --reason <text>

It appends to the `overrides` list the six values an override of the persona records, the first two read from the
file's own d3-figure record: the decision's persona (`decision_persona`, its answer less any below-the-line mark),
its adequacy probability (`adequacy_probability`, or `not asked (...)` where the forms map named the builder), the
parent's own persona (`parent_persona`), the persona chosen instead (`persona_chosen`), the reason and the time. It
sets `triage_persona` to the persona chosen and `chosen_by` to the dispatching agent, each restamped; the decision's
record is left as it was. It refuses, with exit 1 and the file unchanged, a file with no d3-figure record, a record
with no adequacy probability and no forms map's builder (the decision chose no persona to override), a persona the
roster does not list (the record's eligible and excluded names: an unknown name is refused, never matched), the
decision's own persona, an empty parent persona and an empty reason.

The override, when the parent keeps a part the keep-or-send decision answered `send`, or sends one it answered `keep`:

    python3 override.py --pending <file> --decision d8-keep --outcome kept|sent --reason <text>

It appends to the `overrides` list the decision's answer (`decision_answer`) and its probability of `send`
(`send_probability`, read from the file's own d8-keep record, or `unrecorded (...)` where the request failed), the
outcome chosen instead (`outcome_chosen`), the reason and the time. An override to `sent` stamps `kept_or_sent` as
`sent` and `kept_or_sent_by` as the dispatching agent; an override to `kept` removes both, and keep.py stamps them when
it records the keep. It refuses, with exit 1 and the file unchanged, a file with no d8-keep record, a decision that
was not asked, the answer's own outcome (`kept` for `keep`; `sent` for `send` or a failed request, which is sent), a
file already marked kept and an empty reason.

The override, when the parent sends the part with no persona at all (such a dispatch goes out as an override
with its reason):

    python3 override.py --decision no-persona --ledger <folder> --session <id> --member <id> [--attempt 1]
                          --reason <text> [--model <name>] [--level <level>] [list options]
    python3 override.py --decision no-persona --pending <file> --reason <text> [--model <name>] [--level <level>]
                          [list options]

It appends to the `overrides` list the decision (`no-persona`), the persona decision's persona where the file holds a
d3-figure record that named one (`decision_persona`, else `unrecorded (...)` saying why), the model and the level the
dispatch goes out with, where given (`model_passed` and `level_passed`), that no keep-or-send was asked
(`keep_or_send`), the reason and the time. It removes `triage_persona`, since no persona goes out, sets `chosen_by` to
the dispatching agent and stamps `kept_or_sent` as `sent` and `kept_or_sent_by` as the dispatching agent, each
restamped; any decision record is left as it was. Where no triage ran,
the first form writes the member's pending triage file, <ledger>/.pending/<session>/triage-<member>-<attempt>.json,
holding the override alone; the dispatch's brief names that member and attempt as any brief does. The second form
takes a pending file that exists. The dispatch check lets the dispatch through and says why; where a triage decided a
level, or the last no-persona override records one, it does so only at that effort.

--model and --level, either or both, are read against the reachable list, found as decide.py finds it: the file the
option --reachable names, else the one the setting `reachable` in the ledger folder's config.json names, read against
that folder, its harnesses at --reachable-key. The ledger folder is --ledger, else the one the pending file lies in.
The model must be one the list offers on the parent's own harness (--parent-harness, by default the one the session's
own variables name), and the level one that model is offered there; a level alone must be one that some model there is
offered. A later no-persona override replaces an earlier one's values.

It refuses, with exit 1 and nothing written, an empty reason, a named pending file that does not exist, a call that
names neither the file nor the member's ledger, session and id, a model or a level the list does not offer, either
where no list is found, and either where the file holds the triage's own record of that decision, naming the override
to use. A list that is named and cannot be read stops the script with exit 2.

Output: one JSON object, {"pending_file", "override"}. Exit codes: 0 recorded; 1 refused, writing nothing, among the
refusals the ledger skill's scripts not found for the no-persona override's first form; 2 a reachable list that is
named cannot be read, writing nothing. --help prints this text and exits 0; an argument it cannot read exits 1.
"""

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from common import (BELOW_LINE, DISPATCHING_AGENT, EFFORT_DECISION, HARNESS_DECISION, KEEP_DECISION,  # noqa: E402
                    KEPT, LEVELS, MAP_CHOSEN, MODEL_DECISION, NO_PERSONA, PERSONA_DECISION, REACHABLE_KEY, SENT,
                    CannotRun, add_reachable_arguments, calling_harness, fail, ledger_scripts, levels_for, models_of,
                    read_arguments, read_reachable, records_of, stamp, stamped)
from common import parser as make_parser  # noqa: E402

OVERRIDE_CHOSEN_BY = DISPATCHING_AGENT
KEEP_ANSWER = 'keep'
NOT_ASKED_HERE = 'not asked (a dispatch with no persona asks no decision)'
RECORD_AGAIN = '. A dispatch with no persona records its model and level with --decision no-persona, --model and ' \
               '--level: record it again with every value it goes out with'


def effort_override(args, record, data):
    """The override entry for the effort decision, or the reason it is refused: a level the assigned harness does
    not offer the assigned model, where a record names the levels offered. The assigned model is the decision's,
    or, once the parent has overridden the model, the model passed: its levels are the ones the d7-model
    record gives it."""
    exact = record.get('exact_evidence') if isinstance(record.get('exact_evidence'), dict) else {}
    offered = exact.get('levels_offered')
    kept = data.get('overrides')
    passed = [entry.get('model_passed') for entry in (kept.get('value') if isinstance(kept, dict) else None) or []
              if isinstance(entry, dict) and entry.get('decision') == MODEL_DECISION]
    if passed:
        held = data.get('decision_records')
        models = [r for r in (held.get('value') if isinstance(held, dict) else None) or []
                  if isinstance(r, dict) and r.get('question') == MODEL_DECISION]
        model_exact = models[-1].get('exact_evidence') if models else None
        by_model = model_exact.get('levels_offered') if isinstance(model_exact, dict) else None
        offered = by_model.get(passed[-1]) if isinstance(by_model, dict) else None
        if not isinstance(offered, list):
            return None, 'the %s record gives no levels for %s, the model passed: the level cannot be checked' % (
                MODEL_DECISION, passed[-1])
    if isinstance(offered, list) and args.level not in offered:
        return None, 'the level %s is not one the assigned harness offers the assigned model: %s' % (
            args.level, ', '.join(offered) or 'none')
    return {'decision': args.decision, 'decision_level': record.get('answer'), 'level_passed': args.level,
            'reason': args.reason, 'at': stamp()}, None


def listed_override(args, record):
    """The override entry for the harness or model decision, or the reason it is refused: a value off the reachable
    list the record names (the parent's own where it names none), or the decision's own value."""
    what = 'harness' if args.decision == HARNESS_DECISION else 'model'
    value = args.harness if what == 'harness' else args.model
    exact = record.get('exact_evidence') if isinstance(record.get('exact_evidence'), dict) else {}
    reachable = list(exact.get('reachable') or []) or [exact.get('parent_%s' % what)]
    if value not in reachable:
        return None, 'the %s %r is not on the reachable list: %s' % (what, value, ', '.join(
            str(v) for v in reachable))
    if value == record.get('answer'):
        return None, '%s is the decision\'s own %s: there is nothing to override' % (value, what)
    return {'decision': args.decision, 'decision_%s' % what: record.get('answer'), '%s_passed' % what: value,
            'reason': args.reason, 'at': stamp()}, None


def persona_override(args, record):
    """The override entry for the persona decision, or the reason it is refused."""
    basis = record.get('uncertainty_basis') if isinstance(record.get('uncertainty_basis'), dict) else {}
    probability = basis.get('adequacy')
    if probability != MAP_CHOSEN and (isinstance(probability, bool) or not isinstance(probability, (int, float))):
        return None, ('the %s record carries no adequacy probability: the decision chose no persona to override '
                      '(its answer: %s)' % (args.decision, record.get('answer')))
    exact = record.get('exact_evidence') if isinstance(record.get('exact_evidence'), dict) else {}
    excluded = exact.get('excluded') if isinstance(exact.get('excluded'), dict) else {}
    roster = list(exact.get('eligible') or []) + list(excluded)
    if args.persona not in roster:
        return None, 'unknown persona %r: the roster lists %s' % (args.persona, ', '.join(roster) or 'no persona')
    answer = record.get('answer')
    persona = answer[:-len(BELOW_LINE)] if isinstance(answer, str) and answer.endswith(BELOW_LINE) else answer
    if args.persona == persona:
        return None, '%s is the decision\'s own persona: there is nothing to override' % args.persona
    if not (args.parent_persona or '').strip():
        return None, 'the parent\'s own persona is empty'
    return {'decision': args.decision, 'decision_persona': persona, 'adequacy_probability': probability,
            'parent_persona': args.parent_persona, 'persona_chosen': args.persona, 'reason': args.reason,
            'at': stamp()}, None


def keep_override(args, record, data):
    """The override entry for the keep-or-send decision, or the reason it is refused."""
    if 'kept' in data:
        return None, 'the part is already marked kept: there is no answer left to override'
    answer = record.get('answer')
    if not isinstance(answer, str) or answer.startswith('not asked'):
        return None, 'the %s decision was not asked (%s): there is no answer to override' % (KEEP_DECISION, answer)
    current = KEPT if answer == KEEP_ANSWER else SENT
    if args.outcome == current:
        return None, '%s is the outcome the answer (%s) already gives: there is nothing to override' % (
            args.outcome, answer)
    basis = record.get('uncertainty_basis') if isinstance(record.get('uncertainty_basis'), dict) else {}
    probability = basis.get('noul')
    if isinstance(probability, bool) or not isinstance(probability, (int, float)):
        probability = 'unrecorded (the decision gave no probability: %s)' % answer
    return {'decision': args.decision, 'decision_answer': answer, 'send_probability': probability,
            'outcome_chosen': args.outcome, 'reason': args.reason, 'at': stamp()}, None


def no_persona_override(args, record):
    """The override entry for a dispatch with no persona. `record` is the file's d3-figure record, or None."""
    if record is None:
        persona = 'unrecorded (the pending file holds no %s record)' % PERSONA_DECISION
    else:
        answer = record.get('answer')
        basis = record.get('uncertainty_basis') if isinstance(record.get('uncertainty_basis'), dict) else {}
        named = isinstance(answer, str) and answer and (basis.get('adequacy') == MAP_CHOSEN or (
            isinstance(basis.get('adequacy'), (int, float)) and not isinstance(basis.get('adequacy'), bool)))
        persona = (answer[:-len(BELOW_LINE)] if answer.endswith(BELOW_LINE) else answer) if named else \
            'unrecorded (the %s record named no persona: %s)' % (PERSONA_DECISION, answer)
    return {'decision': NO_PERSONA, 'decision_persona': persona, 'reason': args.reason, 'at': stamp()}, None


def no_persona_values(args, data, path):
    """({`model_passed`, `level_passed`} as given, or None; the refusal or None) for a dispatch with no persona: a
    model the reachable list offers on the parent's own harness, and a level it offers that model, or, given alone,
    some model there. A value the triage decided is overridden under its own decision. Raises CannotRun where a list
    is named and cannot be read."""
    given = [(MODEL_DECISION, 'model', args.model), (EFFORT_DECISION, 'level', args.level)]
    given = [(decision, what, value) for decision, what, value in given if value is not None]
    if not given:
        return {}, None
    for decision, what, value in given:
        if records_of(data, decision):
            return None, 'the triage assigned this member its %s: to pass another, override that decision, with ' \
                         '--pending %s --decision %s --%s <%s>' % (what, path, decision, what, what)
    if args.level is not None and args.level not in LEVELS:
        return None, 'unknown level %r: the levels are %s' % (args.level, ', '.join(LEVELS))
    harnesses, no_list = read_reachable(args, args.ledger or path.absolute().parent.parent.parent)
    if no_list:
        return None, '%s: name one with --reachable, or with `%s` in the ledger folder\'s config.json, to record a ' \
                     'model or a level' % (no_list, REACHABLE_KEY)
    harness = (args.parent_harness or '').strip() or calling_harness()
    names = [entry['name'] for entry in models_of(harnesses, harness)]
    if not names:
        return None, 'the reachable list offers no model on the parent\'s own harness, %s' % harness
    if args.model is not None and args.model not in names:
        return None, 'the model %r is not one the reachable list offers on the harness %s: %s' % (
            args.model, harness, ', '.join(names))
    offered = dict((name, levels_for(harnesses, harness, name)) for name in names if args.model in (None, name))
    if args.level is not None and not any(args.level in levels for levels in offered.values()):
        return None, 'the level %s is not one the harness %s offers: %s' % (args.level, harness, '; '.join(
            '%s takes %s' % (name, ', '.join(levels) or 'none') for name, levels in offered.items()))
    return dict(('%s_passed' % what, value) for _, what, value in given), None


def no_persona_path(args):
    """(the pending file to write, whether it may be created, or the refusal)."""
    if args.pending:
        path = Path(args.pending)
        if not path.is_file():
            return None, False, 'the pending file %s does not exist: name the member with --ledger, --session and ' \
                                '--member instead, and the file is written' % path
        return path, False, None
    if not (args.ledger and args.session and args.member):
        return None, False, 'an override of %s names --pending <file>, or the member\'s --ledger, --session and ' \
                            '--member' % NO_PERSONA
    try:
        ledger_scripts()
        import ledger
    except CannotRun as exc:
        return None, False, str(exc)
    folder = Path(args.ledger) / '.pending' / ledger.pending_name(args.session)
    name = '%s.json' % ledger.pending_name('triage-%s-%s' % (args.member, args.attempt))
    return folder / name, True, None


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = make_parser(__doc__)
    parser.add_argument('--pending')
    parser.add_argument('--ledger')
    parser.add_argument('--session')
    parser.add_argument('--member')
    parser.add_argument('--attempt', default='1')
    parser.add_argument('--decision', required=True)
    parser.add_argument('--level')
    parser.add_argument('--persona')
    parser.add_argument('--parent-persona')
    parser.add_argument('--harness')
    parser.add_argument('--model')
    parser.add_argument('--outcome')
    add_reachable_arguments(parser)
    parser.add_argument('--reason', required=True)
    args, code = read_arguments(parser, argv)
    if args is None:
        return code
    takes = (PERSONA_DECISION, EFFORT_DECISION, HARNESS_DECISION, MODEL_DECISION, KEEP_DECISION, NO_PERSONA)
    if args.decision not in takes:
        return fail(1, 'only %s take an override here, not %s' % (', '.join(takes), args.decision))
    if args.decision == EFFORT_DECISION and args.level not in LEVELS:
        return fail(1, 'unknown level %r: the levels are %s' % (args.level, ', '.join(LEVELS)))
    if args.decision == PERSONA_DECISION and not args.persona:
        return fail(1, 'an override of %s names the persona chosen instead, with --persona' % PERSONA_DECISION)
    for decision, value, option in ((HARNESS_DECISION, args.harness, '--harness'),
                                    (MODEL_DECISION, args.model, '--model')):
        if args.decision == decision and not (value or '').strip():
            return fail(1, 'an override of %s names the value passed instead, with %s' % (decision, option))
    if args.decision == KEEP_DECISION and args.outcome not in (KEPT, SENT):
        return fail(1, 'an override of %s names the outcome chosen instead, with --outcome %s or %s' % (
            KEEP_DECISION, KEPT, SENT))
    if not args.reason.strip():
        return fail(1, 'the reason is empty')
    if args.decision == NO_PERSONA:
        path, creatable, refusal = no_persona_path(args)
        if refusal:
            return fail(1, refusal)
    elif not args.pending:
        return fail(1, 'an override of %s names its pending file, with --pending' % args.decision)
    else:
        path, creatable = Path(args.pending), False
    if creatable and not path.exists():
        data = {}
    else:
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError) as exc:
            return fail(1, 'the pending file could not be read: %s' % exc)
        if not isinstance(data, dict):
            return fail(1, 'the pending file holds no JSON object: %s' % path)
    held = data.get('decision_records')
    records = held.get('value') if isinstance(held, dict) else None
    question = PERSONA_DECISION if args.decision == NO_PERSONA else args.decision
    found = [r for r in records or [] if isinstance(r, dict) and r.get('question') == question]
    if args.decision == NO_PERSONA:
        entry, refusal = no_persona_override(args, found[-1] if found else None)
        if entry is not None:
            try:
                values, refusal = no_persona_values(args, data, path)
            except CannotRun as exc:
                return fail(2, str(exc))
            entry = dict(entry, **(values or {}), keep_or_send=NOT_ASKED_HERE)
            entry['at'] = entry.pop('at')
    elif not found:
        return fail(1, 'the pending file holds no %s record: %s%s' % (
            args.decision, path, RECORD_AGAIN if args.decision in (EFFORT_DECISION, MODEL_DECISION) else ''))
    else:
        make = {EFFORT_DECISION: lambda a, r: effort_override(a, r, data), PERSONA_DECISION: persona_override,
                HARNESS_DECISION: listed_override, MODEL_DECISION: listed_override,
                KEEP_DECISION: lambda a, r: keep_override(a, r, data)}[args.decision]
        entry, refusal = make(args, found[-1])
    if refusal:
        return fail(1, refusal)
    kept = data.get('overrides')
    entries = list(kept['value']) if isinstance(kept, dict) and isinstance(kept.get('value'), list) else []
    entries.append(entry)
    data['overrides'] = stamped(entries)
    if args.decision == PERSONA_DECISION:
        data['triage_persona'] = stamped(args.persona)
        data['chosen_by'] = stamped(OVERRIDE_CHOSEN_BY)
    elif args.decision == NO_PERSONA:
        data.pop('triage_persona', None)
        data['chosen_by'] = stamped(OVERRIDE_CHOSEN_BY)
        data['kept_or_sent'] = stamped(SENT)
        data['kept_or_sent_by'] = stamped(OVERRIDE_CHOSEN_BY)
    elif args.decision == KEEP_DECISION:
        data.pop('kept_or_sent', None)
        data.pop('kept_or_sent_by', None)
        if args.outcome == SENT:
            data['kept_or_sent'] = stamped(SENT)
            data['kept_or_sent_by'] = stamped(OVERRIDE_CHOSEN_BY)
    elif args.decision == HARNESS_DECISION:
        data['harness_assigned'] = stamped(args.harness)
    path.parent.mkdir(parents=True, exist_ok=True)
    written = path.with_name(path.name + '.writing')
    written.write_text(json.dumps(data, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    os.replace(str(written), str(path))
    print(json.dumps({'pending_file': str(path), 'override': entry}, indent=1, ensure_ascii=False))
    return 0

if __name__ == '__main__':
    sys.exit(main())
