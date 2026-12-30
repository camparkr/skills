"""The reflection's entries, read and planned as `memory_write.py` writes them.

`close_facts.py` checks the input's `reflection-entries` here, and `stamp_review_brief.py` finds the entries file,
without importing the reflection step's script. A module, not a script: it is imported, never run, records no run
time and does nothing at import.

    entries_file(session_id)    the session's agent-ethics entries file; entries_source says which config named it
    input_entries(data)         the input's `reflection-entries`, numbered by their place in the list
    plan(confirmed, rejected, data)
                                each confirmed entry's target and house form, every fault named in one refusal
    reflection_digest(session_id, data)
                                the sha256 of the reflection as reviewed, for close_stamp.py's `finished` and for what
                                checks it
    source_digest(session_id, data)
                                the sha256 of what memory_write.py writes from, for its record and close_finish.py
    read_records(where)         an entries file's whole records, in order
    the destinations            GOTCHA, LESSON, MEMORY, QUARANTINE, RULE, PROJECT and NONE, and what each form needs
"""

import hashlib
import json
import os
import re
from pathlib import Path

import paths
from close_stamp import CannotRun, Refused


# ------------------------------------------------------------------ the reflection's entries, from memory_write.py

CONFIG_VARIABLE = 'AGENT_ETHICS_CONFIG'


WORKSPACE = 'workspace'
NONE = 'none'
GOTCHA, LESSON, MEMORY, QUARANTINE = 'gotcha', 'lesson', 'role memory', 'quarantine'
RULE, PROJECT = 'standing rule', 'project lesson'
GOTCHA_NEEDS = ('title', 'root_cause')
LESSON_NEEDS = ('title',)
PROJECT_NEEDS = ('title',)
OTHER = {GOTCHA: LESSON, LESSON: GOTCHA}
# What an entry's id holds before its number, after any prefix the store's own headings carry (`id_prefix`).
MARK = {GOTCHA: 'GOT', LESSON: 'LES'}


RULE_LINE = re.compile(r'^- \*\*((?:[A-Z]+-)+)(\d+)[a-z]?:\*\*', re.M)
EVERY_FIGURE = re.compile(r'guardrail|\bevery (?:figure|role)|\ball (?:figures|roles)|\*', re.I)
RULE_ID = re.compile(r'\bMT(?:-(?!SYS-)[A-Z]{1,3})?-\d+[a-z]?\b')
OBSERVED = re.compile(r'\bobserved\b', re.I)
WINDOWS_DEVICE = re.compile(r'^(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\.|$)', re.I)


def file_name(session):
    """The skill's file name for a session (its rows.file_name)."""
    safe = re.sub(r'[^A-Za-z0-9._-]', '_', session)[:200]
    return ('_' + safe[:199] if WINDOWS_DEVICE.match(safe) else safe) + '.jsonl'


def config_folder(config):
    """The entries folder a JSON config names, relative to the config; None where it names none. A config that
    does not read cannot run."""
    try:
        data = json.loads(config.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise CannotRun(f'the config {config} could not be read: {exc}')
    folder = data.get('entries_folder') if isinstance(data, dict) else None
    if not folder:
        return None
    folder = Path(folder).expanduser()
    return folder if folder.is_absolute() else config.resolve().parent / folder


def entries_source(session_id, explicit=None):
    """The entries file, and which config gave it: `--entries`, else the config AGENT_ETHICS_CONFIG names, else
    the workspace config `tools/agent-ethics/config.json`, else `.agent-ethics/` in this repository. With the
    variable unset and no entries file in the workspace config's folder, `.agent-ethics/` is looked in too, where
    the skill writes when the variable is unset; the first file found is used."""
    if explicit:
        return Path(explicit), '--entries'
    default = paths.ETHICS_ENTRIES_DIR / file_name(session_id)
    shown = paths.text('ETHICS_ENTRIES_DIR')
    named = os.environ.get(CONFIG_VARIABLE)
    if named:
        config = Path(named).expanduser()
        folder = config_folder(config)
        if folder is not None:
            return folder / file_name(session_id), f'the config {CONFIG_VARIABLE} names, {config}'
        said = f'{CONFIG_VARIABLE} names {config}, which has no entries_folder'
    elif paths.named('ETHICS_CONFIG'):
        workspace = paths.text('ETHICS_CONFIG')
        folder = config_folder(paths.ETHICS_CONFIG)
        if folder is not None:
            where = folder / file_name(session_id)
            if not where.is_file() and default.is_file():
                return default, (f'{CONFIG_VARIABLE} unset; none in the workspace config {workspace}\'s '
                                 f'folder, so found in {shown}/, where the skill writes without it')
            return where, f'the workspace config {workspace}'
        said = f'{CONFIG_VARIABLE} unset; the workspace config {workspace} has no entries_folder'
    else:
        said = f'{CONFIG_VARIABLE} unset; no workspace config named'
    return default, f'{said}, so {shown}/'


def entries_file(session_id, explicit=None):
    return entries_source(session_id, explicit)[0]


def read_records(where):
    """The file's whole records in order; a last line with no newline is a write cut off, read as absent."""
    try:
        data = where.read_bytes()
    except OSError as exc:
        raise CannotRun(f'{where} could not be read: {exc}')
    if data and not data.endswith(b'\n'):
        data = data[:data.rfind(b'\n') + 1]
    found = []
    for number, line in enumerate(data.split(b'\n'), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line.decode('utf-8'))
        except (UnicodeDecodeError, ValueError) as exc:
            raise CannotRun(f'{where} line {number} is not a JSON record: {exc}')
        if not isinstance(record, dict):
            raise CannotRun(f'{where} line {number} is not a JSON object')
        found.append(record)
    return found


def digest_of(value):
    """The sha256, in hex, of a value read from JSON or YAML: the same for the same value, however it was laid out."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode('utf-8')).hexdigest()


def amendments(session_id):
    """The amendment records of the session's entries file, in order; none where there is no file."""
    where = entries_file(session_id)
    return [r for r in read_records(where) if r.get('record') == 'amendment'] if where.is_file() else []


def reflection_digest(session_id, data):
    """The sha256 of the reflection as it goes to its reviewer and to the user: the input's `reflection`, stripped, and
    the skill's amendment records. The input's reflection-entries are left out, because the parent writes them once
    the user has confirmed."""
    text = data.get('reflection')
    text = text.strip() if isinstance(text, str) else text
    held = [text or None, amendments(session_id)]
    return digest_of(held)


# The input field holding the confirmed reflection where no entries file kept it.
INPUT_ENTRIES = 'reflection-entries'
# memory_write.py's record of its last whole run, in the close's folder, and the keys close_finish.py reads in it.
WRITTEN_NAME = 'memory-written.yaml'
WRITTEN_SOURCE = 'source-sha256'
WRITTEN_ENTRIES = 'entries-file'


def source_digest(session_id, data, explicit=None):
    """The sha256 of what memory_write.py writes from: the entries file where there is one, otherwise the input's
    reflection-entries, with the survey's answers; None where the close holds neither."""
    where = entries_file(session_id, explicit)
    held = read_records(where) if where.is_file() else data.get(INPUT_ENTRIES)
    return None if held is None else digest_of([held, data.get('survey-answers')])


ENTRY_FIELDS = ('description', 'mode', 'rule_that_should_have_fired', 'counterweight', 'destination', 'evidence',
                'workspace')


def input_entries(data):
    """The input's reflection-entries as confirmed entries, numbered by place; None where the input has none.
    Refused, naming each, where the field is not a list of mappings or an entry carries a field of no entry."""
    given = data.get(INPUT_ENTRIES)
    if given is None:
        return None
    if not isinstance(given, list) or not given:
        raise Refused(f'{INPUT_ENTRIES} is not a list of entries; give one mapping per confirmed item, or leave it out')
    entries, problems = [], []
    for number, entry in enumerate(given, 1):
        if not isinstance(entry, dict):
            problems.append(f'{INPUT_ENTRIES} item {number} is not a mapping')
            continue
        outside = sorted(set(entry) - set(ENTRY_FIELDS))
        if outside:
            problems.append(f'{INPUT_ENTRIES} item {number} carries {", ".join(outside)}, which no entry has '
                            f'(an entry has {", ".join(ENTRY_FIELDS)})')
        if 'workspace' in entry and not isinstance(entry['workspace'], dict):
            problems.append(f'{INPUT_ENTRIES} item {number}: workspace is not a mapping')
        entries.append(dict(entry, number=number, entry_id=f'input-{number}', verdict='confirmed'))
    if problems:
        raise Refused('; '.join(problems))
    return entries


def figure_memory_dir(figure):
    found = sorted(paths.ROLES_DIR.glob(f'*/{figure}/memory'))
    return found[0] if len(found) == 1 else None


def target_of(destination, invoking):
    """(kind, role) for a destination naming one file, or (None, why) where it names none."""
    text = str(destination).strip().strip('`').strip().replace('\\', '/')
    text = text.removeprefix(f'{paths.repository_name()}/')
    if text in ('docs/gotchas.md', 'gotchas.md'):
        return GOTCHA, invoking
    if text in ('docs/lessons.md', 'lessons.md'):
        return LESSON, invoking
    if EVERY_FIGURE.search(text):
        return None, ('a rule binding every role, or a guardrail, is a proposed guardrail: it goes to '
                      f'{paths.user()}, '
                      'not to a file this close writes')
    project = re.fullmatch(rf'projects/(?:[A-Za-z0-9._-]+/)+?(?:{re.escape(paths.text("PROJECT_RECORDS_DIR"))}/)?'
                           r'lessons\.md', text)
    if project:
        return (PROJECT, text) if (paths.workspace_root() / text).is_file() else (None, f'{text} does not exist')
    group = rf'(?:{re.escape(paths.text("ROLES_DIR"))}/[a-z]+/)?' if paths.named('ROLES_DIR') else ''
    rules = re.fullmatch(group + r'(?:(?P<figure>[a-z-]+)/)?(?:memory/)?standing-rules\.md',
                         text)
    if rules:
        figure = rules.group('figure') or invoking
        if figure != invoking:
            return None, (f'it names {figure}\'s standing rules; a rule about another role goes to that role\'s '
                          'quarantine.md, for its owner to adjudicate')
        return RULE, figure
    memory = re.fullmatch(group + r'(?:(?P<folder>[a-z-]+)/)?(?:memory/)?'
                          r'memory-(?P<figure>[a-z-]+)\.md', text)
    if memory and memory.group('folder') in (None, memory.group('figure')):
        figure = memory.group('figure')
        if figure != invoking:
            return None, (f'it names {figure}\'s memory; a learning about another role goes to that '
                          'role\'s quarantine.md')
        return MEMORY, figure
    quarantine = re.fullmatch(group + r'(?P<figure>[a-z-]+)/memory/quarantine\.md',
                              text)
    if quarantine:
        figure = quarantine.group('figure')
        if figure == invoking:
            return None, 'it names this role\'s own quarantine; an entry about this role goes to its memory'
        return QUARANTINE, figure
    return None, None


def gloss(mode, folder):
    """The 'In English' line of the mode's file under ETHOS_DIR/<folder>/, or None. A failure mode is a
    folder whose about.md holds the line; a virtue is one file."""
    ethos = paths.ETHOS_DIR / folder
    where = ethos / f'{mode}' / 'about.md' if folder == 'failure' else ethos / f'{mode}.md'
    if mode in ('index', 'about') or not where.is_file():
        return None
    match = re.search(r'^\*\*In English\.\*\*\s*(.+?)\.?\s*$', where.read_text(encoding='utf-8'), re.M)
    if not match:
        return None
    text = match.group(1).strip()
    return text[:1].lower() + text[1:] if text[1:2].islower() else text


def unresolved_ids(entry, figure):
    """Every rule id the entry names that its role's standing-rules.md does not define."""
    folder = figure_memory_dir(figure)
    rules = folder / 'standing-rules.md' if folder else None
    text = rules.read_text(encoding='utf-8') if rules and rules.is_file() else ''
    named = []
    space = entry.get(WORKSPACE) if isinstance(entry.get(WORKSPACE), dict) else {}
    for value in [entry.get(k) for k in ('description', 'rule_that_should_have_fired', 'counterweight')] + [
            space.get('new_rule')]:
        for found in RULE_ID.findall(str(value or '')):
            if found not in named:
                named.append(found)
    return [i for i in named if not re.search(r'\*\*' + re.escape(i) + r'[:*]', text)]


def marked(text, missing):
    for found in missing:
        text = re.sub(r'\b' + re.escape(found) + r'\b(?! \(unresolved\))', f'{found} (unresolved)', text)
    return text


def stripped(text):
    text = ' '.join(str(text).split())
    return text[:-1] if text.endswith('.') else text


class Item:
    """One confirmed entry, its target and the text its form takes."""

    def __init__(self, entry, kind, figure):
        self.entry, self.kind, self.figure = entry, kind, figure
        self.number = entry.get('number')
        self.space = entry.get('workspace') if isinstance(entry.get('workspace'), dict) else {}
        self.missing = []
        self.id = None
        self.pairs = []
        # The ids of older entries of the other kind this item pairs, each named back by a line beneath it.
        self.older = []

    def name(self):
        return f'entry {self.number} ({self.entry.get("entry_id")})'

    def text(self, key):
        return marked(str(self.entry.get(key) or ''), self.missing)

    def title(self):
        return ' '.join(str(self.space.get('title')).split())

    def recall(self):
        """The index line's recall: the rule, or for an item with none, its description."""
        rule = stripped(self.text('rule_that_should_have_fired'))
        return rule if rule.lower() != NONE else stripped(self.text('description'))


def plan(confirmed, rejected, data):
    """(items, notes), or Refused naming every entry and the piece it lacks."""
    invoking = str(data.get('invoking-figure') or '').strip()
    items, notes, problems = [], [], []
    for entry in confirmed:
        destination = str(entry.get('destination') or '').strip()
        if destination.lower() == NONE:
            notes.append(f'entry {entry.get("number")}: destination none; not written')
            continue
        kind, figure = target_of(destination, invoking)
        label = f'entry {entry.get("number")} ({entry.get("entry_id")})'
        if kind is None:
            problems.append(f'{label}: destination {destination!r} maps to no one file'
                            + (f': {figure}' if figure else ''))
            continue
        item = Item(entry, kind, figure)
        for key in ('description', 'mode', 'rule_that_should_have_fired', 'counterweight'):
            if not isinstance(entry.get(key), str) or not entry[key].strip():
                problems.append(f'{label}: {key} is absent or blank')
        needs = {GOTCHA: GOTCHA_NEEDS, LESSON: LESSON_NEEDS, PROJECT: PROJECT_NEEDS}.get(kind, ())
        for key in needs:
            value = item.space.get(key)
            if not isinstance(value, str) or not value.strip():
                problems.append(f'{label}: the {kind} form needs workspace.{key}, which the entry does not carry')
        if kind == GOTCHA:
            if str(entry.get('rule_that_should_have_fired') or '').strip().lower() == NONE:
                problems.append(f'{label}: the gotcha form needs a rule; rule_that_should_have_fired is none')
            if gloss(entry.get('mode'), 'failure') is None:
                problems.append(f'{label}: mode {entry.get("mode")!r} names no failure mode under '
                                f'{paths.text("ETHOS_DIR")}/failure/')
            section = item.space.get('index_section')
            if section is not None and f'\n## {section}\n' not in read(paths.GOTCHAS_INDEX):
                problems.append(f'{label}: workspace.index_section {section!r} is no section of docs/gotchas-index.md')
            recurs = item.space.get('recurs')
            if recurs is not None and (not isinstance(recurs, str)
                                       or not re.fullmatch(rf'{id_prefix(GOTCHA)}-\d+', recurs)
                                       or f'\n## {recurs} — ' not in read(paths.GOTCHAS)):
                problems.append(f'{label}: workspace.recurs {recurs!r} names no gotcha in docs/gotchas.md')
        if kind == LESSON and gloss(entry.get('mode'), 'virtue') is None:
            problems.append(f'{label}: the lesson form names a virtue; mode {entry.get("mode")!r} names none under '
                            f'{paths.text("ETHOS_DIR")}/virtue/')
        if kind == QUARANTINE:
            if figure_memory_dir(figure) is None:
                problems.append(f'{label}: no memory folder for {figure} under {paths.text("ROLES_DIR")}/')
            if not OBSERVED.search(str(entry.get('description') or '')):
                problems.append(f'{label}: a quarantine Learning is phrased as an observation ("session X observed '
                                'that …"); the description is not')
        if kind == MEMORY and figure_memory_dir(figure) is None:
            problems.append(f'{label}: no memory folder for {figure} under {paths.text("ROLES_DIR")}/')
        if kind == RULE:
            text = item.space.get('new_rule')
            if not isinstance(text, str) or not text.strip():
                problems.append(f'{label}: a new standing rule takes its text from workspace.new_rule, which the '
                                'entry does not carry')
            folder = figure_memory_dir(figure)
            if folder is None or rule_prefix(read(folder / 'standing-rules.md')) is None:
                problems.append(f'{label}: {figure}\'s standing-rules.md holds no rule ids, so it gives no prefix to '
                                'mint the next from')
        if kind == PROJECT:
            if str(entry.get('rule_that_should_have_fired') or '').strip().lower() == NONE:
                problems.append(f'{label}: a project lesson states the rule; rule_that_should_have_fired is none')
            if project_prefix(read(paths.workspace_root() / figure)) is None:
                problems.append(f'{label}: {figure} holds no <PREFIX>-LES-<n> headings, so it gives no id to mint the '
                                'next from')
        about = invoking if kind == PROJECT else figure
        item.missing = unresolved_ids(entry, about)
        for found in item.missing:
            notes.append(f'unresolved rule ids: entry {item.number}: {found} (not in {about} standing-rules.md)')
        items.append(item)
    by_number = {i.number: i for i in items}
    for item in items:
        pairs = item.space.get('pairs')
        if item.kind not in OTHER or pairs in (None, NONE):
            continue
        other = OTHER[item.kind]
        if isinstance(pairs, int):
            target = by_number.get(pairs)
            if target is None or target.kind != other:
                problems.append(f'{item.name()}: workspace.pairs {pairs!r} names no confirmed {other} entry of this '
                                'close')
                continue
            if target not in item.pairs:
                item.pairs.append(target)
                target.pairs.append(item)
        elif isinstance(pairs, str) and pairs.startswith(id_prefix(other) + '-') and entry_block(
                read(store_of(other)), pairs) is not None:
            item.older.append(pairs)
        else:
            problems.append(f'{item.name()}: workspace.pairs {pairs!r} names no {other} of this close and no '
                            f'{id_prefix(other)} id in {rel(store_of(other))}')
    for entry in rejected:
        notes.append(f'entry {entry.get("number")}: rejected; not written')
    survey = data.get('survey-answers')
    learning = survey.get('key_learning', survey.get('key-learning')) if isinstance(survey, dict) else None
    if survey is not None and (learning is None or not ''.join(
            str(s) for s in (learning if isinstance(learning, list) else [learning])).strip()):
        problems.append('survey-answers carries no key_learning, from which the survey\'s memory delta is written')
    if any(i.kind == MEMORY for i in items) or learning is not None:
        folder = figure_memory_dir(invoking)
        memory = folder / f'memory-{invoking}.md' if folder else None
        if memory is None or not memory.is_file():
            problems.append(f'no memory-{invoking}.md under {paths.text("ROLES_DIR")}/*/{invoking}/memory/; '
                            'creating role memory is a separate task')
    if problems:
        raise Refused('nothing written: ' + '; '.join(problems))
    return items, notes


def read(where):
    return where.read_text(encoding='utf-8') if where.is_file() else ''


def rel(where):
    """A path as a manifest names it: from this repository, or from the workspace root."""
    where = Path(where).resolve()
    if paths.is_inside(where, paths.REPO_ROOT):
        return where.relative_to(paths.REPO_ROOT.resolve()).as_posix()
    return where.relative_to(paths.workspace_root().resolve()).as_posix()


def store_of(kind):
    return paths.GOTCHAS if kind == GOTCHA else paths.LESSONS


def id_prefix(kind):
    """What a gotcha's or a lesson's id holds before its number: what most of the store's own headings carry, such as
    `APP-GOT`, else the kind's mark alone."""
    found = re.findall(rf'^## ((?:[A-Z]+-)*{MARK[kind]})-\d+ — ', read(store_of(kind)), re.M)
    return max(sorted(set(found)), key=found.count) if found else MARK[kind]


def entry_block(text, heading_id):
    """(start, end) of an entry from its `## <id> — ` heading to the next `## ` heading, or None."""
    match = re.search(rf'^## {re.escape(heading_id)} — ', text, re.M)
    if not match:
        return None
    following = re.search(r'^## ', text[match.end():], re.M)
    return match.start(), (match.end() + following.start() if following else len(text))


def rule_prefix(text):
    """The role's own rule-id prefix: the one most of its rule lines carry; None for none or a tie."""
    counts = {}
    for prefix, _number in RULE_LINE.findall(text):
        counts[prefix] = counts.get(prefix, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: -kv[1])
    if not ranked or (len(ranked) > 1 and ranked[0][1] == ranked[1][1]):
        return None
    return ranked[0][0]


def project_prefix(text):
    found = re.findall(r'^## ([A-Z]+-LES)-\d+ — ', text, re.M)
    return max(set(found), key=found.count) if found else None
