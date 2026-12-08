#!/usr/bin/env python3
"""Record that the parent keeps a part and does it itself, in the part's own pending triage file, in a shell call of
its own, before it starts the part.

    python3 keep.py --pending <file>

The file is the part's pending triage file, <ledger>/.pending/<session>/triage-<member>-<attempt>.json, as decide.py
wrote it. The script stamps the outcome, `kept_or_sent` as `kept`, and who chose it, `kept_or_sent_by`: the planning
skill, where the keep-or-send decision answered `keep`; the dispatching agent, where an override of that decision
(override.py --decision d8-keep --outcome kept) chose the keep, or where no keep-or-send was asked and the part came
back to the parent; and, for a stage, the pipeline that fixes it. Any override stays in the file's `overrides`, with
its reason. Last, it writes the kept mark, `kept`, stamped `true`, and exits 0. At the PostToolUse of this shell call
the ledger's capture writes the file as a kept record, which is no call, and removes it.

It refuses, with exit 1 and the file unchanged:

  * a file that does not exist, cannot be read or is already marked kept;
  * a part custody binds where the parent's own persona, the file's `sender`, is not a custodian of every unit the
    part works on (`custody_binds` and `custodians`): such a part goes only to a custodian. Where the sender is
    unrecorded, the parent is no custodian. The comparison chooses no figure, and no decision reads it;
  * a part custody sent back to the parent as a finding because the form's builder, or a stage's pipeline figure,
    is not a custodian: no one takes its place, the parent included, until the register names that figure;
  * a stage a pipeline fixes, unless the figure it fixes is the parent's own persona and no independence condition the
    stage carries excludes the parent's own harness or model (the harness and model decisions' records);
  * a part whose keep-or-send answer is `send` or `unrecorded (<reason>)`, where no override of the answer chose
    `kept`: override it first, with a reason;
  * a part to be sent with no persona (a no-persona override in the file).

Output: one JSON object, {"pending_file", "kept_or_sent", "kept_or_sent_by", "override"}, the last the override of the
answer that chose the keep, or null. Exit codes: 0 recorded; 1 refused, writing nothing. --help prints this text and
exits 0; an argument it cannot read exits 1.
"""

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from common import (DISPATCHING_AGENT, FIXED_BY, HARNESS_DECISION, KEEP_DECISION, KEPT, MODEL_DECISION,  # noqa: E402
                    NO_PERSONA, PERSONA_DECISION, PIPELINE_RULE, BUILDER_RULE, PLANNING_SKILL, custody_record, fail,
                    parent_outside_custody, read_arguments, records_of, stamped, text, value_of)
from common import parser as make_parser  # noqa: E402

KEPT_MARK = 'kept'
KEEP_ANSWER = 'keep'


def overrides_of(data):
    held = data.get('overrides')
    return [o for o in (held.get('value') if isinstance(held, dict) else None) or [] if isinstance(o, dict)]


def stage_refusal(data, pipeline):
    """Why the parent may not keep the stage the pipeline `pipeline` fixes, or None."""
    figure, sender = value_of(data, 'triage_persona'), value_of(data, 'sender')
    if not text(sender) or sender.startswith('unrecorded (') or figure != sender:
        return 'the pipeline %s fixes %s for the stage, not the parent\'s own persona (%s): send the stage to %s' % (
            pipeline, figure, sender or 'unrecorded', figure)
    for question, what in ((HARNESS_DECISION, 'harness'), (MODEL_DECISION, 'model')):
        found = records_of(data, question)
        exact = found[-1].get('exact_evidence') if found else None
        exact = exact if isinstance(exact, dict) else {}
        own = exact.get('parent_%s' % what)
        if own in (exact.get('excluded_by_independence') or []):
            return 'the stage\'s independence condition excludes the parent\'s own %s, %s: send the stage to %s' % (
                what, own, figure)
    return None


def keep(data):
    """(the outcome's chooser, the override that chose the keep or None), or raises ValueError saying why the keep is
    refused."""
    if KEPT_MARK in data:
        raise ValueError('the part is already marked kept')
    if any(o.get('decision') == NO_PERSONA for o in overrides_of(data)):
        raise ValueError('the file records a dispatch with no persona: the part is to be sent, not kept')
    held = custody_record(data) or {}
    if held.get('sends_back') in (BUILDER_RULE, PIPELINE_RULE):
        raise ValueError('custody sent the part back to the parent as a finding (%s): no one takes it in that '
                         'figure\'s place, the parent included, until the register names it a custodian'
                         % held['sends_back'])
    outside = parent_outside_custody(data, held or None)
    if outside:
        raise ValueError(outside)
    found = records_of(data, PERSONA_DECISION)
    basis = found[-1].get('uncertainty_basis') if found else None
    pipeline = basis.get('fixed_by') if isinstance(basis, dict) else None
    if text(pipeline):
        refusal = stage_refusal(data, pipeline)
        if refusal:
            raise ValueError(refusal)
        return FIXED_BY % pipeline, None
    answers = records_of(data, KEEP_DECISION)
    chose = [o for o in overrides_of(data) if o.get('decision') == KEEP_DECISION]
    if chose and chose[-1].get('outcome_chosen') == KEPT:
        return DISPATCHING_AGENT, chose[-1]
    if not answers:
        # No keep-or-send was asked: the part came back to the parent, which now does it itself.
        return DISPATCHING_AGENT, None
    answer = answers[-1].get('answer')
    if answer == KEEP_ANSWER:
        return PLANNING_SKILL, None
    raise ValueError('the keep-or-send answer is %s, not keep: override it first, with override.py --decision %s '
                     '--outcome kept --reason <text>' % (answer, KEEP_DECISION))


def write(path, data):
    writing = path.with_name(path.name + '.writing')
    writing.write_text(json.dumps(data, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    os.replace(str(writing), str(path))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = make_parser(__doc__)
    parser.add_argument('--pending', required=True)
    args, code = read_arguments(parser, argv)
    if args is None:
        return code
    path = Path(args.pending)
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        return fail(1, 'the pending file could not be read: %s' % exc)
    if not isinstance(data, dict):
        return fail(1, 'the pending file holds no JSON object: %s' % path)
    try:
        chooser, override = keep(data)
    except ValueError as exc:
        return fail(1, 'the keep is refused: %s' % exc)
    data['kept_or_sent'] = stamped(KEPT)
    data['kept_or_sent_by'] = stamped(chooser)
    write(path, data)
    # The kept mark is the last thing written: only a file carrying it becomes a kept record.
    data[KEPT_MARK] = stamped(True)
    write(path, data)
    print(json.dumps({'pending_file': str(path), 'kept_or_sent': KEPT, 'kept_or_sent_by': chooser,
                      'override': override}, indent=1, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
