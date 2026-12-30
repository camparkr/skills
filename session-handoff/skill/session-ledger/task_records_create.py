#!/usr/bin/env python3
"""Where the primary held task has no records, create them through create-task-records.py, and nothing else.

    python3 task_records_create.py [--clock <ISO 8601>]

    exit 0    the tool wrote the three records; or, the envelope standing and the lifecycle not, the scratch run copied
              the lifecycle and the role log where
              absent; or, the records home a worktree of the repository the tool writes into, the scratch run copied the
              lifecycle, the envelope and the role log where
              absent; or all three exist (`records exist`); or only the role log is absent, left
              to invocation_records.py; or no held task
    exit 1    refused, the tool never run: the envelope absent beside a lifecycle (named); for the
              three-record run, the records home neither where the tool writes nor in a worktree
              of that repository, as in a separate clone (the home named); a value the tool would refuse (the field
              named; the list below); a
              copy or the envelope's header write not parsing to the intended change (every file
              of the run restored); or --clock without CLOSE_TOOLS_TEST=1
    exit 2    cannot run: the tool exiting non-zero after the checks, its standard error on one
              line; the tool or the records tool absent; no git repository; or any unexpected
              error, as one line with no traceback
    exit 3    a declared absence: no session id

Where the tool writes. It reads and writes every path under `--root`, here `paths.workspace_root()`,
as `<root>/<PROJECTS[key] store>`; the script runs it there only where that path is the records home.
Where it is not, and the records home's checkout is a worktree of the repository holding that store
(one git common folder, `close_common.common_folder`, for the checkout and the folder holding the
store), the tool runs in the scratch root below and its three records are copied into the home. Any other checkout, a
separate clone or another repository, exits 1 naming the home.

The scratch run. Where the envelope stands and the lifecycle does not, as with an
envelope created early, header only, or where a worktree home holds no record, the tool runs against a temporary root in
the close's scratch
folder holding only its four templates, copied byte for byte from `paths.workspace_root()`'s, so it
creates; its lifecycle, and its role log where the records home lacks one, are copied into the
records home, both or neither, and its envelope and the root are discarded in `finally`; in a
worktree home with no record its envelope is copied too, as the tool wrote it, all three or none. Every read
and check comes first; the writes then run in one block, all undone on any exception, so `wrote`
names only the files that stand. In the
existing envelope only `lifecycle`, `lifecycle_available` and `lifecycle_provenance` are set, each
only where it holds the template's absence (`null`, `false`, `null`); another value is left and
printed. `lifecycle_available` is the value the tool wrote in its scratch envelope, read, not derived
again. Not limited to the main tree, since the copy lands wherever the records home is.

Its brief. A temporary file in the close's scratch folder, written by `yaml.safe_dump` with block
lists and no line wrapping, removed in `finally`: `session-id`, `session-date`, `harness` (the facts'
`harness`), `task-id`, `invoking-figure`, `environment` (the machine), the group and the kind of work under the records'
own words for them, and
`effort`, the record fields by `records_common.record_fields`, `session-models-used` (the facts' models, a block
list, or the named absence), `tokens-before-close` (the four counters of the facts'
`parent-tokens-before-close`), `source-task-disposition` and `dry-run: false`. No
`flagged_uncertainties` (envelope_uncertainties.py lands them) and no `task-summary`.

Its arguments, each from one source: `--project` (the PROJECTS key of the records home),
`--classification`, `--track`, `--track-rationale` and `--component` from `task-records`;
`--output` from `stage-output`; `--artifact` from `artifact`; `--description` from the facts'
`summary.text`; `--branch` from `git -C <records home> rev-parse --abbrev-ref HEAD`;
`--invocation-type` from `records_common.invocation`; `--stage` and `--envelope-phase` from the input
only for a role the register does not name; each `figure-specific` item, the two escalation
fields the close derives included, as `--figure-specific key=<value>` (a non-string by `json.dumps`);
`--no-close-window <reason>` only where the facts' block holds no counters. Neither injection flag:
the tool then writes `unrecorded (no harness records it)`, and the input's `injection-context`, where
still given, is not read.

Refused before the tool runs, each naming the field, being the tool's halts these arguments can
reach: a brief field empty (`session-id`, `session-date`, `environment`, `harness`, `task-id`,
`invoking-figure`, the group, the kind of work, `effort`); `task-records` lacking `classification`, `track` or
`track-rationale`, or a value
outside the tool's `CLASSIFICATIONS` or `TRACKS`; `stage-output` or `artifact` empty; `--stage` given for a role the
register names, or `stage` and `envelope-phase` missing or outside the tool's range and phases for one it
does not; the register giving the stage no envelope phase; no model; a counter of
`tokens-before-close` absent where the block holds a window; `figure-specific` missing or adding a
key of the role's sub-schema; `source-task-disposition` outside the tool's `DISPOSITIONS`
(`superseded` among them); a task id that opens with no date; and any value the tool's own `checked`
refuses (a template marker, or an absence without its reason).

Output and `wrote`: the three paths the tool printed after `wrote`, in order; for the scratch run, the
lifecycle, the role log where copied, and the envelope where a header value changed; for the
worktree run, the lifecycle, the envelope and the role log, as the tool printed them.

Each run records its run time through `run_record.py`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'task_records_create.py'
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
    import re
    import shutil
    import subprocess
    from pathlib import Path
    import yaml
    import records_common as records
    from close_stamp import child_env, child_text
    import close_common as common
    import paths
    import run_record
    from close_stamp import Absent, CannotRun, Faults, Refused
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote, in the order written, for its run-time row.
WROTE = []
# Further fields of this run's row, where the script has one.
ROW_EXTRA = {}

DESCRIPTION = 'Where the primary held task has no records, create them through create-task-records.py.'

BRIEF_NAME = 'task-records-brief.md'
COUNTERS = ('input-tokens', 'cache-creation-tokens', 'cache-read-tokens', 'output-tokens')
WROTE_LINE = re.compile(r'^wrote (?P<path>.+)$', re.M)


def group_and_kind():
    """The two record fields whose names the settings give."""
    return paths.record_word('group'), paths.record_word('work-kind')


def brief_text():
    """The brief's text fields, each refused where empty: environment and harness,
    with the role's group, the kind of work and effort beside them."""
    return ('session-id', 'session-date', 'harness', 'task-id', 'invoking-figure', 'environment',
            *group_and_kind(), 'effort')


def tokens_block(facts):
    """(the four counters, or None, and the block's absence text) from the facts'
    `parent-tokens-before-close`."""
    block = (facts.get('tokens') or {}).get('parent-tokens-before-close')
    if not isinstance(block, str) or not block.strip():
        return None, 'unrecorded (close-facts.yaml holds no parent-tokens-before-close block)'
    try:
        parsed = yaml.safe_load(block)
    except yaml.YAMLError:
        parsed = None
    value = parsed.get('parent-tokens-before-close') if isinstance(parsed, dict) else None
    if isinstance(value, dict) and any(k in value for k in COUNTERS):
        return {k: value.get(k) for k in COUNTERS}, None
    text = value if isinstance(value, str) else ' '.join(block.split())
    return None, text


def check(module, field, value):
    """The tool's own value guard, its halt a refusal naming the field."""
    try:
        return module.checked(field, value)
    except module.Halt as exc:
        raise Refused(f'{field}: {exc}')


def check_task_records(module, data):
    """task-records' three required keys, and classification and track among the tool's values."""
    records_of = data.get('task-records') or {}
    faults = Faults()
    for key in ('classification', 'track', 'track-rationale'):
        with faults.field():
            if not records_of.get(key):
                raise Refused(f'task-records lacks {key}; the tool requires it and only the parent '
                              'can give it')
            if key == 'classification' and records_of[key] not in module.CLASSIFICATIONS:
                raise Refused(f'task-records: classification {records_of[key]!r} is not one of '
                              f'{", ".join(module.CLASSIFICATIONS)}')
            if key == 'track' and records_of[key] not in module.TRACKS:
                raise Refused(f'task-records: track {records_of[key]!r} is not one of '
                              f'{", ".join(module.TRACKS)}')
    faults.done()


def check_first_entry(module, data):
    """stage-output and artifact, which the tool requires on the first entry."""
    faults = Faults()
    for key in ('stage-output', 'artifact'):
        with faults.field():
            if not isinstance(data.get(key), str) or not data[key].strip():
                raise Refused(f'{key} is empty; the tool requires it on the first entry')
    faults.done()


def check_disposition(module, data):
    """source-task-disposition, where given, one the tool maps to a lifecycle status."""
    disposition = data.get('source-task-disposition')
    if disposition and disposition not in module.DISPOSITIONS:
        raise Refused(f'source-task-disposition {disposition!r} maps to no lifecycle status the tool '
                      f'writes: {", ".join(sorted(module.DISPOSITIONS))}')


def figure_payload(module, root, data, figure):
    """The figure-log figure_specific the tool is given: every key the template declares for the
    role, and none it does not."""
    wanted = records.halted(module.payload_keys, root, figure)
    given = records.payload(figure, data) if wanted else dict(data.get('figure-specific') or {})
    faults = Faults()
    with faults.field():
        missing = [k for k in wanted if k not in given] if wanted else []
        if missing:
            raise Refused(f'figure-specific lacks {", ".join(missing)}; the figure-log template '
                          f'declares {", ".join(wanted)} for {figure}')
    with faults.field():
        stray = [k for k in (data.get('figure-specific') or {}) if k not in wanted]
        if stray:
            raise Refused(f'figure-specific carries {", ".join(stray)}, not declared for {figure}')
    faults.done()
    return given


# The input's checks a first close needs, each raising Refused naming its field; arguments() runs
# them where it reads each field, and close_input_check.py runs them all and collects every refusal.
INPUT_CHECKS = (check_task_records, check_first_entry, check_disposition)


def arguments(module, root, facts, data, home, row, task, figure):
    check_task_records(module, data)
    records_of = data.get('task-records') or {}
    check_first_entry(module, data)
    summary = (((facts.get('held') or [{}])[0]).get('summary') or {}).get('text')
    if not isinstance(summary, str) or not summary.strip():
        raise Refused('the facts carry no summary text for the task, the tool\'s --description')
    check_disposition(module, data)
    records.halted(module.task_opened, task)
    if not row['envelope_phase']:
        raise Refused(f'the register gives stage {row["stage"]} no envelope phase, so the tool '
                      'writes no envelope for it')
    _seq, kind = records.invocation(None, row['stage'], facts['session-id'], staged=row['named'])
    args = ['--project', home.key,
            '--classification', records_of['classification'], '--track', records_of['track'],
            '--track-rationale', check(module, '--track-rationale', records_of['track-rationale']),
            '--output', check(module, '--output', data['stage-output']),
            '--artifact', check(module, '--artifact', data['artifact']),
            '--description', check(module, '--description', summary),
            '--branch', check(module, '--branch', records.git_branch(home.repo)),
            '--invocation-type', kind, '--root', root]
    if records_of.get('component'):
        args += ['--component', check(module, '--component', records_of['component'])]
    if not row['named']:
        stage = 'null' if row['stage'] is None else str(row['stage'])
        records.halted(module.parse_stage, stage, root)
        if row['envelope_phase'] not in records.halted(module.envelope_phases, root):
            raise Refused(f'envelope-phase {row["envelope_phase"]!r} is not a phase block the tool '
                          'reads')
        args += ['--stage', stage, '--envelope-phase', row['envelope_phase']]
    given = figure_payload(module, root, data, figure)
    for key, value in given.items():
        args += ['--figure-specific', f'{key}={check(module, "figure_specific." + key, records.passed_value(value))}']
    return args


def brief(facts, data, fields, counters):
    models = records.models_list(facts)
    value = {'session-id': facts.get('session-id'), 'session-date': facts.get('session-date'),
             'harness': fields['harness'], 'task-id': data['held-task-ids'][0],
             'invoking-figure': fields['figure'],
             'environment': fields['environment'], **{word: fields[word] for word in group_and_kind()},
             'effort': fields['effort'],
             'session-models-used': models if models else facts.get('models'),
             'source-task-disposition': data.get('source-task-disposition'),
             'dry-run': False}
    if counters is not None:
        value['tokens-before-close'] = counters
    for key in brief_text():
        if not isinstance(value[key], str) or not value[key].strip():
            raise Refused(f'{key}: the brief would carry no value, and the tool cannot write a record '
                          'without one')
    if not value['session-models-used']:
        raise Refused('session-models-used: the facts name no model and no absence')
    if counters is not None:
        for key in COUNTERS:
            if counters.get(key) is None:
                raise Refused(f'tokens-before-close.{key}: the block holds a window without it')
    text = yaml.safe_dump(value, default_flow_style=False, sort_keys=False, allow_unicode=True,
                          width=1000000)
    # The tool's line reader takes a list item only when it is indented under its key
    # (read_frontmatter), and safe_dump writes a top-level key's list items at column 0: each such
    # item is indented two spaces, which leaves the YAML the same document.
    text = ''.join('  ' + line if line.startswith('- ') else line
                   for line in text.splitlines(keepends=True))
    return '---\n' + text + '---\n'


TEMPLATES = ('pipeline-register.yaml', 'lifecycle-template.yaml', 'figure-log-template.yaml',
             'envelope-template.yaml')
SCRATCH_ROOT = 'task-records-root'
# The three header values the creation makes true, each from the template's absence.
HEADER_ABSENT = {'lifecycle': None, 'lifecycle_available': False, 'lifecycle_provenance': None}


def run_tool(folder, root, facts, data, home, row, task, figure):
    """Run create-task-records.py with its brief and arguments under `root`; [paths it wrote]."""
    module = records.tool()
    fields = records.record_fields(facts, data)
    counters, absence = tokens_block(facts)
    command_args = arguments(module, root, facts, data, home, row, task, figure)
    if counters is None:
        command_args += ['--no-close-window', absence]
    where = folder / BRIEF_NAME
    try:
        with open(where, 'w', encoding='utf-8', newline='') as out:
            out.write(brief(facts, data, fields, counters))
        command = [sys.executable, str(paths.TASK_RECORDS_TOOL), '--brief', str(where)] + command_args
        try:
            done = subprocess.run(command, cwd=str(paths.REPO_ROOT), capture_output=True,
                                  env=child_env())
        except OSError as exc:
            raise CannotRun(f'create-task-records.py could not be started: {exc}')
    finally:
        if where.exists():
            where.unlink()
    said = ' '.join(child_text(done.stderr).split())
    if done.returncode != 0:
        raise CannotRun(f'create-task-records.py exited {done.returncode}: {said}')
    return [Path(m.group('path').strip()) for m in WROTE_LINE.finditer(child_text(done.stdout))]


def scratch_run(folder, facts, data, home, row, task, figure):
    """The envelope present and the lifecycle absent; or
    a worktree home with no record, where the tool's envelope is copied too, as it wrote it, and no
    header is set. The tool runs against a
    temporary root holding only its four templates, copied byte for byte from the templates the
    register rule reads; its lifecycle, and its role log where the records home lacks one, are
    copied into the records home; the tool's envelope and the root are discarded. In the existing
    envelope only `lifecycle`, `lifecycle_available` and `lifecycle_provenance` are set, each only
    where it holds the template's absence.

    Every read and check comes before the first write into
    the records home. Then the writes, each proved by parsing, run inside one block whose handler,
    for any exception, restores every file the run wrote before the exit; `WROTE` names only the
    files that stand."""
    module = records.tool()
    templates = (paths.repository_name(), *paths.relative('ENVELOPE_TEMPLATE')[:-1])
    source = Path(records.tool_root()).joinpath(*templates)
    scratch = folder / SCRATCH_ROOT
    if scratch.exists():
        shutil.rmtree(scratch)
    try:
        target = scratch.joinpath(*templates)
        target.mkdir(parents=True)
        for name in TEMPLATES:
            shutil.copyfile(source / name, target / name)
        made = run_tool(folder, str(scratch), facts, data, home, row, task, figure)
        # Every read and check, before any write into the records home.
        store, _record, _envelope = module.PROJECTS[home.key]
        # The tool's own `task_record_paths` says where it wrote each record and what it names it by.
        named = module.task_record_paths(home.key, store, task)
        made_life = scratch / named['lifecycle'][0]
        made_log = scratch / store / 'figure-logs' / f'{task}-{figure}.yaml'
        made_envelope = scratch / named['envelope'][0]
        # A worktree home with no records takes the tool's envelope too, as the tool wrote it.
        first_records = not home.envelope(task).is_file()
        for path in (made_life, made_log) + ((made_envelope,) if first_records else ()):
            if path not in [p for p in made] and not path.is_file():
                raise CannotRun(f'create-task-records.py wrote no {path.name} under the scratch root')
        plans = [(home.lifecycle(task), made_life)]
        if first_records:
            plans.append((home.envelope(task), made_envelope))
        if not home.figure_log(task, figure).is_file():
            plans.append((home.figure_log(task, figure), made_log))
        copies = []
        for destination, made_path in plans:
            text = made_path.read_text(encoding='utf-8')
            copies.append((destination, None, text, yaml.safe_load(text), 'the records tool\'s record'))
        if first_records:
            return copy_records(copies)
        envelope = home.envelope(task)
        first = envelope.read_bytes()
        document = records.parsed(first, envelope)
        text = first.decode('utf-8')
        expected = records.expect(document, lambda d: None)
        # `lifecycle_available` is the value the tool wrote in
        # its scratch envelope, read rather than derived again by the tool's rule.
        tools_header = yaml.safe_load(made_envelope.read_text(encoding='utf-8')) \
            if made_envelope.is_file() else None
        if not isinstance(tools_header, dict) or 'lifecycle_available' not in tools_header:
            raise CannotRun(f'create-task-records.py wrote no envelope with lifecycle_available under '
                            f'the scratch root ({made_envelope})')
        tools_value = tools_header['lifecycle_available']
        wanted = {'lifecycle': named['lifecycle'][1],
                  'lifecycle_available': tools_value,
                  'lifecycle_provenance': 'agent-written'}
        for key, value in wanted.items():
            if key in document and document[key] == HEADER_ABSENT[key]:
                text = records.set_in_mapping(text, [], key, value)
                expected[key] = value
            else:
                print(f'task records: {envelope}: {key} holds {document.get(key)!r}; left as written')
        if expected != document:
            copies.append((envelope, first, text, expected, 'the three lifecycle header values'))
        return copy_records(copies)
    finally:
        if scratch.exists():
            shutil.rmtree(scratch)


def copy_records(copies):
    """The scratch run's writes into the records home, each proved by parsing, in one block whose
    handler, for any exception, restores every file written; `WROTE` names only the
    files that stand."""
    writes, written = records.Writes(), []
    try:
        for destination, before, new_text, wanted_document, what in copies:
            records.save_proved(destination, before, new_text, wanted_document, what)
            writes.done.append((destination, before))
            written.append(destination)
            WROTE.append(destination)
    except BaseException:
        writes.undo()
        for path in written:
            WROTE.remove(path)
        raise
    for path in writes.paths():
        print(f'task records: wrote {path}')
    return 0


def same_repository(checkout, main):
    """True where `checkout` is a working tree of the repository whose main
    clone is `main`, the folder holding the store the tool writes: both have one git common folder,
    as `common_folder` reads it for a main clone and every worktree of it. A separate clone, or any
    other repository, has its own, and is refused."""
    if not Path(main).is_dir():
        return False
    mine = common.common_folder(checkout)
    return mine is not None and mine == common.common_folder(main)


def run(args):
    common.clock_now(args)
    _session, folder, facts, data, _stamps = common.read_close()
    home = records.records_home(facts, data)
    if home is None:
        print('task records: no held task; nothing to create')
        return 0
    task = data['held-task-ids'][0]
    figure = str(data.get('invoking-figure') or '').strip()
    present = {'lifecycle': home.lifecycle(task).is_file(), 'envelope': home.envelope(task).is_file(),
               'role log': home.figure_log(task, figure).is_file()}
    if all(present.values()):
        print('records exist')
        return 0
    if present['lifecycle'] and present['envelope']:
        print('task records: the role log is absent beside the envelope and lifecycle; '
              'invocation_records.py creates it')
        return 0
    if present['lifecycle']:
        raise Refused(f'{task}: the envelope is absent beside a lifecycle; no rule creates one alone')
    row = records.register(figure, data)
    if present['envelope']:
        print('task records: the envelope stands and the lifecycle does not; the records tool runs '
              'in a scratch root')
        return scratch_run(folder, facts, data, home, row, task, figure)
    module = records.tool()
    root = records.tool_root()
    writes_to = (Path(root) / module.PROJECTS[home.key][0]).resolve()
    if writes_to != home.store.resolve():
        if not same_repository(home.repo, writes_to.parent):
            raise Refused(f'the records home is {home.store.resolve()}, but create-task-records.py '
                          f'writes under {writes_to}, and {home.repo} is not a worktree of '
                          f'{writes_to.parent}; first records are created from the main clone or a '
                          'worktree of it')
        print(f'task records: the records home {home.store} is in a worktree; the records tool runs '
              'in a scratch root')
        return scratch_run(folder, facts, data, home, row, task, figure)
    for written in run_tool(folder, root, facts, data, home, row, task, figure):
        WROTE.append(written)
        print(f'task records: wrote {written}')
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
