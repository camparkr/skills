#!/usr/bin/env python3
"""Prepend this close's entry at the top of the session log, every determined field filled.

    python3 session_log_entry.py [--clock <ISO 8601>]

    exit 0    the entry written before the first `<!-- agent:` line; or an entry with the same
              header comment and title already there (a re-entry, skipped)
    exit 1    refused, nothing written: reviewer-manifest misshapen; a dispatch agent id for which
              close-cost.py prints no row; no lifecycle for the primary task in the claimed set; the
              log changed under the script; the written file not parsing to the intended change
              (original bytes restored); or --clock without CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-facts.yaml, close-input.yaml or
              close-stamps.yaml, close-cost.py failing, or any unexpected error, as one line with
              no traceback
    exit 3    a declared absence: no session id

Each line's source: the facts (session, harness, models, branch, summary and its label),
the machine the close ran on (`close_common.environment()`), the input (judgement
fields, written labelled as the parent's, and the manifests, verbatim), the claimed set (files,
each with the script whose `wrote` holds it or the dispatch whose manifest claims it), the minted
ids in GOTCHAS and LESSONS (from git, as `verify_claims.py` reads them),
`close-stamps.yaml` (wall-times: each phase holding both stamps, in the file's order; a phase not
yet finished is left out and printed; `kickoff-authoring` and `reflection-at-close` written
`not applicable` where neither of their stamps exists), one
`close-cost.py` call for the reviewer dispatch's model (`<reviewer>=<id>` for each of its agent ids, bounded by
close-started-at and the clock; a dispatch sent twice is one row, its ids joined by `+`), and
the output of the settings' tool that lists the session's skills, verbatim.

It runs after `close_stamp.py close finished`, so the `close` phase
holds both its stamps and its line is written as any other phase's.
`reviewer-manifest` holds the one manifest, and the close-models line
reads `every other step: scripts, no model`;
the flagged uncertainties are `close_common.numbered_uncertainties`, one line each, the ids the
kickoff and the envelope carry; `uncertainty_dispositions` one line per item, `- <u-id>:
<disposition> — <basis>`, `none` where absent; `**Decisions this close made:**` one line per
`decisions` item, `- <decision> — why: <why>`, verbatim, `none recorded.` where absent.
The catalogue's outcome and
the link check's reach the records through their run-time rows, not this entry.
An `**elapsed:**` block stands after `**wall-times:**`, kept apart
because `close-efficiency-check.py` parses the wall-times lines. `elapsed_lines` computes nothing: for
each id in `reviewer-manifest`'s `agent-ids` other than `memory_write.py`, the call reader's row for
that agent (`paths.CALL_READER --session <id> --ledger <the ledger folder> --json`), written
`- <reviewer>-dispatch (<id's first 8>): started <dispatched_at> finished <returned_at> (<elapsed_s> s)`;
and where `memory_write.py` ran this close, its exit-0 run-time rows since close-started-at
(`records_common.calls_rows`), `- memory_write.py: <elapsed_s summed> s over <n> run(s)`. Where there
is no value, `unrecorded (<reason>)`: no ledger row for the agent, the reader's own unrecorded
text, `call reader exit <n>`, or `call reader has no elapsed_s` for an older reader; `- none
recorded` where neither ran. No reading stops the close.

A close holding no task: the heading `## <date> — <task-line>`;
`**Task:** none (no queued task) | **Session:** <id> (<Role>)`, keeping the efficiency check's
`**Session:**` slot; `**Environment:**` as at any close; `**Branch:**` from `git rev-parse
--abbrev-ref HEAD` with ` on <repository>`; `**Task summary:** none (no queued task)`; `**Token
readings:** this entry's handoff-cost block`; and, after `**skills-fired:**` and its value, the
survey and handoff-cost blocks of `session_log_cost.py`, the keys composed by
`cost_block.composed`, the run-time rows as they stand.

Each run records its run time through `run_record.py`. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'session_log_entry.py'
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
    import json
    import os
    import time
    import re
    import subprocess

    import yaml

    import queue_common
    import cost_block
    import session_log_cost
    import close_common as common
    import paths
    import records_common
    import run_record
    from close_stamp import Absent, CannotRun, Refused, child_env, child_text
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote, in the order written, for its run-time row.
WROTE = []

DESCRIPTION = "Prepend this close's entry at the top of the session log."
ENTRY_START = '<!-- agent:'
# close-cost.py's row for a dispatch.
DISPATCH_ROW = re.compile(r'^\s*- (\{dispatch: [a-z-]+,.*\})\s*$', re.M)
# The phases this entry always writes, each `not applicable` where neither of its stamps exists.
WRITTEN_PHASES = ('kickoff-authoring', 'reflection-at-close')
# The elapsed block's sources: memory_write.py's id in the
# manifest's agent-ids, and the script whose run-time rows give its time.
MEMORY_SCRIPT = 'memory_write.py'


# What the log opens with where a repository has none yet.
FIRST_LINES = '# Session log\n\nOne entry for each close, the newest first.\n\n'


def close_models(models):
    """The close's models, named by step."""
    if not common.keeps_memory():
        return common.NO_TOOL
    return f'the {paths.reviewer()} dispatch: {models.get(paths.reviewer_word())}; every other step: scripts, no model'


def capital(word):
    return word[:1].upper() + word[1:]


def dispatch_models(session_id, started, clock, dispatches):
    """{<reviewer>: model} from one close-cost.py call.
    Every id of a dispatch is passed under its label, so a re-dispatched agent is one row,
    its ids joined by `+`.
    Where memory_write.py's id stands alone, no agent was dispatched; close-cost.py is asked
    for no row for it, and its model is `cost_block.NO_DISPATCH`."""
    labels, models = {}, {}
    for dispatch, agents, _text in dispatches:
        if list(agents) == [cost_block.NO_DISPATCH_ID]:
            models[dispatch] = cost_block.NO_DISPATCH
        else:
            labels[dispatch] = list(agents)
    if not labels:
        return models
    if not common.runs('costs'):
        return dict(models, **{dispatch: common.NO_TOOL for dispatch in labels})
    command = [sys.executable, str(paths.LEGACY_TOOLS / 'close-cost.py'), session_id, started]
    command += [f'{dispatch}={agent}' for dispatch, agents in labels.items() for agent in agents]
    command += ['--until', clock, '--harnesses', str(paths.HARNESSES_DIR)]
    environment = child_env(dict(os.environ, **paths.tool_variables(HARNESSES=str(paths.HARNESSES_DIR))))
    try:
        done = subprocess.run(command, cwd=str(paths.REPO_ROOT), capture_output=True,
                              env=environment)
    except OSError as exc:
        raise CannotRun(f'close-cost.py could not be started: {exc}')
    printed = child_text(done.stdout)
    if done.returncode != 0:
        said = done.stderr.decode('utf-8', 'replace').strip()
        raise CannotRun(f'close-cost.py exited {done.returncode}: {said}')
    rows = {}
    for match in DISPATCH_ROW.finditer(printed):
        try:
            row = yaml.safe_load(match.group(1))
        except yaml.YAMLError:
            continue
        if isinstance(row, dict):
            rows[str(row.get('dispatch'))] = row
    for dispatch, agents in labels.items():
        row = rows.get(dispatch)
        joined = '+'.join(agents)
        if row is None or not row.get('model') or str(row.get('agent-id')) != joined:
            raise Refused(f'close-cost.py printed no row with a model for the {dispatch} dispatch '
                          f'({joined}); an agent id names no transcript of this session')
        models[dispatch] = str(row['model'])
    return models


def minted_headings(figure, close_base):
    """The heading line of each gotcha and lesson minted this close, as it stands in its store."""
    minted = records_common.minted_ids(figure, close_base)
    out = []
    for rel in (paths.text(name) for name in ('GOTCHAS', 'LESSONS') if paths.named(name)):
        ids = minted.get(rel) or set()
        if not ids:
            continue
        text = (paths.REPO_ROOT / rel).read_text(encoding='utf-8')
        for line in text.splitlines():
            match = re.match(r'^## ((?:[A-Z]+-)?(?:GOT|LES)-\d+) — ', line)
            if match and match.group(1) in ids:
                out.append(line[3:])
    return out


def wall_times(stamps):
    """One line per phase holding both stamps, in the file's order; then each of WRITTEN_PHASES
    that has no stamp at all, as `<phase>: not applicable`. A phase started and not finished is still
    running, the close itself among them: left out and printed, for the parent at Report, sync and hand over."""
    lines, left = [], []
    for phase in WRITTEN_PHASES:
        if f'{phase}-started' not in stamps and f'{phase}-finished' not in stamps:
            lines.append(f'- {phase}: not applicable')
    for key in stamps:
        if not key.endswith('-started'):
            continue
        phase = key[:-len('-started')]
        if f'{phase}-finished' in stamps:
            lines.append(f'- {phase}: started {stamps[key]} finished {stamps[phase + "-finished"]}')
        else:
            left.append(phase)
    return lines, left


def call_reader(session_id):
    """The call reader's parsed output for this session's ledger, or why there is none: `call reader
    exit <n>` (its own exit code), or its output not being JSON. It never stops the close."""
    if not paths.named('CALL_READER', 'SUBAGENT_LEDGER_DIR'):
        return 'no tool named'
    command = [sys.executable, str(paths.CALL_READER), '--session', session_id,
               '--ledger', str(paths.ledger_file(session_id).parent), '--json']
    try:
        done = subprocess.run(command, cwd=str(paths.REPO_ROOT), capture_output=True, env=child_env())
    except OSError as exc:
        return f'call reader could not be started: {exc}'
    if done.returncode != 0:
        return f'call reader exit {done.returncode}'
    try:
        found = json.loads(child_text(done.stdout))
    except ValueError:
        return 'call reader output is not JSON'
    return found if isinstance(found, dict) else 'call reader output is not JSON'


def reflection_lines(stamps):
    """Where the reflection was stamped surfaced, its two parts: the parent composing,
    from started to surfaced, and the user reading and confirming, from surfaced to finished, each with its seconds,
    the one subtraction this block makes. Nothing where any of the three stamps is missing."""
    from datetime import datetime
    keys = [f'reflection-at-close-{e}' for e in ('started', 'surfaced', 'finished')]
    if not all(k in stamps for k in keys):
        return []
    try:
        at = [datetime.fromisoformat(str(stamps[k]).replace('Z', '+00:00')) for k in keys]
    except ValueError:
        return []
    started, surfaced, finished = (str(stamps[k]) for k in keys)
    return [f'- reflection, composed by the parent: started {started} surfaced {surfaced} '
            f'({int((at[1] - at[0]).total_seconds())} s)',
            f'- reflection, read and confirmed by {paths.user()}: surfaced {surfaced} finished {finished} '
            f'({int((at[2] - at[1]).total_seconds())} s)']


def elapsed_lines(reader, agent_ids, rows):
    """The `**elapsed:**` block's lines. It computes nothing: each the reviewer dispatch's
    times and `elapsed_s` are copied from the call reader's row for its agent id, and memory_write.py's
    from its exit-0 run-time rows, summed. Where there is no value it names why, never a zero or a
    guess. `reader` is the reader's parsed output, or the text saying why there is none."""
    lines = []
    calls = reader.get('calls') if isinstance(reader, dict) else None
    for agent in agent_ids:
        if agent == MEMORY_SCRIPT:
            continue
        label = f'- {paths.reviewer_word()}-dispatch ({agent[:8]}):'
        if not isinstance(reader, dict):
            lines.append(f'{label} unrecorded ({reader})')
            continue
        row = next((r for r in calls or [] if isinstance(r, dict) and r.get('agent_id') == agent), None)
        if row is None:
            lines.append(f'{label} unrecorded (no ledger row for this agent)')
        elif 'elapsed_s' not in row:
            lines.append(f'{label} unrecorded (call reader has no elapsed_s)')
        elif isinstance(row['elapsed_s'], str):
            lines.append(f'{label} {row["elapsed_s"]}')
        else:
            lines.append(f'{label} started {row.get("dispatched_at")} finished {row.get("returned_at")} '
                         f'({row["elapsed_s"]} s)')
    runs = [r for r in rows if r.get('exit') == 0 and isinstance(r.get('elapsed_s'), (int, float))]
    if runs:
        total = round(sum(r['elapsed_s'] for r in runs), 6)
        lines.append(f'- {MEMORY_SCRIPT}: {total} s over {len(runs)} run(s)')
    return lines


def skills_fired(session_id):
    if not paths.named('SESSION_SKILLS'):
        return common.NO_TOOL
    try:
        done = subprocess.run([sys.executable, str(paths.SESSION_SKILLS), session_id],
                              cwd=str(paths.REPO_ROOT), capture_output=True,
                              env=child_env())
    except OSError as exc:
        return f'not-measurable (session-skills.py could not be started: {exc})'
    if done.returncode != 0:
        return f'not-measurable (session-skills.py exited {done.returncode})'
    return child_text(done.stdout).rstrip('\n')


def shown_path(claim):
    """A claimed path from its repository's root, the repository named where it is not this one."""
    if claim.repo == paths.REPO_ROOT.resolve():
        return f'`{claim.rel()}`'
    return f'`{claim.rel()}` in {claim.repo.name}'


def workspace_form(claim):
    """The lifecycle path from the workspace root, `<repository>/<path>` for this repository."""
    if claim.repo == paths.REPO_ROOT.resolve():
        return f'{paths.repository_name()}/{claim.rel()}'
    try:
        return claim.path.relative_to(paths.workspace_root()).as_posix()
    except ValueError:
        return claim.path.as_posix()


def text_of(value):
    if isinstance(value, list):
        return '; '.join(str(v) for v in value)
    return '' if value is None else str(value).strip()


def title_of(data, summary, task):
    """The entry's title: the input's task-line; where it has none, the frontmatter `title` of the
    newest commission, the one the task summary names; where that has no title, the
    queue summary's first sentence."""
    line = str(data.get('task-line') or '').strip()
    if line:
        return line
    source = str(summary.get('source') or '')
    if source.startswith('commission '):
        path = common.repo_path(source[len('commission '):].strip())
        meta = common.frontmatter(path) if path.is_file() else {}
        title = ' '.join(str(meta.get('title') or '').split())
        if title:
            return title
    entries = {e['fields'].get('task-id'): e for e in
               queue_common.queue_entries(queue_common.queue_text())}
    text = ' '.join(str(queue_common.unquote((entries.get(task) or {'fields': {}})['fields'].get('summary'))
                        or '').split())
    first = re.match(r'(.+?[.!?])(\s|$)', text)
    return first.group(1) if first else text


NO_TASK = 'none (no queued task)'


def goal_line(held):
    """The goal line: the primary held task's queue summary, or `none (no queued task)`."""
    return f'`goal_restatement` (the queue\'s summary of the task): "{queue_common.queue_goal(held)}"'


def branch_line():
    """`<branch> on <repository>`, from git, for a close holding no task."""
    code, out, err = common.git(paths.REPO_ROOT, 'rev-parse', '--abbrev-ref', 'HEAD')
    if code != 0 or not out.strip():
        raise CannotRun(f'git rev-parse --abbrev-ref HEAD exited {code}: {" ".join(err.split())}')
    return f'{out.strip()} on {paths.repository_name()}'


def no_task_blocks(session_id, facts, data, stamps):
    """The survey and handoff-cost blocks a close holding no task writes at
    its entry's end, the cost keys composed by cost_block.composed, the rows as they stand."""
    keys = cost_block.composed(session_id, facts, data, stamps, 2)
    lines = []
    survey = session_log_cost.survey_lines(data.get('survey-answers'))
    if survey:
        lines += [''] + survey
    lines += [''] + session_log_cost.cost_lines(keys, common.session_rows(session_id))
    return lines


def reflection_block(session_id, data):
    """The confirmed reflection, whole, where the settings name no memory files to keep its entries in: without this
    it would be kept nowhere. Where another skill kept it, the file it is in."""
    if common.keeps_memory():
        return []
    import memory_common
    text = str(data.get('reflection') or '').strip()
    kept = memory_common.entries_file(session_id)
    if not text:
        text = f'kept in `{kept.as_posix()}`' if kept.is_file() else 'none'
    return ['', f'**Reflection, as {paths.user()} confirmed it:**', '', *text.split('\n')]


def compose(session_id, facts, data, stamps, clock, claims, dispatches, models, gotchas, skills,
            log_path, elapsed=()):
    invoking = str(data.get('invoking-figure') or '').strip()
    held = list(data.get('held-task-ids') or [])
    primary = (facts.get('held') or [{}])[0]
    import handoff_items
    items = handoff_items.resolve(data)
    # Every item, each with its task where the close hands on more than one.
    who = '; '.join(f'{i.who} for {i.task}' if i.multi else i.who for i in items)
    session_models = facts.get('models')
    session_models = '; '.join(session_models) if isinstance(session_models, list) else session_models
    kept = common.recorded_tasks(data)
    lifecycle = records_common.record_of(claims, held[0], 'lifecycle') if kept else None
    summary = primary.get('summary') or {}
    title = (str(data.get('task-line') or '').strip() if not held
             else title_of(data, summary, held[0]))
    lines = [f'<!-- agent: {invoking} | session: {session_id} -->',
             f'## {facts["session-date"]} — {title}',
             '',
             f'**Task:** {", ".join(held) if held else NO_TASK} | **Session:** {session_id} '
             f'({capital(invoking)})',
             f'**Environment:** {common.environment()} '
             f'| **Harness:** {facts.get("harness", facts.get("surface"))} | '  # retired-name: surface
             f'**Session models:** {session_models}. Close models: '
             + close_models(models) + '.',
             f'**Handoff:** {who} | **Close status:** {data.get("close-status")}. '
             f'`follow-on-task-id` is {data.get("follow-on-task-id") or "null"}; '
             f'`source-task-disposition` is {data.get("source-task-disposition") or "null"}.',
             f'**Branch:** {primary.get("branch") if held else branch_line()}']
    if lifecycle is not None:
        lines.append(f'**Token readings:** `{workspace_form(lifecycle)}` handoff-cost, session '
                     f'{session_id}')
    else:
        lines.append("**Token readings:** this entry's handoff-cost block")
    summary_line = (f'**Task summary ({summary.get("source")}):** {summary.get("text")}' if held
                    else f'**Task summary:** {NO_TASK}')
    lines += ['', summary_line, '',
              goal_line(held),
              '', '`flagged_uncertainties` (authored by the parent):']
    flagged = common.uncertainty_lines(common.numbered_uncertainties(facts, data))
    lines += flagged if flagged else ['None']
    dispositions = common.disposition_lines(data)
    lines += ['', '`uncertainty_dispositions` (authored by the parent):']
    lines += dispositions if dispositions else ['none']
    lines += ['', '**Files modified:**']
    for claim in claims:
        lines.append(f'- {shown_path(claim)} ({"; ".join(claim.claimants)})')
    lines.append(f'- `{log_path}` ({SCRIPT})')
    lines += reflection_block(session_id, data)
    lines += ['', f'**{records_common.manifest_head()} (verbatim, from the close input):**', ''] if dispatches else ['']
    for _dispatch, _agent, text in dispatches:
        lines += ['```', text.strip('\n'), '```', '']
    decisions = [d for d in data.get('decisions') or [] if isinstance(d, dict)]
    if decisions:
        lines += ['**Decisions this close made:**']
        lines += [f'- {d.get("decision")} — why: {d.get("why")}' for d in decisions]
    else:
        lines += ['**Decisions this close made:** none recorded.']
    lines += ['', '**Gotchas and constraints found:**']
    lines += [f'- {g}' for g in gotchas] if gotchas else ['- none recorded']
    times, left = wall_times(stamps)
    # Kept apart from wall-times, whose lines close-efficiency-check.py parses.
    elapsed = reflection_lines(stamps) + list(elapsed)
    lines += ['', '**wall-times:**'] + times + ['', '**elapsed:**'] + (elapsed or ['- none recorded'])
    lines += ['', '**skills-fired:**', skills]
    if not kept:
        lines += no_task_blocks(session_id, facts, data, stamps)
    lines += ['', '', '']
    return '\n'.join(lines), left


def entries(text):
    """(head, [entry texts]) of the session log, each entry from its `<!-- agent:` line."""
    lines = text.split('\n')
    starts = [i for i, line in enumerate(lines) if line.startswith(ENTRY_START)]
    if not starts:
        return text, []
    head = '\n'.join(lines[:starts[0]]) + '\n'
    out = []
    bounds = starts + [len(lines)]
    for n, start in enumerate(starts):
        chunk = '\n'.join(lines[start:bounds[n + 1]])
        out.append(chunk + ('\n' if n + 1 < len(starts) else ''))
    return head, out


def run(args):
    clock = common.clock_now(args)
    session_id, _folder, facts, data, stamps = common.read_close()
    dispatches = records_common.manifests(data, session_id)
    claims = records_common.present_set(data, session_id)
    started = str(facts.get('close-started-at') or stamps.get('close-started') or '')
    models = dispatch_models(session_id, started, clock, dispatches)
    gotchas = minted_headings(str(data.get('invoking-figure') or '').strip(),
                              str(stamps.get('close-base') or 'HEAD'))
    where = paths.SESSION_LOG
    ids = [agent for _dispatch, agents, _text in dispatches for agent in agents]
    reader = call_reader(session_id) if any(a != MEMORY_SCRIPT for a in ids) else {'calls': []}
    elapsed = elapsed_lines(reader, ids, records_common.calls_rows(session_id, MEMORY_SCRIPT, started))
    text, left = compose(session_id, facts, data, stamps, clock, claims, dispatches, models, gotchas,
                         skills_fired(session_id), where.relative_to(paths.REPO_ROOT).as_posix(), elapsed)
    for phase in left:
        print(f'wall-times: left out, not finished: {phase}')
    first = where.read_bytes() if where.is_file() else None
    head, before = entries(FIRST_LINES if first is None else first.decode('utf-8'))
    new_header = text.split('\n', 2)[:2]
    for entry in before:
        if entry.split('\n', 2)[:2] == new_header:
            print(f'session log: an entry with this header and title is already there (re-entry); '
                  'skipped')
            return 0
    new_text = head + text + ''.join(before)

    def check(_old, written):
        after_head, after = entries(written)
        if after_head != head or after != [text] + before:
            raise Refused(f'{where} does not parse to one more entry, first, every other entry '
                          'byte for byte')

    common.save_checked(where, first, new_text, check)
    WROTE.append(where)
    if first is None:
        print(f"session log: created {paths.text('SESSION_LOG')}")
    print(f'session log: entry written: {new_header[1]}')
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
