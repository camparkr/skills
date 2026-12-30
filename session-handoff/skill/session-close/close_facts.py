#!/usr/bin/env python3
"""Derive every fact a close can read into `close-facts.yaml`.

    python3 close_facts.py [--clock <ISO 8601>]

    exit 0    close-facts.yaml written, its path printed
    exit 1    refused, nothing written: the input names held tasks the queue does not show held (or
              the reverse); an unknown postscript verb in an entry this close touches, later than
              that entry's latest custody postscript; m7-discovered without m7-artefact; a
              succession the input states inconsistently; a field outside the input's schema; a
              push-authorised other than absent, false or the user's words with their date; a
              completed-on-ruling item with no ruling, also held, with no entry, or held or done
              by another; a peer task no other session holds; --clock without
              CLOSE_TOOLS_TEST=1; or an argument refused
    exit 2    cannot run: no git repository, no close-input.yaml or close-stamps.yaml, or
              close-cost.py failed or printed a shape this script does not read; or any
              unexpected error, as one line with no traceback
    exit 3    a declared absence: no session id, or no close-started or close-base stamp

Every fact comes from the system that holds it: the session id from the harness; `close-started-at` and the
close base from `close-stamps.yaml`; tokens, window, models and harness from one call to
`close-cost.py <id> --before-dispatch <close-started-at>` in LEGACY_TOOLS, copied as printed and never
`--whole-session`, whose window would take in the close's own dispatches; the held tasks, their fields and
their summaries from the queue, the commissions it names and the envelopes. Judgement comes only from
`close-input.yaml`.

Postscripts are read by the verb table in queue_common.py, which the queue rules point to. A line under
`postscripts:` is a postscript only when it carries ` @ ` and a date;
any other line is a note, ignored and counted. The longest matching verb wins. The holder is read
only from `picked up by <role> (<session id>)`. A session id is the last parenthesised group
before ` @ `, and a role the word before the first, so `picked up by checker (laptop) (<id>)`
reads holder `<id>`.

The input may name tasks completed on the user's word (`completed-on-ruling`)
and tasks this session closes beside as a peer (`peer-task-ids`); each joins the close's
scope, and the ruled items are written with their source. A heading's tail after its handoff, such
as ` [on hold — after the import]`, is written as `heading-tail`.

Each run records its run time through `run_record.py`. Nothing happens at import.
"""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'close_facts.py'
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
    import importlib.util
    import json
    import os
    import re
    import subprocess
    import time
    from datetime import datetime, timezone

    import yaml

    import close_common as common
    import paths
    import run_record
    import session_log_cost
    from close_stamp import (Absent, CannotRun, Faults, Refused, child_env, child_text, clock_text, pinned_clock,
                             load_harness_contract, read_session_id, read_stamps)
    import handoff_items
    import records_common
    import queue_common
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

FACTS_NAME = 'close-facts.yaml'
INPUT_NAME = 'close-input.yaml'

# The parent's input: judgement only. Any other key is refused, which keeps out facts a script reads.
INPUT_FIELDS = (
    'invoking-figure', 'handoff-to', 'close-status', 'held-task-ids', 'follow-on-task-id',
    'source-task-disposition', 'm7-discovered', 'm7-artefact', 'sensitive-material',
    # `goal-restatement` is no longer used. An input still giving it is admitted and ignored, as `injection-context`
    # is; the session log and the two briefs take the primary held task's queue summary (queue_goal), and a kickoff
    # takes `kickoff-goal`.
    'goal-restatement', 'flagged-uncertainties', 'uncertainty-dispositions', 'reflection',
    'survey-answers', 'directions', 'read-order', 'task-line', 'postbox-body',
    'push-authorised',
    # Tasks completed on the user's word, a note for the queue, and tasks another session holds.
    'completed-on-ruling', 'queue-notes', 'peer-task-ids',
    # The postbox and kickoff scripts' composed parts, close-out, and the two fields the parent adds
    # after the dispatches return, which the scripts reading them check.
    'kickoff-parts', 'postbox-heading', 'close-out', 'commit-message', 'reviewer-manifest',
    # The follow-on's goal and task line, optional; the
    # kickoff and a new successor's summary take them, the closing task's fields feed the log.
    'kickoff-goal', 'kickoff-task-line',
    # Optional, a phase block's name to its artefact; the records scripts copy
    # each into the envelope's phase block.
    'phase-artifacts',
    # Optional, the values the records tool needs and only the
    # parent can give; task_records_create.py passes them to the tool.
    'task-records',
    # The judgement fields the records scripts read. `injection-context` is admitted and read by no
    # script: no harness records it, so the records say `unrecorded (no harness records it)`.
    'stage', 'envelope-phase', 'stage-output', 'artifact', 'phase-complete', 'rework',
    'escalations', 'injection-context', 'figure-specific', 'totals', 'decisions',
    # The kind of work the session did, one of the files under WORK_KINDS_DIR; the parent's judgement, required at
    # every close where the settings name that folder.
    'work-kind',
    # The reflection's items the user confirmed in chat, in the entry's own fields, where no agent-ethics entries file
    # kept them; memory_write.py writes them.
    'reflection-entries')
# `kickoff-home` is a key of each `handoff-to` item, not of the input.
NESTED_FIELDS = ('kickoff-home',)
# `kickoff-parts`: the strings and the lists. Every key but `ground-truth` is required and non-empty where a
# handoff-to item has kickoff: true.
KICKOFF_TEXT = ('description', 'track', 'task-title')
KICKOFF_LISTS = ('tags', 'ground-truth', 'stopping-conditions', 'output-shape', 'tools-required',
                 'tools-excluded')
KICKOFF_OPTIONAL = ('ground-truth',)
CLOSE_OUT_KEYS = ('task-id', 'date', 'outcome', 'postbox')


# `<task-id> — handoff to <role>[ (<bracket>)]<tail>`, the role one word, the tail
# whatever follows, such as ` [on hold — after the import]`. The bracket word is read as written: an old heading may
# hold a word no machine declares.
HANDOFF = re.compile(r'handoff to (?P<figure>\S+)(?: \((?P<bracket>[^)]*)\))?(?P<tail>.*)$')
NO_MODEL = 'unrecorded (close-cost.py read no model in the window)'


# ------------------------------------------------------------------ the queue and its postscripts


def heading_parts(heading):
    """(handoff-to, bracket, tail) from `<task> — handoff to <role>[ (<bracket>)]<tail>`: the
    role one word, the bracket word as written or None where the heading names none, the tail ''
    where there is none."""
    match = HANDOFF.search(heading)
    if not match:
        return None, None, ''
    return match.group('figure'), match.group('bracket'), match.group('tail')


def heading_environment(bracket):
    """The fact `environment` from a heading's bracket word: the word where it is a
    declared machine (close_common.declared_environment); else an absence carrying the word as
    written, never used as a machine."""
    if not bracket:
        return 'absent: the heading names no environment'
    try:
        return common.declared_environment(bracket)
    except Refused:
        return f'absent: the heading names {bracket!r}, no declared machine'


# ------------------------------------------------------------------ per-task facts


def _moment(moment):
    """A frontmatter time as a UTC moment, or None."""
    if isinstance(moment, datetime):
        return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
    if moment is None:
        return None
    try:
        parsed = datetime.fromisoformat(str(moment).replace('Z', '+00:00'))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def generated_at(meta):
    """The commission's `generated.at` as a UTC moment, or None where it has none."""
    generated = meta.get('generated')
    return _moment(generated.get('at') if isinstance(generated, dict) else None)


def task_summary(fields):
    """The newer of the newest commission's description and the latest kickoff's, else the queue
    summary labelled. Both are read because a task whose queue entry names no commission would otherwise carry its
    opening summary into every close, though each close writes a kickoff. A kickoff's moment is its `timestamp`."""
    found = []
    named = queue_common.unquote(fields.get('commission'))
    for order, text in enumerate(t for t in re.split(r'[,;]\s*', named or '') if t.strip()):
        path = common.repo_path(text)
        if path.is_file():
            meta = common.frontmatter(path)
            if meta.get('description'):
                found.append((generated_at(meta), order, f'commission {text.strip()}',
                              str(meta['description']).strip()))
    kickoff = queue_common.unquote(fields.get('kickoff'))
    if kickoff and kickoff.strip() not in ('null', 'none'):
        path = common.repo_path(kickoff)
        if path.is_file():
            meta = common.frontmatter(path)
            if meta.get('description'):
                moment = _moment(meta.get('timestamp')) or generated_at(meta)
                found.append((moment, len(found), f'kickoff {kickoff.strip()}',
                              ' '.join(str(meta['description']).split())))
    if found:
        # Newest by its moment; one without a moment ranks below every one with it; a tie goes to the
        # later in this order, the kickoff after the commissions.
        found.sort(key=lambda item: (item[0] is not None,
                                     item[0] or datetime.min.replace(tzinfo=timezone.utc),
                                     item[1]))
        _when, _order, source, description = found[-1]
        return {'text': description, 'source': source}
    opened = queue_common.unquote(fields.get('opened'))
    return {'text': queue_common.unquote(fields.get('summary')),
            'source': f'queue summary, opened {opened}'}


def next_uncertainty(task_id, branch=None, kickoff_home=None):
    """The next uncertainty id for `task_id`: the highest
    `<task>-U<n>` in the task's envelope at its records home, its kickoffs
    (every role's `kickoff/` folder and the records home's `kickoffs/`) and the session log, plus one, so an id a
    kickoff minted is never minted again. Where no id is found and the task has no envelope, a named
    absence, which numbers from 1."""
    import records_common
    home = records_common.home_for(task_id, branch, kickoff_home)
    envelope = home.envelope(task_id)
    pattern = re.compile(rf'{re.escape(task_id)}-U(\d+)\b')
    sources = [envelope, paths.SESSION_LOG]
    figures = sorted(paths.ROLES_DIR.glob(f'*/*/{paths.KICKOFF_FOLDER}')) if paths.named('ROLES_DIR') else []
    for folder in figures + [home.kickoffs()]:
        if folder.is_dir():
            sources += sorted(folder.rglob('*.md'))
    found = []
    for source in sources:
        if source.is_file():
            found += [int(n) for n in pattern.findall(source.read_text(encoding='utf-8'))]
    if not found and not envelope.is_file():
        shown = (envelope.relative_to(paths.REPO_ROOT).as_posix()
                 if paths.is_inside(envelope, paths.REPO_ROOT) else envelope.as_posix())
        return f'absent: no envelope at {shown}'
    return f'{task_id}-U{max(found) + 1 if found else 1}'


def task_facts(entry, kickoff_home=None):
    fields = entry['fields']
    handoff, bracket, tail = heading_parts(entry['heading'])
    return {
        'task-id': fields['task-id'],
        'handoff-to': handoff,
        'environment': heading_environment(bracket),
        'heading-tail': tail,
        'branch': queue_common.unquote(fields.get('branch')),
        'kickoff': queue_common.unquote(fields.get('kickoff')),
        'commission': queue_common.unquote(fields.get('commission')),
        'next-uncertainty-id': next_uncertainty(fields['task-id'], queue_common.unquote(fields.get('branch')),
                                                                                       kickoff_home),
        'summary': task_summary(fields),
    }


# ------------------------------------------------------------------ close-cost.py

BLOCKS = ('handoff-cost:', 'parent-tokens-before-close:', 'subagent-spend:')


def no_cost():
    """What run_close_cost returns, each role unrecorded, where the settings name no folder of tools holding
    close-cost.py."""
    none = common.NO_TOOL
    return {'command': none, 'models-command': none, 'printed': none, 'blocks': {block: none for block in BLOCKS},
            'listing': None, 'window': none, 'session-totals': none, 'harness': none, 'models-line': none}


def run_close_cost(session_id, started_at):
    """One call, bounded at close-started-at; the output as printed, and its blocks."""
    if not common.runs('costs'):
        return no_cost()
    tool = paths.LEGACY_TOOLS / 'close-cost.py'
    command = [sys.executable, str(tool), session_id, '--before-dispatch', started_at,
               '--harnesses', str(paths.HARNESSES_DIR)]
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
    blocks = split_blocks(printed)
    missing = [b for b in BLOCKS if b not in blocks]
    window = re.search(r'^\s+window:\n\s+since: (\S+)\n\s+until: (\S+)', printed, re.M)
    totals = re.search(r'^\s+session-totals:\n', printed, re.M)
    harness = printed_harness(printed)
    models = re.search(r'^\s+models: (.+)$', printed, re.M)
    if missing or not (window and totals and harness and models):
        raise CannotRun('close-cost.py printed a shape this script does not read: missing '
                        + ', '.join(missing + [n for n, m in (('window', window),
                                                              ('session-totals', totals),
                                                              ('harness', harness),
                                                              ('models', models)) if not m]))
    # The same bounded call again, with --json, for the model lists: the printed
    # models line joins one transcript's models with '/', which no split can undo.
    try:
        listed = subprocess.run(command + ['--json'], cwd=str(paths.REPO_ROOT),
                                capture_output=True, env=environment)
    except OSError as exc:
        raise CannotRun(f'close-cost.py could not be started: {exc}')
    if listed.returncode != 0:
        said = listed.stderr.decode('utf-8', 'replace').strip()
        raise CannotRun(f'close-cost.py --json exited {listed.returncode}: {said}')
    try:
        listing = json.loads(child_text(listed.stdout))
    except ValueError as exc:
        raise CannotRun(f'close-cost.py --json printed no JSON: {exc}')
    shown = ' '.join(['close-cost.py', session_id] + command[3:5])
    return {'command': shown, 'models-command': shown + ' --json',
            'printed': printed, 'blocks': blocks, 'listing': listing,
            'window': {'since': window.group(1), 'until': window.group(2)},
            'session-totals': section(blocks['handoff-cost:'], 'session-totals:'),
            'harness': harness, 'models-line': models.group(1).strip()}


# The harness line of a printed cost block. close-cost.py prints `harness:`; an older block says `surface:`, and is
# read as written.
HARNESS_LINE = re.compile(r'^\s+(?:harness|surface): (\S+)', re.M)  # retired-name: surface


def printed_harness(printed):
    """The harness a printed `handoff-cost` block names, or None."""
    found = HARNESS_LINE.search(printed)
    return found.group(1) if found else None


def split_blocks(printed):
    """Each top-level block of close-cost.py's print, by its heading, as printed."""
    blocks, current = {}, None
    for line in printed.splitlines(keepends=True):
        stripped = line.strip()
        # A block may be one line, its heading and a named absence: `subagent-spend: none found
        # — …` where no dispatch transcript exists. It is kept as printed.
        heading = next((b for b in BLOCKS if stripped == b or stripped.startswith(b + ' ')), None)
        if line.startswith('    ') and not line.startswith('     ') and heading:
            current = heading
            blocks[current] = line
        elif current is not None:
            blocks[current] += line
    return blocks


def section(block, heading):
    """The lines of one nested section of a block, as printed."""
    out, depth = [], None
    for line in block.splitlines(keepends=True):
        if depth is None:
            if line.strip() == heading:
                depth = len(line) - len(line.lstrip())
                out.append(line)
            continue
        if line.strip() and len(line) - len(line.lstrip()) <= depth:
            break
        out.append(line)
    return ''.join(out)


# Names close-cost.py lists beside models that name no model: the harness's marker on turns it
# wrote itself.
NOT_MODELS = ('<synthetic>',)


def calls_since(session_id, started_at, folder=None, log=None):
    """(value, source) for `calls-since`: the newest
    `handoff-cost.close-started-at` among the closing entries of every task folder's `lifecycle.yaml`
    in `folder` (default TASK_DIR) whose `session` is this session's, strictly before this close's
    own start; ('none', None) where there is none. Every lifecycle is read, since the earlier close
    may have been on another task; one that does not parse holds nothing this reader can use, and a
    file in `folder` that is not a task folder's lifecycle is not read.

    The session log `log` (default paths.SESSION_LOG) is read too,
    the handoff-cost block of each of this session's entries that a close holding no task wrote,
    and the newest before this close's start is taken from both stores, so a later close of the
    same session does not count a no-task close's calls again. The source names the file."""
    folder = paths.TASK_DIR if folder is None else folder
    log = paths.SESSION_LOG if log is None else log
    start = common.moment_of(started_at)
    best = None
    if log.is_file():
        try:
            blocks = session_log_cost.cost_blocks(log.read_text(encoding='utf-8'), session_id)
        except (UnicodeDecodeError, OSError):
            blocks = []
        for cost in blocks:
            text = cost.get('close-started-at')
            when = common.moment_of(text) if text is not None else None
            if when is None or start is None or when >= start:
                continue
            if best is None or when > best[0]:
                best = (when, str(text).strip(), log)
    for path in sorted(folder.glob(f'*/{paths.RECORD_NAMES["lifecycle"]}')):
        try:
            document = yaml.safe_load(path.read_text(encoding='utf-8'))
        except (yaml.YAMLError, UnicodeDecodeError, OSError):
            continue
        entries = document.get('lifecycle') if isinstance(document, dict) else None
        for entry in entries if isinstance(entries, list) else []:
            if not isinstance(entry, dict) or entry.get('session') != session_id:
                continue
            cost = entry.get('handoff-cost')
            text = cost.get('close-started-at') if isinstance(cost, dict) else None
            when = common.moment_of(text) if text is not None else None
            if when is None or start is None or when >= start:
                continue
            if best is None or when > best[0]:
                best = (when, str(text).strip(), path)
    if best is None:
        return 'none', None
    return best[1], best[2]


def models_of(listing):
    """The parent's models and every subagent's, first seen first, from close-cost.py's --json
    lists, `parent.models[*].model` and `subagent-spend.agents[*].models[*].model`; nothing is
    split. The harness marker `<synthetic>` is not a model and is left out.
    With none, the named absence."""
    if listing is None:
        return common.NO_TOOL
    found = []
    parent = listing.get('parent') if isinstance(listing.get('parent'), dict) else {}
    spend = listing.get('subagent-spend')
    agents = spend.get('agents') if isinstance(spend, dict) else []
    for entries in [parent.get('models') or []] + [(a or {}).get('models') or [] for a in agents or []]:
        for entry in entries:
            name = entry.get('model') if isinstance(entry, dict) else None
            if name and name not in NOT_MODELS and name not in found:
                found.append(name)
    return found if found else NO_MODEL


# ------------------------------------------------------------------ the effort

NO_EFFORT = 'unrecorded (no record in the close window carries {source})'
ABSENT_SOURCE = 'absent:'


def load_adapters(contract):
    """`harness_adapters.py`, loaded by its path beside the harness contract, which
    it imports by name."""
    where = paths.LEGACY_TOOLS / 'harness_adapters.py'
    sys.modules.setdefault('harness_contract', contract)
    spec = importlib.util.spec_from_file_location('harness_adapters', str(where))
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        raise CannotRun(f'harness_adapters.py at {where} would not load: {exc}')
    return module


def dispatch_rows(decl, session_id):
    """Every dispatch transcript of this session, found as close-cost.py finds the dispatches whose models
    `models` lists: its `subagent_rows`, over the declaration's subagent-evidence pattern. Returns
    (paths, reason): the paths, or None with close-cost.py's named reason where the store cannot be
    enumerated for one session. close-cost.py is loaded by its path and not changed."""
    where = paths.LEGACY_TOOLS / 'close-cost.py'
    spec = importlib.util.spec_from_file_location('close_cost_dispatches', str(where))
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        raise CannotRun(f'close-cost.py at {where} would not load: {exc}')
    rows, reason = module.subagent_rows(decl, session_id, paths.REPO_ROOT)
    if rows is None:
        return None, reason
    return sorted(path for _aid, path in rows), None


def linked_dispatches(contract, adapters, decl, session_id):
    """The transcripts in the declaration's whole store that name this session as their parent, for a harness whose
    store is not keyed by the parent: searched at `transcript-search`, each read as far as the first record that
    carries its `transcript-identity`, and kept where that record's `subagent-parent-link` is this session. None
    where the declaration names no such search; an empty list where no transcript links here. A subagent's own
    subagent names that subagent, so it is not found."""
    evidence = decl.get('evidence') or {}
    search, identity, link = (str(evidence.get(key, '') or '').strip()
                              for key in ('transcript-search', 'transcript-identity', 'subagent-parent-link'))
    if not (search and identity and link):
        return None
    found = []
    for path in contract.evidence_paths(search, paths.REPO_ROOT):
        for record in adapters.iter_records(path):
            if contract.resolve_one(record, identity) is None:
                continue
            if contract.resolve_one(record, link) == session_id:
                found.append(path)
            break
    return found


def efforts_of(session_id, harness, window):
    """The record field `effort`: each level the parent's transcript and
    every dispatch's transcript record at the harness declaration's `effort-source`, inside the close
    window close-cost.py printed, joined by `/` in order of first use as the models are, the
    parent's first. A declaration whose source reads `absent: <reason>`
    gives `unrecorded (<reason>)`; a source no record in the window carries gives
    `unrecorded (no record in the close window carries <source>)`. Where the declaration's dispatch
    evidence cannot be enumerated for one session, the dispatches are those linked_dispatches finds by the
    parent link the declaration names. Where it names none, the parent's levels
    stand and `; dispatches unrecorded (<reason>)` follows them, with close-cost.py's reason. A declaration that
    records no subagent evidence has no dispatches to miss and adds nothing."""
    if harness == common.NO_TOOL:
        return common.NO_TOOL
    contract = load_harness_contract()
    try:
        decl = contract.load(harness, str(paths.HARNESSES_DIR))
    except contract.DeclarationError as exc:
        raise CannotRun(f'the {harness} declaration would not load: {exc}')
    source = decl.get('effort-source')
    if not isinstance(source, str) or not source.strip():
        raise CannotRun(f'the {harness} declaration names no effort-source')
    source = source.strip()
    if source.startswith(ABSENT_SOURCE):
        return f'unrecorded ({source[len(ABSENT_SOURCE):].strip()})'
    adapters = load_adapters(contract)
    since, until = common.moment_of(window.get('since')), common.moment_of(window.get('until'))
    dispatches, dispatch_reason = dispatch_rows(decl, session_id)
    if dispatches is None:
        dispatches = linked_dispatches(contract, adapters, decl, session_id)
        if dispatches is not None:
            dispatch_reason = None
    declared = str((decl.get('evidence') or {}).get('subagent-evidence', '') or '').strip()
    if not declared or declared.lower() == 'none':
        dispatch_reason = None
    found = []
    for path in adapters.transcript_paths(decl, session_id, paths.REPO_ROOT) + (dispatches or []):
        for record in adapters.iter_records(path):
            if not isinstance(record, dict) or not adapters.in_window(record, since, until):
                continue
            for _bound, value in contract.resolve(record, source):
                if isinstance(value, str) and value.strip() and value.strip() not in found:
                    found.append(value.strip())
    value = '/'.join(found) if found else NO_EFFORT.format(source=source)
    return f'{value}; dispatches unrecorded ({dispatch_reason})' if dispatch_reason else value


# ------------------------------------------------------------------ the input and the stamps

def parse_input(folder):
    """close-input.yaml as a mapping: absent cannot run; not YAML, or not a mapping, is refused."""
    where = folder / INPUT_NAME
    if not where.is_file():
        raise CannotRun(f'{where} does not exist; the parent writes it before close_facts.py runs')
    try:
        data = yaml.safe_load(where.read_text(encoding='utf-8')) or {}
    except yaml.YAMLError as exc:
        raise Refused(f'{where} does not parse as YAML: {exc}')
    if not isinstance(data, dict):
        raise Refused(f'{where} is not a mapping')
    return data


def check_schema(data, where):
    for old, new in common.renamed_keys().items():
        if old in data:
            raise Refused(f'{where} carries {old}, which is renamed {new}; write {new}')
    outside = sorted(set(data) - set(INPUT_FIELDS))
    # A key of a handoff-to item at the top level says where it belongs. Other unknown fields keep the words below.
    import handoff_items
    misplaced = [key for key in outside if key in handoff_items.ITEM_KEYS]
    if misplaced:
        raise Refused('; '.join(f'{key} belongs in a handoff-to item, not at the top level' for key in misplaced))
    if outside:
        raise Refused(f'{where} carries fields outside the input schema: {", ".join(outside)}')


# The files under WORK_KINDS_DIR that name no kind of work.
KINDS_NOT_VALUES = ('index', 'about')


def check_work_kind(data, where):
    """`work-kind`, required at every close: the kind of work this session did, the name of a
    file under WORK_KINDS_DIR other than index and about, as the parent judges it. Not checked where the settings name
    no folder of the kinds of work."""
    if not common.runs('kind of work'):
        return
    value = data.get('work-kind')
    if not isinstance(value, str) or not value.strip():
        raise Refused('work-kind is absent; name the kind of work this session did, a file '
                      f'under {paths.WORK_KINDS_DIR} other than index and about')
    name = value.strip()
    if name in KINDS_NOT_VALUES or not (paths.WORK_KINDS_DIR / f'{name}.md').is_file():
        raise Refused(f'work-kind {name!r} names no kind of work: no file {name}.md under '
                      f'{paths.WORK_KINDS_DIR}, other than index and about')


def check_m7(data, where):
    if data.get('m7-discovered') is True and not data.get('m7-artefact'):
        raise Refused('m7-discovered is true and m7-artefact is absent; name the hollow artefact')


def check_held(data, where):
    held = data.get('held-task-ids')
    if held is None:
        raise Refused(f'{where} has no held-task-ids; write [] for a session holding none')
    if not isinstance(held, list) or not all(isinstance(t, str) for t in held):
        raise Refused('held-task-ids must be a list of task ids, primary first')


def check_ruled(data, where):
    held = data['held-task-ids']
    ruled = data.get('completed-on-ruling')
    if ruled is None:
        ruled = data['completed-on-ruling'] = []
    if not isinstance(ruled, list) or not all(
            isinstance(item, dict) and isinstance(item.get('task-id'), str) for item in ruled):
        raise Refused('completed-on-ruling must be a list of {task-id, ruling}, one item per task')
    faults = Faults()
    for item in ruled:
        task, ruling = item['task-id'], item.get('ruling')
        with faults.field():
            # A task this session does not hold is completed only on the user's word.
            if not isinstance(ruling, str) or not ruling.strip():
                raise Refused(f'completed-on-ruling: {task} carries no ruling; a task this session '
                              f"does not hold is completed only on {paths.user()}'s word, quoted")
            if task in held:
                raise Refused(f'completed-on-ruling: {task} is also in held-task-ids; a held task '
                              'closes by close-status, not on a ruling')
    faults.done()


def check_kickoff_homes(data, where):
    # `kickoff-home`, optional, one per handoff-to item, says where the kickoff goes: this repository, or
    # the project repository. queue_upsert.py reads it; this reader checks its shape.
    faults = Faults()
    for item in data.get('handoff-to') or []:
        home = item.get('kickoff-home') if isinstance(item, dict) else None
        with faults.field():
            if home is not None and (not isinstance(home, str) or len(home.split()) != 1):
                raise Refused(f'handoff-to: kickoff-home {home!r} is not one word; it names where '
                              f'the kickoff goes: {paths.repository_name()}, or the project repository')
    faults.done()


def check_handoff_items(data, where):
    """The handoff-to list read by handoff_items.py, each item to its task; in a
    close handing on more than one piece of work, each item's own parts checked as the single item's
    are (check_postbox_kickoff_fields on the item's view). A single item is checked by the scripts reading it."""
    import handoff_items
    if not handoff_items.is_multi(data):
        return
    faults = Faults()
    for item in handoff_items.check(data):
        own = Faults(item.label())
        with own.field():
            check_postbox_kickoff_fields(item.view(data), data['held-task-ids'])
        faults.found += own.found
    faults.done()


def check_peers(data, where):
    peers = data.get('peer-task-ids')
    if peers is None:
        peers = data['peer-task-ids'] = []
    if not isinstance(peers, list) or not all(isinstance(t, str) for t in peers):
        raise Refused('peer-task-ids must be a list of task ids')


# `push-authorised` holds the user's words, quoted, with the
# date they were said. Absent or `false` holds the push; anything else, a bare `true` included, is refused.
PUSH_KEYS = ('words', 'said-at')


def push_shape():
    return (f"push-authorised must be absent, false, or a mapping of two keys: words ({paths.user()}'s words, "
            'quoted) and said-at (the ISO 8601 date or date-time they were said)')


def said_at_value(value):
    """`said-at` as ISO 8601 text, or None where it is not an ISO 8601 date or date-time. YAML reads an
    unquoted date or date-time as an object; a quoted one stays text and is parsed here."""
    from datetime import date
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    try:
        if 'T' in text or ' ' in text:
            datetime.fromisoformat(text[:-1] + '+00:00' if text.endswith('Z') else text)
        else:
            date.fromisoformat(text)
    except ValueError:
        return None
    return text


def _push_mapping(value):
    """(words, said-at) where `push-authorised` is well formed, whatever the day; None otherwise."""
    if not isinstance(value, dict) or set(value) != set(PUSH_KEYS):
        return None
    words, said = value.get('words'), said_at_value(value.get('said-at'))
    if not text_value(words) or said is None:
        return None
    return ' '.join(words.split()), said


def said_day(said):
    """The day of `said-at` text. A date is its own day; a date-time with an offset, `Z` included,
    is the day it falls on; one with no offset is taken as written."""
    from datetime import date
    if 'T' not in said and ' ' not in said:
        return date.fromisoformat(said)
    moment = datetime.fromisoformat(said[:-1] + '+00:00' if said.endswith('Z') else said)
    if moment.tzinfo is None:
        return moment.date()
    return date.fromisoformat(common.record_date(moment))


def earlier_word(value, clock):
    """A push word holds only on the day it was said, since it covers what the user knew then. Where
    `push-authorised` is well formed and `said-at` falls on an earlier day than `clock`, the
    run's time, the line that says so and asks for the word again; None otherwise."""
    from datetime import date
    mapping = _push_mapping(value)
    if mapping is None:
        return None
    said, today = said_day(mapping[1]), date.fromisoformat(common.record_date(clock))
    if said >= today:
        return None
    return f"{paths.user()}'s word was given on {said.day} {said:%B} {said.year}. Ask again today."


def push_words(value, clock):
    """(words, said-at) where `push-authorised` holds the user's words, quoted, with their date, said on
    the day of `clock`, the run's time, or later; None otherwise, so push_branch.py holds the
    push. check_push_authorised names a malformed field; earlier_word, words of an earlier day."""
    mapping = _push_mapping(value)
    if mapping is None or earlier_word(value, clock) is not None:
        return None
    return mapping


def check_push_authorised(data, where):
    """Absent or false holds the push; a mapping of the user's
    words and the date they were said authorises it; anything else, `true` included, is refused, each
    fault of a mapping named."""
    if 'push-authorised' not in data or data['push-authorised'] is False:
        return
    value = data['push-authorised']
    if not isinstance(value, dict):
        raise Refused(f'push-authorised is {value!r}; {push_shape()}')
    faults = Faults()
    with faults.field():
        other = sorted(str(k) for k in value if k not in PUSH_KEYS)
        if other:
            raise Refused(f'push-authorised carries {", ".join(other)}; {push_shape()}')
    with faults.field():
        if not text_value(value.get('words')):
            raise Refused(f"push-authorised: words is absent or empty; quote {paths.user()}'s words that "
                          'authorise the push')
    with faults.field():
        if 'said-at' not in value:
            raise Refused('push-authorised: said-at is absent; give the ISO 8601 date or date-time '
                          f'{paths.user()} said the words')
        if said_at_value(value['said-at']) is None:
            raise Refused(f'push-authorised: said-at {value["said-at"]!r} is not an ISO 8601 date or '
                          'date-time')
    faults.done()


# The input's checks, in the order read_input applies them; each raises Refused naming its field.
# close_input_check.py runs the same functions and collects every refusal.
# A check after check_held reads held-task-ids as a list, so where check_held refuses the rest wait.
# A check covering several fields or items lists every fault in one Refused (`Faults`), so read_input
# refuses on the same faults.
def check_reflection(data, where):
    """A confirmed reflection cannot be left out. Refused where the close's
    close-stamps.yaml, beside the input `where`, holds reflection-at-close-finished, the input's
    `reflection` is absent or blank, and no entries file exists as memory_common.entries_file finds it
    (where the agent-ethics skill kept the reflection, the input does not carry it). With no stamps, it
    passes."""
    from pathlib import Path
    reflection = data.get('reflection')
    if isinstance(reflection, str) and reflection.strip():
        return
    folder = Path(where).parent
    _raw, stamps = read_stamps(folder / paths.STAMPS_NAME)
    finished = stamps.get('reflection-at-close-finished')
    if finished is None:
        return
    prefix = 'close-'
    if folder.name.startswith(prefix):
        import memory_common
        if memory_common.entries_file(folder.name[len(prefix):]).is_file():
            return
    raise Refused(f'reflection: the stamps show the reflection finished at {finished}, and the input has '
                  'none; add the confirmed text')


def check_reflection_entries(data, where):
    """The input's reflection-entries, checked as memory_write.py will write them, every fault named in one
    refusal, so the close is not stopped part-way at Prepare. Absent, or with no memory files named, it
    passes."""
    if data.get('reflection-entries') is None or not common.keeps_memory():
        return
    import memory_common
    memory_common.plan(memory_common.input_entries(data), [], data)


INPUT_CHECKS = (
    check_schema,
    check_work_kind,
    check_m7,
    check_held,
    check_ruled,
    check_kickoff_homes,
    check_peers,
    check_handoff_items,
    check_push_authorised,
    check_reflection,
    check_reflection_entries,
    lambda data, where: check_postbox_kickoff_fields(data, data['held-task-ids']),
    lambda data, where: check_phase_artifacts(data),
    lambda data, where: check_task_records(data),
    lambda data, where: check_records_fields(data, data['held-task-ids']),
)


def read_input(folder):
    data = common.merged(folder, parse_input(folder))
    where = folder / INPUT_NAME
    for check in INPUT_CHECKS:
        check(data, where)
    return data


def check_succession(data):
    """A succession, checked by succession.py rather than restated: (the module, the fields) where it
    holds; refused, naming each finding, where it does not. Only for a close holding a task."""
    held_input = data['held-task-ids']
    module = queue_common.load_succession()
    fields = {'task-id': held_input[0], 'follow-on-task-id': data.get('follow-on-task-id'),
              'source-task-disposition': data.get('source-task-disposition')}
    fields = {k: (None if v is None else str(v)) for k, v in fields.items()}
    findings = module.check(fields)
    if findings:
        raise Refused('; '.join(findings))
    return module, fields


def text_value(value):
    return isinstance(value, str) and bool(value.strip())


PHASE_PREFIX = 'phase_'


def phase_block_names():
    """The envelope template's phase blocks: each top-level `phase_` key holding a mapping."""
    try:
        template = yaml.safe_load(paths.ENVELOPE_TEMPLATE.read_text(encoding='utf-8'))
    except (OSError, yaml.YAMLError) as exc:
        raise CannotRun(f'the envelope template {paths.ENVELOPE_TEMPLATE} cannot be read: {exc}')
    if not isinstance(template, dict):
        raise CannotRun(f'the envelope template {paths.ENVELOPE_TEMPLATE} is not a mapping')
    return [k for k, v in template.items()
            if isinstance(k, str) and k.startswith(PHASE_PREFIX) and isinstance(v, dict)]


def check_phase_artifacts(data):
    """`phase-artifacts`, where given, maps phase-block names of the envelope template to
    non-empty one-line strings; an unknown name is refused by name. Absent means none."""
    given = data.get('phase-artifacts')
    if given is None or not common.runs('record fields'):
        return
    if not isinstance(given, dict):
        raise Refused('phase-artifacts must be a mapping of a phase block\'s name to its artefact, '
                      'such as phase_5_build: notes-app main 9365d94')
    names = phase_block_names()
    unknown = sorted(repr(k) if not isinstance(k, str) else k for k in given if k not in names)
    if unknown:
        raise Refused(f'phase-artifacts names {", ".join(unknown)}, not a phase block of the '
                      f'envelope template: {", ".join(names)}')
    for key, value in given.items():
        if not (isinstance(value, str) and value.strip() and '\n' not in value.strip()):
            raise Refused(f'phase-artifacts: {key} must be the artefact on one non-empty line, '
                          f'not {value!r}')


# `task-records`' keys, the records tool's options only the parent can give.
# `stage` and `envelope-phase` have input fields of their own.
TASK_RECORD_KEYS = ('classification', 'track', 'track-rationale', 'component')
TASK_RECORD_TEXT = ('track-rationale', 'component')


def check_task_records(data):
    """`task-records`, where given, maps
    some of TASK_RECORD_KEYS to values the records tool accepts, read from the tool itself:
    `classification` and `track` from its CLASSIFICATIONS and TRACKS; `track-rationale` and
    `component` non-empty text. Absent means none. `stage` and `envelope-phase` are
    input fields of their own (`check_records_fields`)."""
    given = data.get('task-records')
    if given is None or not common.runs('record fields'):
        return
    if not isinstance(given, dict):
        raise Refused('task-records must be a mapping of classification, track, track-rationale, '
                      'component, stage and envelope-phase, each optional')
    unknown = sorted(str(k) for k in given if k not in TASK_RECORD_KEYS)
    if unknown:
        raise Refused(f'task-records carries keys it does not take: {", ".join(unknown)}')
    tool = records_common.records_tool()
    for key, allowed in (('classification', tool.CLASSIFICATIONS), ('track', tool.TRACKS)):
        if key in given and given[key] not in allowed:
            raise Refused(f'task-records: {key} {given[key]!r} is not one of create-task-records.py\'s '
                          f'values: {", ".join(allowed)}')
    for key in TASK_RECORD_TEXT:
        if key in given and not text_value(given[key]):
            raise Refused(f'task-records: {key} must be non-empty text, not {given[key]!r}')


UNCERTAINTY_KEYS = ('claim', 'why-unverifiable', 'resolution-path')
DISPOSITIONS = ('verified', 'accepted-as-risk', 'escalated')
ESCALATION_REASONS = ('blocker', 'spec-incomplete', 'novel-decision')
REWORK_SCOPES = ('none', 'single-fix', 'replan', 're-critique')
REWORK_CAUSE = ('originating-stage', 'originating-actor', 'criterion-id', 'description')
OUTCOMES = ('completed', 'abandoned', 'deferred')
SHIPPING = ('shipped', 'not-applicable')
U_ID = re.compile(r'^(?P<task>.+)-U\d+$')


def one_line(value):
    return text_value(value) and '\n' not in value.strip()


def halted(tool, call, *args):
    try:
        return call(*args)
    except tool.Halt as exc:
        raise CannotRun(f'the records tool cannot read its templates: {exc}')


def check_no_task_fields(data):
    """A close holding no task needs its `task-line`, one line, the
    session-log heading; it carries no `totals` or `phase-complete`, which nothing writes, and no
    `u-id`, since an id names its task. Each refusal names the field."""
    faults = Faults()
    line = data.get('task-line')
    with faults.field():
        if not isinstance(line, str) or not line.strip() or '\n' in line.strip():
            raise Refused('task-line is required at a close holding no task: one line, the '
                          'session-log heading')
    for key in ('totals', 'phase-complete'):
        with faults.field():
            if data.get(key) is not None:
                raise Refused(f'{key} is given, but held-task-ids is empty: nothing writes it')
    # Each item's u-id is its own fault.
    for item in data.get('flagged-uncertainties') or []:
        with faults.field():
            if isinstance(item, dict) and 'u-id' in item:
                raise Refused(f'flagged-uncertainties: u-id {item["u-id"]!r} is given, but '
                              'held-task-ids is empty: an id names its task, and this close holds '
                              'none')
    faults.done()


def check_records_fields(data, held):
    """The records' judgement fields, the uncertainties' dispositions and the decisions, each refusal naming the
    field. Every field is checked and every fault listed: a field's later tests, which need its earlier ones to pass,
    stop at that field's first fault, and the next field is checked. The fields only a task's records take are checked
    where the settings name the tool that writes them."""
    records = common.runs('record fields')
    given = [k for k in ('stage', 'envelope-phase') if k in data]
    faults = Faults()
    with faults.field():
        if records and not held and given:
            raise Refused(f'{" and ".join(given)} given, but held-task-ids is empty: nothing writes '
                          'them')
    if not held:
        with faults.field():
            check_no_task_fields(data)
    if records:
        check_kept_fields(data, held, given, faults)
    check_uncertainties(data, held, faults)
    faults.done()


def check_kept_fields(data, held, given, faults):
    """The fields a held task's lifecycle, envelope and role log take, against the records tool's own readers."""
    tool = records_common.records_tool()
    root = str(paths.workspace_root())
    figure = str(data.get('invoking-figure') or '').strip().lower()
    named = tool.rows_naming(halted(tool, tool.read_register, root), figure)
    with faults.field():
        if held and named and given:
            stages = [r.get('lifecycle_stage') for r in named]
            raise Refused(f'{" and ".join(given)} given, but the register gives {figure} stage '
                          f'{", ".join(str(s) for s in stages)}; the stage is the register\'s')
        if held and not named and len(given) != 2:
            missing = [k for k in ('stage', 'envelope-phase') if k not in data]
            raise Refused(f'{" and ".join(missing)} absent: the register gives {figure} no row, so the '
                          'input names the stage and the envelope phase this session\'s records go '
                          'under')
    if 'stage' in data:
        with faults.field():
            stage = data['stage']
            if isinstance(stage, bool) or not (stage is None or isinstance(stage, int)):
                raise Refused(f'stage must be an integer or null, not {stage!r}')
            try:
                tool.parse_stage('null' if stage is None else str(stage), root)
            except tool.Halt as exc:
                raise Refused(f'stage: create-task-records.py refuses it: {exc}')
    if 'envelope-phase' in data:
        with faults.field():
            phases = halted(tool, tool.envelope_phases, root)
            if data['envelope-phase'] not in phases:
                raise Refused(f'envelope-phase {data["envelope-phase"]!r} is not one of the phase '
                              f'blocks create-task-records.py reads: {", ".join(phases)}')
    for key in ('stage-output', 'artifact'):
        with faults.field():
            if key in data and not one_line(data[key]):
                raise Refused(f'{key} must be non-empty text on one line')
            if held and key not in data:
                raise Refused(f'{key} is absent; the lifecycle template requires output and artifact '
                              'on the entry this close writes')
    complete = data.get('phase-complete')
    if complete is not None:
        with faults.field():
            if not isinstance(complete, list):
                raise Refused('phase-complete must be a list of {phase, notes}')
        names = phase_block_names() if isinstance(complete, list) else []
        seen = set()
        # The items are independent, so each bad item is its own fault.
        for number, item in enumerate(complete if isinstance(complete, list) else [], 1):
            with faults.field():
                if (not isinstance(item, dict) or set(item) != {'phase', 'notes'}
                        or not text_value(item.get('notes'))):
                    raise Refused('phase-complete: each item is {phase, notes}, notes non-empty text '
                                  f' (item {number})')
                if item['phase'] not in names:
                    raise Refused(f'phase-complete: {item["phase"]!r} is not a phase block of the '
                                  f'envelope template: {", ".join(names)}')
                if item['phase'] in seen:
                    raise Refused(f'phase-complete: {item["phase"]} is named twice')
                seen.add(item['phase'])
    rework = data.get('rework')
    if rework is not None:
        with faults.field():
            cause = rework.get('cause') if isinstance(rework, dict) else None
            if (not isinstance(rework, dict) or set(rework) != {'scope', 'cause'}
                    or not isinstance(cause, dict) or set(cause) != set(REWORK_CAUSE)):
                raise Refused('rework must be {scope, cause: {originating-stage, originating-actor, '
                              'criterion-id, description}}')
            if rework['scope'] not in REWORK_SCOPES:
                raise Refused(f'rework: scope {rework["scope"]!r} is not one of '
                              f'{", ".join(REWORK_SCOPES)}')
            stage = cause['originating-stage']
            if isinstance(stage, bool) or not (stage is None or isinstance(stage, int)):
                raise Refused(f'rework: originating-stage must be an integer or null, not {stage!r}')
    escalations = data.get('escalations')
    with faults.field():
        if escalations is not None and not (isinstance(escalations, list)
                                            and all(e in ESCALATION_REASONS for e in escalations)):
            raise Refused(f'escalations must be a list of {", ".join(ESCALATION_REASONS)}')
    specific = data.get('figure-specific')
    if specific is not None:
        with faults.field():
            keys = halted(tool, tool.payload_keys, root, figure)
            derived = records_common.derived_payload(keys)
            wanted = [k for k in keys if k not in derived]
            if not isinstance(specific, dict) or set(specific) != set(wanted):
                extra = ', '.join(sorted(set(derived) & set(specific or {})))
                note = f'; {extra} come from escalations' if extra else ''
                raise Refused(f'figure-specific must be a mapping whose keys are exactly '
                              f'{", ".join(wanted) or "none"} for {figure}{note}')
    totals = data.get('totals')
    # Required only where a task is held. A close holding no task may be
    # completed without totals, which check_no_task_fields has already refused there.
    with faults.field():
        if held and data.get('close-status') == 'completed':
            if (not isinstance(totals, dict) or set(totals) != {'outcome', 'shipping-status',
                                                                'outcome-notes'}
                    or totals['outcome'] not in OUTCOMES or totals['shipping-status'] not in SHIPPING
                    or not isinstance(totals['outcome-notes'], str)):
                raise Refused('totals must be {outcome, shipping-status, outcome-notes}, outcome one '
                              f'of {", ".join(OUTCOMES)} and shipping-status one of '
                              f'{", ".join(SHIPPING)}, where close-status is completed')
        elif totals is not None:
            raise Refused('totals is given, but close-status is not completed')


def check_uncertainties(data, held, faults):
    """The uncertainties, their dispositions and the decisions, which the log and a kickoff take at every close."""
    scope = set(held) | ({data['follow-on-task-id']} if data.get('follow-on-task-id') else set())
    flagged = data.get('flagged-uncertainties')
    if flagged is not None:
        with faults.field():
            if not isinstance(flagged, list):
                raise Refused('flagged-uncertainties must be a list of {claim, why-unverifiable, '
                              'resolution-path} mappings')
        # Each bad item is its own fault.
        for number, item in enumerate(flagged if isinstance(flagged, list) else [], 1):
            with faults.field():
                if (not isinstance(item, dict) or not set(UNCERTAINTY_KEYS) <= set(item)
                        or set(item) - set(UNCERTAINTY_KEYS) - {'u-id'}
                        or not all(text_value(item.get(k)) for k in UNCERTAINTY_KEYS)):
                    raise Refused('flagged-uncertainties: each item is {claim, why-unverifiable, '
                                  'resolution-path}, each non-empty text, with an optional u-id; a '
                                  f'list of strings is refused (item {number})')
                if 'u-id' in item:
                    match = U_ID.match(str(item['u-id']))
                    if not match or match.group('task') not in scope:
                        raise Refused(f'flagged-uncertainties: u-id {item["u-id"]!r} is not '
                                      '<a held or follow-on task>-U<n>')
    dispositions = data.get('uncertainty-dispositions')
    with faults.field():
        if dispositions is not None and (not isinstance(dispositions, list) or not all(
                isinstance(d, dict) and set(d) == {'u-id', 'disposition', 'basis'}
                and d['disposition'] in DISPOSITIONS and text_value(d['basis'])
                and text_value(d['u-id']) for d in dispositions)):
            raise Refused('uncertainty-dispositions must be a list of {u-id, disposition, basis}, '
                          f'disposition one of {", ".join(DISPOSITIONS)} and basis non-empty text')
    decisions = data.get('decisions')
    with faults.field():
        if decisions is not None and (not isinstance(decisions, list) or not all(
                isinstance(d, dict) and set(d) == {'decision', 'why'}
                and text_value(d['decision']) and text_value(d['why']) for d in decisions)):
            raise Refused('decisions must be a list of {decision, why}, both non-empty text')


def check_postbox_kickoff_fields(data, held):
    """The fields known before the dispatches, checked here where present and refused naming the field. Their presence
    is checked by the script that reads each: kickoff_stamp.py and postbox_entry.py. Every fault is
    listed, each field stopping at its own first."""
    items = [i for i in data.get('handoff-to') or [] if isinstance(i, dict)]
    wants_kickoff = any(i.get('kickoff') is True for i in items)
    faults = Faults()
    # Optional; where given, non-empty prose; the task line one line,
    # since it may become a successor's queue summary.
    for key in ('kickoff-goal', 'kickoff-task-line'):
        with faults.field():
            if key in data and not (text_value(data[key]) and data[key].strip() != 'None'):
                raise Refused(f'{key} must be non-empty prose: not a boolean, not None, not blank')
            line = data.get(key)
            if key == 'kickoff-task-line' and isinstance(line, str) and '\n' in line.strip():
                raise Refused('kickoff-task-line must be one line: it may become a successor\'s '
                              'queue summary')
    parts = data.get('kickoff-parts')
    if parts is not None:
        with faults.field():
            if not isinstance(parts, dict):
                raise Refused('kickoff-parts must be a mapping of description, tags, track, '
                              'ground-truth, stopping-conditions, output-shape, tools-required, '
                              'tools-excluded and task-title')
            unknown = sorted(set(parts) - set(KICKOFF_TEXT + KICKOFF_LISTS))
            if unknown:
                raise Refused(f'kickoff-parts carries keys it does not take: {", ".join(unknown)}')
        for key in KICKOFF_TEXT if isinstance(parts, dict) else ():
            with faults.field():
                value = parts.get(key)
                if value is None and not wants_kickoff:
                    continue
                if not text_value(value):
                    raise Refused(f'kickoff-parts: {key} must be non-empty text')
        for key in KICKOFF_LISTS if isinstance(parts, dict) else ():
            with faults.field():
                value = parts.get(key)
                if value is None and (key in KICKOFF_OPTIONAL or not wants_kickoff):
                    continue
                if not isinstance(value, list) or not all(text_value(x) for x in value):
                    raise Refused(f'kickoff-parts: {key} must be a list of non-empty items')
                if not value and wants_kickoff and key not in KICKOFF_OPTIONAL:
                    raise Refused(f'kickoff-parts: {key} is empty, and a kickoff is written')
    heading = data.get('postbox-heading')
    with faults.field():
        if heading is not None and (
                not isinstance(heading, dict) or set(heading) != {'context', 'brief'}
                or not all(text_value(heading.get(k)) for k in ('context', 'brief'))):
            raise Refused('postbox-heading must be {context, brief}, both non-empty text')
    close_out = data.get('close-out')
    if close_out is not None:
        ruled = [item['task-id'] for item in data.get('completed-on-ruling') or []]
        with faults.field():
            if not isinstance(close_out, list):
                raise Refused('close-out must be a list of {task-id, date, outcome, postbox}')
        for item in close_out if isinstance(close_out, list) else ():
            with faults.field():
                if not isinstance(item, dict) or not isinstance(item.get('task-id'), str):
                    raise Refused('close-out: each item is a mapping with a task-id')
                outside = sorted(set(item) - set(CLOSE_OUT_KEYS))
                if outside:
                    raise Refused(f'close-out: {item["task-id"]} carries keys it does not take: '
                                  f'{", ".join(outside)}')
                if item['task-id'] not in list(held) + ruled:
                    raise Refused(f'close-out: {item["task-id"]} is neither held nor completed on a '
                                  'ruling by this close')
                for key in ('date', 'outcome', 'postbox'):
                    if key in item and not text_value(item[key]):
                        raise Refused(f'close-out: {item["task-id"]}: {key} must be non-empty text')
    faults.done()


def check_held_custody(data, queue_text, session_id, started_at=None):
    """Held tasks: exactly the input's `held-task-ids`, against the queue's custody. Refused,
    naming every difference, where an input task has no queue entry or its latest custody postscript
    does not show this session holding it, or the queue shows this session holding a task the input
    leaves out. Before that, whatever the input gives, refused where this session's own taking postscript
    cannot be read as its, naming the line and the repair: with `held-task-ids` left out, such a
    close would go on holding no task. `started_at` is this close's close-started stamp; before close_prepare.py there
    is none, so with it None `closed_this_close` cannot apply and is false. derive calls it with its
    stamp; close_input_check.py calls it before the close starts, so the refusal comes before the close's work."""
    held_input = data['held-task-ids']
    entries = queue_common.queue_entries(queue_text)
    by_task = {e['fields']['task-id']: e for e in entries}
    custody, held_by_queue, unread = {}, [], []
    for entry in entries:
        task = entry['fields']['task-id']
        read = custody[task] = queue_common.read_custody(entry['items'])
        if read['state']['holder'] == session_id:
            held_by_queue.append(task)
        line = queue_common.unread_taking(entry['items'], read, session_id)
        if line is not None:
            unread.append(f'{task}: `{line}`')
    if unread:
        raise Refused('the queue holds a postscript of this session that does not read as holding its task: '
                      + '; '.join(unread) + '. Write the time, ` @ <ISO 8601 UTC>`, directly after the session id\'s '
                      'brackets, and any note after the time')
    differences = []
    for task in held_input:
        if task not in by_task:
            differences.append(f'{task}: no queue entry')
        elif task not in held_by_queue and not queue_common.closed_this_close(custody[task], session_id,
                                                                             started_at):
            holder = custody[task]['state']['holder']
            differences.append(f'{task}: the latest custody postscript does not show this session '
                               f'holding it (holder {holder or "none"})')
    for task in held_by_queue:
        if task not in held_input:
            differences.append(f'{task}: held by this session in the queue and absent from '
                               'held-task-ids')
    if differences:
        raise Refused('held-task-ids and the queue differ: ' + '; '.join(differences))


def check_invoking_figure(data, queue_text, session_id):
    """`invoking-figure` is a fact the queue holds, the role that picked each
    held task up in this session, so the input's word is checked against it. Refused,
    naming both, where they differ, without regard to case. A task without such a postscript, as at a
    peer close or a close holding no task, is not checked. close_input_check.py calls it."""
    invoking = str(data.get('invoking-figure') or '').strip().lower()
    if not invoking:
        return
    entries = {e['fields']['task-id']: e for e in queue_common.queue_entries(queue_text)}
    mismatches = []
    for task in data.get('held-task-ids') or []:
        if task not in entries:
            continue
        taken = [t for _i, t, _v, kind in queue_common.read_custody(entries[task]['items'])['postscripts']
                 if kind == queue_common.TAKEN and queue_common.last_group(t) == session_id]
        figure = (queue_common.figure_of(taken[-1]) or '').lower() if taken else ''
        if figure and figure != invoking:
            mismatches.append(f'{task}: invoking-figure is {invoking}, and the queue shows {figure} '
                              'picking it up in this session')
    if mismatches:
        raise Refused('invoking-figure and the queue differ: ' + '; '.join(mismatches))


def ruled_facts(item, by_task):
    """A completed-on-ruling item with its queue heading's handoff and environment, read as for a held task, so
    close-out finds the postbox its heading hands to."""
    handoff, bracket, _tail = heading_parts(by_task[item['task-id']]['heading'])
    return {'task-id': item['task-id'], 'ruling': item['ruling'], 'handoff-to': handoff,
            'environment': heading_environment(bracket)}


def check_ruled_and_peers(data, by_task, custody, session_id):
    """The tasks completed on the user's word and the peers, against the queue as read. Each refusal names the
    task."""
    for item in data['completed-on-ruling']:
        task = item['task-id']
        if task not in by_task:
            raise Refused(f'completed-on-ruling: {task}: no queue entry')
        read = custody[task]
        state = read['state']
        if state['holder'] is not None:
            raise Refused(f'completed-on-ruling: {task}: the queue shows it held by '
                          f'{state["holder"]}; a ruling completes only a task no session holds')
        if state['category'] not in ('Open', 'Awaiting pickup') and not queue_common.own_completion(read, session_id):
            raise Refused(f'completed-on-ruling: {task}: the queue shows it {state["category"]}; a '
                          'ruling completes only an Open or Awaiting pickup task')
    for task in data['peer-task-ids']:
        if task not in by_task:
            raise Refused(f'peer-task-ids: {task}: no queue entry')
        holder = custody[task]['state']['holder']
        if holder is None or holder == session_id:
            raise Refused(f'peer-task-ids: {task}: the queue shows it held by {holder or "none"}; a '
                          'peer closes beside a task another session holds')


def handoff_figures(data):
    figures = []
    for item in data.get('handoff-to') or []:
        figures.append(item.get('figure') if isinstance(item, dict) else item)
    return figures


# ------------------------------------------------------------------ the whole derivation

def derive(clock):
    session_id = read_session_id()
    folder = paths.close_folder(session_id)
    stamps_path = paths.stamps_file(session_id)
    if not stamps_path.exists():
        raise CannotRun(f'{stamps_path} does not exist; close_stamp.py close started writes it')
    _raw, stamps = read_stamps(stamps_path)
    for key in ('close-started', 'close-base'):
        if key not in stamps:
            raise Absent(f'{key} is absent from {stamps_path}; close_stamp.py close started '
                         'records it')
    started_at, close_base = str(stamps['close-started']), str(stamps['close-base'])
    data = read_input(folder)
    held_input = data['held-task-ids']

    # The queue, read whole.
    queue_text = queue_common.queue_text()
    entries = queue_common.queue_entries(queue_text)
    by_task = {e['fields']['task-id']: e for e in entries}
    follow_on = queue_common.unquote(str(data.get('follow-on-task-id') or '')) or None
    in_scope = (set(held_input) | ({follow_on} if follow_on else set())
                | {item['task-id'] for item in data['completed-on-ruling']}
                | set(data['peer-task-ids']))
    counts = {'entries': len(entries), 'postscripts': 0, 'classified': 0, 'notes': 0}
    unclassified, custody, custody_facts = [], {}, []
    for entry in entries:
        task = entry['fields']['task-id']
        read = queue_common.read_custody(entry['items'])
        custody[task] = read
        counts['postscripts'] += len(read['postscripts'])
        counts['classified'] += sum(1 for p in read['postscripts'] if p[3] is not None)
        counts['notes'] += read['notes']
        names_me = any(session_id in p[1] for p in read['postscripts'])
        scoped = task in in_scope or names_me
        if scoped:
            custody_facts.append({'task-id': task, **read['state']})
        for index, text in read['unknown']:
            if scoped and index > read['last_custody']:
                raise Refused(f'entry {task}: postscript {text!r} carries a verb in no row of the '
                              'table, after the entry\'s latest custody postscript; it could have '
                              'changed custody. Reword it to start with a verb that close_facts.md '
                              f'lists, or ask {paths.user()}')
            unclassified.append({'entry': task, 'line': text})

    check_ruled_and_peers(data, by_task, custody, session_id)

    # Held tasks: exactly the input's, primary first.
    check_held_custody(data, queue_text, session_id, started_at)
    if not held_input and set(handoff_figures(data)) != {'triage'}:
        raise Refused('this session holds no task, so handoff-to must name triage alone '
                      '(session-close.md § Write the input)')

    # A succession, checked by succession.py rather than restated.
    succession = None
    if held_input:
        module, fields = check_succession(data)
        succession = {'kind': module.kind(held_input[0], fields['follow-on-task-id']),
                      'follow-on-task-id': fields['follow-on-task-id'],
                      'source-task-disposition': fields['source-task-disposition']}
        # A successor's uncertainties are numbered from its own next id.
        follow = fields['follow-on-task-id']
        if follow and follow != held_input[0]:
            follow_entry = by_task.get(follow)
            succession['next-uncertainty-id'] = next_uncertainty(
                follow, queue_common.unquote(follow_entry['fields'].get('branch')) if follow_entry else None)

    cost = run_close_cost(session_id, started_at)
    since_value, since_path = calls_since(session_id, started_at)
    since_source = (since_path.relative_to(paths.REPO_ROOT).as_posix() if since_path is not None
                    else 'no earlier closing entry of this session in the task folders or '
                         f"{paths.text('SESSION_LOG')}")
    facts = {
        'written-by': SCRIPT,
        'facts-read-at': clock,
        'session-id': session_id,
        'session-id-source': (f"the harness declaration, through {paths.text('HARNESS_CONTRACT')}"
                              if paths.named('HARNESS_CONTRACT') else 'the environment'),
        'harness': cost['harness'],
        'close-started-at': started_at,
        'session-date': common.record_date(started_at),
        'close-base': close_base,
        'held': [task_facts(by_task[t], handoff_items.kickoff_home_of(data, t)) for t in held_input],
        'succession': succession,
        'completed-on-ruling': [ruled_facts(item, by_task)
                                for item in data['completed-on-ruling']],
        'ruling-source': f'close-input.yaml, authored by the parent quoting {paths.user()}',
        'tokens': {
            'command': cost['command'],
            'models-command': cost['models-command'],
            'window': cost['window'],
            'session-totals': cost['session-totals'],
            'parent-tokens-before-close': cost['blocks']['parent-tokens-before-close:'],
            'subagent-spend': cost['blocks']['subagent-spend:'],
            'printed': cost['printed'],
        },
        'custody': custody_facts,
        'models': models_of(cost['listing']),
        # The effort the model ran at, read from the parent's and every dispatch's transcript.
        'effort': efforts_of(session_id, cost['harness'], cost['window']),
        # The task-records `--since`: read here, never composed by the parent.
        'calls-since': since_value,
        'calls-since-source': since_source,
        'postscripts': {**counts, 'unclassified': len(unclassified)},
        'unclassified-postscripts': unclassified,
    }
    return folder, facts


def write_facts(folder, facts):
    """Written whole by a serialiser, then proved by parsing; a failed proof removes it."""
    where = folder / FACTS_NAME
    text = yaml.safe_dump(facts, sort_keys=False, allow_unicode=True, width=100)
    folder.mkdir(parents=True, exist_ok=True)
    partial = folder / (FACTS_NAME + '.partial')
    with open(partial, 'w', encoding='utf-8', newline='') as out:
        out.write(text)
    if yaml.safe_load(partial.read_text(encoding='utf-8')) != facts:
        partial.unlink()
        raise Refused(f'{where} would not parse back to the facts derived; nothing written')
    os.replace(partial, where)
    return where


class _Parser(argparse.ArgumentParser):
    """An argument error is a refusal on input, exit 1, not argparse's exit 2."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print(f'{self.prog}: refused: {message}', file=sys.stderr)
        sys.exit(EXIT_REFUSED)


def _exit_code(exc):
    if exc.code is None:
        return 0
    return exc.code if isinstance(exc.code, int) else 1


def _run(argv):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except (AttributeError, ValueError):
        pass
    parser = _Parser(prog=SCRIPT, description='Derive every fact a close can read.')
    parser.add_argument('--clock', help='pin the time; tests only, needs CLOSE_TOOLS_TEST=1')
    args = parser.parse_args(argv)
    try:
        clock = (pinned_clock(args.clock, os.environ) if args.clock is not None
                 else clock_text(datetime.now(timezone.utc)))
        folder, facts = derive(clock)
        where = write_facts(folder, facts)
    except Refused as exc:
        print(f'{SCRIPT}: refused: {exc}', file=sys.stderr)
        return EXIT_REFUSED
    except CannotRun as exc:
        print(f'{SCRIPT}: cannot run: {exc}', file=sys.stderr)
        return EXIT_CANNOT_RUN
    except Absent as exc:
        print(f'{SCRIPT}: absent: {exc}', file=sys.stderr)
        return EXIT_ABSENT
    print(f'facts: {where}')
    return 0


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
        run_record.record(SCRIPT, started, code, [])
    return code


if __name__ == '__main__':
    sys.exit(main())
