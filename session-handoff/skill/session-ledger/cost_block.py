#!/usr/bin/env python3
"""Write the close's cost keys, once, into the closing entry's `handoff-cost` in the primary held
task's lifecycle.

    python3 cost_block.py [--clock <ISO 8601>]

    exit 0    the keys written above `run-times:` in the closing entry's one `handoff-cost`; or
              every key already there with the value this run would write (a re-entry, skipped);
              or a close holding no task, whose session-log entry carries the keys, composed by
              this script's `composed`, nothing written
    exit 1    refused, nothing written: no `close-finished` stamp; reviewer-manifest misshapen; a dispatch
              label for which close-cost.py prints no row (the ids named); a key already present
              with another value (named); no closing entry for this session; the lifecycle
              changed between its read and this write, or not parsing to the lifecycle before plus
              exactly these keys (original bytes restored); or --clock without
              CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-facts.yaml, close-input.yaml or
              close-stamps.yaml, close-cost.py exiting non-zero or printing a shape this script
              does not read, or any unexpected error, as one line with no traceback
    exit 3    a declared absence: no session id

One call: `close-cost.py <session-id> <close-started-at> <reviewer>=<id> … --until
<close-finished> --harnesses <paths.HARNESSES_DIR>`, every id of a re-dispatched agent passed under
its label, the reviewer's name, and the same call with `--json` for the numbers. The keys, in this order: `harness`,
`harness-version`, `declaration-verified` as printed; `close-started-at` and `close-completed-at`
from the stamps; `<reviewer>-invoked: true`; `<reviewer>-invocation-path: scripted`;
`parent-tokens-before-close`, the facts' block; `window` and `models` as printed; `session-totals`
(the facts' before-dispatch session totals plus this reading's parent close phase and its
dispatches, counter by counter, by `yaml.safe_dump`); `parent-close-phase-tokens`,
`<reviewer>-dispatches` and `<reviewer>-totals` as printed;
`cost-note`, the call's note lines, then `Every close step but the <reviewer> dispatch: scripts, no model.` and
`dispatch-block-comparison: not applicable: a scripted close stamps no dispatch block.`

A close that dispatched no reviewer: `memory_write.py` wrote
`reviewer-manifest` with its own name as the one agent id. That id names no transcript, so it is not passed to
close-cost.py and no row is asked for it. The keys record the absence: `<reviewer>-invoked: false`;
`<reviewer>-dispatches` and `<reviewer>-totals` `none (memory_write.py wrote in the dispatch's place)`;
`session-totals` the before-dispatch totals plus the parent close phase, its `composed-from` naming the absent
dispatch; and the note's first added line `Every close step: scripts, no model; no <reviewer> dispatch ran
(memory_write.py wrote in its place).` A real dispatch is checked as before.

The lifecycle is re-read just before the write; after it the parse must equal
the lifecycle before plus exactly these keys in the one `handoff-cost`, or the original bytes are
restored and the script exits 1. A second `handoff-cost` key is never written.

Each run records its run time through `run_record.py`, `wrote` holding the lifecycle where
it wrote it. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'cost_block.py'
EXIT_REFUSED = 1
EXIT_CANNOT_RUN = 2
EXIT_ABSENT = 3


def _unexpected(exc):
    """An exception this script does not raise on purpose is 'cannot run'. One line
    on standard error naming its type, message, file and line, never a traceback; returns 2."""
    last = exc.__traceback__
    while last is not None and last.tb_next is not None:
        last = last.tb_next
    where = (f'{last.tb_frame.f_code.co_filename}:{last.tb_lineno}' if last is not None
             else 'unknown')
    message = ' '.join(str(exc).split())
    print(f'{SCRIPT}: cannot run: unexpected {type(exc).__name__}: {message} ({where})',
          file=sys.stderr)
    return EXIT_CANNOT_RUN


def _import_failed(exc):
    """A failed import is an unexpected error too: its one line, then the run-time row where
    `run_record.py` itself imports, then exit 2."""
    import time as clock
    started = clock.perf_counter()
    code = _unexpected(exc)
    try:
        import run_record as recorder
    except Exception:
        sys.exit(code)
    recorder.record(SCRIPT, started, code, [])
    sys.exit(code)


try:
    import argparse
    import copy
    import json
    import os
    import subprocess
    import time

    import yaml

    import close_common as common
    import paths
    import run_record
    import records_common
    from close_stamp import Absent, CannotRun, Refused, child_env, child_text
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote, in the order written, for its run-time row.
WROTE = []

DESCRIPTION = "Write the close's cost keys into the closing entry's handoff-cost."
# The keys, in order, and where each value comes from.
PRINTED_HEAD = ('harness', 'harness-version', 'declaration-verified')
PRINTED_TAIL = ('window', 'models')
# close-cost.py prints `harness` and `harness-version`; an older
# block says `surface` and `surface-version`, and is read under the new names.
RETIRED_KEYS = (('surface-version', 'harness-version'), ('surface', 'harness'))  # retired-name: surface
INVOCATION_PATH = 'scripted'
# The session-totals counters, and the contract counter each is read from (harness_contract.py,
# BLOCK_LABELS; close-cost.py --json).
COUNTERS = (('input-tokens', 'input'), ('cache-creation-tokens', 'cache-write'),
            ('cache-read-tokens', 'cache-read'), ('output-tokens', 'output'))
DISPATCH_COUNTER = {'input': 'input', 'cache-write': 'cache-creation', 'cache-read': 'cache-read',
                'output': 'output'}
# The agent id memory_write.py writes where no reviewer was dispatched. It names a
# script, not a transcript, so close-cost.py is asked for no row for it.
NO_DISPATCH_ID = 'memory_write.py'
NO_DISPATCH = "none (memory_write.py wrote in the dispatch's place)"


def of_reviewer(rest):
    """A key named for the reviewer, as close-cost.py prints it for the dispatch of that name."""
    return f'{paths.reviewer_word()}-{rest}'


def printed_close():
    return ('parent-close-phase-tokens', of_reviewer('dispatches'), of_reviewer('totals'))


def cost_keys():
    return (PRINTED_HEAD + ('close-started-at', 'close-completed-at', of_reviewer('invoked'),
                            of_reviewer('invocation-path'), 'parent-tokens-before-close')
            + PRINTED_TAIL + ('session-totals',) + printed_close() + ('cost-note',))


def dispatch_names():
    """The dispatches close-cost.py reads, by name: the reviewer's alone."""
    return (paths.reviewer_word(),)


def printed_keys(printed):
    """{key: [lines]} for each key directly under the printed `handoff-cost:`, each key's lines as
    printed (comment and continuation lines kept), from close-cost.py's text."""
    lines = printed.split('\n')
    start = next((i for i, line in enumerate(lines) if line.strip() == 'handoff-cost:'), None)
    if start is None:
        raise CannotRun('close-cost.py printed no handoff-cost: block')
    depth = len(lines[start]) - len(lines[start].lstrip())
    keys, current, inner = {}, None, None
    for line in lines[start + 1:]:
        if not line.strip():
            if current is not None:
                keys[current].append(line)
            continue
        indent = len(line) - len(line.lstrip())
        if indent <= depth:
            break
        if inner is None:
            inner = indent
        if indent == inner and not line.lstrip().startswith('#'):
            current = line.strip().split(':', 1)[0]
            keys[current] = [line]
        elif current is not None:
            keys[current].append(line)
    for key in keys:
        while keys[key] and not keys[key][-1].strip():
            keys[key].pop()
    for old, new in RETIRED_KEYS:
        if old in keys and new not in keys:
            first = keys[old][0]
            at = first.index(old)
            keys[new] = [first[:at] + new + first[at + len(old):]] + keys.pop(old)[1:]
    return keys, inner


def printed_head(printed):
    """{key: value} for PRINTED_HEAD's keys in a printed `handoff-cost:` block, each value its line's
    text after the colon; a key the block does not carry is absent."""
    keys, _inner = printed_keys(printed)
    return dict((key, keys[key][0].split(':', 1)[1].strip()) for key in PRINTED_HEAD if key in keys)


def reindented(lines, old, new):
    """The lines moved from indent `old` to indent `new`, every line by the same amount."""
    out = []
    for line in lines:
        if not line.strip():
            out.append('')
        elif len(line) - len(line.lstrip()) >= old:
            out.append(' ' * new + line[old:])
        else:
            raise CannotRun(f'a printed line sits left of its block: {line!r}')
    return out


def block_lines(text, new_indent):
    """A facts block as close_facts.py copied it (its heading line included), re-indented."""
    lines = text.rstrip('\n').split('\n')
    old = len(lines[0]) - len(lines[0].lstrip())
    return reindented(lines, old, new_indent)


def dumped_key(key, value, indent):
    text = yaml.safe_dump({key: value}, default_flow_style=False, sort_keys=False,
                          allow_unicode=True, width=100)
    return [' ' * indent + line if line else line for line in text.rstrip('\n').split('\n')]


def dispatch_ids(data, session_id):
    """{label: [agent ids]}; a label is [] where memory_write.py's id stands alone, since no agent was
    dispatched."""
    dispatches = records_common.manifests(data, session_id)
    return {dispatch: ([] if list(ids) == [NO_DISPATCH_ID] else list(ids)) for dispatch, ids, _text in dispatches}


def dispatched(ids):
    return any(ids.get(dispatch) for dispatch in dispatch_names())


def close_cost(session_id, started, finished, ids, with_json):
    command = [sys.executable, str(paths.LEGACY_TOOLS / 'close-cost.py'), session_id, started]
    command += [f'{dispatch}={agent}' for dispatch in dispatch_names() for agent in ids.get(dispatch, ())]
    command += ['--until', finished, '--harnesses', str(paths.HARNESSES_DIR)]
    if with_json:
        command.append('--json')
    environment = child_env(dict(os.environ, **paths.tool_variables(HARNESSES=str(paths.HARNESSES_DIR))))
    try:
        done = subprocess.run(command, cwd=str(paths.REPO_ROOT), capture_output=True,
                              env=environment)
    except OSError as exc:
        raise CannotRun(f'close-cost.py could not be started: {exc}')
    if done.returncode != 0:
        said = ' '.join(done.stderr.decode('utf-8', 'replace').split())
        raise CannotRun(f'close-cost.py exited {done.returncode}: {said}')
    shown = ' '.join(['close-cost.py'] + command[2:command.index('--harnesses')])
    return child_text(done.stdout), shown


def check_dispatches(listing, ids):
    """Each label prints one row whose ids are the ids given, in order; else exit 1 naming them."""
    rows = {str(r.get('dispatch')): r for r in listing.get('dispatches') or [] if isinstance(r, dict)}
    for dispatch in dispatch_names():
        if not ids.get(dispatch):
            # No agent was dispatched: no row is asked for, and one printed is beyond what was asked.
            if dispatch in rows:
                raise CannotRun(f'close-cost.py printed a row for the {dispatch} dispatch, which no agent ran')
            continue
        row = rows.get(dispatch)
        if row is None or list(row.get('agent_ids') or []) != ids[dispatch]:
            raise Refused(f'close-cost.py printed no row for the {dispatch} dispatch ({"+".join(ids[dispatch])}); '
                          'an agent id names no transcript of this session')
    extra = sorted(set(rows) - set(dispatch_names()))
    if extra:
        raise CannotRun(f'close-cost.py printed rows for {extra}, beyond the {paths.reviewer()} dispatch')


def number(value):
    return isinstance(value, int) and not isinstance(value, bool)


def session_totals(facts, listing, close_command, ran=True):
    """The facts' before-dispatch session totals plus the close reading's parent close phase and
    its dispatches, counter by counter; a counter that is not a number in any of the three readings is
    that counter's named absence, since a partial sum is a floor. Where no dispatch `ran`, the
    dispatches add nothing and are named absent in `composed-from`."""
    tokens = facts.get('tokens') or {}
    text = tokens.get('session-totals')
    try:
        before = (yaml.safe_load(text) or {}).get('session-totals') if text else None
    except yaml.YAMLError as exc:
        raise CannotRun(f'close-facts.yaml\'s session-totals does not parse: {exc}')
    if not isinstance(before, dict):
        raise CannotRun('close-facts.yaml holds no tokens.session-totals block')
    parent = (listing.get('parent') or {})
    parent_totals = parent.get('totals') or {}
    dispatches = [r for r in listing.get('dispatches') or [] if isinstance(r, dict)]
    out = {}
    # Where the parent close-phase reading is absent (no parent turn in the close
    # window), session-totals is the before-dispatch reading plus the dispatch rows read in the
    # close window, counter by counter, so no figure read in the close is dropped; composed-from
    # names the three sources and the absent one. The plain sum stands where all readings are present.
    if not any(number(parent_totals.get(counter)) for _name, counter in COUNTERS):
        for name, counter in COUNTERS:
            lacking = []
            if not number(before.get(name)):
                lacking.append('the before-dispatch session-totals')
            lacking += [f'the {r.get("dispatch")} dispatch' for r in dispatches
                        if not number((r.get('totals') or {}).get(counter))]
            out[name] = (f'unrecorded ({", ".join(lacking)} lacks {name})' if lacking
                         else before[name] + sum(r['totals'][counter] for r in dispatches))
        out['basis'] = '/'.join(sorted(set([str(before.get('basis'))]
                                           + [str(r.get('basis')) for r in dispatches])))
        reasons = sorted({absence(parent_totals.get(c)) for _n, c in COUNTERS})
        sources = {'before-close': str(tokens.get('command'))}
        for r in dispatches:
            ids = '+'.join(r.get('agent_ids') or [str(r.get('agent_id'))])
            sources[str(r.get('dispatch'))] = f'{close_command}: the {r.get("dispatch")} dispatch ({ids})'
        sources['parent-close-phase'] = (f'absent: {close_command} read no parent close phase: '
                                         + '; '.join(reasons))
        if not ran:
            sources[paths.reviewer_word()] = NO_DISPATCH
        out['composed-from'] = sources
        return out
    for name, counter in COUNTERS:
        lacking = []
        if not number(before.get(name)):
            lacking.append('the before-dispatch session-totals')
        if not number(parent_totals.get(counter)):
            lacking.append('parent-close-phase-tokens')
        if ran and (not dispatches
                    or not all(number((r.get('totals') or {}).get(counter)) for r in dispatches)):
            lacking.append(of_reviewer('totals'))
        if lacking:
            out[name] = f'unrecorded ({", ".join(lacking)} lacks {name})'
        else:
            out[name] = (before[name] + parent_totals[counter]
                         + sum(r['totals'][counter] for r in dispatches))
    bases = [str(before.get('basis')), str(parent.get('basis'))] + [str(r.get('basis'))
                                                                     for r in dispatches]
    out['basis'] = '/'.join(sorted(set(bases)))
    out['composed-from'] = {'before-close': str(tokens.get('command')), 'close': close_command}
    if not ran:
        out['composed-from'][paths.reviewer_word()] = NO_DISPATCH
    return out


def note_lines(printed_note, indent, ran=True):
    """The call's cost-note, its folded lines, then this script's two lines, as one folded scalar; where no
    dispatch `ran`, the first of the two says so."""
    body = [line.strip() for line in printed_note[1:] if line.strip()]
    if not printed_note or printed_note[0].strip() != 'cost-note: >':
        raise CannotRun('close-cost.py printed its cost-note in a form this script does not read')
    added = [f'Every close step but the {paths.reviewer()} dispatch: scripts, no model.' if ran else
             f'Every close step: scripts, no model; no {paths.reviewer()} dispatch ran (memory_write.py wrote in its '
             'place).',
             'dispatch-block-comparison: not applicable: a scripted close stamps no dispatch block.']
    return ([' ' * indent + 'cost-note: >']
            + [' ' * (indent + 2) + line for line in body + added])


def absence(value):
    """A counter as the row holds it: the number, or close-cost.py's named absence as it prints it,
    `unrecorded (<kind>: <reason>)`."""
    if number(value):
        return value
    if isinstance(value, dict):
        return f"{value.get('value', 'unrecorded')} ({value.get('kind')}: {value.get('reason')})"
    return f'unrecorded ({value!r} is not a count)'


def parent_block(listing):
    """`parent-close-phase-tokens` from the --json reading: each counter, or its named absence."""
    parent = listing.get('parent') or {}
    totals = parent.get('totals') or {}
    out = {name: absence(totals.get(counter)) for name, counter in COUNTERS}
    out['basis'] = str(parent.get('basis'))
    return out


def dispatches_block(listing):
    """The dispatches' totals from the --json reading: the dispatches' sum per counter, or the counter's
    named absence where a dispatch lacks it, since a partial sum is a floor."""
    dispatches = [r for r in listing.get('dispatches') or [] if isinstance(r, dict)]
    out = {}
    for counter, label in DISPATCH_COUNTER.items():
        lacking = [str(r.get('dispatch')) for r in dispatches if not number((r.get('totals') or {}).get(counter))]
        out[label] = (f'unrecorded (the {", ".join(lacking)} dispatch lacks {label})' if lacking or not dispatches
                      else sum(r['totals'][counter] for r in dispatches))
    out['basis'] = '/'.join(sorted(set(str(r.get('basis')) for r in dispatches))) or 'unrecorded'
    return out


def parses(lines, indent):
    try:
        value_of(lines, indent)
    except yaml.YAMLError:
        return False
    return True


def without_costs(started, finished, indent):
    """The keys a close writes where the settings name no folder of tools holding close-cost.py: its two times, and
    each role unrecorded."""
    values = (('harness', common.NO_TOOL), ('close-started-at', str(started)), ('close-completed-at', str(finished)),
              ('models', common.NO_TOOL), ('session-totals', common.NO_TOOL))
    return [(key, dumped_key(key, value, indent)) for key, value in values]


def composed(session_id, facts, data, stamps, indent):
    """[(key, [lines])] in order, each key's lines at `indent`, and the close command."""
    finished = stamps.get('close-finished')
    if not finished:
        raise Refused('close-stamps.yaml holds no close-finished stamp; run close_stamp.py close '
                      'finished after the close commit first')
    started = stamps.get('close-started') or facts.get('close-started-at')
    if not started:
        raise CannotRun('close-stamps.yaml holds no close-started stamp')
    if not common.runs('costs'):
        return without_costs(started, finished, indent)
    ids = dispatch_ids(data, session_id)
    printed, command = close_cost(session_id, started, finished, ids, with_json=False)
    listed, _shown = close_cost(session_id, started, finished, ids, with_json=True)
    try:
        listing = json.loads(listed)
    except ValueError as exc:
        raise CannotRun(f'close-cost.py --json printed no JSON: {exc}')
    check_dispatches(listing, ids)
    ran = dispatched(ids)
    keys, inner = printed_keys(printed)
    # close-cost.py prints no key of the reviewer's where it was asked for no dispatch.
    closing = printed_close()
    absent = () if ran else closing[1:]
    wanted = tuple(k for k in PRINTED_HEAD + PRINTED_TAIL + closing + ('cost-note',) if k not in absent)
    missing = [k for k in wanted if k not in keys]
    if missing:
        raise CannotRun(f'close-cost.py printed no {", ".join(missing)} under handoff-cost:')
    before = (facts.get('tokens') or {}).get('parent-tokens-before-close')
    if not isinstance(before, str) or not before.strip():
        raise CannotRun('close-facts.yaml holds no tokens.parent-tokens-before-close block')
    out = []
    for key in cost_keys():
        if key in absent:
            lines = dumped_key(key, NO_DISPATCH, indent)
        elif key in PRINTED_HEAD + PRINTED_TAIL + closing:
            lines = reindented(keys[key], inner, indent)
            # close-cost.py prints an absent counter as
            # `<counter>: unrecorded (<kind>: <reason>)`, which does not parse as YAML. Such a block
            # is written from the --json reading instead, each absent counter its named absence.
            if not parses(lines, indent):
                if key == 'parent-close-phase-tokens':
                    lines = dumped_key(key, parent_block(listing), indent)
                elif key == of_reviewer('totals'):
                    lines = dumped_key(key, dispatches_block(listing), indent)
                else:
                    raise CannotRun(f'close-cost.py printed {key} in a form that does not parse as '
                                    'YAML and the --json reading does not carry')
        elif key == 'close-started-at':
            lines = dumped_key(key, str(started), indent)
        elif key == 'close-completed-at':
            lines = dumped_key(key, str(finished), indent)
        elif key == of_reviewer('invoked'):
            lines = dumped_key(key, ran, indent)
        elif key == of_reviewer('invocation-path'):
            lines = dumped_key(key, INVOCATION_PATH, indent)
        elif key == 'parent-tokens-before-close':
            lines = block_lines(before, indent)
        elif key == 'session-totals':
            lines = dumped_key(key, session_totals(facts, listing, command, ran), indent)
        else:
            lines = note_lines(keys['cost-note'], indent, ran)
        out.append((key, lines))
    return out


def value_of(lines, indent):
    """The value a key's lines parse to, read at their own indent."""
    # Each line ends with its newline, as it will inside the lifecycle: a folded scalar keeps its
    # last line break only where one follows it.
    text = ''.join((line[indent:] if line.strip() else '') + '\n' for line in lines)
    parsed = yaml.safe_load(text)
    return next(iter(parsed.values()))


def where_to_insert(text, session_id):
    """(lines, insert-at line, indent, list key, index, cost exists, cost keys present)."""
    root = yaml.compose(text)
    list_key, index, entry = common.closing_entry(root, session_id)
    lines = text.split('\n')
    costs = [(k, v) for k, v in entry.value if k.value == 'handoff-cost']
    if len(costs) > 1:
        raise Refused('the closing entry holds two handoff-cost keys; a second is never written')
    if not costs:
        indent = entry.value[0][0].start_mark.column
        return lines, common.last_line(entry, lines) + 1, indent, list_key, index, False, {}
    key_node, cost = costs[0]
    if not isinstance(cost, yaml.MappingNode):
        raise Refused("the closing entry's handoff-cost is not a mapping")
    if not cost.value:
        return (lines, key_node.start_mark.line + 1, key_node.start_mark.column + 2, list_key,
                index, True, {})
    indent = cost.value[0][0].start_mark.column
    present = {k.value: k for k, _v in cost.value}
    if 'run-times' in present:
        at = present['run-times'].start_mark.line
    else:
        at = common.last_line(cost, lines) + 1
    return lines, at, indent, list_key, index, True, present


def run(args):
    common.clock_now(args)
    session_id, _folder, facts, data, stamps = common.read_close()
    held = common.recorded_tasks(data)
    if not held:
        # session_log_entry.py writes the keys, by composed(), into the
        # entry's handoff-cost block.
        print('cost: no task: the session-log entry carries the cost keys (session_log_entry.py)')
        return 0
    claims = records_common.present_set(data, session_id)
    lifecycle = records_common.record_of(claims, held[0], 'lifecycle')
    first = lifecycle.path.read_bytes()
    text = first.decode('utf-8')
    lines, at, indent, list_key, index, has_cost, present = where_to_insert(text, session_id)
    keys = composed(session_id, facts, data, stamps, indent + (0 if has_cost else 2))
    before = yaml.safe_load(text)
    current = (before[list_key][index].get('handoff-cost') or {}) if has_cost else {}
    adding, skipped = [], []
    for key, key_lines in keys:
        value = value_of(key_lines, indent + (0 if has_cost else 2))
        if key in current:
            if current[key] != value:
                raise Refused(f'{lifecycle.rel()}: handoff-cost already holds {key} with another '
                              f'value ({json.dumps(current[key], default=str)[:200]}); nothing '
                              'written')
            skipped.append(key)
            continue
        adding.append((key, key_lines, value))
    if not adding:
        print(f'cost keys: every key already in {lifecycle.rel()} with this value (re-entry); '
              'skipped')
        return 0
    block = [line for _key, key_lines, _value in adding for line in key_lines]
    if not has_cost:
        block = [' ' * indent + 'handoff-cost:'] + block
    lines[at:at] = block
    new_text = '\n'.join(lines)
    expected = copy.deepcopy(before)
    entry = expected[list_key][index]
    if entry.get('handoff-cost') is None:
        entry['handoff-cost'] = {}
    old_cost = entry['handoff-cost']
    merged = {}
    for key, value in old_cost.items():
        if key == 'run-times':
            for new_key, _lines, new_value in adding:
                merged[new_key] = new_value
        merged[key] = value
    if 'run-times' not in old_cost:
        for new_key, _lines, new_value in adding:
            merged[new_key] = new_value
    entry['handoff-cost'] = merged

    def check(_old, written):
        after = yaml.safe_load(written)
        if after != expected:
            raise Refused(f'{lifecycle.path} does not parse to the lifecycle before plus exactly '
                          'the cost keys in its one handoff-cost, every other value unchanged')
        if written.count('handoff-cost:') != text.count('handoff-cost:') + (0 if has_cost else 1):
            raise Refused(f'{lifecycle.path}: a second handoff-cost key would be written')

    common.save_checked(lifecycle.path, first, new_text, check)
    WROTE.append(lifecycle.path)
    print(f'cost keys: {len(adding)} written into {lifecycle.rel()}'
          + (f'; {len(skipped)} already there' if skipped else ''))
    return 0


class _Parser(argparse.ArgumentParser):
    """An argument error is a refusal on input, exit 1, not argparse's exit 2."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print(f'{self.prog}: refused: {message}', file=sys.stderr)
        sys.exit(EXIT_REFUSED)


def _exit_code(exc):
    """The code a SystemExit carries, as the process would report it."""
    if exc.code is None:
        return 0
    return exc.code if isinstance(exc.code, int) else 1


def _run(argv):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except (AttributeError, ValueError):
        pass
    parser = _Parser(prog=SCRIPT, description=DESCRIPTION)
    parser.add_argument('--clock', help='pin the time; tests only, needs CLOSE_TOOLS_TEST=1')
    args = parser.parse_args(argv)
    try:
        return run(args)
    except Refused as exc:
        print(f'{SCRIPT}: refused: {exc}', file=sys.stderr)
        return EXIT_REFUSED
    except CannotRun as exc:
        print(f'{SCRIPT}: cannot run: {exc}', file=sys.stderr)
        return EXIT_CANNOT_RUN
    except Absent as exc:
        print(f'{SCRIPT}: absent: {exc}', file=sys.stderr)
        return EXIT_ABSENT


def main(argv=None):
    started = time.perf_counter()
    code = 1
    try:
        code = _run(argv)
    except SystemExit as exc:
        code = _exit_code(exc)
    except Exception as exc:  # an unexpected error is 'cannot run'
        code = _unexpected(exc)
    finally:
        run_record.record(SCRIPT, started, code, WROTE)
    return code


if __name__ == '__main__':
    sys.exit(main())
