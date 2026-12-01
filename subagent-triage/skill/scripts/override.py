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

The override, when the parent sends the part with no persona at all (such a dispatch goes out as an override
with its reason):

    python3 override.py --decision no-persona --ledger <folder> --session <id> --member <id> [--attempt 1]
                          --reason <text>
    python3 override.py --decision no-persona --pending <file> --reason <text>

It appends to the `overrides` list the decision (`no-persona`), the persona decision's persona where the file holds a
d3-figure record that named one (`decision_persona`, else `unrecorded (...)` saying why), the reason and the time. It
removes `triage_persona`, since no persona goes out, and sets `chosen_by` to the dispatching agent, restamped; any
decision record is left as it was. Where no triage ran, the first form writes the member's pending triage file,
<ledger>/.pending/<session>/triage-<member>-<attempt>.json, holding the override alone; the dispatch's brief names
that member and attempt as any brief does. The second form takes a pending file that exists. The dispatch check lets
the dispatch through and says why. It refuses, with exit 1 and nothing written, an empty reason, a named pending file
that does not exist, and a call that names neither the file nor the member's ledger, session and id.

Output: one JSON object, {"pending_file", "override"}. Exit codes: 0 recorded; 1 refused, writing nothing, among the
refusals the ledger skill's scripts not found for the no-persona override's first form. --help prints this text and
exits 0; an argument it cannot read exits 1.
"""

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from common import (BELOW_LINE, EFFORT_DECISION, HARNESS_DECISION, LEVELS, MAP_CHOSEN, MODEL_DECISION,  # noqa: E402
                    NO_PERSONA, PERSONA_DECISION, CannotRun, fail, ledger_scripts, read_arguments, stamp, stamped)
from common import parser as make_parser  # noqa: E402

OVERRIDE_CHOSEN_BY = 'the dispatching agent'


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
    parser.add_argument('--reason', required=True)
    args, code = read_arguments(parser, argv)
    if args is None:
        return code
    takes = (PERSONA_DECISION, EFFORT_DECISION, HARNESS_DECISION, MODEL_DECISION, NO_PERSONA)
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
    elif not found:
        return fail(1, 'the pending file holds no %s record: %s' % (args.decision, path))
    else:
        make = {EFFORT_DECISION: lambda a, r: effort_override(a, r, data), PERSONA_DECISION: persona_override,
                HARNESS_DECISION: listed_override, MODEL_DECISION: listed_override}[args.decision]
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
