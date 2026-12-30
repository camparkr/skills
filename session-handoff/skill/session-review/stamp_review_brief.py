#!/usr/bin/env python3
"""Stamp the brief the parent hands the reviewer to review the close's authored prose, and nothing else.

    python3 stamp_review_brief.py [--clock <ISO 8601>]

    exit 0    the brief written; `brief: <path>` and `review: <path>` printed
    exit 1    refused, nothing written: no invoking role, in the input or as close_derive.py reads it; no
              procedure-read stamp, from
              which the close's date is read; no close report of this session under CLOSE_REPORTS, which
              is written in full before the review; the folder of a close
              that has ended; or --clock without CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-input.yaml, or any unexpected error, as one
              line with no traceback
    exit 3    a declared absence: no session id

It runs at the step, after the input check and before Prepare, so the close has not started: no
close-started stamp and no close-facts.yaml. Each value is read from the close as it stands, never composed.
Where one cannot be read, the brief says `unread:` and why:

- the session id, from the harness (close_stamp.read_session_id);
- the role: the input's `invoking-figure`, with close-derived.yaml laid over it (close_common.merged, through
  close_common.read_close). That file is written at Prepare, after this step, so where neither gives it the role is
  read as close_derive.py reads it: close_common.invoking_figure on the primary held task's queue entry, this
  session's latest `picked up by` or `opened and held by` postscript. Refused where that reads it unread;
- the close's date, the day of the `procedure-read` stamp (close_common.sydney_date);
- the reflection: the input's `reflection` and `reflection-entries` where it holds them, and the agent-ethics
  entries file where memory_common.entries_file finds one;
- the handoff's authored fields: those of AUTHORED the input holds;
- the close report: each file under `paths.CLOSE_REPORTS` whose `generated.by` ends `/<session-id>`
  (close_common.generated_by, as that script finds the session's own report), reviews
  (`-close-review.md`) left out; refused where there is none;
- this session's failure rows: each file the agent-ethics writer kept for it (close_common.session_failure_files),
  whole, by its path and its count of rows; then the old ledger's, by their line numbers in `paths.FAILURE_LEDGER`
  (close_common.session_of). With no row in either place, one line says so and names both;
- the transcript: the one file the harness holding this session's evidence declares
  (harness_contract.detect_harness and evidence_paths), named only as the place to search for the session's git
  commit commands, never as something to read through;
- the commits, under 'The commits read for you': close_common.session_commits on each held task in turn, each
  task's commits or `unread:` and why, then a line saying that only the held tasks' own branches were read, and
  OTHER_COMMITS: find the rest by searching the transcript for its git commit commands, read each, and say in the review
  which were read and how they were found; the held tasks read as close_derive reads
  them where the input gives none;
- the two prose guardrails, `paths.PLAIN_WRITING` and `paths.AUSTRALIAN_ENGLISH`.

The review's path is `<paths.CLOSE_REPORTS>/<date>-<role>-<first 8 of the session id>-close-review.md`, the
close reports' pattern, or with `-2`, `-3` and so on before
`-close-review.md` where an earlier close of the day holds that name. A rerun keeps the path this close's own row
names, except where the reflection was finished on that review and has changed since: each close, and each reflection
it confirms, has a review of its own. The brief is
`<date>-<reviewer>-<primary task, or none>-close-brief-review.md` in the reviewer's delegation folder, a name
remove_briefs.py deletes at Finish and verify_claims.py never claims (`-close-brief-<suffix>.md`).

Each run records its run time through `run_record.py`, `wrote` holding the brief and then the
review's path. That puts the review in the claimed set (records_common.claimed_set reads every row's `wrote`),
so Finish commits it with the close's records; and verify_claims.py refuses the close, naming this script,
while the review is absent. review_named reads the review's path back from that row, for close_input_check.py, which
validates the review's front matter once it is on file; the brief tells the reviewer to run okf_validate.py on the
review before returning. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'stamp_review_brief.py'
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
    import time
    from pathlib import Path

    import close_common as common
    import queue_common
    import close_stamp
    import memory_common
    import paths
    import run_record
    from close_stamp import Absent, CannotRun, Refused
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote, in the order written, for its run-time row.
WROTE = []

DESCRIPTION = "Stamp the brief for the reviewer's review of the close's authored prose."
BRIEF_FOLDER = 'delegation'
# The step's procedure, one of the skill's own files.
PROCEDURE = 'session-review.md'
# The guardrails the step names for the prose: their names in the path table.
GUARDRAILS = ('PLAIN_WRITING', 'AUSTRALIAN_ENGLISH')
# The input fields the parent composes for the handoff (session-close.md, 'Write the input').
AUTHORED = ('handoff-to', 'flagged-uncertainties', 'read-order', 'task-line',
            'kickoff-parts', 'kickoff-goal', 'kickoff-task-line', 'postbox-heading', 'postbox-body',
            'close-out', 'queue-notes')
UNREAD = 'unread: '


def shown(path):
    """A path as the brief gives it: from the repository's root where it lies inside, else absolute."""
    target = Path(path).resolve()
    if paths.is_inside(target, paths.REPO_ROOT):
        return target.relative_to(paths.REPO_ROOT.resolve()).as_posix()
    return target.as_posix()


def close_date(stamps):
    """The day of the procedure-read stamp, the close's first; refused where there is none."""
    read_at = stamps.get(close_stamp.PROCEDURE_READ)
    if not read_at:
        raise Refused('close-stamps.yaml holds no procedure-read stamp, from which the close\'s date is read; '
                      'stamp it first: close_stamp.py procedure-read')
    return common.record_date(read_at)


def reflection_lines(session_id, data):
    found = []
    reflection = data.get('reflection')
    if isinstance(reflection, str) and reflection.strip():
        found.append('the input\'s `reflection`')
    if data.get('reflection-entries') is not None:
        found.append('the input\'s `reflection-entries`')
    entries = memory_common.entries_file(session_id)
    if entries.is_file():
        found.append(f'the agent-ethics entries file, `{shown(entries)}`')
    if found:
        return found
    return [f'{UNREAD}the input holds neither `reflection` nor `reflection-entries`, and no agent-ethics '
            f'entries file is at `{shown(entries)}`']


def review_named(session_id):
    """The review's path as this script gave it: the last path ending REVIEW_SUFFIX in the `wrote` of its latest
    exit-0 run-time row, as a file under the repository; None where it has not run. close_input_check.py reads it;
    close_stamp.review_on_file reads the same row itself."""
    rows = [r for r in common.session_rows(session_id) if r.get('script') == SCRIPT and r.get('exit') == 0]
    named = [w for w in (rows[-1].get('wrote') or []) if str(w).endswith(close_stamp.REVIEW_SUFFIX)] if rows else []
    return common.repo_file(named[-1]) if named else None


def review_path(session_id, stem, data, stamps):
    """Where the review goes: the path this close's own row names, so a rerun keeps it, unless the reflection was
    finished on that review and has changed since. Otherwise the first name for `stem` that no file holds, so no
    review already on file is written over."""
    named = review_named(session_id)
    superseded = (named is not None and stamps.get(close_stamp.REFLECTION_REVIEW) == run_record.as_written(named)
                  and stamps.get(close_stamp.REFLECTION_DIGEST) != memory_common.reflection_digest(session_id, data))
    if named is not None and not superseded:
        return named
    number, where = 1, paths.CLOSE_REPORTS / f'{stem}{close_stamp.REVIEW_SUFFIX}'
    while where.exists():
        number += 1
        where = paths.CLOSE_REPORTS / f'{stem}-{number}{close_stamp.REVIEW_SUFFIX}'
    return where


def close_reports(session_id):
    """This session's close reports, `generated.by` ending `/<session-id>`, reviews left out. Refused where there
    is none: the close report is written in full before the review."""
    folder = paths.CLOSE_REPORTS
    found = sorted(p for p in folder.glob('*.md') if not p.name.endswith(close_stamp.REVIEW_SUFFIX)
                   and (common.generated_by(p) or '').endswith(f'/{session_id}'))
    if not found:
        raise Refused(f'no close report of session {session_id} under {shown(folder)}/ (no file there carries '
                      f'generated.by ending /{session_id}); the close report must be written before the review')
    return found


def failure_lines(session_id):
    """The session's failure rows: each file the agent-ethics writer kept for it, cited whole with its count of rows,
    since every line is this session's; then the old ledger, by line number, where it holds any."""
    found = []
    for where in common.session_failure_files(session_id):
        count = sum(1 for line in where.read_text(encoding='utf-8').splitlines() if line.strip())
        found.append(f'`{shown(where)}`, the whole file: {count} row{"" if count == 1 else "s"}')
    old = ledger_line(session_id)
    if old is None:
        return found or [f'no row of session `{session_id}`, in `{paths.text("FAILURE_ROWS")}/` or '
                         f'in the old ledger, `{shown(paths.FAILURE_LEDGER)}`']
    return found + [old]


def ledger_line(session_id):
    """The old ledger's rows of this session by line number, or None where it holds none."""
    where = paths.FAILURE_LEDGER
    if not where.is_file():
        return f'{UNREAD}`{shown(where)}` does not exist'
    numbers = [n for n, line in enumerate(where.read_text(encoding='utf-8').splitlines(), 1)
               if line.strip() and common.session_of(line) == session_id]
    if not numbers:
        return None
    listed = ', '.join(str(n) for n in numbers[:-1])
    lines = f'{listed} and {numbers[-1]}' if listed else str(numbers[-1])
    return f'`{shown(where)}`, line{"s" if len(numbers) > 1 else ""} {lines}'


def transcript_line(session_id):
    contract = close_stamp.load_harness_contract()
    try:
        harness = contract.detect_harness(session_id, directory=str(paths.HARNESSES_DIR),
                                          root=paths.REPO_ROOT)
        declaration = contract.load(harness, directory=str(paths.HARNESSES_DIR))
        found = contract.evidence_paths(declaration.transcript_pattern(session_id), paths.REPO_ROOT)
    except Exception as exc:  # the contract's DeclarationError and the like
        return f'{UNREAD}{" ".join(str(exc).split())}'
    if len(found) == 1:
        return f'`{Path(found[0]).as_posix()}` ({harness})'
    return f'{UNREAD}{len(found)} transcripts match the {harness} evidence pattern, not one'


def held_of(session_id, data, stamps):
    """The held tasks as close_derive reads them where the input gives none."""
    held = data.get('held-task-ids')
    if held is None:
        started = str(stamps['close-started']) if stamps.get('close-started') else None
        held = common.held_tasks(session_id, started, {}, common.queue_entries())['value']
    return [t for t in held or [] if isinstance(t, str) and t]


COMMITS_SCOPE = ('Only the commits on each held task\'s own branch since this session took it are read; a commit '
                 'the session made anywhere else is not listed here.')
# The scope line always stands, so the list is never whole: the reviewer is told where the rest are.
OTHER_COMMITS = ('This list is not every commit the session made. Find the session\'s other commits by searching '
                 'this session\'s transcript, {transcript}, for its git commit commands. Read each commit you find. '
                 'In your review, say which commits you read and how you found them.')
# The transcript is searched, not read: read through, it costs more than the rest of the review.
TRANSCRIPT_USE = ('This session\'s transcript, which you do not read through: search it only for the session\'s git '
                  'commit commands.')


def commit_lines(session_id, data, stamps):
    """Every held task, each with its commits as close_derive reads them, or `unread:` and why; a list for the first
    task alone would look whole. brief_text adds the scope line and how to find the rest."""
    try:
        held = held_of(session_id, data, stamps)
        entries = common.queue_entries() if held else []
    except (common.Unread, Refused, CannotRun, OSError) as exc:
        return [f'{UNREAD}{" ".join(str(exc).split())}']
    if not held:
        return [f'{UNREAD}the close holds no task, so no task branch holds its commits']
    started = str(stamps['close-started']) if stamps.get('close-started') else None
    lines = []
    for task in held:
        try:
            found, (repo, branch, since) = common.session_commits(task, session_id, started, entries)
        except (common.Unread, Refused, CannotRun, OSError) as exc:
            lines.append(f'{task}: {UNREAD}{" ".join(str(exc).split())}')
            continue
        lines.append(f'{task}: on {branch} on {repo}, since this session took it ({since}):')
        lines += [f'  - `{sha[:9]}` {subject}' for sha, _when, subject, _names in found]
    return lines


def goal_lines(session_id, data, stamps):
    """The task's goal: the primary held task's queue summary or, where none is held, the first peer
    task's, or `none (no queued task)`."""
    try:
        held = held_of(session_id, data, stamps) or list(data.get('peer-task-ids') or [])
        return [queue_common.queue_goal(held)]
    except (common.Unread, Refused, CannotRun, OSError) as exc:
        return [f'{UNREAD}{" ".join(str(exc).split())}']


def guardrail_lines():
    lines = []
    for name in GUARDRAILS:
        if not paths.named(name):
            continue
        where = getattr(paths, name)
        lines.append(f'`{shown(where)}`' if where.is_file() else f'{UNREAD}`{shown(where)}` does not exist')
    return lines


def wrapped(text):
    """A paragraph wrapped at 116 columns, never inside a backticked path."""
    import textwrap
    return textwrap.fill(text, width=116, break_long_words=False, break_on_hyphens=False)


def bullets(lines):
    return '\n'.join(line if line.startswith('  ') else f'- {line}' for line in lines)


def brief_text(session_id, figure, task, clock, input_path, data, stamps, review, reports):
    authored = [f'`{key}`' for key in AUTHORED if data.get(key) is not None]
    authored_line = (f'`{input_path}`, the fields {", ".join(authored)}' if authored else
                     f'{UNREAD}`{input_path}` holds none of {", ".join(AUTHORED)}')
    title = f'Review of the authored prose of session {session_id[:8]}\'s close'
    reviewer, word = paths.reviewer(), paths.reviewer_word()
    has_roles, has_rules = paths.named('ROUTING_VIEW', 'ROLES_DIR'), paths.named(*GUARDRAILS)
    group = f'  {paths.record_word("group")}: {paths.figure_folder(word).parent.name}\n' if paths.named('ROLES_DIR') else ''
    read_first = (f' Read your figure file (`{shown(paths.ROUTING_VIEW)}` names it) and\n'
                  'its `memory/standing-rules.md` first.' if has_roles else '')
    author_rule = (f', under `{shown(paths.PLAIN_WRITING.with_name("author-is-not-reviewer.md"))}`' if has_rules
                   else '')
    against = ('Check\nthe prose below against the record and against the rules for prose.' if has_rules else
               'Check\nthe prose below against the record.')
    against += ('\nReport each claim the record does not support, each failure or unfinished step the prose leaves out, and\n'
                'anything the next session would get wrong.')
    own_words = " The words your review uses are your own\nfile's." if has_roles else ''
    failures = (f"""This session's failure rows. Cite one by its file's name and its line number:

{bullets(failure_lines(session_id))}

""" if paths.named('FAILURE_ROWS', 'FAILURE_LEDGER') else '')
    transcript_part = other_commits = ''
    if paths.named('HARNESSES_DIR'):
        transcript = transcript_line(session_id)
        transcript_part = f'{wrapped(TRANSCRIPT_USE)}\n\n{bullets([transcript])}\n\n'
        by = 'named above' if transcript.startswith(UNREAD) else transcript.rsplit(' (', 1)[0]
        other_commits = f'\n\n{wrapped(OTHER_COMMITS.format(transcript=by))}'
    rules = guardrail_lines()
    prose_rules = f'\n\nThe rules for prose:\n\n{bullets(rules)}' if rules else ''
    validated = f"""- Before you return, run, from the {paths.repository_name()} repository's root,
  `python3 {shown(paths.OKF_VALIDATE)} {shown(review)}`
  and correct what it names. Finish refuses a review whose front matter it refuses: quote a value that holds `: `.
""" if common.runs('validation') else ''
    return f"""---
type: commission
title: '{title.replace("'", "''")}'
description: 'The paths {reviewer} reads to review the authored prose of {figure}''s close of session
  {session_id}, what to read it against, and the path for the review.'
tags: [commission, {word}, close, review]
generated: {{ by: '{figure}/{session_id}', at: '{clock}' }}
{paths.record_word('front-matter')}:
  owner: {word}
{group}  task_id: {task}
  phase: commission
  tier: record
  status: open
---

# {title}

**From:** {figure.capitalize()}, session `{session_id}`, at its close. **You are:** {reviewer}, a subagent of
that session, in a context of your own.{read_first}

**Why.** The step 'Have the authored prose reviewed before {paths.user()} reads it' in
`{shown(paths.script(PROCEDURE))}`{author_rule}. {against}{own_words}

Paths are from the {paths.repository_name()} repository's root, unless absolute: `{paths.REPO_ROOT.as_posix()}`. Where a value could
not be read, the brief says `unread:` and why.

## What you read

The reflection:

{bullets(reflection_lines(session_id, data))}

The handoff's authored fields:

{bullets([authored_line])}

The close report:

{bullets([f'`{shown(p)}`' for p in reports])}

## What you read it against

The task's goal, its queue summary:

{bullets(goal_lines(session_id, data, stamps))}

{failures}{transcript_part}The commits read for you:

{bullets(commit_lines(session_id, data, stamps) + [COMMITS_SCOPE])}{other_commits}{prose_rules}

## What you write

- Your review, to `{shown(review)}`.
  Give it front matter as the close reports in that folder carry it, with `generated.by` set to
  `{word}/{session_id}`. The close commits it with its records, and will not finish while it is absent.
{validated}- Nothing else. Commit nothing.
"""


def invoking_figure(session_id, data, stamps):
    """The input's `invoking-figure`, close-derived.yaml already laid over it by close_common.read_close
    (close_common.merged). That file is written at Prepare, after this step, so where neither gives the role it is
    read as close_derive.py reads it, from the primary held task's queue entry. Refused where that reads it unread: the
    brief names whose close is reviewed, and the review is named by it."""
    figure = str(data.get('invoking-figure') or '').strip()
    if figure:
        return figure
    try:
        held = held_of(session_id, data, stamps)
        if not held:
            raise common.Unread('the close holds no task, so no queue entry names it')
        entry = {e['fields']['task-id']: e for e in common.queue_entries()}.get(held[0])
        return common.invoking_figure(held[0], entry, session_id)['value']
    except (common.Unread, OSError) as exc:
        raise Refused(f'invoking-figure is absent from the input, and close_derive.py reads it unread: '
                      f'{" ".join(str(exc).split())}; give it in the input. The brief names whose close is '
                      'reviewed, and the review is named by it')


def run(args):
    clock = common.clock_now(args)
    session_id = close_stamp.read_session_id()
    close_stamp.refuse_ended(session_id, close_stamp.read_stamps(paths.stamps_file(session_id))[1])
    session_id, folder, _facts, data, stamps = common.read_close(need_facts=False)
    figure = invoking_figure(session_id, data, stamps)
    date = close_date(stamps)
    reports = close_reports(session_id)
    try:
        held = held_of(session_id, data, stamps)
    except (common.Unread, OSError):
        held = []
    task = held[0] if held else NO_TASK
    review = review_path(session_id, f'{date}-{figure}-{session_id[:8]}', data, stamps)
    # With no folder for each role, the brief lies with the close's own files.
    reviewer = paths.reviewer_word()
    held_in = paths.figure_folder(reviewer) / BRIEF_FOLDER if paths.named('ROLES_DIR') else folder
    brief = held_in / f'{date}-{reviewer}-{task}-close-brief-review.md'
    text = brief_text(session_id, figure, task, clock, shown(folder / common.INPUT_NAME), data, stamps, review,
                      reports)
    brief.parent.mkdir(parents=True, exist_ok=True)
    with open(brief, 'w', encoding='utf-8', newline='') as out:
        out.write(text)
    WROTE.append(brief)
    WROTE.append(review)
    print(f'brief: {brief}')
    print(f'review: {review}')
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
