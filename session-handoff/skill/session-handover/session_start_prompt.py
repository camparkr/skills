#!/usr/bin/env python3
"""Print the session-start prompt for the next session, and keep what it printed beside the close's scratch folder.

    python3 session_start_prompt.py [--clock <ISO 8601>]

    exit 0    the prompt printed; or a none line: `triage`, the user, or a handoff with `kickoff:
              false`; or a not-written line, where it cannot fill the prompt (every refusal is
              print-only, since it runs after the push and an exit 1 would keep the run-time
              commit from landing)
    exit 1    refused: an argument refused, or --clock without CLOSE_TOOLS_TEST=1
    exit 2    cannot run: the template without its fenced block under `## Template`, its first two
              lines without a bracketed field, or, for a role with no memory index, line 2 without
              `[memory-index path], `; no git repository; no close-facts.yaml or close-input.yaml
              where no kept copy stands in (below); or any unexpected error, as one line with no
              traceback
    exit 3    a declared absence: no session id

The template, read at run time: the first fenced block under `## Template` in the skill's
`session-start/session-start-prompt.md`. Its first two lines are the template's lines; its third, blank, is the
separator; everything after it is the standing block, copied byte for byte.

The fields, each from one source. `[Task heading]`: `kickoff-parts.task-title`. `[Role]`, which
a template may also write `[Figure]` or `[Figure name]`: the item's role as `handoff_items.handoff_who`
gives it, `self` read as the invoking role, capitalised.
`[branch]`: the kickoff's `Branch:` line as kickoff_stamp.py wrote it, its
full stop removed, given as the `<branch> on <repo>` parts it names joined with `; ` and nothing else
(a place an earlier session wrote into the queue's `branch:` is not carried); a line naming no
repository is given whole. `[kickoff path]`: the kickoff file in the `wrote` of this close's
kickoff_stamp.py row, this repository's own file as `<repository>/<path>`. `[role path]`: the role's `figure_file`
in `paths.ROUTING_VIEW`; `[memory-index path]`: `memory/standing-rules.md` in that file's folder;
`[group path]`, or the same under the records' word for a group: `<ROLES_DIR>/<group>/about.md`. Each path but the
kickoff's is
checked to exist: the kickoff path is not, and where its file cannot be read the
not-written line names `[branch]`, the field it gives. Where the memory index does not exist,
`[memory-index path], ` is removed from line 2 before the fields are filled; only then must
line 2 hold that text.

The prompt goes to standard output between `--- session-start prompt ---` and `--- end ---`.

Kept for after the sweep. close_finish.py deletes
the close's scratch folder after a run that exits 0, and close-facts.yaml with it, so the prompt could not be printed
again. Each run that fills the items writes everything it printed for them, none and not-written lines included, to
`session-start-prompt-<session-id>.txt` in the scratch root, beside the folder and not in it, so the sweep leaves it.
Where the close's folder does not exist, a run prints that file again after a line naming it, and exits 0. A file
that cannot be written is named on standard error and the exit code stands. The file is scratch, not a record:
`wrote: []`. Each run records its run time through `run_record.py`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'session_start_prompt.py'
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
    import yaml
    import handoff_items
    import records_common as records
    import close_common as common
    import paths
    import run_record
    from close_stamp import Absent, CannotRun, Refused, read_session_id
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote, in the order written, for its run-time row.
WROTE = []
# Further fields of this run's row, where the script has one.
ROW_EXTRA = {}

DESCRIPTION = ('Print the session-start prompt for the next session, and keep what it printed beside the '
               "close's scratch folder.")

# The prompt template, one of the skill's own files, where the settings name none of the repository's.
TEMPLATE = 'session-start-prompt.md'
FENCE = '```'
BRACKET = re.compile(r'\[[^\]]+\]')
MEMORY_FIELD = '[memory-index path], '
NONE_TRIAGE = 'session-start prompt: none: a triage close starts no session'
NONE_USER = 'session-start prompt: none: a handoff to {user} starts no role\'s session'
NONE_NO_KICKOFF = ('session-start prompt: none: the handoff writes no kickoff, so line 2 has nothing '
                   'to name')
NOT_WRITTEN = 'session-start prompt: not written: {reason}'
KICKOFF_SCRIPT = 'kickoff_stamp.py'
BRANCH_LINE = re.compile(r'^Branch: (?P<branch>.+)$', re.M)
PRINTED_AGAIN = ('session-start prompt: printed again from {where}, kept when the close printed it; the close\'s '
                 'scratch folder is swept')


class Kept:
    """Standard output, written through and held, so what the items printed can be kept."""

    def __init__(self, out):
        self.out, self.held = out, []

    def write(self, text):
        self.held.append(text)
        return self.out.write(text)

    def flush(self):
        self.out.flush()


def kept_file(session_id):
    """The kept copy: in the scratch root beside `close-<session-id>/`, not in it, so close_finish.py's sweep
    leaves it."""
    return paths.CLOSE_SCRATCH / f'session-start-prompt-{session_id}.txt'


def keep(session_id, text):
    """Write what this run printed for the items to the kept copy; a failure is named, never an exit."""
    where = kept_file(session_id)
    try:
        where.write_text(text, encoding='utf-8', newline='\n')
    except OSError as exc:
        print(f'{SCRIPT}: the prompt is not kept at {where}: {type(exc).__name__}', file=sys.stderr)


def branch_field(line):
    """[branch] from the kickoff's Branch: line: each `<branch> on <repo>` it names, in order, joined
    with `; ` (`handoff_items.named_branches`, the reading this close checks each project checkout
    against). Any other words are left out: they are the queue entry's `branch:` value, which no close
    input rewrites, so a place or worktree an earlier session wrote there would reach the prompt
    unchecked. The place the next session reads from is the
    kickoff path, from this close's own kickoff-home. A line naming no repository is given whole."""
    text = line.strip().rstrip('.')
    named = handoff_items.named_branches(text)
    if not named:
        return text
    return '; '.join(f'{branch} on {repo}' for repo, branch in named.items())


class NotWritten(Exception):
    """A refusal, printed and exit 0."""


def template_file():
    return paths.document('prompt') or paths.script(TEMPLATE)


def template():
    """(line 1, line 2, the standing block, '' where it has none) from the template file, or exit 2 naming it."""
    where = template_file()
    if not where.is_file():
        raise CannotRun(f'the prompt template is not at {where}')
    text = where.read_text(encoding='utf-8')
    head = text.find('\n## Template')
    if head < 0:
        raise CannotRun(f'{where} has no ## Template section')
    start = text.find(FENCE, head)
    if start < 0:
        raise CannotRun(f'{where} has no fenced block under ## Template')
    body_start = text.find('\n', start) + 1
    end = text.find('\n' + FENCE, body_start)
    if end < 0:
        raise CannotRun(f'{where}: the fenced block under ## Template is not closed')
    lines = text[body_start:end].split('\n')
    if len(lines) < 2 or not BRACKET.search(lines[0]) or not BRACKET.search(lines[1]):
        raise CannotRun(f'{where}: the first two lines of the template block carry no bracketed '
                        'field')
    rest = lines[2:]
    if rest and rest[0] == '':
        rest = rest[1:]
    return lines[0], lines[1], '\n'.join(rest)


def routing_row(figure):
    where = paths.ROUTING_VIEW
    if not where.is_file():
        raise NotWritten(f'no routing view at {where}')
    view = yaml.safe_load(where.read_text(encoding='utf-8')) or {}
    for row in view.get('rows') or []:
        if isinstance(row, dict) and row.get('figure') == figure:
            return row
    raise NotWritten(f'{figure} has no row in the routing view ({where.name}); give the prompt by '
                     'hand under Report, sync and hand over')


def in_repo(workspace_path):
    """A path in the workspace form `<repository>/<rest>`, as a file of this repository."""
    prefix = f'{paths.repository_name()}/'
    rest = workspace_path[len(prefix):] if workspace_path.startswith(prefix) else workspace_path
    return paths.REPO_ROOT / rest


def role_fields(name, line2):
    """The fields the routing view gives for `name`: its role file, its memory index and its group's home, each a path
    from the workspace root; and `line2`, with the memory index's field taken out where the role has none."""
    row = routing_row(name)
    role = str(row.get('figure_file') or '')
    if not role or not in_repo(role).is_file():
        raise NotWritten(f'the role file {role!r} for {name} does not exist')
    word = paths.record_word('group')
    group = f'{paths.repository_name()}/{paths.text("ROLES_DIR")}/{row.get(word)}/about.md'
    if not in_repo(group).is_file():
        raise NotWritten(f'the {word} home {group} for {name} does not exist')
    memory = f'{role.rsplit("/", 1)[0]}/memory/standing-rules.md'
    if not in_repo(memory).is_file():
        # Only where the role has no memory index must line 2 hold the field to remove.
        if MEMORY_FIELD not in line2:
            raise CannotRun(f'{template_file()}: line 2 of the template does not hold '
                            f'{MEMORY_FIELD!r}, so the template has changed under the rule')
        line2 = line2.replace(MEMORY_FIELD, '', 1)
    return {'[role path]': role, '[memory-index path]': memory, '[group path]': group, f'[{word} path]': group}, line2


def kickoff_file(session_id, started, name=None):
    """The kickoff in the `wrote` of this close's latest kickoff_stamp.py row; with `name`, the one
    whose file name ends `name` (a close handing on more than one piece of work writes several)."""
    rows = records.calls_rows(session_id, KICKOFF_SCRIPT, started)
    for row in reversed(rows):
        for rel in row.get('wrote') or []:
            if rel.endswith('.md') and (name is None or rel.endswith(name)):
                return rel
    raise NotWritten('no kickoff_stamp.py row of this close holds a kickoff in its wrote'
                     + (f' named *{name}' if name else ''))


def run(args):
    common.clock_now(args)
    # After the sweep there is no folder to fill the prompt from; the kept copy is printed again.
    session_id = read_session_id()
    kept = kept_file(session_id)
    if not paths.close_folder(session_id).is_dir() and kept.is_file():
        print(PRINTED_AGAIN.format(where=kept))
        print(kept.read_text(encoding='utf-8'), end='')
        return 0
    session_id, _folder, facts, data, _stamps = common.read_close()
    # One prompt per handoff-to item.
    out = sys.stdout = Kept(sys.stdout)
    try:
        codes = [prompt(item, session_id, facts, data) for item in handoff_items.resolve(data)]
    finally:
        sys.stdout = out.out
    keep(session_id, ''.join(out.held))
    return next((code for code in codes if code), 0)


def prompt(item, session_id, facts, data):
    _who, figure, _home, flag = handoff_items.handoff_who(data, item)
    if item.multi:
        print(f'session-start prompt for {item.label()}:')
    if figure == 'triage':
        print(NONE_TRIAGE)
        return 0
    if figure == handoff_items.user_word():
        print(NONE_USER.format(user=paths.user()))
        return 0
    if not flag:
        print(NONE_NO_KICKOFF)
        return 0
    data = item.view(data)
    line1, line2, standing = template()
    try:
        name = str(data.get('invoking-figure') or '').strip() if figure == 'self' else figure
        title = (data.get('kickoff-parts') or {}).get('task-title')
        if not isinstance(title, str) or not title.strip():
            raise NotWritten('kickoff-parts.task-title is absent, the prompt\'s [Task heading]')
        # Where a view gives role files from the workspace root, every path in the prompt is from there.
        routed = paths.named('ROUTING_VIEW', 'ROLES_DIR')
        role, line2 = role_fields(name, line2) if routed else ({}, line2)
        started = str(facts.get('close-started-at') or '')
        kickoff_rel = kickoff_file(session_id, started,
                                   f'-{item.task}-for-{name}.md' if item.multi else None)
        kickoff = common.repo_file(kickoff_rel)
        if paths.is_inside(kickoff, paths.REPO_ROOT):
            kickoff_path = ((f'{paths.repository_name()}/' if routed else '')
                            + kickoff.relative_to(paths.REPO_ROOT.resolve()).as_posix())
        else:
            kickoff_path = kickoff.relative_to(paths.workspace_root().resolve()).as_posix()
        # The kickoff path is not checked for existence; `[branch]` is read from the file, so where it cannot be read
        # that field is what is left unfilled.
        try:
            kickoff_text = kickoff.read_text(encoding='utf-8')
        except OSError as exc:
            kickoff_text = ''
            unread = f'; the file could not be read ({type(exc).__name__})'
        else:
            unread = ''
        branch = BRANCH_LINE.search(kickoff_text)
        if branch is None:
            raise NotWritten(f'[branch]: the kickoff {kickoff_path} gives no Branch: line{unread}')
        fields = {'[Task heading]': title.strip(), '[Role]': name.capitalize(),
                  '[Figure name]': name.capitalize(), '[Figure]': name.capitalize(),
                  '[branch]': branch_field(branch.group('branch')), '[kickoff path]': kickoff_path, **role}
        filled = []
        for line in (line1, line2):
            for key, value in fields.items():
                line = line.replace(key, value)
            filled.append(line)
        left = [m for line in filled for m in BRACKET.findall(line)]
        if left:
            raise NotWritten(f'a bracket is left after filling: {", ".join(left)}')
    except NotWritten as exc:
        print(NOT_WRITTEN.format(reason=exc))
        return 0
    print('--- session-start prompt ---')
    print(filled[0])
    print(filled[1])
    if standing:
        print('')
        print(standing)
    print('--- end ---')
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
