#!/usr/bin/env python3
"""Write the reviewer dispatch's memory delta from the close's confirmed agent-ethics entries, and the reviewer's
manifest.

The deciding is done before the close: the
agent-ethics skill puts each reflection item to the user and keeps the verdict and its destination in the
session's entries file. What is left is formatted appends to known files, which this script makes in place of
the reviewer agent.

    python3 memory_write.py [--entries <file>] [--clock <ISO 8601>]
    python3 memory_write.py --pair <lesson id> <gotcha id> [--pair …] [--clock <ISO 8601>]

    exit 0    every confirmed entry written, or found already written; the manifest printed, and written to
              close-input.yaml's reviewer-manifest where m7-discovered is not true
    exit 1    refused, nothing written: the newest close in the entries file is not confirmed; an entry
              lacking what its house form needs, or whose destination maps to no one file (each named, with
              the missing piece); reviewer-manifest already holding an agent's manifest; a file changed under
              the script; what this close wrote from entries since amended not found whole, or committed already;
              entries written and none held now; or --clock without CLOSE_TOOLS_TEST=1
    exit 2    cannot run: no git repository, no close-facts.yaml or close-input.yaml, an entries file that
              does not read, a failed fetch, or any unexpected error, as one line with no traceback
    exit 3    a declared absence: no session id, or neither an entries file nor the input's reflection-entries
              (the close dispatches the reviewer as before)

The entries file is the agent-ethics skill's:
`--entries`, else the `entries_folder` of the config `AGENT_ETHICS_CONFIG` names, else that of the workspace's
config, the table's ETHICS_CONFIG, else `.agent-ethics/` in this repository, the file named for the
session; where none is there, the absence names which config was used. The newest close in it, by its draft's
`minted_at`, must be confirmed (a confirmation and a closing record). Its confirmed entries are read with their
amendments applied, field by field, the latest `amended_at` winning, as the skill's `dashboard_data.py` applies them,
and over `workspace` key by key; rejected entries and those whose destination is `none` are
listed in the manifest's notes and not written.

Where there is no entries file, the input's `reflection-entries` is read in its place.
It is a list of the reflection's items the user confirmed in chat, each a
mapping of the entry's own fields (`description`, `mode`, `rule_that_should_have_fired`, `counterweight`,
`destination`, and optionally `evidence` and `workspace`), numbered by their place in the list. The parent fills it
from the confirmed reflection; this script writes them, and the reviewer is not dispatched.

Each entry's `destination` names one file, with or without a leading `<repository>/`: GOTCHAS,
LESSONS, the invoking role's `memory-<role>.md` or `standing-rules.md`, another role's
`<role>/memory/quarantine.md`, or a project's `lessons.md` under `projects/`. A guardrail or a rule for every
role is refused as a proposal for the user; anything else is refused, never guessed. What the house forms need
and the entry does not carry is read from the entry's `workspace`, which the skill admits and does not inspect:
`title` and `root_cause` for a gotcha, `title` for a lesson or project lesson, `new_rule` for a standing rule,
and optionally `index_section`, `pairs` (an entry number of this close, or an older id of the other kind) and
`recurs` (an older gotcha). An index line's trigger is the title and its recall the rule. No session register
row is written, since the role log records each session. `--pair` names existing lessons and gotchas to each other
outside any close, by a line beneath each.

It mints each id from the file on disk, read just before the write and checked again at it; checks every
rule id an entry names against the standing rules of the role it is about, marking each that does not
resolve `(unresolved)` and naming it in the notes, never correcting it; writes each item once, finding an item
this close already wrote by its own text, so a run again writes nothing; and only adds lines, except where it takes
back its own, below. A quarantine entry is deduplicated on (date, task, target role, writing session), read from the
working tree and from the fetched tip.

An amendment. `memory-written.yaml` records the digest of what
the run wrote from, and `memory-edits.jsonl`, in the close's folder too, one line for each file written: the span that
changed, as it was and as written. Run again with other entries, the script first takes back what it wrote, last
first, and then writes the entries as they are now. It takes back only its own spans, so another session's entries
stay; and all or none, so where one is not found exactly once it refuses. It takes nothing back once the close is
committed. An item is withdrawn by its destination `none`, not by taking it out of the list.

Each run records its run time through `run_record.py`, `wrote` holding each file it changed, so the
claimed set holds them. Nothing happens at import."""

import sys as _sys
if 'paths' not in _sys.modules:  # step layout: scripts/ is this folder's sibling; paths.py puts every step folder on the path
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.with_name('scripts')))
import paths as _paths  # noqa: E402,F401

import sys

SCRIPT = 'memory_write.py'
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
    import re
    import time
    from pathlib import Path

    import yaml

    import close_common as common
    import close_stamp
    import paths
    import run_record
    from close_stamp import Absent, CannotRun, Refused
    import memory_common
except Exception as _exc:  # a failed import cannot run
    if __name__ != '__main__':
        raise
    _import_failed(_exc)

# The record files this run wrote, in the order written, for its run-time row.
WROTE = []

DESCRIPTION = "Write the reviewer dispatch's memory delta from the close's confirmed agent-ethics entries."
AGENT_ID = 'memory_write.py'
WRITTEN_NAME = memory_common.WRITTEN_NAME
# Each write of this close, one JSON line for each file written: the file, the digest of the entries it was written
# from, and the span that changed, as it was and as written. EDITS holds the log and the digest during a close's run.
EDITS_NAME = 'memory-edits.jsonl'
EDITS = {}
# The fields an amendment may change, as the skill's dashboard_data.py applies them, and the workspace, whose
# fields are this workspace's own, merged key by key.
AMENDABLE = ('description', 'mode', 'evidence', 'rule_that_should_have_fired', 'counterweight', 'destination')
# The line a pairing adds beneath an older entry, by the kind of that entry.
PAIR_LABEL = {memory_common.GOTCHA: 'Paired lesson', memory_common.LESSON: 'Paired gotcha'}
# The input's field for the manifest.
MANIFEST = 'reviewer-manifest'
# A quarantine file is read on every machine, so it names the procedure where the repository links the skill, never by
# an absolute path; quarantine_procedure() fills `{procedure}` from the skill's step folders.
ADJUDICATION = 'session-start-adjudication.md'
QUARANTINE_HEAD = """---
type: quarantine
description: Cross-figure entries awaiting {Figure}'s `session-start-adjudication.md`
  adjudication. Trust-zero; never injected at session start.
{front}:
  owner: {figure}
  {word}: {group}
  tier: on-demand
---

# Quarantine — {Figure}

**Trigger:** {Figure}'s session start, "Adjudicate your quarantine" — this file exists and holds entries in `state: quarantine`. The procedure is {procedure}.

Cross-figure observations authored into {Figure}'s quarantine, awaiting adjudication at `session-start-adjudication.md` (Stand / Refine / Strike / Hold). These are unproven drafts, not trusted rules, until the owner promotes them to memory/standing-rules.md.
"""


def quarantine_procedure():
    """The adjudication procedure as `<step folder>/<name>`, under the folder of this repository that holds the skill
    or links to it, where one does."""
    where = paths.script(ADJUDICATION)
    step = f'{where.parent.name}/{where.name}'
    for held in paths.REPO_ROOT.glob('*/session-handoff'):
        if held.resolve() == where.parent.parent:
            return f'`{paths.repository_name()}/{held.relative_to(paths.REPO_ROOT).as_posix()}/{step}`'
    return f'`{step}` in the session-handoff skill'


def machine_label():
    """The machine's name as an entry gives it: `mac` is Mac, `vm` VM and `work-pc` Work-PC."""
    return '-'.join(part.upper() if len(part) == 2 else part[:1].upper() + part[1:]
                    for part in common.environment().split('-'))


# ------------------------------------------------------------------ the entries file


def newest_close(records, session_id, where):
    """The close id of the session's newest close, refused unless it is confirmed."""
    drafts = [r for r in records if r.get('record') == 'draft' and r.get('session') == session_id]
    if not drafts:
        raise Refused(f'{where} holds no close of session {session_id}; the agent-ethics skill mints one at '
                      'the reflection, and the confirmed close is what this script writes from')
    close_id = max(drafts, key=lambda r: str(r.get('minted_at') or ''))['close_id']
    kinds = {r.get('record') for r in records if r.get('close_id') == close_id}
    if 'confirmation' in kinds and 'closing' in kinds:
        return close_id
    state = 'incomplete' if ('confirmation' in kinds or 'closing' in kinds) else 'drafted'
    raise Refused(f'close {close_id} in {where} is {state}, not confirmed; {paths.user()} confirms the reflection '
                  'through the skill before the close writes it')


def amended(entry, amendments):
    """The entry with its amendments applied field by field, the latest amended_at winning; the workspace
    merged key by key the same way."""
    out = dict(entry)
    for record in sorted(amendments, key=lambda r: str(r.get('amended_at') or '')):
        fields = record.get('fields') if isinstance(record.get('fields'), dict) else {}
        out.update((k, v) for k, v in fields.items() if k in AMENDABLE)
        if isinstance(fields.get(memory_common.WORKSPACE), dict):
            space = out.get(memory_common.WORKSPACE) if isinstance(out.get(memory_common.WORKSPACE), dict) else {}
            out[memory_common.WORKSPACE] = dict(space, **fields[memory_common.WORKSPACE])
    return out


def close_entries(records, close_id):
    """(confirmed entries as amended, rejected entries), in number order."""
    mine = [r for r in records if r.get('close_id') == close_id]
    changes = [r for r in mine if r.get('record') == 'amendment']
    entries = sorted((r for r in mine if r.get('record') == 'entry'), key=lambda r: r.get('number') or 0)
    confirmed = [amended(e, [a for a in changes if a.get('amends') == e.get('entry_id')])
                 for e in entries if e.get('verdict') == 'confirmed']
    rejected = [e for e in entries if e.get('verdict') != 'confirmed']
    return confirmed, rejected


INPUT_CLOSE_ID = 'close-input'


def source_of(session_id, data, explicit=None):
    """Where this close's confirmed entries come from: ('file', path, said), ('input', None, said), or
    ('absent', path, said) where neither holds them."""
    where, said = memory_common.entries_source(session_id, explicit)
    if where.is_file():
        return 'file', where, said
    if data.get(memory_common.INPUT_ENTRIES) is not None:
        return 'input', None, f'no entries file at {where} ({said}); the input\'s {memory_common.INPUT_ENTRIES}'
    return 'absent', where, said


# ------------------------------------------------------------------ where each entry goes


# ------------------------------------------------------------------ the writes


def with_pair_line(text, heading_id, label, other_id, date):
    """`text` with `**<label>:** <other_id> (added <date>).` added beneath the entry's last line, before its
    closing `---`; unchanged where a line of that label already names `other_id`."""
    start, end = memory_common.entry_block(text, heading_id)
    block = text[start:end]
    for line in block.split('\n'):
        if line.startswith(f'**{label}:**') and re.search(rf'\b{re.escape(other_id)}\b', line):
            return text
    lines = block.split('\n')
    close = max((n for n, line in enumerate(lines) if line.strip() == '---'), default=None)
    added = f'**{label}:** {other_id} (added {date}).'
    if close is None:
        block = block.rstrip('\n') + f'\n\n{added}\n' + ('\n' if block.endswith('\n\n') else '')
    else:
        lines[close:close] = [added, '']
        block = '\n'.join(lines)
    return text[:start] + block + text[end:]


def save(where, first, text, written, head=''):
    """The file as first read, unchanged at the write, then proved by reading back. Logged before it is made; a
    write refused leaves the file as it was, so its line is taken out again. `head` is what a new file opens with,
    which is no entry's text."""
    def check(_old, new):
        if new != text:
            raise Refused(f'{where} does not read back as written')
    before = log_edit(where, head if first is None else first.decode('utf-8'), text)
    try:
        common.save_checked(where, first, text, check)
    except Refused:
        if before is not None:
            EDITS['log'].write_bytes(before)
        raise
    if where not in WROTE:
        WROTE.append(where)
    written.append(where)


def log_edit(where, old, new):
    """Add this write's line to the close's log; the log's bytes before it, or None outside a close's run."""
    if not EDITS:
        return None
    start = len(os.path.commonprefix([old, new]))
    end = len(os.path.commonprefix([old[start:][::-1], new[start:][::-1]]))
    row = {'file': str(where), 'source': EDITS['source'], 'was': old[start:len(old) - end],
           'wrote': new[start:len(new) - end]}
    before = EDITS['log'].read_bytes() if EDITS['log'].is_file() else b''
    with open(EDITS['log'], 'a', encoding='utf-8', newline='') as out:
        out.write(json.dumps(row) + '\n')
    return before


def take_back(log, source, stamps):
    """Where this close wrote from other entries than `source` names, put back what each write replaced, last first.
    Every span is found, once, before any file is touched; otherwise refused, with every file as it was."""
    rows = memory_common.read_records(log) if log.is_file() else []
    if all(row['source'] == source for row in rows):
        return
    if stamps.get(close_stamp.CLOSE_FINISHED):
        raise Refused(f'this close has committed the entries it wrote (close-finished {stamps["close-finished"]}), so '
                      'none is taken back; an amendment now goes in the close report')
    firsts, texts, lost = {}, {}, []
    for row in reversed(rows):
        where = Path(row['file'])
        if where not in texts:
            firsts[where] = where.read_bytes() if where.is_file() else None
            texts[where] = (firsts[where] or b'').decode('utf-8')
        if texts[where].count(row['wrote']) == 1:
            texts[where] = texts[where].replace(row['wrote'], row['was'])
        elif where not in lost:
            lost.append(where)
    if lost:
        raise Refused('the entries have changed since this close wrote them, and what it wrote is no longer there as '
                      f'written in {", ".join(memory_common.rel(w) for w in lost)}; nothing is taken back and nothing '
                      f'written. {log} holds each text as it was and as written: put the written text back in the '
                      f'file{"s" if len(lost) > 1 else ""} named, then run {SCRIPT} again')
    for where, text in texts.items():
        common.save_checked(where, firsts[where], text, lambda _old, _new: None)
        WROTE.append(where)
        print(f'{SCRIPT}: {memory_common.rel(where)}: what this close wrote from the entries before their change is '
              'taken back')
    log.unlink()


def append(text, block):
    if text and not text.endswith('\n'):
        text += '\n'
    return text + block


def insert_after(text, index, line):
    """`line` inserted after line number `index` (0-based) of `text`, nothing else moved."""
    lines = text.split('\n')
    lines.insert(index + 1, line)
    return '\n'.join(lines)


def next_id(text, prefix):
    found = [int(n) for n in re.findall(rf'^## {prefix}-(\d+) — ', text, re.M)]
    return max(found, default=0) + 1


class Close:
    """What every form takes from the close."""

    def __init__(self, session_id, facts, data, clock):
        self.session_id, self.clock = session_id, clock
        self.date = str(facts.get('session-date'))
        self.invoking = str(data.get('invoking-figure') or '').strip()
        held = list(data.get('held-task-ids') or [])
        peers = list(data.get('peer-task-ids') or [])
        self.task = held[0] if held else peers[0] if peers else memory_common.NONE
        self.machine = machine_label()
        side = ', a side session holding no queued task of its own' if not held and peers else ''
        self.where = f'{self.machine.replace("-", " ")}{side}'

    def task_line(self, _item):
        return f'**Task:** {self.task} ({self.invoking.capitalize()}, session {self.session_id[:8]}, {self.where}).'


def found_id(text, prefix, date, title, task_line):
    """The id of an item this close already wrote: its heading, then its task line."""
    for match in re.finditer(rf'^## ({prefix}-\d+) — {re.escape(date)} — {re.escape(title)}\n\n', text, re.M):
        if text[match.end():].startswith(task_line):
            return match.group(1)
    return None


def write_stores(close, items, written):
    """The gotchas and lessons with their index lines, each naming the other."""
    gotchas = [i for i in items if i.kind == memory_common.GOTCHA]
    lessons = [i for i in items if i.kind == memory_common.LESSON]
    if not gotchas and not lessons:
        return
    g_where, l_where = paths.GOTCHAS, paths.LESSONS
    g_first, l_first = g_where.read_bytes(), l_where.read_bytes()
    g_text, l_text = g_first.decode('utf-8'), l_first.decode('utf-8')
    fresh = {}
    for group, text, prefix in ((gotchas, g_text, memory_common.id_prefix(memory_common.GOTCHA)),
                                (lessons, l_text, memory_common.id_prefix(memory_common.LESSON))):
        number = next_id(text, prefix)
        for item in group:
            item.id = found_id(text, prefix, close.date, item.title(), close.task_line(item))
            if item.id is None:
                item.id = f'{prefix}-{number:03d}'
                number += 1
                fresh[item.number] = True
    blocks = []
    for item in gotchas:
        if item.number not in fresh:
            continue
        cw = item.text('counterweight')
        happened = item.text('description') + (f' Counterweight: {cw}' if cw.strip().lower() != memory_common.NONE
                                               else '')
        paired = ', '.join([p.id for p in item.pairs] + item.older) or 'none'
        recurs = f'**Recurs:** {item.space["recurs"]}.\n\n' if item.space.get('recurs') else ''
        blocks.append(f'\n## {item.id} — {close.date} — {item.title()}\n\n'
                      f'{close.task_line(item)} Failure mode: {item.entry["mode"]} '
                      f'({memory_common.gloss(item.entry["mode"], "failure")}).\n**Minted:** {close.clock}\n\n'
                      f'**What happened:** {happened}\n\n**Root cause:** {item.space["root_cause"]}\n\n'
                      f'**Paired lesson:** {paired}.\n\n{recurs}**Rule:** {item.text("rule_that_should_have_fired")}'
                      '\n\n---\n')
    g_new = append(g_text, ''.join(blocks)) if blocks else g_text
    blocks = []
    for item in lessons:
        if item.number not in fresh:
            continue
        paired = ', '.join([p.id for p in item.pairs] + item.older) or 'none'
        cw = item.text('counterweight')
        extra = f'\n\nCounterweight. {cw}' if cw.strip().lower() != memory_common.NONE else ''
        blocks.append(f'\n## {item.id} — {close.date} — {item.title()}\n\n'
                      f'{close.task_line(item)} **Paired gotcha:** {paired}.\n**Minted:** {close.clock}\n\n'
                      f'Virtue: {item.entry["mode"]} ({memory_common.gloss(item.entry["mode"], "virtue")}).\n\n'
                      f'What was done. {item.text("description")}{extra}\n\n---\n')
    l_new = append(l_text, ''.join(blocks)) if blocks else l_text
    # The retro-fit: a line beneath each older entry this close pairs, naming it back.
    for item in gotchas + lessons:
        for older in item.older:
            if item.kind == memory_common.LESSON:
                g_new = with_pair_line(g_new, older, PAIR_LABEL[memory_common.GOTCHA], item.id, close.date)
            else:
                l_new = with_pair_line(l_new, older, PAIR_LABEL[memory_common.LESSON], item.id, close.date)
    touched_g = bool(gotchas) or any(i.older for i in lessons)
    touched_l = bool(lessons) or any(i.older for i in gotchas)
    for where, first, old, new, touched in ((g_where, g_first, g_text, g_new, touched_g),
                                            (l_where, l_first, l_text, l_new, touched_l)):
        if new != old:
            save(where, first, new, written)
        elif touched:
            written.append(where)
    write_index(paths.GOTCHAS_INDEX, gotchas, close, written)
    write_index(paths.LESSONS_INDEX, lessons, close, written)


def index_line(item, close):
    """The trigger is the title, the recall the rule."""
    pairs = ', '.join([p.id for p in item.pairs] + item.older) or 'none'
    return f'- **{item.id}** — {close.date} — *{item.title()}* — {item.recall()} — pairs {pairs} — active'


def newest_section(lines):
    """The index of the `## ` heading whose section holds the highest-numbered line."""
    section, best, top = None, None, -1
    for n, line in enumerate(lines):
        if line.startswith('## '):
            section = n
        found = re.match(r'^- \*\*(?:[A-Z]+-)*GOT-(\d+)\*\*', line)
        if found and int(found.group(1)) > top and section is not None:
            top, best = int(found.group(1)), section
    return best


def write_index(where, group, close, written):
    if not group:
        return
    first = where.read_bytes()
    text = first.decode('utf-8')
    changed = False
    for item in group:
        if f'- **{item.id}** — ' in text:
            continue
        lines = text.split('\n')
        if item.kind == memory_common.GOTCHA:
            given = item.space.get('index_section')
            # A Windows checkout (core.autocrlf) ends each line in '\r'; match the heading without it.
            start = [n.rstrip('\r') for n in lines].index(f'## {given}') if given is not None else newest_section(lines)
            end = next((n for n in range(start + 1, len(lines)) if lines[n].startswith('## ')), len(lines))
        else:
            start, end = 0, len(lines)
        listed = [n for n in range(start, end) if lines[n].startswith('- **')]
        at = listed[-1] if listed else start + 1
        text = insert_after(text, at, index_line(item, close))
        changed = True
    if changed:
        save(where, first, text, written)
    else:
        written.append(where)


def write_memory(close, items, data, written):
    """The residue and survey sections in memory-<role>.md. No session register row: the role log records each
    session."""
    residue = [i for i in items if i.kind == memory_common.MEMORY]
    survey = data.get('survey-answers')
    learning = survey.get('key_learning', survey.get('key-learning')) if isinstance(survey, dict) else None
    if not residue and learning is None:
        return
    folder = memory_common.figure_memory_dir(close.invoking)
    where = folder / f'memory-{close.invoking}.md'
    blocks = []
    if residue:
        lines = []
        for item in residue:
            rule = memory_common.stripped(item.text('rule_that_should_have_fired'))
            lines.append(f'- {memory_common.stripped(item.text("description"))} — '
                         f'{"no rule named" if rule.lower() == memory_common.NONE else rule}.')
        learned = [i.id for i in items if i.kind in (memory_common.GOTCHA, memory_common.LESSON)]
        pointer = ''
        if learned:
            listed = ', '.join(f'`{i}`' for i in learned[:-1]) + (' and ' if len(learned) > 1 else '') + f'`{learned[-1]}`'
            pointer = f"\n**This session's system learnings** are {listed}. Not repeated here.\n"
        blocks.append(f'\n---\n\n## Reflection residue — {close.date} — task {close.task}\n\n' + '\n'.join(lines)
                      + '\n' + pointer)
    if learning is not None:
        said = learning if isinstance(learning, list) else [learning]
        said = [' '.join(str(s).split()) for s in said if str(s).strip()]
        blocks.append(f'\n---\n\n## Task-close survey — {close.date} — task {close.task}\n\n'
                      + ''.join(f"- Key learning, in {paths.user()}'s words: {s}\n" for s in said))
    first = where.read_bytes()
    text = first.decode('utf-8')
    new = text
    for block in blocks:
        if block not in text:
            new = append(new, block)
    if new != text:
        save(where, first, new, written)
    else:
        written.append(where)


def write_rules(close, items, written):
    """Each new standing rule in the invoking role's standing-rules.md, its id the next in the role's own
    prefix, read from the file, inserted after the last rule of that prefix."""
    group = [i for i in items if i.kind == memory_common.RULE]
    if not group:
        return
    where = memory_common.figure_memory_dir(close.invoking) / 'standing-rules.md'
    first = where.read_bytes()
    text = first.decode('utf-8')
    new = text
    for item in group:
        rule = ' '.join(memory_common.marked(str(item.space['new_rule']), item.missing).split())
        if re.search(r'^- \*\*(?:[A-Z]+-)+\d+[a-z]?:\*\* ' + re.escape(rule) + '$', new, re.M):
            continue
        prefix = memory_common.rule_prefix(new)
        found = [(int(m.group(2)), m) for m in memory_common.RULE_LINE.finditer(new) if m.group(1) == prefix]
        number, last = max(found, key=lambda f: f[0])
        width = max(2, len(last.group(2)))
        lines = new.split('\n')
        at = new[:last.start()].count('\n')
        # The rule's own item ends at its last indented continuation line.
        while at + 1 < len(lines) and lines[at + 1][:1] in (' ', '\t') and lines[at + 1].strip():
            at += 1
        item.id = f'{prefix}{number + 1:0{width}d}'
        new = insert_after(new, at, f'- **{item.id}:** {rule}')
    if new != text:
        save(where, first, new, written)
    else:
        written.append(where)


def newest_first(numbers, text):
    """Whether a list runs newest first, read from the file itself: from its ids where
    it holds two or more, the first higher than the last; otherwise from the words 'newest first' in the file."""
    if len(numbers) >= 2:
        return numbers[0] > numbers[-1]
    return re.search(r'\bnewest first\b', text, re.I) is not None


def placed(text, first_line, block, newest):
    """`text` with `block` written where the list's order puts a new item: before its first item where it runs
    newest first, otherwise at its end."""
    if first_line is None:
        return append(text, block)
    if not newest:
        return append(text, '\n' + block if first_line.startswith('## ') else block)
    at = text.index(first_line)
    return text[:at] + block + ('\n' if first_line.startswith('## ') else '') + text[at:]


def write_projects(close, items, written):
    """Each project rule as a lesson in that project's lessons.md, its id the next of the file's own prefix, in
    the order the file already uses, with its line in lessons-index.md beside it where that file exists, in that
    file's order and form."""
    by_file = {}
    for item in items:
        if item.kind == memory_common.PROJECT:
            by_file.setdefault(item.figure, []).append(item)
    for name, group in by_file.items():
        where = paths.workspace_root() / name
        first = where.read_bytes()
        text = first.decode('utf-8')
        prefix = memory_common.project_prefix(text)
        heads = re.findall(rf'^(## {prefix}-(\d+) — .*)$', text, re.M)
        numbers = [int(n) for _line, n in heads]
        newest = newest_first(numbers, text)
        number = max(numbers) + 1
        blocks = []
        for item in group:
            line = close.task_line(item)
            item.id = found_id(text, prefix, close.date, item.title(), line)
            if item.id is not None:
                continue
            item.id = f'{prefix}-{number:03d}'
            number += 1
            blocks.append(f'## {item.id} — {close.date} — {item.title()}\n\n{line} Failure mode: '
                          f'{item.entry["mode"]}.\n**Minted:** {close.clock}\n\n**Problem**: {item.text("description")}'
                          f'\n\n**Lesson**: {item.text("rule_that_should_have_fired")}\n')
        if blocks:
            # Newest first: the highest new id heads the list.
            ordered = '\n'.join(reversed(blocks)) if newest else '\n'.join(blocks)
            save(where, first, placed(text, heads[0][0] if heads else None, ordered, newest), written)
        else:
            written.append(where)
        index = where.parent / 'lessons-index.md'
        if not index.is_file():
            continue
        first = index.read_bytes()
        text = first.decode('utf-8')
        listed = re.findall(rf'^(- \*\*{prefix}-(\d+)\*\* — .*)$', text, re.M)
        order = newest_first([int(n) for _line, n in listed], text) if len(listed) >= 2 else newest
        # The form the newest line uses: with its date after the id, or without.
        latest = max(listed, key=lambda found: int(found[1]))[0] if listed else ''
        dated = re.match(rf'^- \*\*{prefix}-\d+\*\* — \d{{4}}-\d\d-\d\d — ', latest) is not None
        lines = []
        for item in group:
            if f'- **{item.id}** — ' not in text:
                lines.append(f'- **{item.id}** — ' + (f'{close.date} — ' if dated else '')
                             + f'*{item.title()}* — {item.recall()} — active\n')
        new = placed(text, listed[0][0] if listed else None, ''.join(reversed(lines) if order else lines),
                     order) if lines else text
        if new != text:
            save(index, first, new, written)
        else:
            written.append(index)


def fetched_text(where):
    """The file as the fetched tip holds it; '' where there is no origin, branch or file."""
    code, out, _err = common.git(paths.REPO_ROOT, 'remote')
    if code != 0 or 'origin' not in out.split():
        print(f'{SCRIPT}: no origin remote; the quarantine scan reads the working tree only')
        return ''
    code, _out, err = common.git(paths.REPO_ROOT, 'fetch', '--quiet', 'origin')
    if code != 0:
        raise CannotRun(f'git fetch origin failed before the quarantine scan: {err}')
    code, branch, _err = common.git(paths.REPO_ROOT, 'symbolic-ref', '--short', 'HEAD')
    if code != 0:
        print(f'{SCRIPT}: no branch checked out; the quarantine scan reads the working tree only')
        return ''
    code, text, _err = common.git(paths.REPO_ROOT, 'show',
                                  f'refs/remotes/origin/{branch.strip()}:{memory_common.rel(where)}')
    return text if code == 0 else ''


def has_key(text, close, figure):
    head = f'[{close.date}] (task-id: {close.task}): Cross-figure rule\nTarget figure: {figure}\n'
    for block in text.split(head)[1:]:
        lines = block.split('\n')
        origin = next((line for line in lines[:8] if line.startswith('Origin: ')), '')
        if f'session:{close.session_id}:' in origin:
            return True
    return False


def write_quarantine(close, items, written):
    by_figure = {}
    for item in items:
        if item.kind == memory_common.QUARANTINE:
            by_figure.setdefault(item.figure, []).append(item)
    for figure, group in by_figure.items():
        folder = memory_common.figure_memory_dir(figure)
        where = folder / 'quarantine.md'
        first = where.read_bytes() if where.is_file() else None
        text = first.decode('utf-8') if first is not None else ''
        learnings = []
        for item in group:
            rule = item.text('rule_that_should_have_fired')
            learning = item.text('description').strip()
            if rule.strip().lower() != memory_common.NONE:
                learning += f' Rule that should have fired: {memory_common.stripped(rule)}.'
            learnings.append(learning)
        # The fetched tip's entry counts as written only where a merge is still to bring it in: HEAD does not hold
        # it, and the tip holds every Learning line as confirmed now. Otherwise taking
        # back, then skipping, would let the close commit delete an entry already pushed.
        tip = '' if has_key(text, close, figure) else fetched_text(where)
        _code, at_head, _err = common.git(paths.REPO_ROOT, 'show', f'HEAD:{memory_common.rel(where)}')
        to_come = (has_key(tip, close, figure) and not has_key(at_head, close, figure)
                   and all(f'\nLearning: {learning}\n' in tip for learning in learnings))
        if has_key(text, close, figure) or to_come:
            print(f'{SCRIPT}: {memory_common.rel(where)}: this close\'s entries are there already; not appended again')
            written.append(where)
            continue
        if first is None:
            text = QUARANTINE_HEAD.format(Figure=figure.capitalize(), figure=figure, front=paths.record_word('front-matter'),
                                          word=paths.record_word('group'), group=folder.parent.parent.name,
                                          procedure=quarantine_procedure())
        blocks = []
        for item, learning in zip(group, learnings):
            evidence = '; '.join(f'{e.get("kind")} {e.get("ref")}' for e in item.entry.get('evidence') or []
                                 if isinstance(e, dict)) or memory_common.NONE
            blocks.append(f'\n[{close.date}] (task-id: {close.task}): Cross-figure rule\nTarget figure: {figure}\n'
                          f'Learning: {learning}\nAuthor: {paths.reviewer_word()}\n'
                          f'Origin: session:{close.session_id}:{AGENT_ID}@{close.machine} · task {close.task} · '
                          f'{close.clock} · evidence: {evidence}\nState: quarantine\n')
        save(where, first, append(text, ''.join(blocks)), written, head=text)


# ------------------------------------------------------------------ the manifest

def manifest_text(session_id, written, notes, close_id):
    origin = (f'the input\'s {memory_common.INPUT_ENTRIES}, confirmed by {paths.user()} in chat' if close_id == INPUT_CLOSE_ID
              else f'close {close_id} of the agent-ethics entries file')
    files = []
    for where in written:
        name = memory_common.rel(where)
        if name not in files:
            files.append(name)
    listing = 'files-written:\n' + ''.join(f'- {f}\n' for f in files) if files else 'files-written: none\n'
    said = [f'written by {AGENT_ID} from {origin}'] + notes + [
        'sensitive-material: the script restates and withholds nothing; the parent\'s answer at the reflection is the '
        'input\'s sensitive-material']
    return (f'{paths.reviewer()} manifest — {session_id}\nstatus: complete\n{listing}'
            f'sensitive-material: none\nnotes: {"; ".join(said)}\n')


def write_manifest(folder, data, text, close_id, explicit=None):
    """Into close-input.yaml's reviewer-manifest, where m7-discovered is not true; always into memory-written.yaml,
    with the digest of what was written from, and the `--entries` file where one was given."""
    record = {'close-id': close_id, memory_common.WRITTEN_SOURCE: EDITS['source'], 'manifest': text}
    if explicit:
        record[memory_common.WRITTEN_ENTRIES] = str(Path(explicit).resolve())
    where = folder / WRITTEN_NAME
    with open(where, 'w', encoding='utf-8', newline='') as out:
        out.write(yaml.safe_dump(record, sort_keys=False, allow_unicode=True))
    if data.get('m7-discovered') is True:
        print(f'{SCRIPT}: m7-discovered is true: {paths.reviewer()} is dispatched for the hollow-pass correction alone, and '
              'its manifest goes in reviewer-manifest; these files are claimed through this run\'s run-time row')
        return
    place = folder / common.INPUT_NAME
    first = place.read_bytes()
    given = common.read_yaml(place, 'the parent writes it before the close scripts run')
    for old, new in common.renamed_keys().items():
        if new == MANIFEST and old in given:
            raise Refused(f'close-input.yaml carries {old}, which is renamed {new}; write {new}')
    held = given.get(MANIFEST)
    if held is not None and (not isinstance(held, dict) or held.get('agent-ids') != [AGENT_ID]):
        raise Refused(f'close-input.yaml\'s {MANIFEST} already holds the {paths.reviewer()} agent\'s manifest; '
                      f'this close dispatched {paths.reviewer()}, so the script does not write over it')
    given[MANIFEST] = {'agent-ids': [AGENT_ID], 'manifest': text}
    new = yaml.safe_dump(given, sort_keys=False, allow_unicode=True)

    def check(_old, back):
        if yaml.safe_load(back) != given:
            raise Refused(f'{place} does not read back with the manifest')
    if new.encode('utf-8') != first:
        common.save_checked(place, first, new, check)


def pair_alone(pairs, clock):
    """`--pair <lesson> <gotcha>`, outside any close: each names the other by a line beneath it, where it does not
    already, for re-pairing existing entries. Refused, nothing written, where an id is of
    the wrong kind or names no entry."""
    date = common.record_date(clock)
    g_where, l_where = paths.GOTCHAS, paths.LESSONS
    g_first, l_first = g_where.read_bytes(), l_where.read_bytes()
    g_text, l_text = g_first.decode('utf-8'), l_first.decode('utf-8')
    problems = []
    for lesson, gotcha in pairs:
        if not re.fullmatch(rf'(?:[A-Z]+-)*{memory_common.MARK[memory_common.LESSON]}-\d+', lesson) \
                or memory_common.entry_block(l_text, lesson) is None:
            problems.append(f'{lesson!r} names no lesson in {memory_common.rel(l_where)}')
        if not re.fullmatch(rf'(?:[A-Z]+-)*{memory_common.MARK[memory_common.GOTCHA]}-\d+', gotcha) \
                or memory_common.entry_block(g_text, gotcha) is None:
            problems.append(f'{gotcha!r} names no gotcha in {memory_common.rel(g_where)}')
    if problems:
        raise Refused('nothing written: --pair takes a lesson id then a gotcha id: ' + '; '.join(problems))
    g_new, l_new = g_text, l_text
    for lesson, gotcha in pairs:
        g_new = with_pair_line(g_new, gotcha, PAIR_LABEL[memory_common.GOTCHA], lesson, date)
        l_new = with_pair_line(l_new, lesson, PAIR_LABEL[memory_common.LESSON], gotcha, date)
    written = []
    for where, first, old, new in ((g_where, g_first, g_text, g_new), (l_where, l_first, l_text, l_new)):
        if new != old:
            save(where, first, new, written)
    print(f'{SCRIPT}: --pair: ' + (', '.join(memory_common.rel(w) for w in written) + ' written' if written
                                   else 'every pairing is there already; nothing written'))
    return 0


def run(args):
    clock = common.clock_now(args)
    if args.pair:
        return pair_alone(args.pair, clock)
    session_id, folder, facts, data, stamps = common.read_close()
    kind, where, source = source_of(session_id, data, args.entries)
    log = folder / EDITS_NAME
    if kind == 'absent' and (log.is_file() or (folder / WRITTEN_NAME).is_file()):
        raise Refused('this close has written its memory from confirmed entries, and now holds none; nothing is taken '
                      'back. To withdraw an item, put it back with the others and set its destination to `none`')
    if kind == 'absent':
        raise Absent(f'no entries file at {where} (from {source}), and the input has no {memory_common.INPUT_ENTRIES}; '
                     f'the close dispatches {paths.reviewer()} as before')
    if kind == 'input':
        close_id = INPUT_CLOSE_ID
        confirmed, rejected = memory_common.input_entries(data), []
    else:
        records = memory_common.read_records(where)
        close_id = newest_close(records, session_id, where)
        confirmed, rejected = close_entries(records, close_id)
    items, notes = memory_common.plan(confirmed, rejected, data)
    close = Close(session_id, facts, data, clock)
    digest = memory_common.source_digest(session_id, data, args.entries)
    take_back(log, digest, stamps)
    EDITS.update(log=log, source=digest)
    written = []
    write_stores(close, items, written)
    write_rules(close, items, written)
    write_projects(close, items, written)
    write_memory(close, items, data, written)
    write_quarantine(close, items, written)
    text = manifest_text(session_id, written, notes, close_id)
    write_manifest(folder, data, text, close_id, args.entries)
    print(f'{SCRIPT}: {len(items)} entries placed, {len(WROTE)} files changed this run')
    print(text, end='')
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
    parser.add_argument('--entries', help="the session's agent-ethics entries file, where not found as the skill "
                        'finds it')
    parser.add_argument('--pair', nargs=2, action='append', metavar=('LESSON', 'GOTCHA'),
                        help='outside a close: name a lesson and a gotcha to each other by a line beneath each')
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
