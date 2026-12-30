#!/usr/bin/env python3
"""Stamp the reviewer close brief through the stamper, and nothing else.

    python3 stamp_memory_brief.py [--clock <ISO 8601>]

    exit 0    the brief stamped; `brief: <path>` printed
    exit 1    refused before the stamper runs, nothing stamped: a `handoff-to` list handoff_items.py
              refuses; `directions` that is a mapping, blank or not text; no invoking role; no
              machine declaration naming this system (close_common.environment);
              a question to answer (a field names a
              project and no kickoff-home is given); or --clock without CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-facts.yaml, close-input.yaml or
              close-stamps.yaml, no stamper, any non-zero stamper exit (its standard error on one
              line), or any unexpected error, as one line with no traceback
    exit 3    a declared absence: no session id

It runs `bash <paths.STAMPER> <23 arguments>`, with `--directions <text>` (no dispatch label) where the
input gives it, and in the stamper's environment the repository's root and the workspace's root, each variable named by
`paths.tool_variables`, and `CLOSE_SHEET_DIR`, the settings' CLOSE_SHEETS_DIR, whatever value the shell held; it reads
the stamper's exit code from its own process. It
passes no option that names a dispatch: a scripted close dispatches the reviewer alone. Each argument has one source:
the facts, the input, the harness
declaration for the transcript's file name, and `handoff_items.kickoff_pointer()` for the kickoff
pointer, so the brief, the queue and the kickoff name one file.

A close holding no task stamps the memory brief too: argument 5 the task id
`none`, 6 the input's `task-line`, 4 the close's machine as for any close, 13
the kickoff pointer `null`, and 12 the uncertainties unnumbered; the brief is
`<date>-<reviewer>-none-close-brief.md`.

Argument 12 is the numbered uncertainties' rendered lines
(`close_common.uncertainty_lines`), `null` where there are none; argument 15 the dispositions as the
session log renders them, `- <u-id>: <disposition> — <basis>` one to a line.

Argument 4 is `close_common.environment()`, the machine the close runs on. The stamper fills the template's
`[FILL — workspace root]` from the workspace root in its environment.

Where `memory-written.yaml` is in the close's folder, memory_write.py has written the
memory delta and this brief is for the hollow-pass correction alone: argument 16 is
`WRITTEN_REFLECTION`, which says so, and argument 18 is empty.

Each run records its run time through `run_record.py`, `wrote` holding the brief. The claimed
set never holds a close brief. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'stamp_memory_brief.py'
NO_TASK = 'none'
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
    import os
    import re
    import subprocess
    import time
    from pathlib import Path

    import yaml

    import close_common as common
    import queue_common
    import close_stamp
    import paths
    import handoff_items
    import run_record
    from close_stamp import Absent, CannotRun, Refused, child_env
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote, in the order written, for its run-time row.
WROTE = []

DESCRIPTION = 'Stamp the memory brief for the reviewer through the stamper.'
BRIEF_NAME = re.compile(r'-close-brief\.md$')
STAMPED = re.compile(r'^Stamped brief: (.+)$', re.M)
# memory_write.py's record that it wrote this close's memory delta.
WRITTEN_NAME = 'memory-written.yaml'
WRITTEN_REFLECTION = ('Written by memory_write.py: the memory delta of this close (its gotchas, lessons, '
                      'figure-memory entries, standing rules and quarantine entries) is written from the '
                      'confirmed agent-ethics entries. This dispatch is for the hollow-pass correction '
                      'alone: write what the correction needs and no other memory delta.')


def directions_of(data):
    """The user's directions to the reviewer dispatch at this close, verbatim, or None. The field is the text itself;
    an old input's mapping by dispatch (`{B: <text>}`) is refused, naming the
    form, never read silently. close_input_check.py calls it too."""
    given = data.get('directions')
    if given is None:
        return None
    if isinstance(given, dict):
        raise Refused(f'directions is a mapping; it is {paths.user()}\'s words as text, '
                      '`directions: <the words>`, with no dispatch key. A direction for a script belongs in the '
                      'input field that carries it (task-line, postbox-body or close-out)')
    if not isinstance(given, str) or not given.strip():
        raise Refused(f'directions must be non-empty text, {paths.user()}\'s words verbatim')
    return given


def invoking_of(data):
    """The input's `invoking-figure`, which the stamper needs; refused where it is absent.
    arguments() and close_input_check.py both call it."""
    invoking = str(data.get('invoking-figure') or '').strip()
    if not invoking:
        raise Refused('invoking-figure is absent; the stamper needs it')
    return invoking


def dumped(value):
    """`yaml.safe_dump` of a value, block style, without the document-end marker a scalar takes."""
    text = yaml.safe_dump(value, default_flow_style=False, sort_keys=False, allow_unicode=True)
    if text.endswith('...\n'):
        text = text[:-len('...\n')]
    return text.rstrip('\n')


def survey_answers(value):
    """Row 18: `yaml.safe_dump`, every line indented two spaces so the stamper keeps the nesting
    (its lines 778 and 779 keep a line that starts with a space as given); empty where absent."""
    if value is None:
        return ''
    return '\n'.join('  ' + line if line else line for line in dumped(value).split('\n'))


def transcript_name(facts, session_id):
    """Row 10: the file name of the one transcript the facts' harness declares for this session,
    or the named absence for none or several."""
    contract = close_stamp.load_harness_contract()
    harness = str(facts.get('harness', facts.get('surface')))  # retired-name: surface, in older facts
    try:
        declaration = contract.load(harness, directory=str(paths.HARNESSES_DIR))
        found = contract.evidence_paths(declaration.transcript_pattern(session_id), paths.REPO_ROOT)
    except Exception as exc:  # the contract's own DeclarationError and the like
        raise CannotRun(f'the {harness} declaration could not be read for the transcript: {exc}')
    if len(found) == 1:
        return Path(found[0]).name
    return f'unrecorded ({len(found)} transcripts match the {harness} evidence pattern)'


def tokens_before_close(facts):
    """Row 11: the facts' `parent-tokens-before-close` block, its heading line removed."""
    block = (facts.get('tokens') or {}).get('parent-tokens-before-close')
    if not isinstance(block, str) or not block.strip():
        raise CannotRun('close-facts.yaml holds no tokens.parent-tokens-before-close block')
    lines = block.rstrip('\n').split('\n')
    return '\n'.join(lines[1:])


def models_yaml(facts):
    """Row 23: the facts' `models` by `yaml.safe_dump` as a block list; the named absence as
    written."""
    models = facts.get('models')
    if isinstance(models, list):
        return dumped(models)
    return str(models)


def null_or(value):
    return 'null' if value is None else str(value)


def arguments(session_id, facts, data):
    """The stamper's 23 positional arguments, each from its one source, in order."""
    held = list(data.get('held-task-ids') or [])
    items = handoff_items.resolve(data)
    invoking = invoking_of(data)
    if held:
        primary = (facts.get('held') or [{}])[0]
        if primary.get('task-id') != held[0]:
            raise CannotRun(f'close-facts.yaml\'s first held task is {primary.get("task-id")!r}, '
                            f'not {held[0]!r}; run close_facts.py again')
        task_id = held[0]
        succession = facts.get('succession') or {}
        follow_on = (succession.get('follow-on-task-id')
                     if succession.get('kind') == 'cross-task-succession' else None)
        kickoff_task = follow_on if follow_on and follow_on != held[0] else held[0]
        # The brief carries one handoff, the stamper's one role and pointer: the
        # item handing on the kickoff's task, which every reading of the list names.
        item = handoff_items.for_task(items, kickoff_task) or items[0]
        _who, figure, home, flag = handoff_items.handoff_who(data, item)
        pointer = handoff_items.kickoff_pointer(figure, invoking, facts['session-date'], home,
                                                flag, primary, kickoff_task)
        summary = primary.get('summary') or {}
    else:
        # A close holding no task stamps the memory brief with task id
        # `none`, the input's task-line as its summary and no kickoff pointer.
        task_id = NO_TASK
        _who, figure, _home, _flag = handoff_items.handoff_who(data, items[0])
        pointer = None
        summary = {'text': str(data.get('task-line') or '').strip()}
    flagged = common.uncertainty_lines(common.numbered_uncertainties(facts, data))
    reflection = data.get('reflection')
    survey = survey_answers(data.get('survey-answers'))
    if (paths.close_folder(session_id) / WRITTEN_NAME).is_file():
        # memory_write.py wrote the memory delta; the reviewer dispatch does the hollow-pass
        # correction alone, so the brief carries neither the reflection nor the survey to write from.
        reflection, survey = WRITTEN_REFLECTION, ''
    return [
        invoking,                                             # 1
        session_id,                                           # 2
        str(facts['session-date']),                           # 3
        common.environment(),                                 # 4, the close's machine
        task_id,                                              # 5
        str(summary.get('text') or ''),                       # 6
        figure,                                               # 7
        str(data.get('close-status') or ''),                  # 8
        str(facts['close-started-at']),                       # 9
        transcript_name(facts, session_id),                   # 10
        tokens_before_close(facts),                           # 11
        '\n'.join(flagged) if flagged else 'null',            # 12
        null_or(pointer),                                     # 13
        queue_common.queue_goal(held),                         # 14, the queue's summary
        '\n'.join(common.disposition_lines(data)),           # 15
        reflection if isinstance(reflection, str) and reflection.strip() else 'null',  # 16
        'false',                                              # 17: a rehearsal runs from a clone
        survey,                                               # 18
        'true' if data.get('m7-discovered') is True else 'false',  # 19
        str(facts.get('harness', facts.get('surface'))),      # 20; retired-name: surface, in older facts
        null_or(data.get('follow-on-task-id')),               # 21
        null_or(data.get('source-task-disposition')),         # 22
        models_yaml(facts),                                   # 23
    ]


def stamper_environment():
    """The stamper's environment. The roots in forward slashes:
    the stamper is a bash script, and a Windows path's backslashes are escapes to the tools it hands paths
    to. Its python3 children read and write UTF-8. Both roots, since the brief names the workspace's too."""
    environment = child_env(dict(os.environ, **paths.tool_variables(
        REPO_ROOT=paths.REPO_ROOT.as_posix(), WORKSPACE_ROOT=paths.workspace_root().as_posix())))
    # The settings' sheets, in place of any value inherited from the caller's shell; the stamper's own where they
    # name none.
    environment.pop('CLOSE_SHEET_DIR', None)
    if paths.named('CLOSE_SHEETS_DIR'):
        environment['CLOSE_SHEET_DIR'] = str(paths.CLOSE_SHEETS_DIR)
    return environment


def run(args):
    common.clock_now(args)
    session_id, _folder, facts, data, _stamps = common.read_close()
    directions = directions_of(data)
    positional = arguments(session_id, facts, data)
    stamper = paths.STAMPER
    if not stamper.is_file():
        raise CannotRun(f'the stamper is not at {stamper}')
    command = ['bash', str(stamper)] + positional
    if directions is not None:
        # The user's words alone, no dispatch label.
        command += ['--directions', directions]
    environment = stamper_environment()
    try:
        done = subprocess.run(command, cwd=str(paths.REPO_ROOT), capture_output=True,
                              env=environment)
    except OSError as exc:
        raise CannotRun(f'bash could not be started for the stamper: {exc}')
    said = done.stderr.decode('utf-8', 'replace')
    printed = done.stdout.decode('utf-8', 'replace')
    if done.returncode != 0:
        raise CannotRun(f'the stamper exited {done.returncode}: {" ".join(said.split())}')
    found = [Path(p.strip()) for p in STAMPED.findall(printed) if BRIEF_NAME.search(p.strip())]
    if len(found) != 1:
        raise CannotRun(f'the stamper exited 0 but printed {len(found)} {paths.reviewer()} briefs, not one: '
                        f'{" ".join(printed.split())}')
    WROTE.append(found[0])
    print(f'brief: {found[0]}')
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
