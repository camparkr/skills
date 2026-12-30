#!/usr/bin/env python3
"""Write this invocation's record once, on all three sides: the lifecycle entry, the figure-log entry and the envelope
phase block. One script writes every side, so that they agree.

    python3 invocation_records.py [--clock <ISO 8601>]

    exit 0    written; or this close's entries already stand and equal what this run would write
              (a re-entry); or no held task
    exit 1    refused, nothing written: for a role the register gives a stage, `rework` at
              invocation_seq 1 (invocation_seq above 1 with no `rework` is a counted rework,
              written, not refused; for a role it names in no
              row nothing about `rework` is refused, and a given `rework` is written as one); a block named by
              `phase-artifacts` or
              `phase-complete` that the envelope lacks (this session's own block, where lacking, is
              inserted); the register giving the stage no
              envelope phase; the lifecycle or envelope absent; this close's entry
              differing from what this run would write (the file and key named); models of
              several families; a file changed under the script, or a write not parsing to the
              intended change (every file this run wrote restored); or --clock without
              CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-facts.yaml, close-input.yaml or
              close-stamps.yaml, the records tool not loading, git failing, or any unexpected
              error, as one line with no traceback
    exit 3    a declared absence: no session id

The values. The register row (stage, composite id, envelope phase, stage kind) through the records
tool's readers, or the input's `stage` and `envelope-phase` for a role it names in no row;
invocation_seq and invocation_type by `records_common.invocation`; the model joined by `/` and its
family by the tool's `model_family`; the record fields by `records_common.record_fields`:
`environment` the machine by `close_common.environment`, `harness` the facts'
`harness`, `figure` the input's `invoking-figure`, the group the role's own file's, the kind of work the
input's `work-kind`, `effort` the facts'; `output`, `artifact`, `rework`, `escalations`, `figure-specific`,
`phase-artifacts` and `phase-complete` from the input. The lifecycle entry's keys, in order, the group and the kind of
work under the records' own words for them (`paths.record_word`):
lifecycle_stage, composite_id, invocation_seq, figure, <group>, <kind of work>, execution_type,
invocation_type, output, artifact, gate_decision, outcome_recipients, session, date,
close_started_at, environment, harness, model, effort, git_commit `[pending]`, injection_context,
notes (fixed text). The figure-log entry's: task_id, composite_id, invocation_seq, lifecycle_stage,
figure, <group>, <kind of work>, session, date, close_started_at, environment, harness, model, effort,
actor_model_family, invocation_type, artifact, injection_context, provenance, rework_cause,
downstream_outcome, figure_specific. A role log absent beside an
envelope and lifecycle is created with the template's header and this one entry. Both
entries' injection_context is `unrecorded (no harness records it)`, the text create-task-records.py
writes at a first close; the input's `injection-context`, where still given, is not read.

The envelope phase block (the register's or the input's): each facts model not in `models_used`
appended; the pointer appended to `token_readings` where absent; `artifact` from `phase-artifacts`
for each block it names; the record fields the template gives the block (`environment`, `harness`,
`figure` and the group), each set where the block holds it empty or lacks it, and left where it holds a
value; for each `{phase, notes}` of `phase-complete`, that block's `date` from the
clock and ` Phase summary (session <id>, <date>): <notes>` appended to its notes, both skipped where
that summary for this session is already there; where the block carries `escalations`, the
input's count added and its reasons' union taken (once, with this close's figure-log entry); where
it carries `rework_triggered`, a rework sets it, `rework_scope` and `rework_cause`. A counted rework
(a role the register gives a stage, invocation_seq above 1,
no `rework` given) is written with invocation_type `rework`; it sets `rework_triggered` only, and the
role log's `rework_cause` stays null, since scope and cause are not facts the script reads. No
token counter is ever written.

Re-entry. This close's own entry (an entry of this session the file at its base does not hold) is
compared with what this run would write on the keys it carries, less `git_commit`, `handoff-cost`
and `survey`, which other scripts own; for an entry create-task-records.py wrote this close (its file
in this close's task_records_create.py row), less its `notes`, each `figure_specific` value compared
as the string passed to the tool. Equal is skipped; different is exit 1 naming the file
and key.

Each run records its run time through `run_record.py`, `wrote` each file changed, in order.
Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'invocation_records.py'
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
    import time
    import yaml
    import records_common as records
    import close_common as common
    import paths
    import run_record
    from close_stamp import Absent, CannotRun, Refused
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote, in the order written, for its run-time row.
WROTE = []
# Further fields of this run's row, where the script has one.
ROW_EXTRA = {}

DESCRIPTION = "Write this invocation's lifecycle entry, figure-log entry and envelope phase-block fields."

TOOL_SCRIPT = 'task_records_create.py'
OWNED_ELSEWHERE = ('git_commit', 'handoff-cost', 'survey')
# No harness records what it put into the session's context; the
# text create-task-records.py writes at a first close.
NO_INJECTION = 'unrecorded (no harness records it)'
NOTES = ('Written by invocation_records.py at the close started {started}, from close-input.yaml '
         'and close-facts.yaml.')
SUMMARY = ' Phase summary (session {session}, {date}): {notes}'
FIGURE_LOG_VERSION = '1.1.0'


def phase_fields():
    """The record fields an envelope phase carries, as the template gives them."""
    return ('environment', 'harness', 'figure', paths.record_word('group'))


def group_and_kind(fields):
    """The two record fields whose names the settings give."""
    return {word: fields[word] for word in (paths.record_word('group'), paths.record_word('work-kind'))}


def rework_of(data):
    value = data.get('rework')
    return value if isinstance(value, dict) else None


def lifecycle_entry(data, facts, row, seq, kind, fields, model, started):
    rework = rework_of(data)
    notes = NOTES.format(started=started)
    if rework is not None:
        cause = rework.get('cause') or {}
        notes += f' Rework: {rework.get("scope")}; cause: {cause.get("description")}.'
    return {
        'lifecycle_stage': row['stage'], 'composite_id': row['composite'], 'invocation_seq': seq,
        'figure': fields['figure'], **group_and_kind(fields),
        'execution_type': 'mechanical' if row.get('stage_kind') == 'transport' else 'llm',
        'invocation_type': kind, 'output': data.get('stage-output'), 'artifact': data.get('artifact'),
        'gate_decision': None, 'outcome_recipients': None, 'session': facts['session-id'],
        'date': facts['session-date'], 'close_started_at': started,
        'environment': fields['environment'], 'harness': fields['harness'], 'model': model,
        'effort': fields['effort'], 'git_commit': '[pending]',
        'injection_context': NO_INJECTION, 'notes': notes}


def rework_cause(data, task):
    rework = rework_of(data)
    if rework is None:
        return None
    cause = rework.get('cause') or {}
    stage = cause.get('originating-stage')
    composite = None
    if stage is not None:
        module = records.tool()
        rows = records.halted(module.read_register, records.tool_root())
        match = [r for r in rows if r.get('lifecycle_stage') == stage]
        if match:
            found = match[0]
            actor = str(cause.get('originating-actor') or '')
            actors = str(found.get('actor', '')).split('|')
            if found.get('composite_ids') and actor in actors:
                composite = found['composite_ids'][actors.index(actor)]
            else:
                composite = found.get('composite_id')
    return {'originating_composite_id': composite, 'originating_task_entry': None,
            'criterion_id': cause.get('criterion-id'), 'description': cause.get('description')}


def figure_entry(data, facts, row, seq, kind, fields, model, family, started, task, figure):
    return {
        'task_id': task, 'composite_id': row['composite'], 'invocation_seq': seq,
        'lifecycle_stage': row['stage'], 'figure': fields['figure'], **group_and_kind(fields),
        'session': facts['session-id'], 'date': facts['session-date'],
        'close_started_at': started, 'environment': fields['environment'],
        'harness': fields['harness'], 'model': model, 'effort': fields['effort'],
        'actor_model_family': family, 'invocation_type': kind,
        'artifact': data.get('artifact'), 'injection_context': NO_INJECTION,
        'provenance': 'agent-written', 'rework_cause': rework_cause(data, task),
        'downstream_outcome': {'next_stage_verdict': None, 'rework_triggered_downstream': False},
        'figure_specific': records.payload(figure, data)}


def compared(existing, wanted, by_tool):
    """The first key on which `existing` (this close's entry as it stands) differs from `wanted`,
    over the keys it carries less those another writer owns; None where equal."""
    for key in existing:
        if key in OWNED_ELSEWHERE or key not in wanted:
            continue
        if by_tool and key == 'notes':
            continue
        have, want = existing[key], wanted[key]
        if by_tool and key == 'figure_specific' and isinstance(have, dict) and isinstance(want, dict):
            have = {k: records.passed_value(v) for k, v in have.items()}
            want = {k: records.passed_value(v) for k, v in want.items()}
        if have != want:
            return key
    return None


def place_entry(path, first, document, base, wanted, session_id, list_key, by_tool):
    """(new text, expected document) appending `wanted`, or None where this close's entry stands
    equal; exit 1 where it stands different."""
    mine = records.own_indexes(document, base, session_id)
    if mine:
        existing = records.list_of(document)[1][mine[-1]]
        key = compared(existing, wanted, by_tool)
        if key is not None:
            raise Refused(f'{path}: this close\'s entry differs from what this run would write at '
                          f'{key}: {existing.get(key)!r}, not {wanted.get(key)!r}')
        print(f'records: {path}: this close\'s entry stands; skipped')
        return None
    text = records.append_list_item(first.decode('utf-8'), list_key, wanted)
    expected = records.expect(document, lambda d: d[list_key].append(wanted))
    return text, expected


def unopened(value):
    """True where a phase block holds nothing yet: absent, null, or only the template's empty
    values ("", [], {}, null, 0, false), at any depth."""
    if isinstance(value, dict):
        return all(unopened(v) for v in value.values())
    return value in (None, '', [], 0, False)


def phase_mapping(document, name):
    """A phase block as a mapping to write into: refused where the envelope lacks the key."""
    if name not in document:
        raise Refused(f'the envelope has no {name} block')
    value = document[name]
    if value is not None and not isinstance(value, dict):
        raise Refused(f'the envelope\'s {name} is not a mapping')
    return value


def template_order():
    """The envelope template's top-level keys, in its order."""
    template = yaml.safe_load(paths.ENVELOPE_TEMPLATE.read_text(encoding='utf-8'))
    return list(template) if isinstance(template, dict) else []


def template_keys(name):
    """The keys the envelope template gives phase block `name`."""
    template = yaml.safe_load(paths.ENVELOPE_TEMPLATE.read_text(encoding='utf-8'))
    block = template.get(name) if isinstance(template, dict) else None
    return set(block) if isinstance(block, dict) else set()


class EnvelopeEdit:
    """The envelope's text and the document it must parse to, changed together."""

    def __init__(self, first, document):
        self.text = first.decode('utf-8')
        self.expected = records.expect(document, lambda d: None)
        self.original = document
        self.changed = []
        self.touched = []

    def note(self, name, what):
        self.changed.append(what)
        if name not in self.touched:
            self.touched.append(name)

    def date_opened(self, day):
        """A block this close opened (unopened before it, written by it) takes this close's day as
        its `date` where the date is missing or empty, so no opened phase is left undated. A block
        an earlier close opened keeps what it holds: its opening day is not this close's to give."""
        for name in self.touched:
            if unopened(self.original.get(name)) and self.expected[name].get('date') in (None, ''):
                self.set(name, 'date', day)

    def ensure_block(self, name):
        """A null block (`phase_5_build: null`) becomes a mapping, seeded with the one key every
        session writes, `token_readings`, so the later insertions land in a block mapping."""
        if self.expected.get(name) is None:
            knode, node = records.child(records.compose(self.text), name)
            self.text = records.replace_span(self.text, node, '')
            self.text = records.insert_lines(self.text, knode.start_mark.line + 1,
                                             ['  token_readings: []'])
            self.expected[name] = {'token_readings': []}
            self.note(name, f'{name} (was null)')

    def insert_block(self, name):
        """A phase block the envelope lacks, as a header-only envelope does,
        inserted with `date: ""`, `flagged_uncertainties: []`, `models_used: []` and
        `token_readings: []`, before the first top-level key that follows it in the template's
        order, otherwise at the end of the file."""
        block = {'date': '', 'flagged_uncertainties': [], 'models_used': [], 'token_readings': []}
        order = template_order()
        later = order[order.index(name) + 1:] if name in order else []
        root = records.compose(self.text)
        at = None
        for knode, _vnode in root.value:
            if knode.value in later:
                at = knode.start_mark.line
                break
        new_lines = records.dumped({name: block}, 0) + ['']
        lines = self.text.split('\n')
        if at is None:
            if lines and lines[-1] == '':
                lines.pop()
            lines += [''] + new_lines
        else:
            lines[at:at] = new_lines
        self.text = '\n'.join(lines)
        self.expected[name] = dict(block)
        self.note(name, f'{name} (inserted)')

    def append(self, name, key, items):
        block = self.expected[name]
        have = block.get(key)
        if have is not None and not isinstance(have, list):
            raise Refused(f'the envelope\'s {name}.{key} is not a list')
        new = []
        for item in items:
            if item not in (have or []) and item not in new:
                new.append(item)
        if not new:
            return
        self.text = records.append_to_list(self.text, [name, key], new)
        block[key] = list(have or []) + new
        self.note(name, f'{name}.{key}')

    def set(self, name, key, value):
        block = self.expected[name]
        if key in block and block[key] == value:
            return
        self.text = records.set_in_mapping(self.text, [name], key, value)
        block[key] = value
        self.note(name, f'{name}.{key}')


def run(args):
    clock = common.clock_now(args)
    session_id, _folder, facts, data, stamps = common.read_close()
    home = records.records_home(facts, data)
    if home is None:
        print('records: no held task; nothing to write')
        return 0
    task = data['held-task-ids'][0]
    figure = str(data.get('invoking-figure') or '').strip()
    row = records.register(figure, data)
    phase = records.current_phase(row)
    if not phase:
        raise Refused(f'the register gives stage {row["stage"]} no envelope phase, so this '
                      'session\'s records have no phase block (stage 9)')
    started = str(facts.get('close-started-at'))
    fields = records.record_fields(facts, data)
    model = records.model_value(facts)
    family = records.model_family(facts)
    paths_of = {'lifecycle': home.lifecycle(task), 'envelope': home.envelope(task),
                'log': home.figure_log(task, figure)}
    firsts = {k: records.read_bytes(p) for k, p in paths_of.items()}
    for key in ('lifecycle', 'envelope'):
        if firsts[key] is None:
            raise Refused(f'no {key} at {paths_of[key]}; task_records_create.py creates the first '
                          'records, and no rule creates one alone')
    docs = {k: records.parsed(firsts[k], paths_of[k]) for k in paths_of}
    bases = {k: (records.at_base(stamps, records.claim_of(paths_of[k])) if firsts[k] is not None
                 else None) for k in paths_of}
    seq, kind = records.invocation(docs['log'], row['stage'], session_id, staged=row['named'])
    if not row['named'] and rework_of(data) is not None:
        # The work of a role with no stage can be sent back by whoever checks it,
        # so a given rework is written as one, with its cause; its invocation_seq never demands one.
        kind = 'rework'
    # For a role the register gives a
    # stage, invocation_seq above 1 is a rework, counted by records_common.invocation, so no rework
    # given is not refused. Its scope and cause are not facts this script reads, so none is
    # invented: the role log's rework_cause stays null and the envelope's rework_scope and
    # rework_cause stand; only rework_triggered, a fact of the count, is set.
    counted = row['named'] and seq > 1 and rework_of(data) is None
    if row['named'] and seq == 1 and rework_of(data) is not None:
        raise Refused('rework is given, but invocation_seq is 1: no earlier entry of another session '
                      'stands at this stage')
    life = lifecycle_entry(data, facts, row, seq, kind, fields, model, started)
    log = figure_entry(data, facts, row, seq, kind, fields, model, family, started, task, figure)
    by_tool = records.wrote_this_close(session_id, TOOL_SCRIPT, paths_of['lifecycle'])
    writes = records.Writes()
    plans = []
    placed = place_entry(paths_of['lifecycle'], firsts['lifecycle'], docs['lifecycle'],
                         bases['lifecycle'], life, session_id, 'lifecycle', by_tool)
    if placed is not None:
        plans.append(('lifecycle', placed[0], placed[1], 'this close\'s lifecycle entry'))
    new_log_entry = False
    if firsts['log'] is None:
        header = {'schema_version': FIGURE_LOG_VERSION, 'task_id': task, 'figure': figure,
                  'project': (docs['lifecycle'] or {}).get('project'), 'entries': [log]}
        text = yaml.safe_dump(header, sort_keys=False, allow_unicode=True, width=1000000)
        plans.append(('log', text, header, 'the role log this close creates'))
        new_log_entry = True
    else:
        log_by_tool = records.wrote_this_close(session_id, TOOL_SCRIPT, paths_of['log'])
        placed = place_entry(paths_of['log'], firsts['log'], docs['log'], bases['log'], log,
                             session_id, 'entries', log_by_tool)
        if placed is not None:
            plans.append(('log', placed[0], placed[1], 'this close\'s figure-log entry'))
            new_log_entry = not log_by_tool
    envelope = docs['envelope']
    if not isinstance(envelope, dict):
        raise Refused(f'{paths_of["envelope"]} is not a mapping')
    named = [name for name in (data.get('phase-artifacts') or {})]
    named += [item.get('phase') for item in data.get('phase-complete') or []]
    for name in named:
        if name != phase:
            phase_mapping(envelope, name)
    edit = EnvelopeEdit(firsts['envelope'], envelope)
    if phase not in envelope:
        edit.insert_block(phase)
    else:
        phase_mapping(envelope, phase)
    edit.ensure_block(phase)
    models = records.models_list(facts) or []
    edit.append(phase, 'models_used', models)
    edit.append(phase, 'token_readings', [records.pointer(home, task, session_id)])
    # The block follows the template, so each record field the template
    # gives it is filled where empty; a value already written, by an earlier close, stands.
    keys_given = template_keys(phase)
    for key in phase_fields():
        if key in keys_given and edit.expected[phase].get(key) in (None, ''):
            edit.set(phase, key, fields[key])
    for name, artefact in (data.get('phase-artifacts') or {}).items():
        edit.ensure_block(name)
        edit.set(name, 'artifact', artefact)
    today = common.record_date(clock)
    for item in data.get('phase-complete') or []:
        name = item.get('phase')
        edit.ensure_block(name)
        notes = edit.expected[name].get('notes')
        marker = f' Phase summary (session {session_id}, '
        if isinstance(notes, str) and marker in notes:
            continue
        edit.set(name, 'date', today)
        line = SUMMARY.format(session=session_id, date=today, notes=item.get('notes'))
        value = f'{notes}{line}' if isinstance(notes, str) and notes.strip() else line.lstrip()
        edit.set(name, 'notes', value)
    keys = template_keys(phase)
    reasons = list(data.get('escalations') or [])
    block = edit.expected[phase]
    if reasons and 'escalations' in keys:
        tool_block = by_tool and 'escalations' not in block
        if new_log_entry or tool_block:
            count = block.get('escalations') if isinstance(block.get('escalations'), int) else 0
            union = list(block.get('escalation_reasons') or [])
            for reason in reasons:
                if reason not in union:
                    union.append(reason)
            edit.set(phase, 'escalations', count + len(reasons))
            edit.set(phase, 'escalation_reasons', union)
    rework = rework_of(data)
    if rework is not None and 'rework_triggered' in keys:
        cause = rework.get('cause') or {}
        edit.set(phase, 'rework_triggered', True)
        edit.set(phase, 'rework_scope', rework.get('scope'))
        edit.set(phase, 'rework_cause', {'originating_stage': cause.get('originating-stage'),
                                         'originating_actor': cause.get('originating-actor'),
                                         'criterion_id': cause.get('criterion-id'),
                                         'description': cause.get('description')})
    elif counted and 'rework_triggered' in keys:
        edit.set(phase, 'rework_triggered', True)
    edit.date_opened(today)
    if edit.changed:
        plans.append(('envelope', edit.text, edit.expected, 'this session\'s phase-block fields'))
    if not plans:
        print('records: every write already stands (a re-entry); nothing written')
        return 0
    for key, text, expected, what in plans:
        writes.write(paths_of[key], firsts[key], text, expected, what)
    for path in writes.paths():
        WROTE.append(path)
        print(f'records: wrote {path}')
    if edit.changed:
        print(f'records: envelope fields: {"; ".join(edit.changed)}')
    print(f'records: invocation_seq {seq}, invocation_type {kind}')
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
        run_record.record(SCRIPT, started, code, WROTE, **ROW_EXTRA)
    return code


if __name__ == '__main__':
    sys.exit(main())
