#!/usr/bin/env python3
"""Upsert this session's `sensitive_material` entry in each held task's envelope.

    python3 envelope_sensitive.py [--clock <ISO 8601>]

    exit 0    each envelope holds this session's entry with the value below, written or already so
    exit 1    refused, nothing written: `sensitive-material` absent, null, blank or a `[FILL`
              placeholder; an envelope with no `schema_version`; a held task with no envelope in
              the claimed set, or more than one; a file changed under the script; a written file
              not parsing to the intended change (original bytes restored); or --clock without
              CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-facts.yaml or close-input.yaml, or any
              unexpected error, as one line with no traceback
    exit 3    a declared absence: no session id

The value, copied, never judged: the input's `sensitive-material`; then the reviewer's manifest
`sensitive-material:` line where it is not `none`,
joined with `; `, or in place of an input `none`.

The write, under the top-level `sensitive_material:` list: `{session, date, routed_out}`, the
template's form. An entry for this session with the same value is left; with another value its
`routed_out` value is replaced whole, in whatever scalar style it was written: a quoted line, or a
folded or literal block over several lines, each becoming
one double-quoted line. The template's blank entry (`session` and `date` empty), which an
envelope new at this close carries from `create-task-records.py`, is filled in place, its comments
kept; otherwise the entry is appended. An envelope without the block gains it at its end, and its
`schema_version` becomes "0.9.0" where it is lower; a `schema_version` is never lowered. Each write
is a text insertion proved by parsing.

Each run records its run time through `run_record.py`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'envelope_sensitive.py'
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
    import time
    import copy
    import json
    import re

    import yaml

    import close_common as common
    import records_common as records
    import run_record
    from close_stamp import Absent, CannotRun, Refused
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote, in the order written, for its run-time row.
WROTE = []

DESCRIPTION = "Upsert this session's sensitive_material entry in each held task's envelope."
BLOCK_VERSION = '0.9.0'
VERSION_LINE = re.compile(r'^schema_version:[ \t]*(?P<value>.+?)[ \t]*$', re.M)


def input_value(data):
    value = data.get('sensitive-material')
    if not isinstance(value, str) or not value.strip() or value.strip().startswith('[FILL'):
        raise Refused('sensitive-material is absent, null, blank or a placeholder; the parent '
                      'answers it at the reflection (session-reflection/session-reflection.md, '
                      "'The sensitive-material question')")
    return value.strip()


def composed(value, dispatches):
    """The input's answer, then the reviewer dispatch's line, each where not none."""
    for _dispatch, _agent, text in dispatches:
        line = records.manifest_value(text, 'sensitive-material')
        if line is None or line.strip().lower() == 'none' or not line.strip():
            continue
        value = line.strip() if value.lower() == 'none' else f'{value}; {line.strip()}'
    return value


def version_tuple(text):
    return tuple(int(n) for n in re.findall(r'\d+', text)[:3])


def quoted(value):
    return json.dumps(value, ensure_ascii=False)


def upsert(text, session_id, date, value):
    """(new text, what changed) for one envelope; the text unchanged where nothing changes."""
    document = yaml.safe_load(text) or {}
    version = VERSION_LINE.search(text)
    if 'schema_version' not in document or version is None:
        raise Refused('the envelope has no schema_version')
    entries = document.get('sensitive_material')
    entry = {'session': session_id, 'date': date, 'routed_out': value}
    lines = text.split('\n')
    if isinstance(entries, list):
        root = yaml.compose(text)
        node = next(v for k, v in root.value if k.value == 'sensitive_material')
        mine = [n for n in node.value if isinstance(n.value, list)
                and any(k.value == 'session' and v.value == session_id for k, v in n.value)]
        if mine:
            item = mine[-1]
            routed = next((v for k, v in item.value if k.value == 'routed_out'), None)
            if routed is not None and routed.value == value:
                return text, 'unchanged'
            if routed is None:
                raise Refused('this session\'s entry has no routed_out line to replace')
            first, last, tail = value_span(routed, lines)
            lines[first:last + 1] = [lines[first][:routed.start_mark.column] + quoted(value) + tail]
            return '\n'.join(lines), 'replaced'
        blank = blank_entry(node)
        if blank is not None:
            for key, scalar in blank:
                wanted = {'session': session_id, 'date': date, 'routed_out': value}[key]
                if key == 'routed_out' and scalar.value == wanted:
                    continue
                line = lines[scalar.start_mark.line]
                start, end = scalar.start_mark.column, scalar.end_mark.column
                lines[scalar.start_mark.line] = line[:start] + quoted(wanted) + line[end:]
            return '\n'.join(lines), 'filled'
        if not node.value:
            line = node.start_mark.line
            lines[line] = lines[line][:node.start_mark.column].rstrip()
            indent, at = 4, line + 1
        else:
            indent = node.value[0].start_mark.column
            at = verify_last_line(node.value[-1], lines) + 1
        pad = ' ' * indent
        lines[at:at] = [f'{" " * (indent - 2)}- session: {quoted(session_id)}',
                        f'{pad}date: {quoted(date)}', f'{pad}routed_out: {quoted(value)}']
        return '\n'.join(lines), 'added'
    if entries is not None:
        raise Refused('sensitive_material is not a list')
    current = version.group('value').strip().strip('"\'')
    new_text = text
    if version_tuple(current) < version_tuple(BLOCK_VERSION):
        new_text = (text[:version.start('value')] + quoted(BLOCK_VERSION)
                    + text[version.end('value'):])
    if not new_text.endswith('\n'):
        new_text += '\n'
    new_text += ('\nsensitive_material:\n'
                 f'  - session: {quoted(session_id)}\n'
                 f'    date: {quoted(date)}\n'
                 f'    routed_out: {quoted(value)}\n')
    return new_text, 'block added'


def value_span(scalar, lines):
    """(first line, last line, what follows the value on its last line) for a scalar value, in
    whatever style it was written. A quoted or plain value
    ends at its end mark, which may lie on a later line than it starts; a block value (`|` or `>`,
    as the dispatch ceremony wrote `routed_out: >-`) runs to its last line holding content, and its end
    mark, which lies past the line break, is not used. A carriage return closing the last line is
    kept."""
    first = scalar.start_mark.line
    if scalar.style in ('|', '>'):
        last = scalar.end_mark.line if scalar.end_mark.column > 0 else scalar.end_mark.line - 1
        last = min(last, len(lines) - 1)
        while last > first and not lines[last].strip():
            last -= 1
        tail = '\r' if lines[last].endswith('\r') else ''
        return first, last, tail
    last = scalar.end_mark.line
    return first, last, lines[last][scalar.end_mark.column:]


def blank_entry(node):
    """The template's blank entry: the first item of the
    `sensitive_material` list whose `session` and `date` are empty strings, as
    `create-task-records.py` leaves it in an envelope new at this close, given as
    [(key, scalar node)] for `session`, `date` and `routed_out`, each on its own line; or None."""
    for item in node.value:
        if not isinstance(item, yaml.MappingNode):
            continue
        found = {k.value: v for k, v in item.value if isinstance(v, yaml.ScalarNode)}
        if set(found) != {'session', 'date', 'routed_out'}:
            continue
        if found['session'].value != '' or found['date'].value != '':
            continue
        scalars = [(key, found[key]) for key in ('session', 'date', 'routed_out')]
        if len({s.start_mark.line for _key, s in scalars}) != 3:
            continue
        if any(s.start_mark.line != s.end_mark.line for _key, s in scalars):
            continue
        return scalars
    return None


def verify_last_line(node, lines):
    """The last line holding content of a block node."""
    last = node.start_mark.line
    stack = [node]
    while stack:
        current = stack.pop()
        if isinstance(current, yaml.ScalarNode) or getattr(current, 'flow_style', False):
            end = current.end_mark
            line = end.line if end.column > 0 else end.line - 1
            last = max(last, line)
        elif isinstance(current, yaml.MappingNode):
            for key, value in current.value:
                stack += [key, value]
        elif isinstance(current, yaml.SequenceNode):
            stack += list(current.value)
    while last > node.start_mark.line and not lines[last].strip():
        last -= 1
    return last


def expected_document(before, session_id, date, value, change):
    document = copy.deepcopy(before)
    entry = {'session': session_id, 'date': date, 'routed_out': value}
    if change == 'block added':
        if version_tuple(str(document['schema_version'])) < version_tuple(BLOCK_VERSION):
            document['schema_version'] = BLOCK_VERSION
        document['sensitive_material'] = [entry]
    elif change == 'added':
        document['sensitive_material'].append(entry)
    elif change == 'filled':
        items = document['sensitive_material']
        index = next(i for i, e in enumerate(items) if isinstance(e, dict)
                     and e.get('session') == '' and e.get('date') == '')
        items[index] = entry
    elif change == 'replaced':
        mine = [e for e in document['sensitive_material']
                if isinstance(e, dict) and e.get('session') == session_id]
        mine[-1]['routed_out'] = value
    return document


def run(args):
    common.clock_now(args)
    session_id, _folder, facts, data, _stamps = common.read_close()
    value = input_value(data)
    dispatches = records.manifests(data, session_id)
    value = composed(value, dispatches)
    date = facts.get('session-date')
    if not isinstance(date, str):
        raise CannotRun('close-facts.yaml holds no session-date; run close_facts.py again')
    claims = records.present_set(data, session_id)
    # A project task's envelope sits in its repository's PROJECT_RECORDS_DIR; where no dispatch claims it, take the
    # primary held task's home as the sibling parts do (records_common.records_home).
    home = records.records_home(facts, data)
    primary = (data.get('held-task-ids') or [None])[0]
    for task in data.get('held-task-ids') or []:
        claimed = [c for c in claims if records.is_record_path(c.path, task, 'envelope')]
        # The sensitive_material entry is this script's own write, made whenever the task's envelope exists, whatever
        # a dispatch claimed; the envelope then joins the claimed set through this run's `wrote`.
        if claimed:
            where = records.record_of(claims, task, 'envelope').path
        elif home is not None and task == primary and home.envelope(task).is_file():
            where = home.envelope(task)
        elif records.agents_home().envelope(task).is_file():
            where = records.agents_home().envelope(task)
        else:
            raise Refused(f'{task}: no envelope is claimed and none exists at '
                          f'{records.agents_home().envelope(task)}; the sensitive_material entry has '
                          'nowhere to go')
        first = records.read_bytes(where)
        text = first.decode('utf-8')
        new_text, change = upsert(text, session_id, date, value)
        if change == 'unchanged':
            print(f'sensitive: {where}: this session\'s entry already holds the value; left')
            continue
        before = common.load(text) or {}
        expected = expected_document(before, session_id, date, value, change)

        def check(_old, written, expected=expected, where=where):
            try:
                parsed = common.load(written)
            except yaml.YAMLError as exc:
                # A written file that does not parse is a mismatch too, so the original bytes are restored.
                raise Refused(f'{where} does not parse after the write: '
                              f'{" ".join(str(exc).split())}') from None
            if parsed != expected:
                raise Refused(f'{where} does not parse to the envelope before plus this session\'s '
                              'sensitive_material entry')

        common.save_checked(where, first, new_text, check)
        WROTE.append(where)
        print(f'sensitive: {where}: {change}: routed_out {value}')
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
